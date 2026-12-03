#!/usr/bin/env python3
"""walk_audit: read a robot player's trail and find where the world is broken.

A robot player (or a recorded human one) writes one JSON line per sample:
  {"t": 12.5, "x": 104.0, "y": 33.2, "z": 0.0}
Optional keys:
  "want_move": false     the walker is standing on purpose (default true)
  "goal": "market gate"  the place it is trying to reach right now
  "reached": "market gate"  it got there
t is seconds; x, y, z are metres (use --unit cm for centimetres). z is up.
Any engine can write this format; nothing here is tied to one.

Five checks:
  STUCK     wanted to move but stayed inside half a metre for 5 s or more
  FELL      dropped more than 5 m inside one second, or went under --floor
  TELEPORT  moved faster than 30 m/s between two samples (and was not falling)
  CIRCLING  walked over 40 m in a minute without ever getting 10 m from where it began
  GOALS     every goal it was given was reached

Usage:  walk_audit.py TRAIL.jsonl [--unit m|cm] [--floor Z] [--json]
        walk_audit.py --selftest
Exit code: 0 all pass, 1 any check fails or the trail is unusable, 2 bad usage.
Limits: it sees only where the walker went. A hole nobody walked into is not
found, so coverage depends on the robot. It needs a small script inside your
engine to write the trail.
Python 3.9+, standard library only.
"""
import argparse, json, math, os, sys, tempfile

CHECKS = ("STUCK", "FELL", "TELEPORT", "CIRCLING", "GOALS")


def read_trail(path, scale):
    pts, goals, reached, last_t = [], [], set(), -math.inf
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                o = json.loads(line)
                t, x, y, z = (float(o[k]) for k in ("t", "x", "y", "z"))
                if not all(math.isfinite(v) for v in (t, x, y, z)) or t < last_t:
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return None, "line {} is not a usable sample".format(n), None, None
            last_t = t
            pts.append((t, x / scale, y / scale, z / scale, o.get("want_move", True) is not False))
            if isinstance(o.get("goal"), str) and o["goal"] not in goals:
                goals.append(o["goal"])
            if isinstance(o.get("reached"), str):
                reached.add(o["reached"])
    return pts, "", goals, reached


def audit(path, scale=1.0, floor=None):
    try:
        pts, problem, goals, reached = read_trail(path, scale)
    except OSError:
        pts, problem = None, "cannot read the trail"
    if pts is not None and len(pts) < 2:
        pts, problem = None, "fewer than two samples"
    if pts is None:
        return [{"check": c, "verdict": "NO RESULT", "detail": problem} for c in CHECKS]
    d2 = lambda a, b: math.hypot(a[1] - b[1], a[2] - b[2])
    stuck, fell, tele, circ = [], [], [], []
    # STUCK: anchor-and-hold
    a = 0
    for i in range(1, len(pts) + 1):
        if i == len(pts) or d2(pts[a], pts[i]) > 0.5 or abs(pts[a][3] - pts[i][3]) > 0.5 or not pts[i][4] or not pts[a][4]:
            if pts[a][4] and pts[i - 1][0] - pts[a][0] >= 5.0:
                stuck.append((pts[a][0], pts[i - 1][0] - pts[a][0], pts[a][1:4]))
            a = i
    # FELL / TELEPORT
    j = 0
    for i in range(1, len(pts)):
        dt = pts[i][0] - pts[i - 1][0]
        while pts[i][0] - pts[j][0] > 1.0:
            j += 1
        drop = max(p[3] for p in pts[j:i + 1]) - pts[i][3]
        under = floor is not None and pts[i][3] < floor <= pts[i - 1][3]
        if (drop > 5.0 and (not fell or pts[i][0] - fell[-1][0] > 2.0)) or under:
            fell.append((pts[i][0], drop, pts[i][1:4]))
        elif dt > 0 and d2(pts[i], pts[i - 1]) / dt > 30.0 and drop <= 5.0:
            tele.append((pts[i][0], d2(pts[i], pts[i - 1]), pts[i][1:4]))
    # CIRCLING: 60 s windows
    j, path_len = 0, 0.0
    seg = [0.0] + [d2(pts[i], pts[i - 1]) for i in range(1, len(pts))]
    for i in range(1, len(pts)):
        path_len += seg[i]
        while pts[i][0] - pts[j][0] > 60.0:
            j += 1; path_len -= seg[j]
        if pts[i][0] - pts[j][0] >= 55.0 and path_len > 40.0 and (not circ or pts[i][0] - circ[-1][0] > 60.0) and max(d2(pts[k], pts[j]) for k in range(j, i + 1)) < 10.0:
            circ.append((pts[i][0], path_len, pts[i][1:4]))
    missed = [g for g in goals if g not in reached]
    where = lambda p: "({:.1f}, {:.1f}, {:.1f}) m".format(*p)
    rows = []
    def row(name, items, text):
        rows.append({"check": name, "verdict": "FAIL" if items else "PASS", "detail": text if items else "none", "count": len(items)})
    row("STUCK", stuck, stuck and "{} place{}; first at {:.0f} s for {:.0f} s at {}".format(len(stuck), "" if len(stuck) == 1 else "s", stuck[0][0], stuck[0][1], where(stuck[0][2])))
    row("FELL", fell, fell and "{} fall{}; first at {:.0f} s near {}".format(len(fell), "" if len(fell) == 1 else "s", fell[0][0], where(fell[0][2])))
    row("TELEPORT", tele, tele and "{} jump{}; first at {:.0f} s, {:.0f} m in one step, to {}".format(len(tele), "" if len(tele) == 1 else "s", tele[0][0], tele[0][1], where(tele[0][2])))
    row("CIRCLING", circ, circ and "{} time{}; first by {:.0f} s near {}".format(len(circ), "" if len(circ) == 1 else "s", circ[0][0], where(circ[0][2])))
    row("GOALS", missed, missed and "{} of {} never reached: {}".format(len(missed), len(goals), ", ".join(missed[:5])))
    if not missed:
        rows[-1]["detail"] = "{} of {} reached".format(len(goals), len(goals)) if goals else "no goals were given"
    return rows


def selftest():
    def trail(d, name, samples):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as f:
            for s in samples:
                f.write((s if isinstance(s, str) else json.dumps(s)) + "\n")
        return p
    walk = lambda t0, t1, x0=0.0, z=0.0, v=1.5: [{"t": t0 + i * 0.5, "x": x0 + v * i * 0.5, "y": 0.0, "z": z} for i in range(int((t1 - t0) * 2))]
    good = walk(0, 60); good[0]["goal"] = "gate"; good[-1]["reached"] = "gate"
    stand = [{"t": 20 + i * 0.5, "x": 30.0, "y": 0.0, "z": 0.0} for i in range(20)]
    rest = [dict(s, want_move=False) for s in stand]
    circle = [{"t": i * 0.5, "x": 4 * math.cos(i * 0.25), "y": 4 * math.sin(i * 0.25), "z": 0.0} for i in range(200)]
    cases = [
        ("clean walk", good, [], 1.0, None),
        ("stuck for 10 s", walk(0, 20) + stand + walk(30, 40, 30.0), ["STUCK"], 1.0, None),
        ("resting on purpose", walk(0, 20) + rest + walk(30, 40, 30.0), [], 1.0, None),
        ("fell through the floor", walk(0, 10) + [{"t": 10.0, "x": 15.0, "y": 0.0, "z": -4.0}, {"t": 10.5, "x": 15.0, "y": 0.0, "z": -22.0}], ["FELL"], 1.0, None),
        ("went under the floor line", walk(0, 10) + [{"t": 10.0, "x": 15.0, "y": 0.0, "z": -2.0}], ["FELL"], 1.0, -1.0),
        ("teleported", walk(0, 10) + walk(10, 20, 500.0), ["TELEPORT"], 1.0, None),
        ("walking in circles", circle, ["CIRCLING"], 1.0, None),
        ("goal never reached", [dict(s, goal="tower") for s in walk(0, 30)], ["GOALS"], 1.0, None),
        ("centimetre trail, clean", [dict(s, x=s["x"] * 100) for s in walk(0, 30)], [], 100.0, None),
    ]
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for name, samples, want, scale, floor in cases:
            got = [r["check"] for r in audit(trail(d, "t.jsonl", samples), scale, floor) if r["verdict"] != "PASS"]
            ok = got == want; bad += not ok
            print(("PASS " if ok else "FAIL ") + name + " -> fails " + (", ".join(got) or "nothing") + ("" if ok else "  (want {})".format(want)))
        for name, samples in (("broken line", walk(0, 5) + ["{oops"]), ("time running backwards", walk(0, 5) + walk(0, 5)), ("empty trail", []), ("not-a-number position", [{"t": 0, "x": "NaN", "y": 0, "z": 0}] * 3)):
            got = {r["verdict"] for r in audit(trail(d, "b.jsonl", samples))}
            ok = got == {"NO RESULT"}; bad += not ok
            print(("PASS " if ok else "FAIL ") + name + " gives NO RESULT, never a pass")
        ok = {r["verdict"] for r in audit(os.path.join(d, "missing.jsonl"))} == {"NO RESULT"}; bad += not ok
        print(("PASS " if ok else "FAIL ") + "missing file gives NO RESULT")
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog="walk_audit.py")
    ap.add_argument("trail"); ap.add_argument("--unit", choices=("m", "cm"), default="m")
    ap.add_argument("--floor", type=float, default=None); ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        return 2
    scale = 100.0 if a.unit == "cm" else 1.0
    rows = audit(a.trail, scale, None if a.floor is None else a.floor / scale)
    if a.json:
        print(json.dumps({"trail": os.path.basename(a.trail), "checks": rows}, indent=2))
    else:
        for r in rows:
            print("{:<10} {:<9} {}".format(r["verdict"], r["check"], r["detail"]))
    return 0 if all(r["verdict"] == "PASS" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
