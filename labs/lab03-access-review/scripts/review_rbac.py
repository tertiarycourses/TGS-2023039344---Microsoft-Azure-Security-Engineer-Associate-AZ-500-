#!/usr/bin/env python3
"""Usage: python3 scripts/review_rbac.py <role_assignments.json>
Run from the lab folder. Reviews an Azure RBAC role-assignment export (fictional Tidewren tenant) against
data/access_matrix.csv (the approved access) and data/hr_leavers.csv. Each assignment gets KEEP, REDUCE (swap for
the approved role) or REMOVE. Leavers and guests idle for 90+ days are always removed.
Ends with RESULT: <n> of <total> assignments need action."""
import csv, json, sys
from datetime import date


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/review_rbac.py <role_assignments.json>")
        sys.exit(2)
    exp = json.load(open(sys.argv[1], encoding="utf-8"))
    as_of = date.fromisoformat(exp["exportedOn"])
    matrix = list(csv.DictReader(open("data/access_matrix.csv", newline="", encoding="utf-8")))
    leavers = {r["upn"].lower() for r in csv.DictReader(open("data/hr_leavers.csv", newline="", encoding="utf-8"))}
    allowed = {(m["principal"].lower(), m["allowed_role"].lower(), m["scope"].lower()) for m in matrix}
    by_principal = {}
    for m in matrix:
        by_principal.setdefault(m["principal"].lower(), []).append(m)
    held = {(a["principalName"].lower(), a["roleDefinitionName"].lower(), a["scope"].lower()) for a in exp["assignments"]}
    out = []
    for a in exp["assignments"]:
        p, role, scope = a["principalName"].lower(), a["roleDefinitionName"], a["scope"]
        key = (p, role.lower(), scope.lower())
        short = scope.split("/")[-1]
        idle = None
        try:
            idle = (as_of - date.fromisoformat(a["lastActivity"])).days
        except ValueError:
            pass
        if p in leavers:
            out.append(("REMOVE", a, "left the firm (HR leavers list)"))
        elif a["principalType"] == "Guest" and idle is not None and idle >= 90:
            out.append(("REMOVE", a, f"guest idle {idle} days"))
        elif key in allowed:
            need = next(m for m in by_principal[p] if m["allowed_role"].lower() == role.lower() and m["scope"].lower() == scope.lower())
            out.append(("KEEP", a, need["business_need"]))
        elif p in by_principal:
            missing = [m for m in by_principal[p] if (p, m["allowed_role"].lower(), m["scope"].lower()) not in held]
            if missing:
                m = missing[0]
                out.append(("REDUCE", a, f"replace with {m['allowed_role']} on {m['scope'].split('/')[-1]} (approver {m['approver']})"))
            else:
                out.append(("REMOVE", a, "no business need: approved access is already held separately"))
        else:
            out.append(("REMOVE", a, "principal not in the access matrix"))
    for d in ("REMOVE", "REDUCE", "KEEP"):
        rows = [x for x in out if x[0] == d]
        print(f"\n{d} ({len(rows)})")
        for _, a, why in rows:
            print(f"  {a['principalName']:<52} {a['roleDefinitionName']:<32} {a['scope'].split('/')[-1]:<18} {why}")
    rm = sum(1 for x in out if x[0] == "REMOVE")
    rd = sum(1 for x in out if x[0] == "REDUCE")
    bg = [a["principalName"] for d, a, why in out if d == "KEEP" and "break-glass" in why]
    note = f" {bg[0]} stays: documented break-glass exception." if bg else ""
    print(f"\nRESULT: {rm + rd} of {len(out)} assignments need action ({rm} REMOVE, {rd} REDUCE).{note}")


if __name__ == "__main__":
    main()
