#!/usr/bin/env python3
"""Usage: python3 scripts/dlp_scan.py <file> [reference.csv]
A small DLP scan: counts NRIC-style numbers, Singapore mobiles, email addresses and exact client names in any text
file, the way a browser or email DLP rule checks what is about to leave. Names come from the reference CRM file
(exact data match); by default data/crm_extract_farah.csv if it exists.
Prints LEAK with counts, or CLEAN. Tidewren is fictitious. Python 3 standard library only."""
import csv, os, re, sys

PATTERNS = {"NRIC": r"\b[STFGM]\d{7}[A-Z]\b", "mobile": r"\+65\s?[689]\d{3}\s?\d{4}", "email": r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"}

def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__); sys.exit(2)
    text = open(sys.argv[1], encoding="utf-8").read()
    ref = sys.argv[2] if len(sys.argv) == 3 else "data/crm_extract_farah.csv"
    counts = {k: len(re.findall(p, text)) for k, p in PATTERNS.items()}
    if os.path.exists(ref) and os.path.abspath(ref) != os.path.abspath(sys.argv[1]):
        names = [r["name"] for r in csv.DictReader(open(ref, encoding="utf-8")) if r.get("name")]
        counts["client name"] = sum(1 for n in names if n in text)
    total = sum(counts.values())
    for k, v in counts.items():
        print(f"{k:12} {v}")
    if total:
        print("RESULT: LEAK " + ", ".join(f"{v} {k}" for k, v in counts.items() if v))
    else:
        print("RESULT: CLEAN (0 personal data items found)")

if __name__ == "__main__":
    main()
