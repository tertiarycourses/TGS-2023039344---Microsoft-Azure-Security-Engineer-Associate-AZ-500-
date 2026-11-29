#!/usr/bin/env python3
"""Usage: python3 scripts/login_report.py data/portal_logins.csv
Reads Tidewren's portal sign-in log (fictional) and answers four questions:
 1. Is this credential stuffing (many usernames per IP, almost all failing)?
 2. Would the current per-IP limit of 5 attempts a minute have stopped any of it?
 3. Which accounts did the attacker open, and where did MFA save us?
 4. Was there a password spray on the adviser accounts?
Standard library only. Prints a one-line RESULT at the end."""
import csv, sys, datetime
from collections import defaultdict, deque

if len(sys.argv) != 2:
    sys.exit(__doc__)
rows = list(csv.DictReader(open(sys.argv[1], newline="")))
for r in rows:
    r["t"] = datetime.datetime.fromisoformat(r["ts"])
FAIL = {"fail_password", "fail_unknown_user", "mfa_failed"}
by_ip = defaultdict(list)
for r in rows:
    by_ip[r["src_ip"]].append(r)

print(f"Sign-in events: {len(rows):,}  window {rows[0]['ts'][11:19]} to {rows[-1]['ts'][11:19]}")
res = defaultdict(int)
for r in rows:
    res[r["result"]] += 1
print("By result:", ", ".join(f"{k} {v:,}" for k, v in sorted(res.items())))

# 1. stuffing signature
flagged = []
for ip, ev in sorted(by_ip.items()):
    users = {e["username"] for e in ev}
    fails = sum(1 for e in ev if e["result"] in FAIL)
    if len(users) >= 10 and fails / len(ev) >= 0.9:
        flagged.append(ip)
stuff = [r for r in rows if r["src_ip"] in flagged]
print(f"\n[1] Stuffing signature (>=10 usernames per IP, >=90% failing): {len(flagged)} IPs, {len(stuff):,} attempts")
if stuff:
    subnets = sorted({".".join(ip.split(".")[:3]) + ".0/24" for ip in flagged})
    print(f"    window {stuff[0]['ts'][11:19]} to {stuff[-1]['ts'][11:19]}, subnets {', '.join(subnets)}")

# 2. per-IP 5/min rule, as deployed
def max_per_minute(ev):
    q, best = deque(), 0
    for e in ev:
        q.append(e["t"])
        while (e["t"] - q[0]).total_seconds() >= 60:
            q.popleft()
        best = max(best, len(q))
    return best
blocked_ip = 0
for ip in flagged:
    q = deque()
    for e in by_ip[ip]:
        while q and (e["t"] - q[0]).total_seconds() >= 60:
            q.popleft()
        if len(q) >= 5:
            blocked_ip += 1
        else:
            q.append(e["t"])
peak = max((max_per_minute(by_ip[ip]) for ip in flagged), default=0)
print(f"\n[2] Busiest attacking IP made {peak} attempts in any 60 s. Per-IP 5/min limit would block {blocked_ip} attempts.")
# same traffic seen per /24 subnet: 30 failures a minute
q, blocked_sub = deque(), 0
for e in stuff:
    while q and (e["t"] - q[0]).total_seconds() >= 60:
        q.popleft()
    if len(q) >= 30:
        blocked_sub += 1
    else:
        q.append(e["t"])
print(f"    A per-/24 limit of 30 failures/min would block {blocked_sub:,} of {len(stuff):,} ({blocked_sub / max(len(stuff), 1):.0%}).")

# 3. what got in
opened = [r for r in stuff if r["result"] == "success"]
saved = [r for r in stuff if r["result"] == "mfa_failed"]
print(f"\n[3] Accounts opened by the attacker (password right, no MFA): {len(opened)}")
for r in opened:
    print(f"    {r['ts'][11:19]}  {r['username']:<36} from {r['src_ip']}  mfa={r['mfa']}")
print(f"    Password right but MFA stopped it: {len(saved)}")
for r in saved:
    print(f"    {r['ts'][11:19]}  {r['username']:<36} from {r['src_ip']}  mfa={r['mfa']}")

# 4. spray on staff accounts
spray = defaultdict(set)
for r in rows:
    if r["username"].endswith("@tidewren.example") and r["result"] in FAIL:
        spray[r["src_ip"]].add(r["username"])
sp = {ip: u for ip, u in spray.items() if len(u) >= 3}
staff = sorted({u for s in sp.values() for u in s})
print(f"\n[4] Password spray on adviser accounts: {len(sp)} IPs tried {len(staff)} staff accounts")
for r in rows:
    if r["src_ip"] in sp and r["result"] == "mfa_failed":
        print(f"    {r['ts'][11:19]}  {r['username']} password guessed, {r['mfa'].upper()} MFA not approved: MFA saved it")

if flagged:
    print(f"\nRESULT: STUFFING DETECTED - {len(stuff):,} attempts from {len(flagged)} IPs, "
          f"{stuff[0]['ts'][11:16]}-{stuff[-1]['ts'][11:16]}; {len(opened)} accounts opened without MFA; "
          f"per-IP 5/min limit blocked {blocked_ip}")
else:
    print("\nRESULT: NO STUFFING PATTERN FOUND")
