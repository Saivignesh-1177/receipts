<p align="center">
  <img src="docs/header.png" width="100%" alt="receipts: checks whether an AI agent's done points to proof, or is a guess, a boast or a leak. 9 single-file tools; 0 installs; 3 exit codes everywhere">
</p>

**Checks for anyone who lets an AI agent build their project and wants to know the work is real: which claims in the agent's report point to proof, which are guesses or boasts, and which leak a secret.** On the built-in boastful sample, 8 of 10 lines are voided, 1 cites proof and 1 secret is redacted.

**Try it in your browser:** https://saivignesh-1177.github.io/receipts/ (runs on your device, nothing is sent)

Nine small tools. Each one is a single Python file with no installs (Python 3.9+; `sound_check.py` also needs
ffmpeg). Each one has a `--selftest`, and no result is ever counted as a pass.

| Tool | What it answers |
|---|---|
| `claim_audit.py` | Which sentences of the AI's report point to proof, and which are guesses, boasts or leaks? |
| `can_it_fail.py` | Is each check actually able to fail? |
| `selftest_all.py` | Does the whole kit still work? One command. |
| `evidence_fresh.py` | Is this proof new, or an old file passed off as new work? |
| `licence_ledger.py` | Does every asset have a source, a sellable licence and an honest AI mark? |
| `sound_check.py` | Is the recording too loud, clipping, jumpy, silent or looping? |
| `walk_audit.py` | Where did the automated walker get stuck, fall, teleport or go in circles? |
| `rulebook.py` | Are the twelve session rules still in the rule file? |
| `kit_mcp.py` | Lets an AI coding agent call all of the above as tools (MCP, stdio). |

Start here:

    python3 selftest_all.py          # everything should say PASS
    python3 rulebook.py init         # writes AGENTS.md with the twelve rules
    python3 claim_audit.py report.txt

Exit codes are the same everywhere: 0 pass, 1 fail or no result, 2 bad usage.
Run any tool with no arguments to read what it does and what it cannot do.

Licence: Apache-2.0. See `LICENSE`.

