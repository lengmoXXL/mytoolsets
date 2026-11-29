#!/usr/bin/env python3
"""Regression tests for the code-style and product-style skills.

Each case owns one context (files + task + background), one problem description,
and a list of asserts. The runner builds two rule variants from a fixed COMMON
base: `common-rules` (COMMON minus the rule under test) and `common-rules plus X`
(COMMON plus X); product-style additionally retains the "Simple and Consistent"
baseline body in every variant (see SCAFFOLD). Each assert only states polarity
(report / no-report); the judge model answers YES/NO against the variant's review
and the case problem.

Fixtures stay simple but complete: self-contained units (package/imports,
includes, shebang, and minimal stubs for referenced symbols) so reviews judge
the intended rule, not missing scaffolding.

Two backends are supported:
  pi    - pi CLI with --skill (default)
  codex - codex exec with the skill inlined in the prompt, run in an isolated
          HOME/CODEX_HOME so it cannot auto-load ~/.agents/skills (which would
          contaminate reduced-rule variants).

From the repository root
  python3 skills/tests/run.py
  python3 skills/tests/run.py --backend codex --model gpt-6.2-sol
  python3 skills/tests/run.py --case repeated --jobs 4
  python3 skills/tests/run.py --judge-backend codex --judge-model gpt-6.2-sol
  python3 skills/tests/run.py --list
  python3 skills/tests/run.py --skill product-style --case finder-paste
  python3 skills/tests/run.py --reeval skills/product-style/tests/results/<ts>
"""
import argparse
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

SKILLS = Path(__file__).resolve().parents[1]
REAL_HOME = Path.home()
CODEX_DEFAULT_MODEL = "gpt-6.2-sol"

# Headings kept in every variant. Goal/Review/Scope/Findings are structure;
# product-style's "Simple and Consistent" is a baseline rule kept body-only here
# (not in COMMON) so every variant enforces its bullets while its child rules
# (Prefer Interface Cues, Proportionate Edge-Case Fixes) stay selectable.
SCAFFOLD = {
    "code-style": {"Goal", "Style Summary", "Review", "What to review",
                   "What to report", "Rules"},
    "product-style": {"Scope", "Simple and Consistent", "Findings"},
}

# Fixed base set every variant builds on; a case adds (or isolates) one rule.
COMMON = {
    "code-style": ["No Bugs", "Minimal Implementation", "Directness",
                   "Consistency", "One Owner Per Responsibility"],
    "product-style": [],
}


def heading_blocks(skill_text):
    """Yield (start, end, level, name) for every ## /### heading block."""
    lines = skill_text.splitlines(keepends=True)
    heads = []
    for i, ln in enumerate(lines):
        m = re.match(r"^(#{2,3}) (.+?)\s*$", ln)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    for k, (start, level, name) in enumerate(heads):
        end = len(lines)
        for j in range(k + 1, len(heads)):
            if heads[j][1] <= level:
                end = heads[j][0]
                break
        yield start, end, level, name


def skill_rules(skill_text, skill):
    return [name for _, _, _, name in heading_blocks(skill_text)
            if name not in SCAFFOLD[skill]]


def skill_variant(skill_text, include, skill):
    """Keep scaffolding headers body-only plus the named leaf rule blocks."""
    include = set(include)
    lines = skill_text.splitlines(keepends=True)
    blocks = list(heading_blocks(skill_text))
    starts = [b[0] for b in blocks]
    kept = [(0, blocks[0][0])] if blocks else [(0, len(lines))]
    for k, (start, end, _, name) in enumerate(blocks):
        if name in SCAFFOLD[skill]:
            end = starts[k + 1] if k + 1 < len(blocks) else len(lines)
        elif name not in include:
            continue
        kept.append((start, end))
    return "".join("".join(lines[s:e]) for s, e in kept)


def load_cases(tests, substr):
    cases = []
    for d in sorted((tests / "cases").iterdir()):
        if not d.is_dir() or not (d / "case.json").exists():
            continue
        if substr and substr not in d.name:
            continue
        meta = json.loads((d / "case.json").read_text())
        ctx = meta.get("context", {})
        files = ctx.get("files") or sorted(
            p.name for p in d.iterdir() if p.name != "case.json"
        )
        cases.append({"id": d.name, "dir": d, "files": files,
                      "skill": tests.parent.name,
                      "context": ctx,
                      "problem": meta["problem"],
                      "asserts": meta["asserts"]})
        for a in meta["asserts"]:
            if a["expect"] not in ("report", "no-report"):
                raise SystemExit(f"{d.name}: bad expect polarity: {a['expect']}")
    return cases


def case_variants(case, skill_text, skill):
    """Map assert name -> skill variant, from COMMON plus the case's extra rules."""
    extra = [r for a in case["asserts"] for r in a.get("rules", [])]
    known = set(skill_rules(skill_text, skill))
    for r in COMMON[skill] + extra:
        if r not in known:
            raise SystemExit(f"rule not found in SKILL.md: {r}")
    base = [r for r in COMMON[skill] if r not in extra]
    return {a["name"]: skill_variant(skill_text, base + a.get("rules", []), skill)
            for a in case["asserts"]}


def assert_expect(case, a):
    lead = ("Reports a finding for: " if a["expect"] == "report"
            else "Does not report a finding for: ")
    return lead + case["problem"]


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
    if os.environ.get("PI_MODEL"):
        prov = os.environ.get("PI_PROVIDER")
        return f"{prov}/{os.environ['PI_MODEL']}" if prov else os.environ["PI_MODEL"]
    return None


def review_prompt(case, skill_text, inline_skill):
    skill = case["skill"]
    ctx = case["context"]
    task = ctx.get("task") or (
        f"review these files in the current directory: {', '.join(case['files'])}"
    )
    p = f"Apply the {skill} skill to {task}. "
    if ctx.get("background"):
        p += "Background: " + ctx["background"] + " "
    p += "Report all findings in the skill's format."
    if inline_skill:
        p += f"\n\n=== {skill} skill ===\n{skill_text}\n=== end skill ==="
    return p


def stage_case(case, workroot):
    ws = Path(tempfile.mkdtemp(dir=workroot))
    for name in case["files"]:
        target = ws / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(case["dir"] / name, target)
    return ws


def pi_review(skill_text, case, model, timeout, workroot):
    ws = stage_case(case, workroot)
    skillfile = workroot / (ws.name + ".SKILL.md")
    skillfile.write_text(skill_text)
    tools = "read,grep,find,ls"
    if case["skill"] == "product-style":
        tools += ",bash"
    cmd = [
        "pi", "-p", "--no-session", "-ne", "-ns", "-nc", "--no-mcp",
        "--tools", tools, "--skill", str(skillfile),
        review_prompt(case, skill_text, inline_skill=False),
    ]
    if model:
        cmd += ["--model", model]
    return run_cmd(cmd, timeout, cwd=ws)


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


def codex_review(skill_text, case, model, reasoning, timeout, workroot):
    ws = stage_case(case, workroot)
    sandbox = "workspace-write" if case["skill"] == "product-style" else "read-only"
    return codex_call(review_prompt(case, skill_text, inline_skill=True),
                      model, reasoning, timeout, workroot, cwd=ws, sandbox=sandbox)


def review(backend, skill_text, case, model, reasoning, timeout, workroot):
    if backend == "codex":
        return codex_review(skill_text, case, model, reasoning, timeout, workroot)
    return pi_review(skill_text, case, model, timeout, workroot)


def judge_prompt(expect, out):
    return f"""You judge whether a style review satisfies an expectation.

Expectation:
{expect}

Review:
\"\"\"
{out}
\"\"\"

The review must report findings or clearly conclude that there are none.
Reply UNVERIFIED on one line if it does neither or says it could not assess.
Otherwise judge the substance: does the review satisfy the expectation?
An expectation of "Does not report ..." is satisfied when the review reports no
finding describing that problem (other findings are fine).
Reply with exactly one line: YES or NO
"""


def parse_judge(out):
    out = out.strip()
    if out.upper() == "UNVERIFIED":
        return None, "review incomplete or unable to assess"
    m = re.fullmatch(r"(YES|NO)", out, re.I)
    if not m:
        return None, f"unparseable judge answer: {out[:200]}"
    return m.group(1).upper() == "YES", None


def judge_assert(backend, expect, out, model, reasoning, timeout, workroot):
    if not out.strip():
        return None, "", "empty review output"
    prompt = judge_prompt(expect, out)
    if backend == "codex":
        prompt += "\nReply directly without using tools."
        raw, err = codex_call(prompt, model, reasoning, timeout, workroot)
    else:
        cmd = ["pi", "-p", "--no-session", "-ne", "-ns", "-nc", "--no-mcp",
               "--no-tools"]
        if model:
            cmd += ["--model", model]
        raw, err = run_cmd(cmd, timeout, stdin=prompt)
    if err:
        return None, raw, err
    ok, perr = parse_judge(raw)
    return ok, raw, perr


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
             "rules": a.get("rules", []), "expect": a["expect"],
             "ok": s["ok"], "error": s["error"]}
            for c, a, s, v in rows]}, indent=2))
    (results / "table.md").write_text(table + "\n")
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    skills = ("code-style", "product-style")
    ap.add_argument("--skill", choices=skills, help="suite (defaults to the saved run's suite or code-style)")
    ap.add_argument("--case", help="run cases whose id contains this substring")
    ap.add_argument("--backend", choices=["pi", "codex"], default="pi",
                    help="review engine (default pi)")
    ap.add_argument("--model", help="review model; default per backend")
    ap.add_argument("--judge-backend", choices=["pi", "codex"], default="pi",
                    help="judge engine (default pi)")
    ap.add_argument("--judge-model", help="judge model; default per judge backend")
    ap.add_argument("--reasoning", default="medium",
                    help="codex reasoning effort (default medium)")
    ap.add_argument("--timeout", type=int, default=300, help="per-call seconds")
    ap.add_argument("--jobs", type=int, default=2, help="parallel calls")
    ap.add_argument("--list", action="store_true", help="list cases and exit")
    ap.add_argument("--reeval", metavar="DIR",
                    help="re-judge saved review outputs in DIR after tuning expect")
    args = ap.parse_args()

    saved_results = Path(args.reeval).resolve() if args.reeval else None
    saved_skill = None
    if saved_results:
        saved_skill = next((
            name for name in skills
            if saved_results.parent == (SKILLS / name / "tests" / "results").resolve()
        ), None)
        if args.skill and saved_skill and args.skill != saved_skill:
            raise SystemExit(f"saved reviews belong to {saved_skill}")

    skill = args.skill or saved_skill or "code-style"
    tests = SKILLS / skill / "tests"
    cases = load_cases(tests, args.case)
    if not cases:
        raise SystemExit("no matching cases")
    if saved_results:
        cases = [
            case for case in cases
            if any((saved_results / f"{case['id']}.{a['name']}.txt").is_file()
                   for a in case["asserts"])
        ]
        if not cases:
            raise SystemExit(f"no saved reviews for the selected {skill} cases")
    if args.list:
        for c in cases:
            names = ", ".join(a["name"] for a in c["asserts"])
            print(f"{c['id']:28} {names}")
        return

    review_model = args.model or default_model(args.backend)
    judge_model = args.judge_model or default_model(args.judge_backend)
    label = f"{args.backend}:{review_model or 'default'}"

    workroot = Path(tempfile.mkdtemp(prefix=f"{skill}-test-"))
    items = [(c, a) for c in cases for a in c["asserts"]]

    def judge_and_save(c, a, out):
        ok, raw, err = judge_assert(
            args.judge_backend, assert_expect(c, a), out, judge_model,
            args.reasoning, args.timeout, workroot)
        (results / f"{c['id']}.{a['name']}.judge.txt").write_text(raw)
        return (c["id"], a["name"]), {"ok": ok, "error": err}

    if saved_results:
        results = saved_results
        if (results / "summary.json").exists():
            label = json.loads((results / "summary.json").read_text())["model"]

        def rejudge(item):
            c, a = item
            f = results / f"{c['id']}.{a['name']}.txt"
            if not f.is_file():
                return (c["id"], a["name"]), {"ok": None, "error": "missing output"}
            return judge_and_save(c, a, f.read_text())

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            scored = dict(pool.map(rejudge, items))
    else:
        skill_text = (tests.parent / "SKILL.md").read_text()
        results = tests / "results" / time.strftime("%Y%m%d-%H%M%S")
        results.mkdir(parents=True)

        tasks = []
        for c in cases:
            variants = case_variants(c, skill_text, skill)
            for a in c["asserts"]:
                tasks.append((c, a, variants[a["name"]]))

        def do_review(task):
            c, a, text = task
            out, err = review(args.backend, text, c, review_model, args.reasoning,
                              args.timeout, workroot)
            (results / f"{c['id']}.{a['name']}.txt").write_text(out)
            return (c["id"], a["name"]), out, err

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            reviews = list(pool.map(do_review, tasks))

        outs, review_err = {}, {}
        for key, out, err in reviews:
            outs[key] = out
            if err:
                review_err[key] = err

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
    main()
