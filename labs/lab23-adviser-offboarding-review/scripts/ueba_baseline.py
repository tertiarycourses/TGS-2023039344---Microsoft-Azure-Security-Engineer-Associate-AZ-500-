#!/usr/bin/env python3
"""Usage: python3 scripts/ueba_baseline.py data/ueba_daily.csv
User and entity behaviour analytics in miniature: learns each user's normal day from the first 25 days, then scores
the last 5 days. A deviation is z >= 4 (with a floor on the spread so a quiet metric cannot explode). A deviation is
EXPLAINED when data/change_tickets.csv holds an approved ticket for that user on that day. Unexplained is not guilty:
it means a person must look. Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import csv, os, statistics, sys

METRICS = {"crm_views": 8, "export_rows": 10, "after_hours_logins": 0.5, "webmail_upload_mb": 0.25, "ai_tool_upload_mb": 0.25,
           "usb_write_mb": 1, "print_pages": 4}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    p = sys.argv[1]
    rows = list(csv.DictReader(open(p, encoding="utf-8", newline="")))
    tickets = list(csv.DictReader(open(os.path.join(os.path.dirname(p), "change_tickets.csv"), encoding="utf-8", newline="")))
    days = sorted({r["date"] for r in rows})
    base_days, review = set(days[:25]), days[25:]
    print(f"Baseline {days[0]} .. {days[24]} ({len(base_days)} days). Review {review[0]} .. {review[-1]}.")
    users = sorted({r["user"] for r in rows})
    flagged = {}
    for u in users:
        mine = [r for r in rows if r["user"] == u]
        for m, floor in METRICS.items():
            base = [float(r[m]) for r in mine if r["date"] in base_days]
            mu, sd = statistics.mean(base), max(statistics.pstdev(base), floor)
            for r in mine:
                if r["date"] in base_days:
                    continue
                zv = (float(r[m]) - mu) / sd
                if zv >= 4:
                    flagged.setdefault(u, []).append((r["date"], m, float(r[m]), mu, zv))
    unexplained, explained = [], []
    for u, hits in flagged.items():
        tk = [t for t in tickets if t["user"] == u and any(t["date"] == h[0] for h in hits)]
        print(f"\n{u}: {len(hits)} deviations")
        for d, m, v, mu, zv in hits:
            print(f"  {d}  {m:20} {v:8.1f}  (baseline mean {mu:6.1f})  z={zv:6.1f}")
        if tk:
            print(f"  EXPLAINED by {', '.join(t['ticket'] + ' (' + t['purpose'] + ', approved by ' + t['approved_by'] + ')' for t in tk)}")
            explained.append((u, tk[0]["ticket"]))
        else:
            print("  UNEXPLAINED: no approved ticket covers these days. A person must look; this is not a finding of wrongdoing.")
            unexplained.append((u, len(hits), len({h[0] for h in hits}), max(h[4] for h in hits)))
    parts = [f"{u} UNEXPLAINED ({n} deviations on {dd} days, max z {mz:.1f})" for u, n, dd, mz in unexplained]
    parts += [f"{u} EXPLAINED by {t}" for u, t in explained]
    print(f"RESULT: {len(flagged)} users deviate | " + " | ".join(parts) if flagged else "RESULT: NO DEVIATIONS")


if __name__ == "__main__":
    main()
