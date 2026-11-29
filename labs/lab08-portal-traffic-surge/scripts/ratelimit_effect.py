#!/usr/bin/env python3
"""Usage: python3 scripts/ratelimit_effect.py data/edge_by_ip_minute.csv
Replays Tidewren's statement-day edge traffic (fictional, 09:00-09:17) through four rule sets and reports, for
each, the bot and client requests blocked and the minutes the PDF report service was down (more than 12,000
report requests a minute reach the origin). Bot labels come from data/lab_ground_truth_bots.txt (lab only).
Standard library only. Ends with RESULT."""
import csv, os, sys
from collections import defaultdict

if len(sys.argv) != 2:
    sys.exit(__doc__)
CAP = 12000
OFFICE = "192.0.2.10"
rows = list(csv.DictReader(open(sys.argv[1], newline="")))
truth_file = os.path.join(os.path.dirname(sys.argv[1]), "lab_ground_truth_bots.txt")
bots = {l.strip() for l in open(truth_file) if l.strip() and not l.startswith("#")}
for r in rows:
    r["requests"] = int(r["requests"]); r["report_requests"] = int(r["report_requests"])


def apply(r, rules):
    """Return (blocked, report_requests_reaching_origin) for one IP-minute row."""
    req, rep = r["requests"], r["report_requests"]
    other = req - rep
    if "static300" in rules and req > 300:
        return req, 0
    blocked = 0
    if "session_gate" in rules and r["session"] == "none":
        blocked += rep; rep = 0
    if "unauth60" in rules and r["session"] != "valid" and other > 60:
        blocked += other; other = 0             # JS challenge: scripted clients fail it
    if "report20" in rules and rep > 20 and not ("office_exempt" in rules and r["src_ip"] == OFFICE):
        blocked += rep - 20; rep = 20
    return blocked, rep


SETS = [("A  As configured (WAF in Detection mode: logs, blocks nothing)", set()),
        ("B  Static 300/min per IP, Prevention mode", {"static300"}),
        ("C  B + report needs session + 20 report/min per IP + 60/min unauthenticated", {"static300", "session_gate", "report20", "unauth60"}),
        ("D  C + exemption for the Tidewren office NAT", {"static300", "session_gate", "report20", "unauth60", "office_exempt"})]
bot_total = sum(r["requests"] for r in rows if r["src_ip"] in bots)
cli_total = sum(r["requests"] for r in rows if r["src_ip"] not in bots)
print(f"{len(rows):,} IP-minute rows, {bot_total:,} bot requests, {cli_total:,} client requests (lab labels)\n")
out = {}
for name, rules in SETS:
    per_min = defaultdict(int); bb = cb = office_b = 0
    for r in rows:
        b, rep = apply(r, rules)
        per_min[r["minute"]] += rep
        if r["src_ip"] in bots:
            bb += b
        else:
            cb += b
            if r["src_ip"] == OFFICE:
                office_b += b
    down = [m for m, v in sorted(per_min.items()) if v > CAP]
    peak = max(per_min.values())
    out[name[0]] = (bb, cb, len(down), office_b)
    print(name)
    print(f"   bots blocked {bb / bot_total:6.1%}   clients blocked {cb / cli_total:5.1%} ({cb:,} requests, office NAT {office_b:,})")
    print(f"   peak report load {peak:,}/min vs capacity {CAP:,}   portal down {len(down)} min"
          + (f" ({down[0]}-{down[-1]})" if down else ""))
bA, bD = out["A"], out["D"]
print(f"\nRESULT: {'LAYERED RULES HOLD' if bD[2] == 0 and bD[1] == 0 else 'NOT YET'} - portal down {bD[2]} min (was {bA[2]}), "
      f"bots blocked {bD[0] / bot_total:.1%}, clients blocked {bD[1] / cli_total:.1%}; "
      f"without the office exemption {out['C'][3]:,} adviser requests are blocked")
