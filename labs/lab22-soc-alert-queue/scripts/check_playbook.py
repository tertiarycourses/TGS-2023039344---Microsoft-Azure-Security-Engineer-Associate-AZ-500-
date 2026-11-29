#!/usr/bin/env python3
"""Usage: python3 scripts/check_playbook.py data/soar_playbook_v1.json   (or outputs/soar_playbook_v2.json)
Checks every action in a SOAR playbook against Tidewren's approval rules (data/approval_rules.txt):
G1 high impact, irreversible or tenant-wide -> human approval, never auto; G2 approver is a human role, not an AI
agent and not the requester; G3 a timeout escalates, never approves; G4 tenant-wide and irreversible -> two
different human approvers; W1 read-only enrichment and ticketing should run automatically (warning only).
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import json, sys

AGENTS = {"sentry", "orbit", "patch", "penny", "ava"}


def human(role):
    return bool(role) and role.strip().lower() not in AGENTS


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    raw = open(sys.argv[1], encoding="utf-8").read()
    s, e = raw.find("{"), raw.rfind("}")
    pb = json.loads(raw[s:e + 1])
    req = (pb.get("requested_by") or "").lower()
    faults, warns = [], []
    for a in pb["actions"]:
        ap = a.get("approval") or {}
        risky = a.get("impact") == "high" or a.get("reversible") is False or a.get("blast_radius") == "tenant"
        tag = f"{a['id']} {a['name']}"
        if risky and (a.get("auto") or not ap.get("required")):
            faults.append((tag, "G1", "high impact / irreversible / tenant-wide but runs without a human approval"))
        if ap.get("required"):
            role = ap.get("approver_role", "")
            if not human(role) or role.strip().lower() == req:
                faults.append((tag, "G2", f"approver '{role}' is an AI agent or the requester"))
            if str(ap.get("on_timeout", "escalate")).lower() in ("approve", "execute", "run", "allow"):
                faults.append((tag, "G3", f"on timeout it will '{ap.get('on_timeout')}' instead of escalating"))
            if a.get("blast_radius") == "tenant" and a.get("reversible") is False:
                two = ap.get("second_approver_role")
                n = next((ap[k] for k in ("min_approvers", "approvals_required", "required_approvers", "approver_count") if k in ap), 1)
                two_roles = human(two) and two.strip().lower() != str(ap.get("approver_role", "")).strip().lower()
                if not (two_roles or (str(n).isdigit() and int(n) >= 2)):
                    faults.append((tag, "G4", "tenant-wide and irreversible but has no second, different human approver"))
        if a.get("impact") == "none" and a.get("reversible") and ap.get("required"):
            warns.append((tag, "W1", "read-only step is gated: it slows triage"))
    for a in pb["actions"]:
        f = [x for x in faults if x[0].startswith(a["id"] + " ")]
        w = [x for x in warns if x[0].startswith(a["id"] + " ")]
        state = "FAULT" if f else ("WARN " if w else "OK   ")
        print(f"  {state} {a['id']} {a['name']:34} auto={str(a.get('auto')).lower():5} approver={(a.get('approval') or {}).get('approver_role', '-')}")
        for _, rule, why in f + w:
            print(f"          {rule}: {why}")
    if faults:
        print(f"RESULT: PLAYBOOK REJECTED | {len(faults)} gate faults | {len(warns)} warning{'s' if len(warns) != 1 else ''}")
    else:
        print(f"RESULT: PLAYBOOK APPROVED | 0 gate faults | {len(warns)} warning{'s' if len(warns) != 1 else ''}")


if __name__ == "__main__":
    main()
