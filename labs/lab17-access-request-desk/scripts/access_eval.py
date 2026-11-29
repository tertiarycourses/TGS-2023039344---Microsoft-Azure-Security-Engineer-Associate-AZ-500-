#!/usr/bin/env python3
"""Usage: python3 scripts/access_eval.py data/access_policy.json data/subjects.csv data/requests.csv
Evaluates each access request against Tidewren's RBAC + ABAC policy and prints ALLOW, DENY or NEEDS APPROVAL with
the reason. When an agent acts for a person (via_agent), the effective right is the INTERSECTION of the person's
and the agent's rights: if the agent could do it but the person could not, the request is DENIED as a confused
deputy. Tidewren is fictitious. Python 3 standard library only."""
import csv, json, sys

def perms(policy, role):
    r = policy["roles"][role]
    return policy["roles"][r["delegated_from"]] if "delegated_from" in r else r

def decide(policy, subj, req):
    p = perms(policy, subj["role"]).get(req["resource"])
    if not p:
        return "DENY", f"{subj['name']} ({subj['role']}) has no right to {req['resource']}"
    if "pim" in p:
        days = int(req["duration_days"] or 0)
        if days * 24 > p["pim"]["max_hours"]:
            return "DENY", f"no standing admin; activate through PIM: max {p['pim']['max_hours']} h, approver {p['pim']['approver']}"
        return "NEEDS APPROVAL", f"PIM activation, approver {p['pim']['approver']}"
    if req["action"] not in p["actions"]:
        return "DENY", f"action {req['action']} not allowed for {subj['role']} (allowed: {', '.join(p['actions'])})"
    cols = [c for c in req["columns"].split(";") if c]
    allowed = p.get("columns", ["*"])
    if "*" in cols and allowed != ["*"]:
        return "DENY", "all columns (*) requested; ask only for the columns the task needs"
    bad = [c for c in cols if allowed != ["*"] and c not in allowed]
    if bad:
        return "DENY", f"column(s) {', '.join(bad)} not allowed for {subj['role']}"
    if "nric" in cols and not (subj["role"] == "compliance" and req["purpose"] in ("kyc", "regulator")):
        return "DENY", "nric needs the compliance role and purpose kyc or regulator"
    scope = p.get("scope")
    if scope == "assigned":
        if req["scope"] == "all" or req["scope"].startswith("tag:"):
            return "DENY", f"{subj['role']} sees assigned clients only, not {req['scope']}"
        other = req["scope"].split(":", 1)[1]
        if other != subj["name"]:
            cov = next((c for c in policy["cover_assignments"] if c["adviser"] == subj["name"] and c["covers"] == other), None)
            if not cov:
                return "DENY", f"no cover assignment for {other}'s clients"
            if cov["status"] != "approved":
                return "NEEDS APPROVAL", f"cover assignment {cov['status']}; approver {cov['approver']}, until {cov['until']}"
    return "ALLOW", "within role and attributes"

def main():
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(2)
    policy = json.load(open(sys.argv[1], encoding="utf-8"))
    subjects = {r["id"]: r for r in csv.DictReader(open(sys.argv[2], encoding="utf-8"))}
    counts, deputy = {"ALLOW": 0, "DENY": 0, "NEEDS APPROVAL": 0}, []
    for req in csv.DictReader(open(sys.argv[3], encoding="utf-8")):
        person = subjects[req["requester"]]
        d, why = decide(policy, person, req)
        who = person["name"]
        if req["via_agent"]:
            agent = subjects[req["via_agent"]]
            ad, awhy = decide(policy, agent, req)
            who += f" via {agent['name']}"
            if ad == "ALLOW" and d == "DENY":
                why = f"CONFUSED DEPUTY: {agent['name']} could, {person['name']} could not ({why})"; deputy.append(req["req_id"])
            elif ad == "DENY":
                d, why = "DENY", f"{agent['name']}: {awhy}"
        counts[d] += 1
        print(f"{req['req_id']}  {d:15} {who:24} {req['action']:6} {req['resource']:22} {why}")
    print(f"RESULT: {sum(counts.values())} requests: {counts['ALLOW']} ALLOW, {counts['DENY']} DENY "
          f"({len(deputy)} confused deputy: {', '.join(deputy)}), {counts['NEEDS APPROVAL']} NEEDS APPROVAL")

if __name__ == "__main__":
    main()
