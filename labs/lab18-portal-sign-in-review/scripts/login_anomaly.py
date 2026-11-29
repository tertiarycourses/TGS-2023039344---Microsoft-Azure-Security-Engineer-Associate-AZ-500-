#!/usr/bin/env python3
"""Usage: python3 scripts/login_anomaly.py data/portal_signins.csv data/labels.csv [--rules R1,R2,R3,R4,R5]
SIEM-style detection rules over the client-portal sign-in log, scored against the trainer's labels:
  R1 fail burst     5 or more failed logins from one IP within 10 minutes
  R2 fail spike     an hour whose failed logins exceed 3x the median hourly failures (minimum 3)
  R3 impossible     two successful logins by one user faster than 900 km/h, more than 500 km apart
  R4 new country    a successful login from a country this user never used before, without MFA
  R5 risky change   change_email, add_payee or change_mobile within 30 minutes of an R3 or R4 login
Prints each rule's true and false positives, then precision and recall for the rules chosen, and writes the
alerts to outputs/alerts.csv for the AI summary step. Tidewren is fictitious. Python 3 standard library only."""
import csv, datetime as dt, math, os, statistics, sys

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))

def main():
    args = sys.argv[1:]
    rules = ["R1", "R2", "R3", "R4", "R5"]
    if "--rules" in args:
        i = args.index("--rules"); rules = args[i + 1].split(","); args = args[:i] + args[i + 2:]
    if len(args) != 2:
        print(__doc__); sys.exit(2)
    ev = list(csv.DictReader(open(args[0], encoding="utf-8")))
    lab = {r["event_id"]: r["label"] for r in csv.DictReader(open(args[1], encoding="utf-8"))}
    for e in ev:
        e["t"] = dt.datetime.strptime(e["ts_sgt"], "%Y-%m-%d %H:%M"); e["pos"] = (float(e["lat"]), float(e["lon"]))
    hits = {r: set() for r in ["R1", "R2", "R3", "R4", "R5"]}
    why = {}
    fails = [e for e in ev if e["result"] == "fail"]
    by_ip = {}
    for e in fails:
        by_ip.setdefault(e["src_ip"], []).append(e)
    for ip, lst in by_ip.items():
        for e in lst:
            win = [x for x in lst if 0 <= (x["t"] - e["t"]).total_seconds() <= 600]
            if len(win) >= 5:
                for x in win: hits["R1"].add(x["event_id"]); why.setdefault(x["event_id"], f"R1 {len(win)} fails from {ip} in 10 min")
    hours = {}
    for e in fails:
        hours.setdefault(e["t"].strftime("%Y-%m-%d %H"), []).append(e)
    start, end = min(e["t"] for e in ev), max(e["t"] for e in ev)
    counts = []
    h = start.replace(minute=0)
    while h <= end:
        counts.append(len(hours.get(h.strftime("%Y-%m-%d %H"), []))); h += dt.timedelta(hours=1)
    limit = max(3, 3 * statistics.median(counts))
    for k, lst in hours.items():
        if len(lst) > limit:
            for x in lst: hits["R2"].add(x["event_id"]); why.setdefault(x["event_id"], f"R2 {len(lst)} fails in hour {k}:00")
    seen, last, risky = {}, {}, {}
    for e in sorted(ev, key=lambda x: (x["t"], x["event_id"])):
        if e["result"] != "success":
            continue
        u = e["user"]
        if e["event"] == "login":
            if u in last:
                p = last[u]; d = km(p["pos"], e["pos"]); hrs = max((e["t"] - p["t"]).total_seconds() / 3600, 1 / 60)
                if d > 500 and d / hrs > 900:
                    hits["R3"].add(e["event_id"]); risky[u] = e["t"]
                    why[e["event_id"]] = f"R3 {p['city']} {p['ts_sgt'][11:]} -> {e['city']} {e['ts_sgt'][11:]}: {d:,.0f} km in {hrs * 60:.0f} min"
            if u in seen and e["country"] not in seen[u] and e["mfa"] != "pass":
                hits["R4"].add(e["event_id"]); risky[u] = e["t"]
                why.setdefault(e["event_id"], f"R4 first login from {e['country']} for {u}, MFA {e['mfa']}")
            seen.setdefault(u, set()).add(e["country"]); last[u] = e
        elif e["event"] in ("change_email", "add_payee", "change_mobile") and u in risky and (e["t"] - risky[u]).total_seconds() <= 1800:
            hits["R5"].add(e["event_id"]); why[e["event_id"]] = f"R5 {e['event']} {e['ts_sgt'][11:]} right after a risky login"
    attacks = {k for k, v in lab.items() if v == "attack"}
    print(f"{len(ev)} sign-in events, {len(attacks)} labelled attack")
    print(f"{'rule':5} {'alerts':>6} {'true pos':>9} {'false pos':>10}")
    for r in ["R1", "R2", "R3", "R4", "R5"]:
        tp = len(hits[r] & attacks)
        print(f"{r:5} {len(hits[r]):6} {tp:9} {len(hits[r]) - tp:10}" + ("" if r in rules else "   (off)"))
    flagged = set().union(*(hits[r] for r in rules))
    tp, fp = len(flagged & attacks), len(flagged - attacks)
    fn = len(attacks - flagged)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    byid = {e["event_id"]: e for e in ev}
    print(f"rules {','.join(rules)}: TP {tp}  FP {fp}  FN {fn}  precision {prec:.2f}  recall {rec:.2f}")
    print("false positives: " + (", ".join(f"{k} {byid[k]['user']} ({why.get(k, '')[:2]})" for k in sorted(flagged - attacks)) or "none"))
    missed = sorted(attacks - flagged)
    print("missed: " + (", ".join(f"{k} {byid[k]['user']} {byid[k]['src_ip']} {byid[k]['ts_sgt'][11:]}" for k in missed[:8]) or "none"))
    if os.path.isdir("outputs"):
        with open("outputs/alerts.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["event_id", "ts_sgt", "user", "src_ip", "country", "event", "rule_and_reason"])
            for k in sorted(flagged):
                e = byid[k]; w.writerow([k, e["ts_sgt"], e["user"], e["src_ip"], e["country"], e["event"], why.get(k, "")])
    breakin = {r for r in rules for k in hits[r] if byid[k]["user"] == "H-0177"}
    print(f"RESULT: precision {prec:.2f}, recall {rec:.2f} (TP {tp}, FP {fp}, FN {fn}); break-in H-0177 "
          + ("FLAGGED (" + ", ".join(sorted(breakin)) + ")" if breakin else "MISSED"))

if __name__ == "__main__":
    main()
