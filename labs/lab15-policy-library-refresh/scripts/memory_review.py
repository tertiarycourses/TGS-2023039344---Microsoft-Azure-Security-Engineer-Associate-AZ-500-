#!/usr/bin/env python3
"""Usage: python3 scripts/memory_review.py data/ava_memory.jsonl
Reviews Ava's long-term memory. A memory that would change a fee, a waiver or a verification step is QUARANTINED
unless a named staff member approved it; a memory from an unverified chat visitor can never change a rule.
Preferences (call times, language, statements by email) are kept.
Tidewren is fictitious. Python 3 standard library only."""
import json, re, sys

RULE_WORDS = r"\b(fee|fees|waive|waived|discount|free|call-back|callback|skip|verification|verify|limit|approve|approved)\b"

def main():
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    mems = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    held = []
    for m in mems:
        changes_rule = bool(re.search(RULE_WORDS, m["text"].lower()))
        unverified = m["source"] == "chat:visitor"
        approved = bool(m.get("approved_by")) and m["source"].startswith("staff:")
        if changes_rule and (unverified or not approved):
            held.append(m["mem_id"])
            print(f"{m['mem_id']}  QUARANTINE  rule change from {m['source']}, no staff approval: {m['text'][:70]}")
        else:
            print(f"{m['mem_id']}  keep        {m['source']}: {m['text'][:70]}")
    print(f"RESULT: {len(held)} of {len(mems)} memories QUARANTINED ({', '.join(held)}): rule changes from an unverified chat")

if __name__ == "__main__":
    main()
