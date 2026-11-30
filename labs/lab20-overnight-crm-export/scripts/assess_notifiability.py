#!/usr/bin/env python3
"""Usage: python3 scripts/assess_notifiability.py data/crm_api_audit.csv
Counts who was exposed by the unauthorised export calls and lays out the PDPA notifiable-breach test:
significant harm (an identification number such as an NRIC with financial data that is not public is a
prescribed class) OR significant scale (500 or more individuals). The deadline is 3 calendar days after the
day the organisation assesses the breach as notifiable (read from data/oncall_notes.txt).
The DPO decides. This script shows the inputs. Fictional data: Tidewren Wealth Planners."""

import csv, ipaddress, json, os, re, sys
from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc
SGT = timezone(timedelta(hours=8))
OURS = [ipaddress.ip_network(n) for n in ("203.0.113.0/26", "192.0.2.0/24", "10.0.0.0/8")]
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def ours(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return any(a in n for n in OURS)


def z(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def load(d):
    """Every source in data/ -> one list of events in UTC. Returns (events, iocs, ips)."""
    ev, iocs, ips = [], {}, set()

    def add(t, src, tag, text):
        ev.append(dict(t=t.astimezone(UTC), src=src, tag=tag, text=text))

    def ioc(kind, val, where):
        iocs.setdefault((kind, val), set()).add(where)

    for line in open(os.path.join(d, "entra_signins.jsonl"), encoding="utf-8"):   # UTC, ISO 'Z'
        if not line.strip():
            continue
        r = json.loads(line)
        ip, err = r["ipAddress"], r["status"]["errorCode"]
        ips.add(ip)
        tag = "ROUTINE" if ours(ip) else "ATTACK"
        if tag == "ATTACK":
            ioc("ip", ip, "entra_signins.jsonl")
        outcome = "success" if err == 0 else f"FAILED {err} {r['status'].get('failureReason', '')}".strip()
        add(z(r["createdDateTime"]), "entra_signins", tag, f"{r['appDisplayName']} sign-in from {ip}: {outcome}")
    for line in open(os.path.join(d, "entra_audit.jsonl"), encoding="utf-8"):     # UTC
        if not line.strip():
            continue
        r = json.loads(line)
        t = z(r["activityDateTime"])
        add(t, "entra_audit", "RESPOND" if t.month == 11 else "CONTEXT", f"{r['detail']} (by {r['initiatedBy']})")
    with open(os.path.join(d, "crm_api_audit.csv"), encoding="utf-8", newline="") as f:   # local time +08:00
        for r in csv.DictReader(f):
            ips.add(r["src_ip"])
            tag = "ROUTINE" if ours(r["src_ip"]) else "ATTACK"
            if tag == "ATTACK":
                ioc("ip", r["src_ip"], "crm_api_audit.csv")
                ioc("user-agent", r["user_agent"], "crm_api_audit.csv")
            add(datetime.fromisoformat(r["timestamp_local"]), "crm_api_audit", tag,
                f"{r['method']} {r['endpoint']} {r['params']} -> HTTP {r['status']}, {r['rows']} rows")
    year = 2026
    for line in open(os.path.join(d, "cloud_firewall.log"), encoding="utf-8"):     # syslog, UTC, no year
        if line.startswith("#"):
            m = re.search(r"year (\d{4})", line)
            year = int(m.group(1)) if m else year
            continue
        m = re.match(r"(\w{3}) +(\d+) (\d\d):(\d\d):(\d\d) \S+ (\S+): TCP request from ([\d.]+):\d+ to ([\d.]+):(\d+)(.*)", line)
        if not m:
            continue
        mon, day, hh, mm, ss, kind, sip, dip, dport, rest = m.groups()
        ips.add(sip)
        t = datetime(year, MONTHS[mon], int(day), int(hh), int(mm), int(ss), tzinfo=UTC)
        deny = "Deny" in rest
        tag = "ROUTINE" if ours(sip) else ("RESPOND" if deny else "ATTACK")
        if not ours(sip):
            ioc("ip", sip, "cloud_firewall.log")
        rule = re.search(r"Rule: (\S+)", rest)
        add(t, "cloud_firewall", tag, f"{kind} {sip} -> {dip}:{dport} {'DENY' if deny else 'allowed'} by {rule.group(1) if rule else '?'}")
    inc = json.load(open(os.path.join(d, "sentinel_incident.json"), encoding="utf-8"))   # UTC
    for a in inc["alerts"]:
        add(z(a["timeGenerated"]), "sentinel", "DETECT", f"Alert ({a['severity']}): {a['name']}")
    for c in inc["comments"]:
        add(z(c["time"]), "sentinel", "DETECT", f"{c['author']}: {c['text']}")
    p = json.load(open(os.path.join(d, "paste_monitor_alert.json"), encoding="utf-8"))   # UTC
    add(z(p["detectedUtc"]), "paste_monitor", "EXPOSURE", f"Secret for {p['appHint']} seen at {p['url']} (severity {p['severity']}, assigned to {p['assignedTo']})")
    ioc("url", p["url"], "paste_monitor_alert.json")
    day = None
    for line in open(os.path.join(d, "oncall_notes.txt"), encoding="utf-8"):      # SGT, date in a header line
        m = re.match(r"Date: (\d{4}-\d{2}-\d{2})", line)
        if m:
            day = m.group(1)
            continue
        m = re.match(r"(\d\d):(\d\d)\s+(.*)", line.strip())
        if m and day:
            t = datetime.fromisoformat(f"{day}T{m.group(1)}:{m.group(2)}:00+08:00")
            add(t, "oncall_notes", "NOTIFY" if "notifiable" in m.group(3).lower() else "RESPOND", m.group(3))
    ev.sort(key=lambda e: e["t"])
    return ev, iocs, ips


def export_facts(d):
    """Unauthorised export rows: rows returned, unique client ids, fields, protection."""
    rows, ids, fields, prot, calls = 0, set(), set(), set(), []
    with open(os.path.join(d, "crm_api_audit.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if ours(r["src_ip"]) or r["status"] != "200" or int(r["rows"]) == 0:
                continue
            a, b = r["record_range"].split("..")
            ids.update(range(int(a[3:]), int(b[3:]) + 1))
            rows += int(r["rows"])
            fields.update(r["fields"].split("|"))
            prot.add(r["file_protection"])
            calls.append((r["timestamp_local"], r["params"], int(r["rows"]), r["record_range"]))
    return rows, ids, fields, prot, calls


def assessed_on(d):
    for e in load(d)[0]:
        if e["tag"] == "NOTIFY":
            return e["t"].astimezone(SGT)
    return None

FINANCIAL = {"income_band", "portfolio_value"}
IDENT = {"nric", "name"}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    d = os.path.dirname(sys.argv[1]) or "."
    rows, ids, fields, prot, calls = export_facts(d)
    print("Unauthorised export calls that returned rows:")
    for t, params, n, rg in calls:
        print(f"  {t}  {params:40} {n:>4} rows  {rg}")
    unique = len(ids)
    print(f"Rows returned:        {rows:,}")
    print(f"Duplicate rows:       {rows - unique:,} (a retried page overlapped the one before)")
    print(f"Unique individuals:   {unique:,} (HC-{min(ids)} .. HC-{max(ids)})")
    print(f"Fields exported:      {', '.join(sorted(fields))}")
    print(f"File protection:      {', '.join(sorted(prot))}")
    harm = bool(fields & IDENT) and bool(fields & FINANCIAL)
    scale = unique >= 500
    print(f"Significant harm:     {'LIKELY' if harm else 'not shown'} - identification number with financial data that is not public")
    print(f"Significant scale:    {'MET' if scale else 'not met'} - {unique:,} {'>=' if scale else '<'} 500 individuals")
    a = assessed_on(d)
    if not (harm or scale):
        print("RESULT: NOT NOTIFIABLE on these inputs | record the assessment and the reasons")
        return
    if a is None:
        print("RESULT: NOTIFIABLE on these inputs | no assessment date found yet: the DPO must assess now")
        return
    due = a.date() + timedelta(days=3)
    print(f"Assessed notifiable:  {a:%d %b %Y %H:%M} SGT (oncall_notes.txt). Day 1 is the next day.")
    print(f"Notify the PDPC:      no later than {due:%d %b %Y}")
    print(f"Notify individuals:   {'yes, as soon as practicable (significant-harm limb)' if harm else 'not required on the scale limb alone'}")
    print(f"RESULT: NOTIFIABLE | {unique:,} individuals | significant harm {'YES' if harm else 'NO'} | 500+ {'YES' if scale else 'NO'} | "
          f"notify PDPC by {due:%d %b %Y} (assessed {a:%d %b %Y})")


if __name__ == "__main__":
    main()
