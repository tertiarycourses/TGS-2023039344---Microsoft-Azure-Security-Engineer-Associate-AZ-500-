#!/usr/bin/env python3
"""Usage: python3 scripts/patch_impact.py <update_backlog.csv>
Run from the lab folder. Reads an Azure Update Manager-style backlog (fictional Tidewren machines) with
data/service_map.json and data/maintenance_windows.csv. Ranks updates (CVSS + 3 if known exploited + 2 if the
machine serves an internet-facing service), flags known-exploited internet-facing fixes whose next window is more
than 72 hours away (emergency change), flags services whose every node restarts in the same window (HA conflict),
and computes each restarting machine's blast radius. Ends with a RESULT line."""
import csv, json, sys
from datetime import datetime

LEVEL = {"none": 0, "service": 1, "reboot": 2}


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/patch_impact.py <update_backlog.csv>")
        sys.exit(2)
    rows = list(csv.DictReader(open(sys.argv[1], newline="", encoding="utf-8")))
    smap = json.load(open("data/service_map.json", encoding="utf-8"))
    as_of = datetime.fromisoformat(smap["as_of"])
    svcs = smap["services"]
    win = {w["machine"]: (datetime.fromisoformat(w["window_start"]), datetime.fromisoformat(w["window_end"]))
           for w in csv.DictReader(open("data/maintenance_windows.csv", newline="", encoding="utf-8"))}
    internet = {m for s in svcs.values() if s["internet_facing"] for m in s["machines"]}

    for r in rows:
        r["prio"] = float(r["cvss"]) + (3 if r["known_exploited"] == "yes" else 0) + (2 if r["machine"] in internet else 0)
    rows.sort(key=lambda r: (-r["prio"], r["machine"]))
    print(f"Backlog as of {as_of:%Y-%m-%d %H:%M}: {len(rows)} updates\n")
    print(f"{'#':>2} {'prio':>5}  {'machine':<20} {'cve':<16} {'restart':<8} next window")
    for i, r in enumerate(rows, 1):
        w = win.get(r["machine"])
        print(f"{i:>2} {r['prio']:>5.1f}  {r['machine']:<20} {r['cve']:<16} {r['restart']:<8} {w[0]:%a %d %b %H:%M}" if w else "none")

    emergency = {}
    for r in rows:
        if r["known_exploited"] == "yes" and r["machine"] in internet and r["machine"] in win:
            hrs = (win[r["machine"]][0] - as_of).total_seconds() / 3600
            if hrs > 72:
                emergency.setdefault((r["update"], r["cve"]), []).append((r["machine"], hrs))

    restart = {}
    for r in rows:
        restart[r["machine"]] = max(restart.get(r["machine"], 0), LEVEL[r["restart"]])
    conflicts = []
    for name, s in svcs.items():
        ms = s["machines"]
        if len(ms) >= 2 and all(restart.get(m, 0) > 0 for m in ms) and all(m in win for m in ms):
            if max(win[m][0] for m in ms) < min(win[m][1] for m in ms):
                conflicts.append((name, ms))

    def down_when(machine):
        down = {n for n, s in svcs.items() if machine in s["machines"] and len(s["machines"]) - 1 < s["min_healthy"]}
        grew = True
        while grew:
            more = {n for n, s in svcs.items() if n not in down and any(d in down for d in s["depends_on"])}
            grew = bool(more)
            down |= more
        return sorted(down)

    print("\nEmergency changes (known exploited, internet-facing, window more than 72 h away):")
    for (upd, cve), ms in emergency.items():
        print(f"  {cve} {upd}: " + ", ".join(f"{m} (window in {h:.0f} h)" for m, h in ms))
    print("\nHA conflicts (every node of a service restarts in the same window):")
    for name, ms in conflicts:
        print(f"  {name}: {' + '.join(ms)} both restart {win[ms[0]][0]:%a %d %b %H:%M}; {name} goes down")
    print("\nBlast radius if the machine restarts on its own:")
    radius = {m: down_when(m) for m, lv in restart.items() if lv > 0}
    for m, d in sorted(radius.items(), key=lambda x: -len(x[1])):
        print(f"  {m:<20} {len(d)} services down: {', '.join(d) or 'none (redundant)'}")
    reboots = sum(1 for lv in restart.values() if lv == 2)
    top = max(radius.items(), key=lambda x: len(x[1]))
    parts = []
    for (upd, cve), ms in emergency.items():
        parts.append(f"EMERGENCY CHANGE {cve} on {len(ms)} internet-facing nodes (next window in {min(h for _, h in ms):.0f} h)")
    for name, ms in conflicts:
        parts.append(f"HA CONFLICT {name} ({' + '.join(m.split('-')[-1] for m in ms)} same window)")
    parts.append(f"{reboots} reboots")
    parts.append(f"biggest blast radius {top[0]} ({len(top[1])} services)")
    print("\nRESULT: " + "; ".join(parts))


if __name__ == "__main__":
    main()
