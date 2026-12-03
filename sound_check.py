#!/usr/bin/env python3
"""sound_check: measure a recording before anyone has to listen to it.

Five checks on any audio or video file ffmpeg can read:

  LOUDNESS  overall loudness is near the target      (default -24 LUFS, +-2)
  PEAK      true peak stays under the ceiling        (default -1 dBTP)
  JUMPS     no sudden rise in loudness               (default: over +10 dB against the 3 s before)
  SILENCE   no dead air                              (default: over 3 s)
  REPEAT    no exact loop (the same stretch playing again and again)

Usage:  sound_check.py FILE [--target -24] [--tolerance 2] [--peak -1]
                            [--jump 10] [--max-silence 3] [--json]
        sound_check.py --selftest
Exit code: 0 all five pass, 1 any check fails or gives no result, 2 bad usage.
Needs ffmpeg on the PATH (it does the loudness maths: EBU R128 / BS.1770).
Limits: it measures; it cannot judge whether a sound is good or fits the
scene. REPEAT finds exact loops of 1 second or longer in the first 10
minutes; a loop with small variations is not caught.
Python 3.9+, standard library plus ffmpeg.
"""
import argparse, array, json, math, os, random, re, shutil, struct, subprocess, sys, tempfile, wave

TIMEOUT = 900


def ff(args, binary=False):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin"] + args, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT)
    return (p.stdout if binary else b""), p.stderr.decode("utf-8", "replace"), p.returncode


def measure(path, noise_db=-60.0, min_silence=3.0):
    _, log, rc = ff(["-nostats", "-i", path, "-vn", "-af",
                     "silencedetect=noise={}dB:d={},ebur128=peak=true:framelog=info".format(noise_db, min_silence), "-f", "null", "-"])
    if rc != 0:
        return None
    m_i = re.findall(r"Integrated loudness:\s+I:\s+(-?[\d.]+|-?inf|nan) LUFS", log)
    m_p = re.findall(r"True peak:\s+Peak:\s+(-?[\d.]+|-?inf|nan) dBFS", log)
    if not m_i or not m_p:
        return None
    num = lambda s: float("-inf") if "inf" in s or "nan" in s else float(s)
    short = [(float(t), num(s)) for t, s in re.findall(r"\bt:\s*([\d.]+)\s.*?\bS:\s*(-?[\d.]+|-?inf|nan)", log)]
    sil = [float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", log)]
    return {"lufs": num(m_i[-1]), "peak": num(m_p[-1]), "short": short, "silences": sil,
            "duration": short[-1][0] if short else 0.0}


def jumps(env, limit):
    """A rise of more than `limit` dB between the 3 seconds before and the 1 second after.
    A sound that starts out of silence is an ordinary start, not a jump."""
    power = [10 ** (x / 10) for x in env]
    events, last = [], -1e9
    for i in range(30, len(env) - 10):
        before = env[i - 30:i]
        if min(before) <= -60 or i - last <= 30:
            continue
        rise = 10 * math.log10(max(1e-12, sum(power[i:i + 10]) / 10)) - 10 * math.log10(max(1e-12, sum(power[i - 30:i]) / 30))
        if rise > limit:
            events.append((round(i / 10.0, 1), round(rise, 1))); last = i
    return events


def envelope(path, max_seconds=600, rate=8000, frame=800):
    raw, _, rc = ff(["-loglevel", "error", "-t", str(max_seconds), "-i", path, "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], binary=True)
    if rc != 0:
        return None
    a = array.array("h"); a.frombytes(raw[:len(raw) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    env = []
    for i in range(0, len(a) - frame + 1, frame):
        ms = sum(x * x for x in a[i:i + frame]) / frame
        env.append(max(-90.0, 10 * math.log10(ms / 1073741824.0)) if ms > 0 else -90.0)
    return env   # dB per 100 ms


def find_loop(env, min_lag=10, need=0.85):
    """Looks for a lag where the frame-to-frame changes repeat almost exactly."""
    d = [env[i + 1] - env[i] for i in range(len(env) - 1)]
    n = len(d)
    if n < 3 * min_lag:
        return None
    mean = sum(d) / n
    d = [x - mean for x in d]
    energy = sum(x * x for x in d)
    if energy / n < 0.01:          # a steady sound: nothing to compare
        return None
    best = (0.0, 0)
    for lag in range(min_lag, n // 3 + 1):
        num = sum(d[i] * d[i + lag] for i in range(n - lag))
        den = math.sqrt(sum(x * x for x in d[:n - lag]) * sum(x * x for x in d[lag:]))
        r = num / den if den else 0.0
        if r > best[0]:
            best = (r, lag)
            if r > 0.97:
                break
    return (round(best[1] / 10.0, 1), round(best[0], 2)) if best[0] >= need else None


def check(path, target=-24.0, tolerance=2.0, peak=-1.0, jump=10.0, max_silence=3.0):
    rows = []
    def row(name, ok, detail):
        rows.append({"check": name, "verdict": "PASS" if ok else "FAIL", "detail": detail})
    try:
        m = measure(path, min_silence=max_silence)
        env = envelope(path) if m else None
    except (OSError, subprocess.TimeoutExpired):
        m = env = None
    if not m or env is None or m["duration"] < 1.0:
        return [{"check": c, "verdict": "NO RESULT", "detail": "could not measure (unreadable, no audio, or under 1 second)"}
                for c in ("LOUDNESS", "PEAK", "JUMPS", "SILENCE", "REPEAT")]
    row("LOUDNESS", abs(m["lufs"] - target) <= tolerance, "{:.1f} LUFS (target {:g}, +-{:g})".format(m["lufs"], target, tolerance))
    row("PEAK", m["peak"] <= peak, "{:.1f} dBTP (ceiling {:g})".format(m["peak"], peak))
    ev = jumps(env, jump)
    row("JUMPS", not ev, "none" if not ev else "{} jump{}; first at {} s, +{} dB".format(len(ev), "" if len(ev) == 1 else "s", ev[0][0], ev[0][1]))
    row("SILENCE", not m["silences"], "none" if not m["silences"] else "{} gap{}; longest {:.1f} s".format(len(m["silences"]), "" if len(m["silences"]) == 1 else "s", max(m["silences"])))
    loop = find_loop(env)
    row("REPEAT", loop is None, "no exact loop found" if loop is None else "repeats every {} s (match {})".format(*loop))
    return rows


# ---------- self-test: make known-good and known-bad recordings ----------
def write_wav(path, samples, rate=48000):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack("<{}h".format(len(samples)), *[max(-32768, min(32767, int(s * 32767))) for s in samples]))


def tone(seconds, peak_db, rng, wobble_db=1.5, rate=48000, freq=997.0):
    """A tone whose level wanders a little every 100 ms, so it never repeats."""
    out, g, step = [], 0.0, rate // 10
    for i in range(int(seconds * rate)):
        if i % step == 0:
            g = max(-wobble_db, min(wobble_db, g + rng.uniform(-0.6, 0.6)))
        out.append(10 ** ((peak_db + g) / 20) * math.sin(2 * math.pi * freq * i / rate))
    return out


def selftest():
    if not shutil.which("ffmpeg"):
        print("FAIL ffmpeg not found on the PATH: nothing was measured"); print("selftest: 1 failed"); return 1
    rng = random.Random(7)
    with tempfile.TemporaryDirectory() as d:
        p = lambda n: os.path.join(d, n)
        good = tone(20, -21, rng)                                   # about -24 LUFS
        seg = tone(2.5, -21, rng, wobble_db=4)
        cases = [
            ("good recording", good, [], ["LOUDNESS", "PEAK", "JUMPS", "SILENCE", "REPEAT"]),
            ("too loud", tone(20, -6, rng), ["LOUDNESS"], ["PEAK", "SILENCE", "REPEAT"]),
            ("clipping", [max(-1.0, min(1.0, 3 * s)) for s in tone(20, -3, rng)], ["LOUDNESS", "PEAK"], ["SILENCE"]),
            ("dead air", good[:48000 * 7] + [0.0] * 48000 * 5 + good[48000 * 12:], ["SILENCE"], ["PEAK", "JUMPS", "LOUDNESS"]),
            ("sudden jump", tone(10, -45, rng) + tone(10, -21, rng), ["JUMPS"], ["PEAK", "SILENCE"]),
            ("exact loop", seg * 8, ["REPEAT"], ["PEAK", "SILENCE", "JUMPS"]),
        ]
        bad = 0
        for name, samples, must_fail, must_pass in cases:
            f = p(name.replace(" ", "_") + ".wav"); write_wav(f, samples)
            got = {r["check"]: r["verdict"] for r in check(f)}
            ok = all(got.get(c) == "FAIL" for c in must_fail) and all(got.get(c) == "PASS" for c in must_pass)
            bad += not ok
            print(("PASS " if ok else "FAIL ") + name + " -> fails " + (", ".join(c for c, v in got.items() if v != "PASS") or "nothing") + ("" if ok else "   " + str(got)))
        open(p("notsound.wav"), "wb").write(b"this is not audio")
        got = {r["verdict"] for r in check(p("notsound.wav"))} | {r["verdict"] for r in check(p("missing.wav"))}
        ok = got == {"NO RESULT"}; bad += not ok
        print(("PASS " if ok else "FAIL ") + "unreadable and missing files give NO RESULT, never a pass")
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog="sound_check.py")
    ap.add_argument("file"); ap.add_argument("--target", type=float, default=-24.0); ap.add_argument("--tolerance", type=float, default=2.0)
    ap.add_argument("--peak", type=float, default=-1.0); ap.add_argument("--jump", type=float, default=10.0)
    ap.add_argument("--max-silence", type=float, default=3.0); ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit:
        return 2
    if a.tolerance < 0 or a.jump <= 0 or a.max_silence <= 0:
        print("tolerance, jump and max-silence must be positive", file=sys.stderr); return 2
    if not shutil.which("ffmpeg"):
        print("NO RESULT  ffmpeg not found on the PATH"); return 1
    rows = check(a.file, a.target, a.tolerance, a.peak, a.jump, a.max_silence)
    if a.json:
        print(json.dumps({"file": os.path.basename(a.file), "checks": rows}, indent=2))
    else:
        for r in rows:
            print("{:<10} {:<9} {}".format(r["verdict"], r["check"], r["detail"]))
    return 0 if all(r["verdict"] == "PASS" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
