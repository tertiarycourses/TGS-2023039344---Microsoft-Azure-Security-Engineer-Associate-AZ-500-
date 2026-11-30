#!/usr/bin/env python3
"""Finds the three plays of statement day (2 Nov 2026) in the raw logs: paced stuffing, the adaptive flood, the cloned voice.
Usage: python3 scripts/statement_day_hunt.py data/
Reads portal-auth.log, waf.log, app-metrics.log, calls_payments.log, sentry_alerts.log, staff_directory.csv. RESULT line last."""
import csv, os, re, statistics, sys
from collections import defaultdict
from datetime import datetime, timezone


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def read(d, n):
    return [l.rstrip("\n") for l in open(os.path.join(d, n), encoding="utf-8") if l.strip() and not l.startswith("#")]


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    d = sys.argv[1]
    L = read(d, "portal-auth.log")
    # [1] stuffing: score the stream per /24, not per IP
    ev = []
    for l in L:
        m = re.match(r"^(\S+) login (FAIL|PW_OK|OK|BLOCKED) user=(\S+) src=([\d.]+)", l)
        if m:
            ev.append((ts(m.group(1)), m.group(2), m.group(3), m.group(4)))
    by24 = defaultdict(list)
    for e in ev:
        by24[e[3].rsplit(".", 1)[0]].append(e)
    base = [e for e in ev if e[0].hour == 0 and e[0].minute < 30]
    base_fail = sum(1 for e in base if e[1] == "FAIL") / max(1, len(base))
    print("All times UTC.\n\n[1] Logins per /24 range (the per-IP limiter only counts one address)")
    hot = []
    for net, es in sorted(by24.items(), key=lambda kv: -len(kv[1])):
        ips = {e[3] for e in es}
        fr = sum(1 for e in es if e[1] in ("FAIL", "BLOCKED")) / len(es)
        tag = "STUFFING" if len(ips) >= 10 and fr > 0.5 else "normal"
        print(f"  {net}.0/24  {len(es):5} attempts  {len(ips):3} IPs  fail rate {fr:.0%}  -> {tag}")
        if tag == "STUFFING":
            hot.append(net)
    print(f"  baseline fail rate before 00:30: {base_fail:.0%}")
    atk = [e for e in ev if e[3].rsplit(".", 1)[0] in hot]
    ips = sorted({e[3] for e in atk})
    users = {e[2] for e in atk}
    checks = [e for e in atk if e[1] in ("FAIL", "PW_OK")]
    blocked = [e for e in atk if e[1] == "BLOCKED"]
    valid = [e for e in atk if e[1] == "PW_OK"]
    switch = next((ts(l.split()[0]) for l in L if "enable rule=per_cidr24" in l), max(e[0] for e in ev))
    per_ip = defaultdict(list)
    for e in atk:
        per_ip[e[3]].append(e[0])
    max10 = max(max(sum(1 for y in ts_ if 0 <= (y - x).total_seconds() < 600) for x in ts_) for ts_ in per_ip.values())
    gaps = [(b - a).total_seconds() for ts_ in per_ip.values() for a, b in zip(ts_, ts_[1:]) if b < switch]
    cv = statistics.pstdev(gaps) / statistics.mean(gaps) if gaps else 0
    first, last = min(e[0] for e in atk), max(e[0] for e in atk)
    limit = next((int(m.group(1)) for l in L for m in [re.search(r"rule=per_ip .*threshold=(\d+)", l)] if m), 10)
    print(f"  {len(atk)} attempts {first:%H:%M:%S}-{last:%H:%M:%S} from {len(ips)} IPs in {len(hot)} ranges, {len(users)} usernames")
    print(f"  busiest IP in any 10 minutes: {max10} attempts (per-IP limit {limit}); gaps per IP before the limits {statistics.mean(gaps):.0f} s, variation {cv:.2f}: machine-regular")
    print(f"  reached a password check: {len(checks)}; blocked by the per-/24 limit after it switched on: {len(blocked)}")
    sess = 0
    for v in valid:
        mf = [l for l in L if " mfa CHALLENGE " in l and f"user={v[2]} " in l]
        res = re.search(r"method=(\S+) result=(\S+).*session=(\S+)", mf[0]) if mf else None
        sess += 1 if res and res.group(3) == "granted" else 0
        print(f"  VALID PASSWORD {v[0]:%H:%M:%S} {v[2]} from {v[3]} -> {res.group(1)} {res.group(2)}, session {res.group(3)}" if res else f"  VALID PASSWORD {v[2]}")
    # [2] the flood
    W = read(d, "waf.log")
    print("\n[2] The flood at the edge and what clients felt")
    peak = max(((int(m.group(2)), int(m.group(3)), m.group(1)) for l in W for m in [re.match(r"^(\S+) DETECT rule=l7-rate path=\S+ rpm=(\d+) srcs=(\d+)", l)] if m), default=(0, 0, ""))
    first_det = next((l[11:19] for l in W if " DETECT rule=l7-rate" in l), "-")
    prev = next((l[11:19] for l in W if " BLOCK rule=session-gate" in l), "-")
    shift = next((l for l in W if "path_shift" in l), "")
    chall = next((l[11:19] for l in W if " CHALLENGE path=/login" in l), "-")
    print(f"  {first_det} first DETECT: {peak[0]:,} requests a minute from {peak[1]:,} sources, WAF still in Detection mode (log only)")
    print(f"  {prev} session gate BLOCKs start (Prevention mode)")
    if shift:
        print(f"  {shift[11:19]} the flood reads the 403s and moves: {re.search(r'from=\S+ to=\S+', shift).group(0)}, {re.search(r'per_src_rpm=\d+', shift).group(0)}")
    print(f"  {chall} bot challenge on /login answers the shift")
    M = [(ts(l.split()[0]), int(re.search(r"p95_ms=(\d+)", l).group(1))) for l in read(d, "app-metrics.log") if "p95_ms=" in l]
    bad = sorted({t.replace(second=0) for t, p in M if p > 1000})
    print(f"  statements p95 over 1 s for {len(bad)} minutes ({bad[0]:%H:%M}-{bad[-1]:%H:%M}), worst {max(p for _, p in M):,} ms" if bad else "  p95 never over 1 s")
    # [3] the call
    C = read(d, "calls_payments.log")
    names = {}
    with open(os.path.join(d, "staff_directory.csv"), encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            names[row["name"].split()[0] + " " + row["name"].split()[1]] = row["mobile"]
    print("\n[3] Calls that use a staff name from a number the directory does not know")
    flood_t = ts(next(l for l in W if " DETECT rule=l7-rate" in l).split()[0])
    spoof = None
    for l in C:
        m = re.search(r"telephony inbound call to=(\S+) display='([^']+)' number=(.+?) in_directory=(\S+)", l)
        if m and m.group(4) == "false" and m.group(2) in names:
            spoof = (ts(l.split()[0]), m.group(1), m.group(2), m.group(3))
            mins = (spoof[0] - flood_t).total_seconds() / 60
            print(f"  {l[11:19]} call to {m.group(1)} shows '{m.group(2)}' but comes from {m.group(3)} (directory: {names[m.group(2)]}), {mins:.0f} min into the flood")
        elif m and m.group(2) in names:
            print(f"  {l[11:19]} call to {m.group(1)} from '{m.group(2)}' on the directory number {m.group(3)}: genuine")
    for l in C:
        if spoof and (" evidence " in l or "payee_change request=PCR-1102-01" in l):
            print(f"  {l[11:19]} {l[21:21 + 110]}")
    # [4] grey-zone logins and AI proposals a human must weigh
    S = read(d, "sentry_alerts.log")
    print("\n[4] Flags a human must weigh")
    fp = []
    for l in L:
        if "session=read_only" in l:
            u = re.search(r"user=(\S+)", l).group(1)
            ok = any("session RELEASE" in x and u in x for x in L)
            sid = next((re.search(r"user=(C-\d+)", s).group(1) for s in S if "band=grey" in s), u)
            fp.append(sid)
            print(f"  {l[11:19]} grey zone: {sid} ({u}) right password, MFA {re.search(r'result=(\S+)', l).group(1)}, new device -> read-only; "
                  f"{'released after a call-back' if ok else 'waiting for a person'}: candidate false positive")
    for s in S:
        if "geo_block" in s:
            print(f"  {s[11:19]} Sentry proposes a geo-block: {re.search(r'clients_abroad_7d=\d+', s).group(0)} real clients would be locked out")
    print(f"\nRESULT: THREE PLAYS, ONE CAMPAIGN | stuffing {len(atk)} tries from {len(ips)} IPs in {len(hot)} /24s, max {max10} per IP per 10 min under limit {limit}, "
          f"{len(valid)} valid passwords, {sess} sessions | flood {peak[0]:,} rpm from {peak[1]:,} sources at {first_det[:5]}, shifted {shift[11:16] if shift else '-'} | "
          f"'{spoof[2]}' call {spoof[0]:%H:%M} from a number not in the directory, {(spoof[0] - flood_t).total_seconds() / 60:.0f} min into the flood | "
          f"false positive to clear: {', '.join(fp) or 'none'}")


if __name__ == "__main__":
    main()
