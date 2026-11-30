#!/usr/bin/env python3
"""Checks a containment decision record: a named human approves, the evidence is cited, the false positive is cleared.
Usage: python3 scripts/check_decision.py outputs/decision-record.txt
Copy data/decision_template.txt to outputs/decision-record.txt, fill every field, then run this. RESULT line last."""
import json, re, sys

CFG = json.loads(r"""{"lab": 28, "two_person": true, "required": ["Incident", "Approver", "Second approver", "Action", "Rejected", "Evidence", "False positive cleared", "Time (UTC)"], "approvers": ["Daniel Wong", "Siti Rahman", "Mei Ling Tan"], "actions": [{"name": "revoke svc-penny's tokens", "re": "revok\\w*"}, {"name": "disable the leaked secret", "re": "disabl\\w*.{0,30}secret|secret.{0,30}disabl"}, {"name": "block 203.0.113.140 and 198.51.100.61", "re": "block\\w*.{0,40}(203\\.0\\.113\\.140|198\\.51\\.100\\.61|\\bIPs?\\b)"}, {"name": "pause Penny and cancel jobs rpt-7730..7733", "re": "paus\\w*.{0,30}Penny|Penny.{0,30}paus|kill[- ]?switch|cancel\\w*.{0,20}(job|rpt-77)"}], "evidence": ["agent-api.log", "mail-gateway.log", "egress-proxy.log", "resolver.log", "cloud-audit.log", "sentry_alerts.log", "18:13:07", "18:16:10", "18:16:26", "18:17:06", "18:17:51", "18:18:41", "18:19:51"], "min_evidence": 3, "reject": {"name": "Sentry's sweep: disable all five agents and reset every staff password", "re": "sweep|all (five |5 )?agents|every (staff|agent)|all staff|force_reset", "hint": "read Sentry's 18:22:30 proposal and its blast radius"}, "fp": {"name": "the UEBA alert on svc-patch from 10.20.5.25 (change CHG-1120-04)", "re": "10\\.20\\.5\\.25|svc-patch|ALRT-92410|CHG-1120-04", "hint": "one UEBA alert after 19:00 is a planned maintenance move"}}""")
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
