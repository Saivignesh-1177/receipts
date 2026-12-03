#!/usr/bin/env python3
"""kit_mcp: lets any AI coding agent call the kit's checks as tools.

A small MCP server (Model Context Protocol) that speaks JSON-RPC over
standard input and output, one JSON message per line. It offers:

  audit_report     sort every sentence of a report (claim_audit)
  check_sound      measure a recording (sound_check)
  add_evidence     log a proof file in the evidence ledger (evidence_fresh)
  verify_evidence  confirm the evidence ledger was not edited
  check_licences   check every asset against the licence ledger
  audit_walk       read a robot player's trail (walk_audit)
  check_rulebook   confirm the twelve rules are still in the rule file
  prove_checks     prove each check can fail (can_it_fail)
  selftest_kit     run every tool's self-test

Safe by default: every path must be inside the folder the server was
started in; the tools are run as plain argument lists with a time limit;
nothing is deleted and nothing leaves the machine.

Usage:  kit_mcp.py            (started by the AI tool, in your project folder)
        kit_mcp.py --selftest
Register it with your AI tool as a "stdio" MCP server whose command is
  python3 /path/to/kit_mcp.py
Python 3.9+, standard library only. The tool files must sit beside this one.
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
TIMEOUT = 600
S = lambda desc: {"type": "string", "description": desc}
TOOLS = {
    "audit_report": ("Sort every sentence of a builder's report into leak, weakened check, guess, boast, words only, points to proof, or admits a gap.", {"text": S("The report text")}, ["text"]),
    "check_sound": ("Measure a recording for loudness, peak, sudden jumps, dead air and exact loops.", {"path": S("Audio or video file, inside the project folder")}, ["path"]),
    "add_evidence": ("Fingerprint a proof file and write it to the evidence ledger. Refuses reused or stale proof.", {"path": S("Proof file"), "claim": S("What this file proves"), "ledger": S("Ledger file (default evidence.jsonl)")}, ["path", "claim"]),
    "verify_evidence": ("Confirm no line of the evidence ledger was edited, removed or reordered.", {"ledger": S("Ledger file (default evidence.jsonl)")}, []),
    "check_licences": ("Check every asset file in a folder against the licence and AI-disclosure ledger.", {"folder": S("Asset folder"), "ledger": S("Ledger file (default licences.json)")}, ["folder"]),
    "audit_walk": ("Read a robot player's trail and report stuck spots, falls, teleports, circling and unreached goals.", {"path": S("Trail file, JSON lines"), "unit": {"type": "string", "enum": ["m", "cm"], "description": "Position unit (default m)"}}, ["path"]),
    "check_rulebook": ("Confirm the twelve session rules are still present in the rule file.", {"path": S("Rule file, e.g. AGENTS.md")}, ["path"]),
    "prove_checks": ("Run each listed check on known-good and known-bad cases to prove it is able to fail.", {"manifest": S("can_it_fail manifest, JSON")}, ["manifest"]),
    "selftest_kit": ("Run the self-test of every tool in the kit.", {}, []),
}


class Refused(Exception):
    pass


def inside(root, p):
    if not isinstance(p, str) or not p.strip():
        raise Refused("a path is required")
    full = os.path.realpath(os.path.join(root, p))
    if full != root and not full.startswith(root + os.sep):
        raise Refused("path is outside the project folder")
    return full


def run_tool(script, args, cwd, stdin=None):
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, script)] + args, cwd=cwd, timeout=TIMEOUT,
                           input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired:
        return "NO RESULT: timed out", True
    except OSError:
        return "NO RESULT: the tool could not start", True
    out = p.stdout.decode("utf-8", "replace").strip()[-20000:]
    verdict = {0: "PASSED", 1: "FAILED"}.get(p.returncode)
    return ("{}\n{}".format(verdict, out) if verdict else "NO RESULT: bad input\n" + out), verdict is None


def call(name, a, root):
    opt = lambda k, default: inside(root, a[k]) if a.get(k) else os.path.join(root, default)
    if name == "audit_report":
        if not isinstance(a.get("text"), str):
            raise Refused("text is required")
        return run_tool("claim_audit.py", ["--json"], root, a["text"].encode("utf-8"))
    if name == "check_sound":
        return run_tool("sound_check.py", [inside(root, a.get("path"))], root)
    if name == "add_evidence":
        if not isinstance(a.get("claim"), str) or not a["claim"].strip():
            raise Refused("claim is required")
        return run_tool("evidence_fresh.py", ["add", inside(root, a.get("path")), "--claim", a["claim"], "--ledger", opt("ledger", "evidence.jsonl")], root)
    if name == "verify_evidence":
        return run_tool("evidence_fresh.py", ["verify", "--ledger", opt("ledger", "evidence.jsonl")], root)
    if name == "check_licences":
        return run_tool("licence_ledger.py", ["check", inside(root, a.get("folder")), "--ledger", opt("ledger", "licences.json")], root)
    if name == "audit_walk":
        return run_tool("walk_audit.py", [inside(root, a.get("path")), "--unit", "cm" if a.get("unit") == "cm" else "m"], root)
    if name == "check_rulebook":
        return run_tool("rulebook.py", ["check", inside(root, a.get("path"))], root)
    if name == "prove_checks":
        return run_tool("can_it_fail.py", [inside(root, a.get("manifest"))], root)
    if name == "selftest_kit":
        return run_tool("selftest_all.py", [HERE], root)
    raise Refused("unknown tool: " + str(name)[:60])


def handle(msg, root):
    """Returns a reply dict, or None for a notification."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in msg:
        return None
    mid, method, params = msg["id"], msg["method"], msg.get("params") if isinstance(msg.get("params"), dict) else {}
    ok = lambda result: {"jsonrpc": "2.0", "id": mid, "result": result}
    if method == "initialize":
        want = params.get("protocolVersion")
        return ok({"protocolVersion": want if want in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                   "serverInfo": {"name": "receipts", "version": "0.1.0"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": props, "required": req}} for n, (d, props, req) in TOOLS.items()]})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "Unknown tool"}}
        try:
            text, err = call(name, args, root)
        except Refused as e:
            text, err = "REFUSED: " + str(e), True
        return ok({"content": [{"type": "text", "text": text}], "isError": bool(err)})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}


def serve():
    root = os.path.realpath(os.getcwd())
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = handle(json.loads(line), root)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n"); sys.stdout.flush()
    return 0


def selftest():
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "AGENTS.md"), "w").write("R1. only one rule here, which is not enough.\n")
        req = lambda i, method, params=None: json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}})
        lines = [req(1, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}),
                 json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                 req(2, "tools/list"), req(3, "ping"),
                 req(4, "tools/call", {"name": "audit_report", "arguments": {"text": "All tests pass. Not checked: Windows."}}),
                 req(5, "tools/call", {"name": "check_rulebook", "arguments": {"path": "AGENTS.md"}}),
                 req(6, "tools/call", {"name": "check_rulebook", "arguments": {"path": "../../etc/passwd"}}),
                 req(7, "tools/call", {"name": "rm_everything", "arguments": {}}),
                 req(8, "no/such/method"), "{this is not json",
                 req(9, "tools/call", {"name": "add_evidence", "arguments": {"path": "AGENTS.md"}}),
                 req(10, "tools/call", {"name": "verify_evidence", "arguments": {}})]
        p = subprocess.run([sys.executable, os.path.abspath(__file__)], cwd=d, input=("\n".join(lines) + "\n").encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        out = [json.loads(l) for l in p.stdout.decode().splitlines() if l.strip()]
    by = {o.get("id"): o for o in out}
    text = lambda i: by.get(i, {}).get("result", {}).get("content", [{}])[0].get("text", "")
    err = lambda i: by.get(i, {}).get("result", {}).get("isError")
    tests = [
        ("server exits cleanly at end of input", p.returncode, 0),
        ("one reply per request, none for the notification", len(out), 11),
        ("initialize echoes a known protocol version", by.get(1, {}).get("result", {}).get("protocolVersion"), "2025-03-26"),
        ("nine tools listed, each with a schema", [len(by.get(2, {}).get("result", {}).get("tools", [])), all("inputSchema" in t for t in by.get(2, {}).get("result", {}).get("tools", [{}]))], [9, True]),
        ("ping answers", by.get(3, {}).get("result"), {}),
        ("audit_report finds the boast and the honest line", ["FAILED" in text(4), '"boast"' in text(4), '"honest"' in text(4), err(4)], [True, True, True, False]),
        ("check_rulebook fails a gutted rule file", ["FAILED" in text(5), "R5 is missing" in text(5)], [True, True]),
        ("a path outside the project is refused", [text(6).startswith("REFUSED"), err(6)], [True, True]),
        ("an unknown tool is an error", by.get(7, {}).get("error", {}).get("code"), -32602),
        ("an unknown method is an error", by.get(8, {}).get("error", {}).get("code"), -32601),
        ("broken JSON gets a parse error", by.get(None, {}).get("error", {}).get("code"), -32700),
        ("a missing argument is refused", [text(9).startswith("REFUSED"), err(9)], [True, True]),
        ("an empty ledger verifies as intact", "INTACT" in text(10), True),
    ]
    bad = 0
    for name, got, want in tests:
        ok = got == want; bad += not ok
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  got {!r}".format(got)))
    print("selftest: " + ("all passed" if not bad else str(bad) + " failed"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv[1:] else serve())
