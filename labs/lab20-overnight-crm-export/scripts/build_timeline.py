#!/usr/bin/env python3
"""Usage: python3 scripts/build_timeline.py data/ [--all]
Merges every log in data/ into ONE timeline in UTC, with Singapore time (SGT, UTC+8) beside it.
Each source keeps time its own way: Entra and Sentinel in UTC ('Z'), the CRM audit in +08:00,
the firewall in syslog UTC with no year, Daniel's notes in SGT. Routine events are hidden unless --all.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""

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
    for line in open(os.path.join(d, "azure_firewall.log"), encoding="utf-8"):     # syslog, UTC, no year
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
            ioc("ip", sip, "azure_firewall.log")
        rule = re.search(r"Rule: (\S+)", rest)
        add(t, "azure_firewall", tag, f"{kind} {sip} -> {dip}:{dport} {'DENY' if deny else 'allowed'} by {rule.group(1) if rule else '?'}")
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


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    d, show_all = sys.argv[1], "--all" in sys.argv
    ev, iocs, _ = load(d)
    print(f"{'UTC':19}  {'SGT (UTC+8)':15}  {'SOURCE':14} {'TAG':8} EVENT")
    hidden = 0
    for e in ev:
        if e["tag"] in ("ROUTINE", "CONTEXT") and not show_all:
            hidden += 1
            continue
        print(f"{e['t']:%Y-%m-%d %H:%M:%S}  {e['t'].astimezone(SGT):%d %b %H:%M:%S}  {e['src']:14} {e['tag']:8} {e['text']}")
    print("\nINDICATORS OF COMPROMISE (from the logs, not from any report)")
    for (kind, val), where in sorted(iocs.items()):
        print(f"  {kind:10} {val:34} seen in {', '.join(sorted(where))}")
    first = next(e for e in ev if e["tag"] == "ATTACK")
    cont = next(e for e in ev if e["src"] == "entra_audit" and "Removed client secret" in e["text"])
    dw = int((cont["t"] - first["t"]).total_seconds() // 60)
    srcs = len({e["src"] for e in ev})
    print(f"\nRESULT: {srcs} sources | {len(ev) - hidden} incident events ({hidden} routine hidden) | first unauthorised access "
          f"{first['t']:%Y-%m-%d %H:%M:%S} UTC = {first['t'].astimezone(SGT):%d %b %H:%M} SGT | contained "
          f"{cont['t']:%H:%M:%S} UTC = {cont['t'].astimezone(SGT):%H:%M} SGT | dwell {dw // 60}h{dw % 60:02d}m | {len(iocs)} IOCs")


if __name__ == "__main__":
    main()
