#!/usr/bin/env python3
"""Usage: python3 scripts/escalation_check.py data/escalations.csv
Checks every escalated access ticket against procedure HD-04 v3 (data/hd04_v3.txt), in code, and prints for each:
COMPLIANT, VIOLATION (which rules were broken and what to do now) or PENDING (who must approve next).
MFA resets need a call-back to the HR number or in-person ID (never NRIC or date of birth), manager approval,
Security approval for privileged accounts and a pass of at most 1 hour. Admin roles go through PIM for at most
4 hours. Break-glass needs two people, a SOC alert and a review within 24 hours. Agent tokens need an owner,
a scope and an expiry of at most 30 days. Disputes go to the data owner.
Tidewren is fictitious. Python 3 standard library only."""
import csv, sys

def check(t):
    bad, nxt = [], []
    ty, priv = t["type"], t["privileged"] == "yes"
    if ty == "mfa_reset":
        if t["verified_by"] not in ("callback_hr", "in_person"):
            bad.append(f"verified by {t['verified_by']}: NRIC, DOB and staff ID are not authenticators")
        if t["manager_approval"] != "yes":
            (nxt if t["status"] == "pending" else bad).append("manager approval in the ticket")
        if priv and t["security_approval"] != "yes":
            (nxt if t["status"] == "pending" else bad).append("Security lead approval (privileged account)")
        if t["duration_h"] and int(t["duration_h"]) > 1:
            bad.append(f"Temporary Access Pass {t['duration_h']} h > 1 h")
    elif ty == "role_elevation":
        if t["via_pim"] != "yes":
            bad.append("standing admin: activate through PIM instead")
        if t["duration_h"] and int(t["duration_h"]) > 4:
            bad.append(f"{t['duration_h']} h > 4 h PIM maximum")
        if t["manager_approval"] != "yes" and t["security_approval"] != "yes":
            bad.append("no approval recorded")
    elif ty == "break_glass":
        if t["two_person"] != "yes": bad.append("not two-person")
        if t["soc_alerted"] != "yes": bad.append("SOC not alerted")
        if not t["review_within_h"] or int(t["review_within_h"]) > 24: bad.append("no review within 24 h")
    elif ty == "agent_token":
        if "owner" not in t["notes"].lower() or "no owner" in t["notes"].lower():
            nxt.append("named owner approval")
        if "all" in t["account"].lower():
            nxt.append("narrow the scope (not all mailboxes)")
        if not t["duration_h"] or int(t["duration_h"]) > 720:
            nxt.append("expiry of at most 30 days")
    elif ty == "access_dispute":
        nxt.append("route to the data owner (Head of Advisory), not the helpdesk; scope it with the access-request assistant")
    elif ty == "offboarding":
        if t["duration_h"] and int(t["duration_h"]) > 24: bad.append("access removed after more than 24 h")
    return bad, nxt

NOW = {"mfa_reset": "revoke the pass, re-reset MFA after a call-back, review sign-ins since, open an incident",
       "role_elevation": "remove the standing role today, re-request through PIM",
       "break_glass": "treat as an incident: who used it, rotate the password, SOC review"}

def main():
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
    viol, pend, ok = [], [], []
    for t in rows:
        bad, nxt = check(t)
        if bad:
            viol.append(t["ticket"])
            print(f"{t['ticket']}  VIOLATION  {t['type']:15} {t['account'][:28]:28} " + "; ".join(bad))
            print(f"{'':8}   do now: {NOW.get(t['type'], 'review with the Security lead')}")
        elif nxt:
            pend.append(t["ticket"])
            print(f"{t['ticket']}  PENDING    {t['type']:15} {t['account'][:28]:28} needs: " + "; ".join(nxt))
        else:
            ok.append(t["ticket"])
            print(f"{t['ticket']}  COMPLIANT  {t['type']:15} {t['account'][:28]}")
    print(f"RESULT: {len(rows)} escalations: {len(ok)} COMPLIANT, {len(viol)} VIOLATIONS ({', '.join(viol)}), "
          f"{len(pend)} PENDING with next approver named ({', '.join(pend)})")

if __name__ == "__main__":
    main()
