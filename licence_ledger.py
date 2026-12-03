#!/usr/bin/env python3
"""licence_ledger: every asset has a source, a licence you may sell under,
and an honest note on whether AI made it.

The ledger is one JSON file you keep beside the project:
  {"assets": [
     {"path": "textures/brick.png", "source": "https://example.org/brick",
      "licence": "CC0", "author": "A. Maker", "ai": "none"},
     {"path": "packs/stones/", "source": "own work", "licence": "own",
      "author": "the project", "ai": "assisted", "ai_note": "upscaled"}]}
A path ending in "/" covers every file under that folder.
"ai" must be one of: none, assisted, generated.

  check FOLDER   one verdict per asset file found in FOLDER:
      OK          listed, licence allowed, all fields present
      UNLISTED    the file is not in the ledger
      REFUSED     the licence is not on the allowed list
                  (non-commercial, no-derivatives, GPL family, unknown ...)
      INCOMPLETE  a field is missing or "ai" is not one of the three words
    and GONE for a ledger line whose file no longer exists.
  disclose       a plain AI-disclosure summary for a store page
  credits        the credit lines the licences require

Allowed by default: own, purchased, public-domain, CC0, CC-BY, MIT,
Apache-2.0, BSD-2-Clause, BSD-3-Clause, OFL-1.1, Unlicense, Zlib.
To change it, add {"policy": {"allow": ["CC0", ...]}} to the ledger.

Usage:  licence_ledger.py check FOLDER [--ledger licences.json] [--json]
        licence_ledger.py disclose [--ledger licences.json]
        licence_ledger.py credits [--ledger licences.json]
        licence_ledger.py --selftest
Exit code: 0 all OK, 1 something needs fixing, 2 bad usage or unreadable ledger.
This is bookkeeping, not legal advice. It cannot tell whether a licence
claim is true; it makes sure one is written down for every file.
Python 3.9+, standard library only.
"""
import argparse, json, os, re, sys, tempfile

KINDS = {"image": "png jpg jpeg webp tga exr hdr psd svg bmp tif tiff", "sound": "wav mp3 ogg flac aif aiff",
         "model": "fbx obj glb gltf blend uasset umap", "font": "ttf otf woff woff2", "video": "mp4 mov webm mkv"}
EXT = {e: k for k, v in KINDS.items() for e in v.split()}
ALLOW = ["own", "purchased", "public-domain", "CC0", "CC-BY", "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "OFL-1.1", "Unlicense", "Zlib"]
CREDIT = ("CC-BY", "MIT", "APACHE", "BSD", "OFL", "ZLIB")
AI = ("none", "assisted", "generated")


def norm(lic):
    s = re.sub(r"[\s_]+", "-", str(lic or "").strip().upper())
    s = re.sub(r"^CC-?BY", "CC-BY", s)
    if s in ("CC0-1.0", "CC-0", "CC-ZERO"):
        s = "CC0"
    return s


def allowed(lic, allow):
    n = norm(lic)
    if not n or re.search(r"(^|-)(NC|ND)(-|$)|NON-?COMMERCIAL|GPL|UNKNOWN|ALL-RIGHTS", n):
        return False
    base = re.sub(r"-\d+(\.\d+)*(-[A-Z]{2,})?$", "", n) if n.startswith("CC-BY") else n   # CC-BY-4.0 -> CC-BY
    return any(x in (n, base) for x in (norm(a) for a in allow)) and "-SA" not in n


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("assets"), list):
        raise ValueError('ledger needs an "assets" list')
    allow = (data.get("policy") or {}).get("allow") or ALLOW
    entries = [e for e in data["assets"] if isinstance(e, dict) and isinstance(e.get("path"), str) and e["path"].strip()]
    for e in entries:
        e["path"] = e["path"].replace("\\", "/").lstrip("./")
    return entries, allow


def find_entry(rel, entries):
    best = None
    for e in entries:
        p = e["path"]
        if p == rel or (p.endswith("/") and rel.startswith(p)):
            if best is None or len(p) > len(best["path"]):
                best = e
    return best


def judge(entry, allow):
    if entry is None:
        return "UNLISTED", "not in the ledger"
    missing = [k for k in ("source", "licence", "author") if not str(entry.get(k) or "").strip()]
    if str(entry.get("ai") or "").strip().lower() not in AI:
        missing.append('ai (none, assisted or generated)')
    if "licence" not in missing and not allowed(entry["licence"], allow):
        return "REFUSED", 'licence "{}" is not on the allowed list'.format(entry["licence"])
    if missing:
        return "INCOMPLETE", "missing: " + ", ".join(missing)
    return "OK", norm(entry["licence"])


def check(folder, entries, allow):
    rows, seen = [], set()
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if ext not in EXT or name.startswith("."):
                continue
            rel = os.path.relpath(os.path.join(root, name), folder).replace(os.sep, "/")
            e = find_entry(rel, entries)
            if e:
                seen.add(e["path"])
            v, d = judge(e, allow)
            rows.append({"file": rel, "verdict": v, "detail": d})
    for e in entries:
        if e["path"] not in seen:
            rows.append({"file": e["path"], "verdict": "GONE", "detail": "listed but no such asset file in the folder"})
    return rows


def disclose(entries):
    out, any_ai = ["AI disclosure, drafted from the ledger:"], False
    for level, lead in (("generated", "Made by AI"), ("assisted", "Made by people with AI help")):
        items = [e for e in entries if str(e.get("ai") or "").lower() == level]
        if not items:
            continue
        any_ai = True
        out.append("{}: {} ledger line{}.".format(lead, len(items), "" if len(items) == 1 else "s"))
        for e in items:
            note = str(e.get("ai_note") or "").strip()
            out.append("  - {}{}".format(e["path"], ": " + note if note else " (no note written: add ai_note)"))
    if not any_ai:
        out.append("No asset in the ledger is marked as made or helped by AI.")
    unmarked = sum(str(e.get("ai") or "").lower() not in AI for e in entries)
    if unmarked:
        out.append("NOT READY: {} ledger line{} with no AI mark.".format(unmarked, "" if unmarked == 1 else "s"))
    return out, unmarked


def credits(entries):
    lines = set()
    for e in entries:
        n = norm(e.get("licence"))
        if any(n.startswith(c) for c in CREDIT) and str(e.get("author") or "").strip():
            lines.add("{} by {} ({}), {}".format(e["path"], e["author"], e.get("licence"), e.get("source") or "source not recorded"))
    return sorted(lines)


def selftest():
    with tempfile.TemporaryDirectory() as d:
        files = ["tex/brick.png", "snd/bell.wav", "mdl/statue.glb", "snd/song.mp3", "tex/mystery.jpg", "tex/noai.png",
                 "pack/a.png", "pack/sub/b.png", "mdl/gpl.fbx", "fonts/nice.ttf", "notes/readme.txt", ".hidden/x.png", "tex/sa.png"]
        for f in files:
            os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
            open(os.path.join(d, f), "wb").write(b"x")
        ledger = {"assets": [
            {"path": "tex/brick.png", "source": "https://example.org/b", "licence": "cc0 1.0", "author": "A", "ai": "none"},
            {"path": "snd/bell.wav", "source": "https://example.org/s", "licence": "CC BY 4.0", "author": "Bell Maker", "ai": "none"},
            {"path": "snd/song.mp3", "source": "https://example.org/m", "licence": "CC-BY-NC-4.0", "author": "C", "ai": "none"},
            {"path": "tex/mystery.jpg", "source": "found online", "licence": "unknown", "author": "?", "ai": "none"},
            {"path": "tex/noai.png", "source": "own work", "licence": "own", "author": "the project"},
            {"path": "pack/", "source": "own work", "licence": "own", "author": "the project", "ai": "generated", "ai_note": "stone textures from an image model"},
            {"path": "mdl/gpl.fbx", "source": "https://example.org/g", "licence": "GPL-3.0", "author": "D", "ai": "none"},
            {"path": "fonts/nice.ttf", "source": "https://example.org/f", "licence": "OFL-1.1", "author": "Type Co", "ai": "assisted"},
            {"path": "tex/sa.png", "source": "https://example.org/sa", "licence": "CC-BY-SA-4.0", "author": "E", "ai": "none"},
            {"path": "old/deleted.png", "source": "x", "licence": "CC0", "author": "F", "ai": "none"}]}
        lp = os.path.join(d, "licences.json"); json.dump(ledger, open(lp, "w"))
        entries, allow = load(lp)
        got = {r["file"]: r["verdict"] for r in check(d, entries, allow)}
        dis, unmarked = disclose(entries); cred = credits(entries)
    want = {"tex/brick.png": "OK", "snd/bell.wav": "OK", "mdl/statue.glb": "UNLISTED", "snd/song.mp3": "REFUSED", "tex/mystery.jpg": "REFUSED",
            "tex/noai.png": "INCOMPLETE", "pack/a.png": "OK", "pack/sub/b.png": "OK", "mdl/gpl.fbx": "REFUSED", "fonts/nice.ttf": "OK",
            "tex/sa.png": "REFUSED", "old/deleted.png": "GONE"}
    tests = [(k + " -> " + v, got.get(k), v) for k, v in want.items()]
    tests += [("text and hidden files are left alone", sorted(got) == sorted(want), True),
              ("disclosure names the generated pack", any("pack/" in l and "image model" in l for l in dis), True),
              ("disclosure counts the unmarked line", unmarked, 1),
              ("credits list the CC-BY sound", any("Bell Maker" in c for c in cred), True),
              ("credits skip CC0", any("brick" in c for c in cred), False),
              ("a policy can narrow the list", allowed("MIT", ["CC0"]), False)]
    bad = 0
    for name, g, x in tests:
        ok = g == x; bad += not ok
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  got {!r}".format(g)))
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog="licence_ledger.py")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("check"); c.add_argument("folder"); c.add_argument("--json", action="store_true")
    for s in (c, sub.add_parser("disclose"), sub.add_parser("credits")):
        s.add_argument("--ledger", default="licences.json")
    try:
        args = ap.parse_args(argv)
    except SystemExit:
        return 2
    if not args.cmd:
        print(__doc__); return 2
    try:
        entries, allow = load(args.ledger)
    except (OSError, ValueError) as e:
        print("cannot read ledger: " + str(e), file=sys.stderr); return 2
    if args.cmd == "disclose":
        lines, unmarked = disclose(entries); print("\n".join(lines)); return 1 if unmarked else 0
    if args.cmd == "credits":
        print("\n".join(credits(entries)) or "No licence in the ledger requires a credit line."); return 0
    if not os.path.isdir(args.folder):
        print("not a folder: " + args.folder, file=sys.stderr); return 2
    rows = check(args.folder, entries, allow)
    ok = sum(r["verdict"] == "OK" for r in rows)
    if args.json:
        print(json.dumps({"ok": ok, "total": len(rows), "files": rows}, indent=2))
    else:
        for r in rows:
            if r["verdict"] != "OK":
                print("{:<11} {}   ({})".format(r["verdict"], r["file"], r["detail"]))
        print("{} of {} asset files OK.".format(ok, len(rows)))
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
