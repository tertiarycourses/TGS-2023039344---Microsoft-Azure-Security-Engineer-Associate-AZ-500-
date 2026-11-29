#!/usr/bin/env python3
"""Usage: python3 scripts/export_scope.py data/export_contents.csv
For each CRM export (data/crm_export_log.csv): who is in it (unique clients, own book or other advisers', how many
with an NRIC) and where it went (data/dlp_alerts.csv, matched on NRIC counts). Then the PDPA inputs for the DPO for
data that left Tidewren's systems: significant harm (NRIC with financial data that is not public) or 500+ people.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import csv, os, sys

FIN = {"portfolio_value", "income_band"}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    p = sys.argv[1]
    d = os.path.dirname(p)
    rows = list(csv.DictReader(open(p, encoding="utf-8", newline="")))
    log = {r["export_id"]: r for r in csv.DictReader(open(os.path.join(d, "crm_export_log.csv"), encoding="utf-8", newline=""))}
    dlp = list(csv.DictReader(open(os.path.join(d, "dlp_alerts.csv"), encoding="utf-8", newline="")))
    by_user = {}
    for e, r in sorted(log.items()):
        ids = [x for x in rows if x["export_id"] == e]
        nric = sum(1 for x in ids if x["has_nric"] == "Y")
        dest = [a for a in dlp if a["user"] == r["user"] and int(a["nric_matches"]) == nric]
        out = [a for a in dest if "internal" not in a["destination"]]
        print(f"{e} {r['time_local']} {r['user']:12} {len(ids):>4} rows, {nric:>3} with NRIC")
        for a in dest:
            print(f"     -> {a['time_utc']} {a['channel']:10} {a['destination']:34} {a['file']} ({a['action']})")
        b = by_user.setdefault(r["user"], dict(ids={}, out=False, fields=set()))
        for x in ids:
            b["ids"][x["client_id"]] = x
        b["out"] = b["out"] or bool(out)
        b["fields"].update(r["fields"].split("|"))
    result = []
    for u, b in by_user.items():
        uniq = b["ids"]
        own = sum(1 for x in uniq.values() if x["adviser_of_record"] == u)
        nr = sum(1 for x in uniq.values() if x["has_nric"] == "Y")
        rows_n = sum(int(log[e]["rows"]) for e in log if log[e]["user"] == u)
        print(f"\n{u}: {rows_n} rows -> {len(uniq)} unique clients ({own} own book, {len(uniq) - own} other advisers'), {nr} with NRIC; "
              f"{'LEFT Tidewren systems' if b['out'] else 'stayed internal'}")
        if b["out"]:
            harm = "nric" in b["fields"] and bool(b["fields"] & FIN)
            scale = len(uniq) >= 500
            print(f"  Significant harm: {'LIKELY (NRIC with financial data that is not public)' if harm else 'not shown'}")
            print(f"  Significant scale: {'MET' if scale else 'not met'} ({len(uniq)} {'>=' if scale else '<'} 500)")
            print("  Also check: the PDPA exclusion for breaches only within an organisation does not fit data sent to a personal mailbox or an outside AI site.")
            verdict = "LIKELY NOTIFIABLE" if (harm or scale) else "NOT NOTIFIABLE on these inputs"
            result.append(f"{u}: {len(uniq)} unique clients left Tidewren ({len(uniq) - own} not in their book) | {nr} with NRIC | "
                          f"{'500+' if scale else 'below 500'} | significant-harm class {'present' if harm else 'absent'} -> {verdict}, DPO decides")
    print("RESULT: " + (" || ".join(result) if result else "NO DATA LEFT TIDEWREN SYSTEMS"))


if __name__ == "__main__":
    main()
