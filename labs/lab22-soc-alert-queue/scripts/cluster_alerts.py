#!/usr/bin/env python3
"""Usage: python3 scripts/cluster_alerts.py data/sentinel_alerts.csv
De-duplicates and clusters a SOC alert queue, then ranks the clusters two ways: the naive way (highest severity,
then loudest) and by a score that rewards many different alert types and products on one entity, success outcomes
and crown-jewel users (data/staff_directory.csv). Alerts from Tidewren's own VPN egress are marked likely benign.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import csv, ipaddress, os, sys

SEV = {"Informational": 0, "Low": 1, "Medium": 2, "High": 3}
OURS = [ipaddress.ip_network(n) for n in ("203.0.113.0/26", "192.0.2.0/24", "10.0.0.0/8")]


def ours(ip):
    try:
        return any(ipaddress.ip_address(ip) in n for n in OURS)
    except ValueError:
        return False


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    p = sys.argv[1]
    alerts = list(csv.DictReader(open(p, encoding="utf-8", newline="")))
    staff = {r["user"]: r for r in csv.DictReader(open(os.path.join(os.path.dirname(p), "staff_directory.csv"), encoding="utf-8", newline=""))}
    seen, dedup = {}, []
    for a in alerts:
        is_staff = a["user"] in staff
        key = (a["rule"], a["user"] if is_staff else "", "" if is_staff else a["src_ip"], a["host"])
        if key in seen:
            seen[key]["count"] += 1
            continue
        d = dict(a, count=1)
        seen[key] = d
        dedup.append(d)
    clusters = {}
    for d in dedup:
        if d["user"] in staff:
            k = d["user"]
        elif d["host"] and not d["src_ip"]:
            k = "host " + d["host"]
        else:
            k = f"{d['product']} | {'.'.join(d['src_ip'].split('.')[:3])}.0/24"
        clusters.setdefault(k, []).append(d)
    out = []
    for k, ds in clusters.items():
        n = sum(d["count"] for d in ds)
        rules = {d["rule"] for d in ds}
        prods = {d["product"] for d in ds}
        sev = max(SEV[d["severity"]] for d in ds)
        success = any(d["outcome"] == "success" for d in ds)
        crown = k in staff and (staff[k]["privileged"] == "Y" or staff[k]["handles_transfers"] == "Y")
        benign = all(ours(d["src_ip"]) for d in ds if d["src_ip"]) and any(d["src_ip"] for d in ds)
        score = 10 * sev + 12 * len(rules) + 8 * len(prods) + (15 if success else 0) + (12 if crown else 0) - (25 if benign else 0)
        first = min(d["time_utc"] for d in ds)
        out.append(dict(key=k, n=n, rules=rules, prods=prods, sev=sev, score=max(0, min(99, score)), success=success, crown=crown, benign=benign, first=first))
    ranked = sorted(out, key=lambda c: (-c["score"], -c["n"]))
    top = ranked[0]
    raw = sorted(alerts, key=lambda a: (-SEV[a["severity"]], a["time_utc"]))
    pos = next(i for i, a in enumerate(raw, 1) if (a["user"] if a["user"] in staff else None) == top["key"])
    print(f"Queue: {len(alerts)} alerts -> {len(dedup)} after de-duplication -> {len(out)} clusters\n")
    print("RAW QUEUE (sorted by severity, then time), the way an overloaded analyst works it:")
    for a in raw[:3]:
        print(f"  {a['alert_id']} {a['severity']:6} {a['rule']:40} {a['src_ip']}")
    print(f"  ... the first alert for the top cluster's entity is #{pos} of {len(alerts)}")
    print("\nCLUSTERED AND SCORED:")
    print(f"  {'#':>2} {'SCORE':>5} {'ALERTS':>6} {'TYPES':>5} {'PRODUCTS':>8}  ENTITY / NOTES")
    for i, c in enumerate(ranked, 1):
        notes = [x for x, on in (("success outcomes", c["success"]), ("crown-jewel user", c["crown"]), ("likely benign: own VPN egress", c["benign"])) if on]
        print(f"  {i:>2} {c['score']:>5} {c['n']:>6} {len(c['rules']):>5} {len(c['prods']):>8}  {c['key']}  first {c['first']}  {'; '.join(notes)}")
        if i == 1:
            for r in sorted(c["rules"]):
                print(f"{'':32}- {r}")
    loud = max(out, key=lambda c: c["n"])
    lr = ranked.index(loud) + 1
    print(f"RESULT: {len(alerts)} alerts -> {len(dedup)} after dedupe -> {len(out)} clusters | #1 {top['key']} (score {top['score']}, "
          f"{len(top['rules'])} alert types, {len(top['prods'])} products; #{pos} in the raw queue) | loudest cluster ({loud['n']} alerts) ranks #{lr}")


if __name__ == "__main__":
    main()
