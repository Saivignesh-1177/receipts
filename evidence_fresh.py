#!/usr/bin/env python3
"""evidence_fresh: old proof cannot pass for new work.

Every proof file (a screenshot, a log, a clip) is fingerprinted and written
to a ledger with the time taken from the machine clock, never typed by hand.

  add FILE --claim "what this proves"
      ACCEPTED  new file, made recently: written to the ledger
      REUSED    the same content was already used as proof (says when)
      STALE     the file is older than the allowed age (default 24 hours)
      REJECTED  the file is missing or empty
  verify    checks the ledger itself: each line is chained to the one before,
            so an edited, removed or reordered line is found
  list      shows the ledger

Usage:  evidence_fresh.py add FILE --claim TEXT [--ledger evidence.jsonl] [--max-age-hours 24]
        evidence_fresh.py verify [--ledger evidence.jsonl]
        evidence_fresh.py list [--ledger evidence.jsonl]
        evidence_fresh.py --selftest
Exit code: 0 accepted / ledger intact, 1 refused / ledger damaged, 2 bad usage.
The ledger stores the file's name only, never its folder path.
Limit: it matches exact content. A re-saved or cropped copy of an old picture
has a new fingerprint and is not caught.
Python 3.9+, standard library only.
"""
import argparse, hashlib, json, os, shutil, sys, tempfile, time

FIELDS = ("n", "time", "sha256", "size", "name", "claim", "prev")


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def entry_hash(e):
    return hashlib.sha256(json.dumps([e[k] for k in FIELDS], ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def read_ledger(path):
    """Returns (entries, problem). problem is '' when the chain is intact."""
    if not os.path.exists(path):
        return [], ""
    entries, prev, last_time = [], "", ""
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                ok = isinstance(e, dict) and all(k in e for k in FIELDS + ("entry",))
            except ValueError:
                ok = False
            if not ok:
                return entries, "line {} is not a ledger entry".format(i)
            if e["n"] != len(entries) + 1 or e["prev"] != prev:
                return entries, "line {} does not follow the line before it (removed or reordered)".format(i)
            if e["entry"] != entry_hash(e):
                return entries, "line {} was edited after it was written".format(i)
            if str(e["time"]) < last_time:
                return entries, "line {} is dated earlier than the line before it".format(i)
            prev, last_time = e["entry"], str(e["time"])
            entries.append(e)
    return entries, ""


def add(path, claim, ledger, max_age_hours=24.0, now=None):
    now = time.time() if now is None else now
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return "REJECTED", "file is missing or empty"
    entries, problem = read_ledger(ledger)
    if problem:
        return "REJECTED", "ledger is damaged: " + problem
    digest = file_hash(path)
    for e in entries:
        if e["sha256"] == digest:
            return "REUSED", 'same content was already used on {} for "{}"'.format(e["time"], e["claim"])
    age_h = (now - os.path.getmtime(path)) / 3600
    if age_h > max_age_hours:
        return "STALE", "file is {:.0f} hours old; the limit is {:g}".format(age_h, max_age_hours)
    e = {"n": len(entries) + 1, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "sha256": digest,
         "size": os.path.getsize(path), "name": os.path.basename(path), "claim": " ".join(str(claim).split())[:300],
         "prev": entries[-1]["entry"] if entries else ""}
    e["entry"] = entry_hash(e)
    with open(ledger, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return "ACCEPTED", "entry {} written".format(e["n"])


def selftest():
    results = []
    with tempfile.TemporaryDirectory() as d:
        p = lambda n: os.path.join(d, n)
        def w(name, data):
            with open(p(name), "wb") as f:
                f.write(data)
        L = p("ledger.jsonl")
        w("shot1.png", b"picture one"); w("shot2.png", b"picture two"); w("empty.png", b""); w("old.png", b"old picture")
        os.utime(p("old.png"), (time.time() - 72 * 3600,) * 2)
        results.append(("fresh file", add(p("shot1.png"), "door opens", L)[0], "ACCEPTED"))
        results.append(("same file again", add(p("shot1.png"), "door opens again", L)[0], "REUSED"))
        shutil.copy(p("shot1.png"), p("renamed.png"))
        results.append(("same content, new name", add(p("renamed.png"), "new feature", L)[0], "REUSED"))
        results.append(("three-day-old file", add(p("old.png"), "it works", L)[0], "STALE"))
        results.append(("empty file", add(p("empty.png"), "x", L)[0], "REJECTED"))
        results.append(("missing file", add(p("nope.png"), "x", L)[0], "REJECTED"))
        results.append(("second fresh file", add(p("shot2.png"), "lamp lights", L)[0], "ACCEPTED"))
        entries, problem = read_ledger(L)
        results.append(("ledger intact with 2 entries", (len(entries), problem), (2, "")))
        results.append(("no folder path stored", any(d in json.dumps(e) for e in entries), False))
        good = open(L, encoding="utf-8").read()
        open(L, "w", encoding="utf-8").write(good.replace("door opens", "everything works"))
        results.append(("edited line is found", "edited" in read_ledger(L)[1], True))
        open(L, "w", encoding="utf-8").write(good.split("\n", 1)[1])
        results.append(("removed line is found", "removed" in read_ledger(L)[1], True))
        results.append(("damaged ledger takes no new proof", add(p("old.png"), "x", L, max_age_hours=999)[0], "REJECTED"))
    bad = 0
    for name, got, want in results:
        ok = got == want; bad += not ok
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  want {!r} got {!r}".format(want, got)))
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog="evidence_fresh.py", add_help=True, description="Old proof cannot pass for new work.")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("add"); a.add_argument("file"); a.add_argument("--claim", required=True)
    a.add_argument("--max-age-hours", type=float, default=24.0)
    for s in (a, sub.add_parser("verify"), sub.add_parser("list")):
        s.add_argument("--ledger", default="evidence.jsonl")
    try:
        args = ap.parse_args(argv)
    except SystemExit:
        return 2
    if not args.cmd:
        print(__doc__); return 2
    if args.cmd == "add":
        if args.max_age_hours <= 0:
            print("--max-age-hours must be above 0", file=sys.stderr); return 2
        verdict, detail = add(args.file, args.claim, args.ledger, args.max_age_hours)
        print(verdict + "  " + detail)
        return 0 if verdict == "ACCEPTED" else 1
    entries, problem = read_ledger(args.ledger)
    if args.cmd == "list":
        for e in entries:
            print("{:>4}  {}  {}  {}  {}".format(e["n"], e["time"], e["sha256"][:12], e["name"], e["claim"]))
    if problem:
        print("DAMAGED  " + problem); return 1
    print("INTACT  {} entries".format(len(entries)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
