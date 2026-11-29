#!/usr/bin/env python3
"""Usage: python3 scripts/pii_mask.py data/crm_extract_farah.csv outputs/crm_extract_masked.csv
Masks personal data BEFORE any AI tool sees the file. Column rules: name, NRIC, mobile and email are dropped;
income and portfolio value become bands. Pattern rules then scan every remaining cell (free-text notes too) for
NRIC-style numbers, Singapore mobiles and email addresses, because people write them into notes.
Tidewren is fictitious. Python 3 standard library only."""
import csv, re, sys

DROP = {"name", "nric", "mobile", "email"}
NRIC = re.compile(r"\b[STFGM]\d{7}[A-Z]\b")
PHONE = re.compile(r"\+65\s?[689]\d{3}\s?\d{4}")
MAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")

def band(v, steps):
    v = int(v)
    for lo, hi in zip(steps, steps[1:]):
        if lo <= v < hi:
            return f"S${lo // 1000}k-{hi // 1000}k"
    return f"S${steps[-1] // 1000}k+"

def main():
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(2)
    rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
    out_cols = ["client_id", "risk_profile", "income_band", "portfolio_band", "notes"]
    dropped = pattern_hits = 0
    with open(sys.argv[2], "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(out_cols)
        for r in rows:
            dropped += sum(1 for c in DROP if r.get(c))
            note = r.get("notes", "")
            for rx, tag in ((NRIC, "[NRIC]"), (PHONE, "[MOBILE]"), (MAIL, "[EMAIL]")):
                note, n = rx.subn(tag, note); pattern_hits += n
            w.writerow([r["client_id"], r["risk_profile"], band(r["annual_income_sgd"], [0, 100000, 150000, 200000, 250000]),
                        band(r["portfolio_value_sgd"], [0, 250000, 500000, 750000, 1000000]), note])
    print(f"rows: {len(rows)}  column values dropped: {dropped}  free-text items masked: {pattern_hits}")
    print(f"wrote {sys.argv[2]}")
    print(f"RESULT: MASKED {len(rows)} rows ({dropped} column values dropped, {pattern_hits} found in free-text notes)")

if __name__ == "__main__":
    main()
