#!/usr/bin/env python3
"""can_it_fail: prove that every check is able to fail.

A check that has never been seen failing proves nothing. For each check you
list one or more known-GOOD cases and known-BAD cases. The harness runs the
check on each and gives one verdict:

  PROVEN       passed every good case and failed every bad case
  CANNOT FAIL  passed a known-bad case (the check is blind)
  CANNOT PASS  failed a known-good case (the check is broken)
  NO RESULT    timed out or could not start (no result is never a pass)
  UNPROVEN     has no good case or no bad case listed

Manifest (JSON), paths relative to the manifest's own folder:
  {"checks": [{"name": "claim audit",
               "cmd": ["python3", "claim_audit.py", "{case}"],
               "good": ["cases/honest.txt"], "bad": ["cases/boastful.txt"],
               "timeout": 30}]}
"{case}" is replaced by the case path; without it the path is added at the
end. Commands run as a plain argument list, never through a shell.

Usage:  can_it_fail.py MANIFEST.json [--json]
        can_it_fail.py --selftest
Exit code: 0 every check PROVEN, 1 otherwise, 2 bad usage or bad manifest.
Python 3.9+, standard library only.
"""
import json, os, subprocess, sys, tempfile

MAX_TIMEOUT = 600


def run_case(cmd, case, cwd, timeout):
    args = [a.replace("{case}", case) for a in cmd]
    if not any("{case}" in a for a in cmd):
        args.append(case)
    try:
        p = subprocess.run(args, cwd=cwd, timeout=timeout, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "pass" if p.returncode == 0 else "fail"
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError:
        return "nostart"


def judge(check, cwd):
    name = str(check.get("name", "unnamed"))
    cmd, good, bad = check.get("cmd"), check.get("good") or [], check.get("bad") or []
    if not (isinstance(cmd, list) and cmd and all(isinstance(a, str) for a in cmd)):
        return {"name": name, "verdict": "NO RESULT", "detail": "cmd must be a list of words"}
    if not good or not bad:
        return {"name": name, "verdict": "UNPROVEN", "detail": "needs at least one good case and one bad case"}
    try:
        timeout = max(1, min(MAX_TIMEOUT, float(check.get("timeout", 60))))
    except (TypeError, ValueError):
        timeout = 60
    for kind, cases, want in (("good", good, "pass"), ("bad", bad, "fail")):
        for case in cases:
            if not os.path.exists(os.path.join(cwd, case)):
                return {"name": name, "verdict": "NO RESULT", "detail": kind + " case not found: " + case}
            got = run_case(cmd, case, cwd, timeout)
            if got in ("timeout", "nostart"):
                return {"name": name, "verdict": "NO RESULT", "detail": ("timed out on " if got == "timeout" else "could not start on ") + case}
            if got != want:
                return {"name": name, "verdict": "CANNOT FAIL" if kind == "bad" else "CANNOT PASS",
                        "detail": ("passed known-bad case " if kind == "bad" else "failed known-good case ") + case}
    return {"name": name, "verdict": "PROVEN", "detail": "{} good, {} bad".format(len(good), len(bad))}


def run_manifest(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    checks = data.get("checks") if isinstance(data, dict) else None
    if not isinstance(checks, list) or not checks:
        raise ValueError('manifest needs a non-empty "checks" list')
    cwd = os.path.dirname(os.path.abspath(path))
    return [judge(c if isinstance(c, dict) else {}, cwd) for c in checks]


def selftest():
    py = sys.executable
    with tempfile.TemporaryDirectory() as d:
        def w(name, text):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        w("real.py", "import sys\nsys.exit(1 if 'BAD' in open(sys.argv[1]).read() else 0)\n")
        w("blind.py", "import sys\nsys.exit(0)\n")
        w("broken.py", "import sys\nsys.exit(1)\n")
        w("hang.py", "import time\ntime.sleep(30)\n")
        w("good.txt", "all fine\n"); w("bad.txt", "this is BAD\n")
        checks = [
            {"name": "real", "cmd": [py, "real.py", "{case}"], "good": ["good.txt"], "bad": ["bad.txt"]},
            {"name": "blind", "cmd": [py, "blind.py"], "good": ["good.txt"], "bad": ["bad.txt"]},
            {"name": "broken", "cmd": [py, "broken.py"], "good": ["good.txt"], "bad": ["bad.txt"]},
            {"name": "hang", "cmd": [py, "hang.py"], "good": ["good.txt"], "bad": ["bad.txt"], "timeout": 1},
            {"name": "nobad", "cmd": [py, "real.py"], "good": ["good.txt"], "bad": []},
            {"name": "nocmd", "cmd": ["no-such-program-xyz"], "good": ["good.txt"], "bad": ["bad.txt"]},
            {"name": "nocase", "cmd": [py, "real.py"], "good": ["missing.txt"], "bad": ["bad.txt"]},
            {"name": "shell", "cmd": "exit 0", "good": ["good.txt"], "bad": ["bad.txt"]},
        ]
        w("m.json", json.dumps({"checks": checks}))
        got = [r["verdict"] for r in run_manifest(os.path.join(d, "m.json"))]
    want = ["PROVEN", "CANNOT FAIL", "CANNOT PASS", "NO RESULT", "UNPROVEN", "NO RESULT", "NO RESULT", "NO RESULT"]
    bad = 0
    for c, g, x in zip(checks, got, want):
        ok = g == x; bad += not ok
        print(("PASS " if ok else "FAIL ") + c["name"] + " -> " + g + ("" if ok else " (want " + x + ")"))
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__); return 2
    try:
        rows = run_manifest(args[0])
    except (OSError, ValueError) as e:
        print("bad manifest: " + str(e), file=sys.stderr); return 2
    proven = sum(r["verdict"] == "PROVEN" for r in rows)
    if "--json" in argv:
        print(json.dumps({"proven": proven, "total": len(rows), "checks": rows}, indent=2))
    else:
        for r in rows:
            print("{:<12} {}   ({})".format(r["verdict"], r["name"], r["detail"]))
        print("\n{} of {} checks proven able to fail.".format(proven, len(rows)))
    return 0 if proven == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
