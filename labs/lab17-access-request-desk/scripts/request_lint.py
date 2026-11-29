#!/usr/bin/env python3
"""Usage: python3 scripts/request_lint.py <access_request.json> [data/access_policy.json]
Checks one access request for least privilege before it goes to the approver, and prints the request so the
approver sees exactly what is asked. Checks: every field present; read unless justified; no * and no 'all';
only columns the requester's role allows (no nric outside Compliance); an end date, at most 30 days and inside any
cover assignment; the approver is the person the policy names and never the requester.
Accepts a file holding a ```json block (pasted from an AI assistant) as well as plain JSON.
Tidewren is fictitious. Python 3 standard library only."""
import datetime as dt, json, re, sys

FIELDS = ["requester", "resource", "action", "columns", "scope", "purpose", "start", "end", "approver"]

def load(path):
    raw = open(path, encoding="utf-8").read()
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)

def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__); sys.exit(2)
    try:
        req = load(sys.argv[1])
    except FileNotFoundError:
        print(f"{sys.argv[1]} not found: save the AI's JSON block there first (lab folder root, outputs/ folder).")
        print("RESULT: NEEDS CHANGES (no request file)"); sys.exit(1)
    except ValueError as e:
        print(f"Could not read JSON from {sys.argv[1]}: {e}. Use straight quotes and one JSON object.")
        print("RESULT: NEEDS CHANGES (request file is not valid JSON)"); sys.exit(1)
    pol = json.load(open(sys.argv[2] if len(sys.argv) == 3 else "data/access_policy.json", encoding="utf-8"))
    print("REQUEST")
    for f in FIELDS:
        v = req.get(f, "")
        print(f"  {f:10} {', '.join(v) if isinstance(v, list) else v}")
    checks = []
    missing = [f for f in FIELDS if not req.get(f)]
    checks.append(("all fields filled", not missing, "missing: " + ", ".join(missing)))
    checks.append(("least action (read)", req.get("action") == "read", f"action is {req.get('action')}; read covers calls, newsletters and switch requests"))
    cols = req.get("columns") or []
    if isinstance(cols, str):
        cols = [c.strip() for c in re.split(r"[;,]", cols) if c.strip()]
    adv = pol["roles"]["adviser"]["crm.clients"]["columns"]
    checks.append(("no wildcard", "*" not in cols and str(req.get("scope", "")).lower() not in ("all", "*"), "uses * or all"))
    checks.append(("columns within the adviser role", all(c in adv for c in cols) and "nric" not in cols,
                   "not allowed: " + ", ".join(c for c in cols if c not in adv)))
    cover = next((c for c in pol["cover_assignments"] if c["adviser"] == req.get("requester")), None)
    ok_dates, why = False, "no valid end date"
    try:
        s, e = dt.date.fromisoformat(req["start"]), dt.date.fromisoformat(req["end"])
        ok_dates = 0 <= (e - s).days <= 30 and (not cover or e <= dt.date.fromisoformat(cover["until"]))
        why = f"{(e - s).days} days" + (f"; cover ends {cover['until']}" if cover else "")
    except (KeyError, ValueError):
        pass
    checks.append(("time-bound, inside the cover", ok_dates, why))
    if cover:
        checks.append(("scope matches the cover", req.get("scope") == "adviser:" + cover["covers"], f"scope should be adviser:{cover['covers']}"))
    want = cover["approver"] if cover else None
    checks.append(("approver named by policy, not the requester",
                   req.get("approver") and req.get("approver") != req.get("requester") and (not want or req.get("approver") == want),
                   f"approver should be {want}" if want else "approver must not be the requester"))
    print("CHECKS")
    fails = []
    for name, ok, why in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  ({why})"))
        if not ok: fails.append(name)
    if fails:
        print(f"RESULT: NEEDS CHANGES ({len(fails)} of {len(checks)} checks failed: {'; '.join(fails)})")
    else:
        print(f"RESULT: READY FOR APPROVAL ({len(checks)} of {len(checks)} checks passed) - send to {req['approver']}")

if __name__ == "__main__":
    main()
