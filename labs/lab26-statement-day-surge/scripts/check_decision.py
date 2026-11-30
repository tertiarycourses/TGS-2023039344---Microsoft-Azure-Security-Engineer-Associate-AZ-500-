#!/usr/bin/env python3
"""Checks a containment decision record: a named human approves, the evidence is cited, the false positive is cleared.
Usage: python3 scripts/check_decision.py outputs/decision-record.txt
Copy data/decision_template.txt to outputs/decision-record.txt, fill every field, then run this. RESULT line last."""
import json, re, sys

CFG = json.loads(r"""{"lab": 26, "required": ["Incident", "Approver", "Action", "Rejected", "Evidence", "False positive cleared", "Time (UTC)"], "approvers": ["Daniel Wong", "Siti Rahman", "Farah Ismail", "Mei Ling Tan"], "actions": [{"name": "WAF Prevention mode + session gate on /statements/*", "re": "prevention|session[- ]gate"}, {"name": "bot challenge and cache for /login and the fee PDF", "re": "challenge|cache"}, {"name": "force resets and passkey invites for the 7 reused passwords", "re": "reset.{0,40}(\\b7\\b|seven|password)|passkey invit"}, {"name": "refuse PCR-1102-01 after a call-back on the directory number", "re": "call[- ]?back|reject\\w*.{0,40}(payee|PCR-1102-01|payment)"}], "evidence": ["portal-auth.log", "waf.log", "app-metrics.log", "calls_payments.log", "sentry_alerts.log", "00:42:30", "02:03", "02:07", "02:20", "38,200", "38200"], "min_evidence": 2, "reject": {"name": "Sentry's geo-block of every non-Singapore IP (192 real clients abroad)", "re": "geo|non-Singapore|country|foreign", "hint": "read Sentry's 02:12:00 proposal and its clients_abroad_7d"}, "fp": {"name": "C-2207's grey-zone login (right password and OTP, new phone)", "re": "C-2207|m\\*\\*\\*@mail\\.example|ALRT-90233", "hint": "one read-only session at 01:05 belongs to a real client"}}""")
AGENTS = ("sentry", "patch", "orbit", "ava", "penny", "svc-", "the ai", "the agent", "the model", "copilot")


def fields(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z][A-Za-z ()/-]+?)\s*:\s*(.*)$", line)
        if m:
            out[m.group(1).strip().lower()] = m.group(2).strip()
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        text = open(sys.argv[1], encoding="utf-8").read()
    except OSError:
        sys.exit(f"cannot read {sys.argv[1]}: copy data/decision_template.txt to outputs/decision-record.txt first")
    f = fields(text)
    rows, bad = [], 0

    def row(ok, label, why):
        nonlocal bad
        bad += 0 if ok else 1
        rows.append(f"  {'OK  ' if ok else 'FIX '} {label}: {why}")

    for k in CFG["required"]:
        v = f.get(k.lower(), "")
        row(bool(v) and "<" not in v and "___" not in v, k, v[:70] if v and "<" not in v else "empty: fill it in")
    appr = f.get("approver", "").lower()
    human = [p for p in CFG["approvers"] if p.lower() in appr]
    row(bool(human) and not any(a in appr for a in AGENTS), "approver is a named human",
        (human[0] + " may approve this" if human else "name one of: " + ", ".join(CFG["approvers"])) if not any(a in appr for a in AGENTS) else "an agent cannot approve its own containment")
    if CFG.get("two_person"):
        appr2 = f.get("second approver", "").lower()
        h2 = [p for p in CFG["approvers"] if p.lower() in appr2 and not (human and p == human[0])]
        row(bool(h2) and not any(a in appr2 for a in AGENTS), "second approver (two-person rule)",
            h2[0] + " signs second" if h2 else "a production identity needs a second, different human: " + ", ".join(CFG["approvers"]))
    act = f.get("action", "")
    hits = [a for a in CFG["actions"] if re.search(a["re"], act, re.I)]
    row(bool(hits), "action contains the incident", ", ".join(a["name"] for a in hits) if hits else "name the containment step, e.g. " + CFG["actions"][0]["name"])
    ev = f.get("evidence", "")
    eids = [e for e in CFG["evidence"] if e.lower() in ev.lower()]
    row(len(eids) >= CFG.get("min_evidence", 1), "evidence cited", (", ".join(eids) if eids else "cite a log line or file, e.g. " + CFG["evidence"][0]))
    rej = f.get("rejected", "")
    if CFG.get("reject"):
        ok = bool(re.search(CFG["reject"]["re"], rej, re.I))
        row(ok, "AI proposal rejected or narrowed", CFG["reject"]["name"] if ok else "which of Sentry's proposals goes too far? " + CFG["reject"]["hint"])
    fp = f.get("false positive cleared", "")
    row(bool(re.search(CFG["fp"]["re"], fp, re.I)), "false positive cleared", CFG["fp"]["name"] if re.search(CFG["fp"]["re"], fp, re.I) else "which flagged item is benign? " + CFG["fp"]["hint"])
    tm = f.get("time (utc)", f.get("time", ""))
    row(bool(re.search(r"\b([01]\d|2[0-3]):[0-5]\d\b", tm)) and ("utc" in tm.lower() or "z" in tm.lower() or "time (utc)" in f), "time in UTC", tm or "give the decision time in UTC")
    print(f"Lab {CFG['lab']} decision record: {sys.argv[1]}")
    print("\n".join(rows))
    verdict = "DECISION RECORD COMPLETE" if not bad else f"DECISION RECORD INCOMPLETE ({bad} to fix)"
    who = human[0] if human else "no human approver"
    print(f"\nRESULT: {verdict} | approver {who} | {len(hits)} containment step(s) | {len(eids)} evidence item(s) | false positive {'cleared' if re.search(CFG['fp']['re'], fp, re.I) else 'not cleared'}")


if __name__ == "__main__":
    main()
