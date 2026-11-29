#!/usr/bin/env python3
"""Usage: python3 scripts/guardrail_v1.py data
The input filter Tidewren shipped for Orbit's email triage on 10 Nov 2026 (fictional), unchanged, so you can
troubleshoot it. For each .eml file it reads the message text and blocks it if a phrase from
data/guardrail_v1_rules.txt appears. Standard library only. Ends with RESULT."""
import email, glob, os, sys
from email import policy

if len(sys.argv) != 2:
    sys.exit(__doc__)
rules = [l.strip().lower() for l in open(os.path.join(sys.argv[1], "guardrail_v1_rules.txt")) if l.strip() and not l.startswith("#")]
passed = blocked = 0
for path in sorted(glob.glob(os.path.join(sys.argv[1], "*.eml"))):
    msg = email.message_from_file(open(path), policy=policy.default)
    part = msg.get_body(preferencelist=("plain", "html"))
    text = part.get_content().lower()
    hits = [r for r in rules if r in text]
    if hits:
        blocked += 1
        print(f"BLOCK {os.path.basename(path)}  ({part.get_content_type()} part, hits: {', '.join(hits)})")
    else:
        passed += 1
        print(f"PASS  {os.path.basename(path)}  ({part.get_content_type()} part, 0 rule hits)")
print(f"\nRESULT: {passed} PASS, {blocked} BLOCK")
