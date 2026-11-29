#!/usr/bin/env python3
"""Regression tests for the code-style and product-style skills.

The runner reviews each fixture with the tested rule removed (absent) and with
the full skill (present). A judge model checks whether each review reports a
finding with the same location and underlying reason as the case's target
problem.

Fixtures stay simple but complete: self-contained units (package/imports,
includes, shebang, and minimal stubs for referenced symbols) so reviews judge
the intended rule, not missing scaffolding.

Two backends are supported:
  pi    - pi CLI with --skill (default)
  codex - codex exec with the skill inlined in the prompt, run in an isolated
          HOME/CODEX_HOME so it cannot auto-load ~/.agents/skills (which would
          contaminate the absent variant).

The present review must detect the problem unless the case sets
`expect_finding` to false. The absent review can go either way. The verdict
is IDEAL when adding the rule changes the result to the expected one, OK
when both already agree with it, and FAIL when the present result differs.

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


def load_cases(tests, substr):
    cases = []
    for d in sorted((tests / "cases").iterdir()):
        if not d.is_dir() or not (d / "case.json").exists():
            continue
        if substr and substr not in d.name:
            continue
        meta = json.loads((d / "case.json").read_text())
        files = meta.get("files") or sorted(
            p.name for p in d.iterdir() if p.name != "case.json"
        )
        cases.append({"id": d.name, "dir": d, "files": files,
                      "skill": tests.parent.name, "expect_finding": True, **meta})
    return cases


def rule_removed(skill_text, rule):
    lines = skill_text.splitlines(keepends=True)
    start = next(
        (i for i, ln in enumerate(lines) if ln.rstrip("\n") in (f"## {rule}", f"### {rule}")),
        None,
    )
    if start is None:
        raise SystemExit(f"rule not found in SKILL.md: {rule}")
    boundaries = ("## ", "### ") if lines[start].startswith("### ") else ("## ",)
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith(boundaries):
            end = j
            break
    return "".join(lines[:start] + lines[end:])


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
    task = case.get("task") or (
        f"review these files in the current directory: {', '.join(case['files'])}"
    )
    p = f"Apply the {skill} skill to {task}. "
    if case.get("context"):
        p += "Background: " + case["context"] + " "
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


def judge_prompt(expected, absent_out, present_out):
    e = expected
    return f"""You judge whether a style review reports a specific expected problem.

Expected problem:
- Location: {e['location']}
- Rule: {e['rule']}
- Reason: {e['reason']}

Review A (produced with the rule removed from the skill):
\"\"\"
{absent_out}
\"\"\"

Review B (produced with the full skill):
\"\"\"
{present_out}
\"\"\"

Each review must report findings or clearly conclude that there are none.
Reply with UNVERIFIED on one line if either review does neither or says it
could not assess the expected problem.

Otherwise, decide whether each review contains a finding that describes the SAME
problem as the expected problem. The location in the file or workflow and the
underlying reason must match. Judge the substance of the finding. A mention
of the location alone is insufficient.
For Review B also record attribution: MATCH = the matching finding cites the
expected rule name; OTHER = same problem but a different rule; NO = no match.

Reply with exactly these two lines.
A: YES or NO
B: MATCH or OTHER or NO
"""


def parse_judge(out):
    out = out.strip()
    if out.upper() == "UNVERIFIED":
        return None, None, "review incomplete or unable to assess the expected problem"
    answer = re.fullmatch(
        r"A[ \t]*[:：][ \t]*(YES|NO)[ \t]*\r?\n"
        r"[ \t]*B[ \t]*[:：][ \t]*(MATCH|OTHER|NO)", out, re.I,
    )
    if not answer:
        return None, None, f"unparseable judge answer: {out[:200]}"
    return answer[1].upper() == "YES", answer[2].upper(), None


def record(absent=None, present=None, attribution=None, error=None):
    return {"absent": absent, "present": present,
            "present_attribution": attribution, "error": error}


def judge_case(backend, case, absent_out, present_out, model, reasoning,
               timeout, workroot):
    if not absent_out.strip() or not present_out.strip():
        return None, None, "", "empty review output"
    prompt = judge_prompt(case["expected"], absent_out, present_out)
    if backend == "codex":
        prompt += "\nReply directly without using tools."
        out, err = codex_call(prompt, model, reasoning, timeout, workroot)
    else:
        cmd = ["pi", "-p", "--no-session", "-ne", "-ns", "-nc", "--no-mcp",
               "--no-tools"]
        if model:
            cmd += ["--model", model]
        out, err = run_cmd(cmd, timeout, stdin=prompt)
    if err:
        return None, None, out, err
    a, b, perr = parse_judge(out)
    return a, b, out, perr


def verdict(p_detected, a_detected, err, expect_finding):
    if err or p_detected is None or a_detected is None:
        return "ERR"
    if p_detected != expect_finding:
        return "FAIL"
    return "OK" if a_detected == expect_finding else "IDEAL"


def mark(detected, err, want):
    if err or detected is None:
        return "ERR"
    return "Y" if detected == want else "N"


def report(cases, scored, label, results):
    lines = ["| model | case | rule | absent | present | B | verdict |",
             "|---|---|---|---|---|---|---|"]
    rows = []
    for c in cases:
        s = scored[c["id"]]
        expect_finding = c["expect_finding"]
        v = verdict(s["present"], s["absent"], s["error"], expect_finding)
        rows.append((c, s, v))
        lines.append(
            f"| {label} | {c['id']} | {c['rule']} | "
            f"{mark(s['absent'], s['error'], not expect_finding)} | "
            f"{mark(s['present'], s['error'], expect_finding)} | "
            f"{s['present_attribution'] or 'ERR'} | {v} |"
        )
    table = "\n".join(lines)
    legend = (
        "\nabsent Y = review without the rule gives the opposite result; "
        "present Y = review with the rule meets the case expectation.\n"
        "B: MATCH = detected and cites the expected rule; OTHER = detected but "
        "cites a different rule; NO = not detected.\n"
        "verdict: IDEAL = only the review with the rule meets the expectation; "
        "OK = both meet it; FAIL = present N; ERR = run/judge error.\n"
    )
    print(table + legend)
    print(f"raw outputs: {results}")
    (results / "summary.json").write_text(json.dumps(
        {"model": label, "rows": [
            {"case": c["id"], "rule": c["rule"], "verdict": v,
             "expect_finding": c["expect_finding"],
             "present_detected": s["present"], "absent_detected": s["absent"],
             "present_attribution": s["present_attribution"],
             "error": s["error"]} for c, s, v in rows]}, indent=2))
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
                    help="re-judge saved review outputs in DIR after tuning expected")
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
            if any((saved_results / f"{case['id']}.{variant}.txt").is_file()
                   for variant in ("absent", "present"))
        ]
        if not cases:
            raise SystemExit(f"no saved reviews for the selected {skill} cases")
    if args.list:
        for c in cases:
            print(f"{c['id']:28} {c['rule']}")
        return

    review_model = args.model or default_model(args.backend)
    judge_model = args.judge_model or default_model(args.judge_backend)
    label = f"{args.backend}:{review_model or 'default'}"

    workroot = Path(tempfile.mkdtemp(prefix=f"{skill}-test-"))

    def judge_and_save(c, absent_out, present_out):
        a, p, raw, err = judge_case(
            args.judge_backend, c, absent_out, present_out, judge_model,
            args.reasoning, args.timeout, workroot)
        (results / f"{c['id']}.judge.txt").write_text(raw)
        return c["id"], record(absent=a,
                               present=None if p is None else p in ("MATCH", "OTHER"),
                               attribution=p, error=err)

    if saved_results:
        results = saved_results
        if (results / "summary.json").exists():
            label = json.loads((results / "summary.json").read_text())["model"]

        def rejudge(c):
            fa = results / f"{c['id']}.absent.txt"
            fp = results / f"{c['id']}.present.txt"
            if not fa.is_file() or not fp.is_file():
                return c["id"], record(error="missing output")
            return judge_and_save(c, fa.read_text(), fp.read_text())

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            scored = dict(pool.map(rejudge, cases))
        rows = report(cases, scored, label, results)
        sys.exit(1 if any(v in ("FAIL", "ERR") for _, _, v in rows) else 0)

    skill_text = (tests.parent / "SKILL.md").read_text()
    results = tests / "results" / time.strftime("%Y%m%d-%H%M%S")
    results.mkdir(parents=True)

    tasks = []
    for c in cases:
        tasks.append((c, "present", skill_text))
        tasks.append((c, "absent", rule_removed(skill_text, c["rule"])))

    def do_review(task):
        c, variant, text = task
        out, err = review(args.backend, text, c, review_model, args.reasoning,
                          args.timeout, workroot)
        (results / f"{c['id']}.{variant}.txt").write_text(out)
        return c["id"], variant, out, err

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        reviews = list(pool.map(do_review, tasks))

    outs, review_err = {}, {}
    for cid, variant, out, err in reviews:
        outs.setdefault(cid, {})[variant] = out
        if err:
            review_err[cid] = err

    def do_judge(c):
        if c["id"] in review_err:
            return c["id"], record(error=review_err[c["id"]])
        o = outs[c["id"]]
        return judge_and_save(c, o["absent"], o["present"])

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        scored = dict(pool.map(do_judge, cases))

    rows = report(cases, scored, label, results)
    if any(v in ("FAIL", "ERR") for _, _, v in rows):
        sys.exit(1)


if __name__ == "__main__":
    main()
