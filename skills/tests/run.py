#!/usr/bin/env python3
"""Regression tests for a skill's review stage.

Each case contains a context and a list of asserts. Each assert names a variant,
lists its selected blocks, optionally restricts `files` to a subset of the
case fixtures, optionally adds assert-specific `context` text to the review
prompt, and supplies its complete expectation in `expect`. The judge answers
YES or NO based on that expectation and the variant's review. Product cases set
`"product": true`, which grants workspace write access and asks for only the
highest-impact finding; the code-style skill covers code, documentation, and
product behavior.

`--skill` selects the skill under test (default code-style); its cases live in
`skills/<skill>/tests/cases` and its SKILL.md supplies the blocks.

SKILL.md delimits every selectable block with paired `<block name="id">` ...
`</block>` tags, using dotted hierarchical ids
(e.g. rules.separate-paths, rules.cohesion.module). A block may wrap a heading section
or a single paragraph; nesting expresses containment. Variants are built from
these ids and the markers are stripped from the text sent to the model; the
install scripts strip them from the deployed skill.
Text outside the blocks is the common baseline, present in every variant.

Fixtures stay simple but complete: self-contained units (package/imports,
includes, shebang, and minimal stubs for referenced symbols) so reviews judge
the intended rule, not missing scaffolding.
Cases that need a repository set context.source.url and context.source.commit
to a Git URL and full commit ID. Each review gets a checkout in source/ from
a shared local cache.

Three backends are supported:
  pi       - pi CLI with --skill (default)
  codex    - codex exec with the skill inlined in the prompt, run in an isolated
             HOME/CODEX_HOME so it cannot auto-load ~/.agents/skills (which would
             contaminate reduced-block variants).
  opencode - opencode run --standalone with the skill inlined in the prompt, in
             an isolated HOME/XDG layout (own config, data, cache, state and
             agents dirs; credentials imported from the real store).

From the repository root
  python3 skills/tests/run.py
  python3 skills/tests/run.py --skill doc-writing --backend opencode --model alibaba-token-plan-cn/qwen4-max
  python3 skills/tests/run.py --backend codex --model gpt-6.2-sol
  python3 skills/tests/run.py --backend opencode --model alibaba-token-plan-cn/qwen4-max
  python3 skills/tests/run.py --case repeated --jobs 4
  python3 skills/tests/run.py --judge-backend codex --judge-model gpt-6.2-sol
  python3 skills/tests/run.py --list
  python3 skills/tests/run.py --case finder-paste
  python3 skills/tests/run.py --reeval skills/code-style/tests/results/<ts>
"""
import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parents[1]
SKILL_RESOURCES = {
    "code-style": (),
    "code-writing": (),
    "doc-writing": (
        "reference/html-report.md", "reference/components.md",
        "reference/diagrams.md", "reference/notebook.css",
        "reference/outline.js", "reference/validate.py",
    ),
}
BACKENDS = ("pi", "codex", "opencode")
REAL_HOME = Path.home()
CODEX_DEFAULT_MODEL = "gpt-6.2-sol"
OPENCODE_DEFAULT_MODEL = "alibaba-token-plan-cn/qwen4-max"
# opencode's review tools mirror pi's read,grep,find,ls (plus bash for product
# cases); everything else is denied so the run stays read-only.
OPENCODE_TOOL_DENIES = ["webfetch", "websearch", "task", "skill", "question",
                        "external_directory"]

BLOCK_OPEN = re.compile(r'^<block\s+name="([a-z0-9.\-]+)"[^>]*>\s*$')
BLOCK_CLOSE = re.compile(r"^</block\s*>\s*$")


def block_spans(skill_text):
    """Return (id, start, end) tuples in document order; [start, end) spans the
    open marker line through the close marker line."""
    lines = skill_text.splitlines(keepends=True)
    stack, regions = [], []
    for i, ln in enumerate(lines):
        mo = BLOCK_OPEN.match(ln)
        if mo:
            stack.append((mo.group(1), i))
        elif BLOCK_CLOSE.match(ln):
            if not stack:
                raise SystemExit("block close without open")
            bid, start = stack.pop()
            regions.append((bid, start, i + 1))
    if stack:
        raise SystemExit(f"block not closed: {stack[-1][0]}")
    regions.sort(key=lambda r: r[1])
    return regions


def skill_variant(skill_text, include):
    """Drop unselected blocks; a block's own text (lines outside its children)
    survives when the block is selected or has a selected descendant.
    Selected blocks survive whole; markers removed."""
    include = set(include)
    lines = skill_text.splitlines(keepends=True)
    regions = block_spans(skill_text)
    selected = [(s, e) for bid, s, e in regions if bid in include]
    keep = [True] * len(lines)
    for bid, start, end in regions:
        if bid in include:
            continue
        if any(s <= start and end <= e or start <= s and e <= end
               for s, e in selected):
            continue
        # Close markers are stripped later; skip them so the drop reaches the
        # blank lines beyond a surviving parent's close.
        while end < len(lines) and (not lines[end].strip()
                                    or BLOCK_CLOSE.match(lines[end])):
            end += 1
        keep[start:end] = [False] * (end - start)
    return "".join(ln for ln, k in zip(lines, keep) if k
                   and not BLOCK_OPEN.match(ln) and not BLOCK_CLOSE.match(ln))


def validate_assert(case_name, assertion):
    if not ({"name", "blocks", "expect"} <= assertion.keys()
            <= {"name", "blocks", "expect", "files", "context"}):
        raise SystemExit(
            f"{case_name}: each assert must contain name, blocks, expect, "
            "and optional files and context")
    name = assertion["name"]
    expect = assertion["expect"]
    if not isinstance(expect, str) or not expect.strip():
        raise SystemExit(f"{case_name}: {name}: expect must be nonempty text")
    files = assertion.get("files")
    if files is not None and (
            not isinstance(files, list) or not files
            or not all(isinstance(f, str) and f for f in files)):
        raise SystemExit(
            f"{case_name}: {name}: files must be a nonempty list of paths")
    context = assertion.get("context")
    if context is not None and (
            not isinstance(context, str) or not context.strip()):
        raise SystemExit(f"{case_name}: {name}: context must be nonempty text")


def load_cases(tests, substr):
    cases = []
    for d in sorted((tests / "cases").iterdir()):
        if not d.is_dir() or not (d / "case.json").exists():
            continue
        if substr and substr not in d.name:
            continue
        meta = json.loads((d / "case.json").read_text())
        if not {"context", "asserts"} <= meta.keys() <= {"context", "asserts", "product"}:
            raise SystemExit(
                f"{d.name}: case must contain context and asserts, optional product")
        if not isinstance(meta.get("product", False), bool):
            raise SystemExit(f"{d.name}: product must be true or false")
        ctx = meta["context"]
        files = ctx.get("files") or sorted(
            p.name for p in d.iterdir() if p.is_file() and p.name != "case.json"
        )
        for assertion in meta["asserts"]:
            validate_assert(d.name, assertion)
        cases.append({"id": d.name, "dir": d, "files": files,
                      "product": meta.get("product", False),
                      "context": ctx,
                      "asserts": meta["asserts"]})
    return cases


def case_variants(case, skill_text):
    """Map assert name -> skill variant from the assert's selected blocks."""
    known = {bid for bid, _, _ in block_spans(skill_text)}
    for a in case["asserts"]:
        for b in a["blocks"]:
            if b not in known:
                raise SystemExit(f"block not found in SKILL.md: {b}")
    return {a["name"]: skill_variant(skill_text, a["blocks"])
            for a in case["asserts"]}


def run_cmd(cmd, timeout, cwd=None, stdin=None, env=None):
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, input=stdin, capture_output=True, text=True,
            timeout=timeout, env=env,
        )
        err = None if proc.returncode == 0 else (
            f"exit {proc.returncode}: {proc.stderr[-500:]}"
        )
        return proc.stdout, err
    except subprocess.TimeoutExpired:
        return "", f"timeout after {timeout}s"


def default_model(backend):
    if backend == "codex":
        return CODEX_DEFAULT_MODEL
    if backend == "opencode":
        return os.environ.get("OPENCODE_MODEL") or OPENCODE_DEFAULT_MODEL
    if os.environ.get("PI_MODEL"):
        prov = os.environ.get("PI_PROVIDER")
        return f"{prov}/{os.environ['PI_MODEL']}" if prov else os.environ["PI_MODEL"]
    return None


def review_prompt(case, files, skill, skill_text, inline_skill, assert_context=None):
    ctx = case["context"]
    task = ctx.get("task") or (
        f"review these files in the current directory: {', '.join(files)}"
    )
    parts = [f"Apply the {skill} skill to {task}."]
    if ctx.get("background"):
        parts.append("Background: " + ctx["background"])
    if source := ctx.get("source"):
        parts.append(f"The local checkout of {source['url']} at commit "
                     f"{source['commit']} is in source/.")
    if assert_context:
        parts.append("Additional context: " + assert_context)
    if case["product"]:
        parts.append("If any findings qualify, report only the one with the greatest "
                     "observable impact on the user's goal. Use the skill's format. "
                     "If none qualify, say so.")
    else:
        parts.append("Report all findings in the skill's format.")
    prompt = " ".join(parts)
    if inline_skill:
        prompt += f"\n\n=== {skill} skill ===\n{skill_text}\n=== end skill ==="
    return prompt


def stage_source(source, target, timeout):
    url, commit = source["url"], source["commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError(f"Expected a full commit ID for {url}, got {commit!r}")
    root = Path(os.environ.get("XDG_CACHE_HOME") or REAL_HOME / ".cache")
    cache = root / "mytoolsets" / "skill-tests" / f"{Path(url).stem}-{commit}.git"
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not cache.exists():
            with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
                subprocess.run(["git", "init", "--quiet", "--bare",
                                "--initial-branch=source", tmp], check=True)
                subprocess.run(["git", "fetch", "--quiet", "--depth=1", "--no-tags",
                                "--", url, f"{commit}:refs/heads/source"],
                               cwd=tmp, check=True, timeout=timeout)
                Path(tmp).rename(cache)
    subprocess.run(["git", "clone", "--quiet", "--no-local", "--", cache, target],
                   check=True, timeout=timeout)


def stage_case(skill, case, files, workroot, timeout):
    ws = Path(tempfile.mkdtemp(dir=workroot))
    for name in SKILL_RESOURCES[skill]:
        target = ws / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(SKILLS_DIR / skill / name, target)
    for name in files:
        target = ws / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(case["dir"] / name, target)
    if source := case["context"].get("source"):
        stage_source(source, ws / "source", timeout)
    return ws


def pi_call(args, model, timeout, cwd=None, stdin=None):
    cmd = ["pi", "-p", "--no-session", "-ne", "-ns", "-nc", "--no-mcp", *args]
    if model:
        cmd += ["--model", model]
    return run_cmd(cmd, timeout, cwd=cwd, stdin=stdin)


def codex_env(workroot):
    home = Path(tempfile.mkdtemp(dir=workroot, prefix="home-"))
    (home / ".codex").mkdir()
    (home / ".agents").mkdir()
    shutil.copy(REAL_HOME / ".codex" / "auth.json", home / ".codex" / "auth.json")
    return {**os.environ, "HOME": str(home),
            "CODEX_HOME": str(home / ".codex"),
            "AGENTS_HOME": str(home / ".agents")}


def codex_call(prompt, model, reasoning, timeout, workroot, cwd=None, sandbox="read-only"):
    outfile = Path(tempfile.mktemp(dir=workroot, suffix=".out.txt"))
    cmd = [
        "codex", "exec", "--skip-git-repo-check", "--sandbox", sandbox,
        "--ignore-user-config", "--ephemeral", "--color", "never",
        "-m", model, "-c", f'model_reasoning_effort="{reasoning}"',
        "-o", str(outfile),
    ]
    if cwd:
        cmd += ["-C", str(cwd)]
    _, err = run_cmd(cmd, timeout, cwd=cwd, stdin=prompt, env=codex_env(workroot))
    out = outfile.read_text() if outfile.exists() else ""
    return out, err


def opencode_agent_md(description, denies):
    rules = "".join(f'  - action: "{action}"\n    resource: "*"\n    effect: deny\n'
                    for action in denies)
    return (f"---\ndescription: {description}\nmode: primary\n"
            f"permissions:\n{rules}---\n")


def opencode_env(workroot):
    home = Path(tempfile.mkdtemp(dir=workroot, prefix="home-"))
    agents = home / "cfg" / "opencode" / "agents"
    for d in (agents, home / "data", home / "cache", home / "state", home / "agents"):
        d.mkdir(parents=True)
    (agents / "eval-reviewer.md").write_text(opencode_agent_md(
        "Eval reviewer (read-only)", ["edit", "bash"] + OPENCODE_TOOL_DENIES))
    (agents / "eval-reviewer-bash.md").write_text(opencode_agent_md(
        "Eval reviewer (read-only, bash)", ["edit"] + OPENCODE_TOOL_DENIES))
    (agents / "eval-judge.md").write_text(opencode_agent_md(
        "Eval judge (no tools)", ["*"]))
    env = {**os.environ, "HOME": str(home),
           "XDG_CONFIG_HOME": str(home / "cfg"),
           "XDG_DATA_HOME": str(home / "data"),
           "XDG_CACHE_HOME": str(home / "cache"),
           "XDG_STATE_HOME": str(home / "state"),
           "AGENTS_HOME": str(home / "agents")}
    raw, err = run_cmd(["opencode", "auth", "export", "--standalone"], 60)
    if err:
        raise RuntimeError(f"opencode auth export failed: {err}")
    creds = Path(tempfile.mktemp(dir=workroot, suffix=".auth.json"))
    creds.write_text(raw)
    try:
        _, err = run_cmd(["opencode", "auth", "import", "--standalone", str(creds)],
                         60, env=env)
    finally:
        creds.unlink()
    if err:
        raise RuntimeError(f"opencode auth import failed: {err}")
    return env


def opencode_call(prompt, model, agent, timeout, workroot, cwd=None):
    cmd = ["opencode", "run", "--standalone", "--format", "json",
           "--agent", agent, "--model", model, prompt]
    raw, err = run_cmd(cmd, timeout, cwd=cwd, env=opencode_env(workroot))
    texts = []
    for line in raw.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        part = event.get("part") or {}
        if event.get("type") == "text" and part.get("type") == "text":
            texts.append(part.get("text", ""))
    return "\n".join(texts), err


def call_backend(backend, prompt, model, reasoning, timeout, workroot,
                 *, cwd=None, agent=None, skill=None, tools=None,
                 sandbox="read-only"):
    if backend == "codex":
        return codex_call(prompt, model, reasoning, timeout, workroot,
                          cwd=cwd, sandbox=sandbox)
    if backend == "opencode":
        return opencode_call(prompt, model, agent, timeout, workroot, cwd=cwd)
    if tools is None:
        return pi_call(["--no-tools"], model, timeout, cwd=cwd, stdin=prompt)
    return pi_call(["--tools", tools, "--skill", str(skill), prompt],
                   model, timeout, cwd=cwd)


def review(backend, skill, skill_text, case, files, assert_context,
           model, reasoning, timeout, workroot):
    try:
        ws = stage_case(skill, case, files, workroot, timeout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return "", str(exc)
    prompt = review_prompt(case, files, skill, skill_text,
                           inline_skill=backend != "pi",
                           assert_context=assert_context)
    if backend == "pi":
        skillfile = ws / "SKILL.md"
        skillfile.write_text(skill_text)
        tools = "read,grep,find,ls" + (",bash" if case["product"] else "")
        return call_backend(backend, prompt, model, reasoning, timeout, workroot,
                            cwd=ws, skill=skillfile, tools=tools)
    if backend == "codex":
        sandbox = "workspace-write" if case["product"] else "read-only"
        return call_backend(backend, prompt, model, reasoning, timeout, workroot,
                            cwd=ws, sandbox=sandbox)
    agent = "eval-reviewer-bash" if case["product"] else "eval-reviewer"
    return call_backend(backend, prompt, model, reasoning, timeout, workroot,
                        cwd=ws, agent=agent)


def judge_assert(backend, expect, out, model, reasoning, timeout, workroot):
    prompt = f"""Does the review satisfy the expectation?
Reply with exactly one line containing YES or NO.

Expectation:
{expect}

Review:
\"\"\"
{out}
\"\"\"
"""
    if backend == "codex":
        prompt += "\nReply directly without using tools."
    raw, err = call_backend(backend, prompt, model, reasoning, timeout,
                            workroot, agent="eval-judge")
    if err:
        return None, err
    answer = raw.strip().upper()
    if answer not in ("YES", "NO"):
        return None, "judge must reply with YES or NO"
    return answer, None


def report(cases, scored, label, results):
    lines = ["| model | case | assert | result |", "|---|---|---|---|"]
    rows = []
    for c in cases:
        for a in c["asserts"]:
            s = scored[(c["id"], a["name"])]
            v = "ERR" if s["error"] or s["ok"] is None else (
                "PASS" if s["ok"] else "FAIL")
            rows.append((c, a, s, v))
            lines.append(f"| {label} | {c['id']} | {a['name']} | {v} |")
    table = "\n".join(lines)
    legend = ("\nresult: PASS = review satisfies the assert expectation; "
              "FAIL = it does not; ERR = run/judge error.\n")
    print(table + legend)
    print(f"raw outputs: {results}")
    (results / "summary.json").write_text(json.dumps(
        {"model": label, "rows": [
            {"case": c["id"], "assert": a["name"],
             "blocks": a["blocks"], "expect": a["expect"],
             "ok": s["ok"], "error": s["error"]}
            for c, a, s, _ in rows]}, indent=2))
    (results / "table.md").write_text(table + "\n")
    return rows


def main(workroot):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skill", choices=SKILL_RESOURCES, default="code-style",
                    help="skill under test; its cases live in skills/<skill>/tests/cases")
    ap.add_argument("--case", help="run cases whose id contains this substring")
    ap.add_argument("--assert", dest="assert_filter",
                    help="run asserts whose name contains this substring")
    ap.add_argument("--backend", choices=BACKENDS, default="pi",
                    help="review engine (default pi)")
    ap.add_argument("--model", help="review model; default per backend")
    ap.add_argument("--judge-backend", choices=BACKENDS, default="pi",
                    help="judge engine (default pi)")
    ap.add_argument("--judge-model", help="judge model; default per judge backend")
    ap.add_argument("--reasoning", default="medium",
                    help="codex reasoning effort (default medium)")
    ap.add_argument("--timeout", type=int, default=600, help="per-call seconds")
    ap.add_argument("--jobs", type=int, default=2, help="parallel calls")
    ap.add_argument("--list", action="store_true", help="list cases and exit")
    ap.add_argument("--reeval", metavar="DIR",
                    help="re-judge saved review outputs in DIR after tuning expect")
    args = ap.parse_args()

    skill = args.skill
    skill_dir = SKILLS_DIR / skill
    tests = skill_dir / "tests"
    saved_results = Path(args.reeval).resolve() if args.reeval else None
    cases = load_cases(tests, args.case)
    if args.assert_filter:
        for c in cases:
            c["asserts"] = [
                a for a in c["asserts"] if args.assert_filter in a["name"]
            ]
        cases = [c for c in cases if c["asserts"]]
    if not cases:
        raise SystemExit("no matching cases")
    if saved_results:
        cases = [
            case for case in cases
            if any((saved_results / f"{case['id']}.{a['name']}.txt").is_file()
                   for a in case["asserts"])
        ]
        if not cases:
            raise SystemExit("no saved reviews for the selected cases")
    if args.list:
        for c in cases:
            names = ", ".join(a["name"] for a in c["asserts"])
            print(f"{c['id']:28} {names}")
        return

    review_model = args.model or default_model(args.backend)
    judge_model = args.judge_model or default_model(args.judge_backend)
    label = f"{args.backend}:{review_model or 'default'}"
    results = saved_results
    if results is None:
        results = tests / "results" / time.strftime("%Y%m%d-%H%M%S")
        results.mkdir(parents=True)
    elif (results / "summary.json").exists():
        label = json.loads((results / "summary.json").read_text())["model"]

    items = [(c, a) for c in cases for a in c["asserts"]]

    def judge_and_save(c, a, out):
        answer, err = judge_assert(
            args.judge_backend, a["expect"], out, judge_model,
            args.reasoning, args.timeout, workroot)
        (results / f"{c['id']}.{a['name']}.judge.txt").write_text(answer or "")
        ok = answer == "YES" if answer is not None else None
        return (c["id"], a["name"]), {"ok": ok, "error": err}

    if saved_results:
        def rejudge(item):
            c, a = item
            f = results / f"{c['id']}.{a['name']}.txt"
            if not f.is_file():
                return (c["id"], a["name"]), {"ok": None, "error": "missing output"}
            return judge_and_save(c, a, f.read_text())

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            scored = dict(pool.map(rejudge, items))
    else:
        skill_text = (skill_dir / "SKILL.md").read_text()
        tasks = []
        for c in cases:
            variants = case_variants(c, skill_text)
            for a in c["asserts"]:
                tasks.append((c, a, variants[a["name"]]))

        def do_review(task):
            c, a, text = task
            files = a.get("files") or c["files"]
            out, err = review(args.backend, skill, text, c, files,
                              a.get("context"), review_model, args.reasoning,
                              args.timeout, workroot)
            (results / f"{c['id']}.{a['name']}.txt").write_text(out)
            return (c["id"], a["name"]), out, err

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            reviews = list(pool.map(do_review, tasks))

        outs = {key: out for key, out, _ in reviews}
        review_err = {key: err for key, _, err in reviews if err}

        def do_judge(item):
            c, a = item
            key = (c["id"], a["name"])
            if key in review_err:
                return key, {"ok": None, "error": review_err[key]}
            return judge_and_save(c, a, outs[key])

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            scored = dict(pool.map(do_judge, items))

    rows = report(cases, scored, label, results)
    sys.exit(1 if any(v in ("FAIL", "ERR") for _, _, _, v in rows) else 0)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="skill-test-") as workroot:
        main(Path(workroot))
