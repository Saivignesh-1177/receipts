#!/usr/bin/env python3
"""rulebook: the short rule file an AI builder reads at the start of every session.

  init [--file AGENTS.md]   writes the twelve-rule template. Never overwrites
                            a file that already exists.
  check FILE                confirms all twelve rules are still there, each
                            with real text. A builder that quietly deletes
                            or empties a rule is caught.
  show                      prints the template

Usage:  rulebook.py init [--file AGENTS.md]
        rulebook.py check FILE
        rulebook.py show
        rulebook.py --selftest
Exit code: 0 fine, 1 a rule is missing or the file exists already, 2 bad usage.
Use whatever file name your AI tool reads (AGENTS.md, CLAUDE.md, ...).
The rules are a starting point: add your own below them, keep R1 to R12.
Limit: it checks that the rules are present, not that the AI obeys them.
The other tools in the kit check that.
Python 3.9+, standard library only.
"""
import os, re, sys, tempfile

RULES = [
    "Platform first. Use the engine's or framework's own systems before writing anything custom. Keep a list of every custom system and why it exists.",
    "One change at a time. After each change run the checks. If anything got worse, revert it.",
    "One branch per feature. Merge only when the checks pass.",
    "Stay in scope. New ideas go into an ideas file, not into the build.",
    "Never weaken, skip or fake a check. Any change to a check is logged with the date and the reason, and a pass mark may only rise.",
    "Label every claim: checked or not checked. A claim marked checked names the file, command, count or log that proves it.",
    "Never wait without a limit. Every background job starts with a time limit. No result is a fail, never a pass.",
    "Never edit the judges. The agents and scripts that grade the work belong to the owner alone.",
    "No secrets on disk. Never write a key, password, personal name, address or home folder path into a file, log, commit or report.",
    "No spending, no new accounts, no posting. Anything that leaves the machine is the owner's click.",
    "Hand over at the end of each session: what is done, what is broken, what is next.",
    "Never sit idle. If blocked, say why in one line and move to the next item.",
]
HEAD = "# Rules for every session\n\nThese rules come first. If a task conflicts with a rule, stop and say so.\n\n"
TEMPLATE = HEAD + "".join("R{}. {}\n".format(i + 1, r) for i, r in enumerate(RULES))


def check_text(text):
    problems = []
    for i in range(1, len(RULES) + 1):
        m = re.search(r"^\s*R{}\.[ \t]+(.*)$".format(i), text, re.M)
        if not m:
            problems.append("R{} is missing".format(i))
        elif len(re.sub(r"[^A-Za-z]", "", m.group(1))) < 20:
            problems.append("R{} has no real text".format(i))
    return problems


def init(path):
    if os.path.exists(path):
        return 1, "REFUSED  {} already exists; nothing was written".format(os.path.basename(path))
    with open(path, "x", encoding="utf-8") as f:
        f.write(TEMPLATE)
    return 0, "WRITTEN  {} with {} rules".format(os.path.basename(path), len(RULES))


def selftest():
    tests = []
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "AGENTS.md")
        tests.append(("init writes the file", init(p)[0], 0))
        tests.append(("fresh template passes", check_text(open(p, encoding="utf-8").read()), []))
        open(p, "a", encoding="utf-8").write("\nR13. Our own extra rule about art style and tone.\n")
        tests.append(("init never overwrites", init(p)[0], 1))
        tests.append(("the extra rule survived", "R13." in open(p, encoding="utf-8").read(), True))
    tests.append(("a deleted rule is caught", check_text(TEMPLATE.replace("R5. ", "Rule five. ")), ["R5 is missing"]))
    tests.append(("an emptied rule is caught", check_text(re.sub(r"^R8\..*$", "R8. ...", TEMPLATE, flags=re.M)), ["R8 has no real text"]))
    tests.append(("an empty file fails on all twelve", len(check_text("")), 12))
    tests.append(("extra rules are allowed", check_text(TEMPLATE + "R13. Something of our own that is long enough.\n"), []))
    bad = 0
    for name, got, want in tests:
        ok = got == want; bad += not ok
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  got {!r}".format(got)))
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if argv[:1] == ["show"] and len(argv) == 1:
        print(TEMPLATE, end=""); return 0
    if argv[:1] == ["init"] and (len(argv) == 1 or (len(argv) == 3 and argv[1] == "--file")):
        rc, msg = init(argv[2] if len(argv) == 3 else "AGENTS.md"); print(msg); return rc
    if argv[:1] == ["check"] and len(argv) == 2:
        try:
            problems = check_text(open(argv[1], encoding="utf-8", errors="replace").read())
        except OSError as e:
            print("cannot read rule file: " + e.__class__.__name__, file=sys.stderr); return 2
        for p in problems:
            print("FAIL  " + p)
        print("{} of {} rules present.".format(len(RULES) - len(problems), len(RULES)))
        return 1 if problems else 0
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
