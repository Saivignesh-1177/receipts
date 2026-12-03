#!/usr/bin/env python3
"""selftest_all: check the whole kit with one command.

Looks at every .py tool in a folder (default: this file's own folder) and
runs its "--selftest". If can_it_fail.py and can_it_fail.json are both
there, it also runs the can-it-fail manifest. One verdict per tool:

  PASS          the tool's self-test exited 0
  FAIL          the self-test exited non-zero
  NO RESULT     it timed out or could not start (never counted as a pass)
  NO SELF-TEST  the tool has no "--selftest" (counted as a failure:
                a tool nobody can test is not finished)

Usage:  selftest_all.py [FOLDER] [--json] [--timeout=SECONDS]
        selftest_all.py --selftest
Exit code: 0 everything passed, 1 otherwise, 2 bad usage.
Python 3.9+, standard library only.
"""
import json, os, subprocess, sys, tempfile


def run(args, cwd, timeout):
    try:
        p = subprocess.run(args, cwd=cwd, timeout=timeout, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        last = (p.stdout.decode("utf-8", "replace").strip().splitlines() or [""])[-1][:120]
        return ("PASS" if p.returncode == 0 else "FAIL"), last
    except subprocess.TimeoutExpired:
        return "NO RESULT", "timed out after {:g} s".format(timeout)
    except OSError as e:
        return "NO RESULT", "could not start: " + e.__class__.__name__


def check_folder(folder, timeout=120.0, skip=()):
    rows = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py") or name.startswith(("_", ".")) or name in skip:
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                has = "--selftest" in f.read()
        except OSError:
            has = False
        if not has:
            rows.append({"tool": name, "verdict": "NO SELF-TEST", "detail": 'no "--selftest" found'})
            continue
        v, d = run([sys.executable, name, "--selftest"], folder, timeout)
        rows.append({"tool": name, "verdict": v, "detail": d})
    if os.path.isfile(os.path.join(folder, "can_it_fail.py")) and os.path.isfile(os.path.join(folder, "can_it_fail.json")):
        v, d = run([sys.executable, "can_it_fail.py", "can_it_fail.json"], folder, timeout)
        rows.append({"tool": "can_it_fail.json", "verdict": v, "detail": d})
    return rows


def selftest():
    with tempfile.TemporaryDirectory() as d:
        def w(name, text):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        w("a_good.py", "import sys\nif '--selftest' in sys.argv: print('ok'); sys.exit(0)\n")
        w("b_bad.py", "import sys\nif '--selftest' in sys.argv: print('1 failed'); sys.exit(1)\n")
        w("c_hang.py", "import sys, time\nif '--selftest' in sys.argv: time.sleep(30)\n")
        w("d_none.py", "print('a tool with no test')\n")
        w("_private.py", "raise SystemExit(1)\n")
        w("notes.txt", "--selftest\n")
        rows = check_folder(d, timeout=1.5)
        got = [(r["tool"], r["verdict"]) for r in rows]
        w("only_good.py", "import sys\nsys.exit(0)  # --selftest\n")
        for n in ("b_bad.py", "c_hang.py", "d_none.py"):
            os.remove(os.path.join(d, n))
        clean = all(r["verdict"] == "PASS" for r in check_folder(d, timeout=5))
    want = [("a_good.py", "PASS"), ("b_bad.py", "FAIL"), ("c_hang.py", "NO RESULT"), ("d_none.py", "NO SELF-TEST")]
    bad = 0
    for i, x in enumerate(want):
        g = got[i] if i < len(got) else ("missing", "")
        ok = g == x; bad += not ok
        print(("PASS " if ok else "FAIL ") + x[0] + " -> " + g[1] + ("" if ok else " (want " + x[1] + ")"))
    for ok, name in ((len(got) == len(want), "private and non-Python files are left alone"), (clean, "an all-good folder passes")):
        bad += not ok; print(("PASS " if ok else "FAIL ") + name)
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    timeout, args = 120.0, []
    for a in argv:
        if a.startswith("--timeout="):
            try:
                timeout = max(1.0, min(1800.0, float(a.split("=", 1)[1])))
            except ValueError:
                print(__doc__); return 2
        elif not a.startswith("--"):
            args.append(a)
    if len(args) > 1:
        print(__doc__); return 2
    here = os.path.dirname(os.path.abspath(__file__))
    folder = os.path.abspath(args[0]) if args else here
    if not os.path.isdir(folder):
        print("not a folder: " + folder, file=sys.stderr); return 2
    rows = check_folder(folder, timeout)
    passed = sum(r["verdict"] == "PASS" for r in rows)
    if "--json" in argv:
        print(json.dumps({"passed": passed, "total": len(rows), "tools": rows}, indent=2))
    else:
        for r in rows:
            print("{:<13} {}   ({})".format(r["verdict"], r["tool"], r["detail"]))
        print("\n{} of {} passed.".format(passed, len(rows)))
    return 0 if rows and passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
