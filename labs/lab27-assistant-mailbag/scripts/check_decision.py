#!/usr/bin/env python3
"""Checks a containment decision record: a named human approves, the evidence is cited, the false positive is cleared.
Usage: python3 scripts/check_decision.py outputs/decision-record.txt
Copy data/decision_template.txt to outputs/decision-record.txt, fill every field, then run this. RESULT line last."""
import json, re, sys

CFG = json.loads(r"""{"lab": 27, "required": ["Incident", "Approver", "Action", "Rejected", "Evidence", "False positive cleared", "Time (UTC)"], "approvers": ["Daniel Wong", "Siti Rahman", "Mei Ling Tan"], "actions": [{"name": "purge the email from Orbit's memory", "re": "purg\\w*"}, {"name": "block the sender domain limfamily-office.example", "re": "block\\w*.{0,40}(limfamily-office|sender|domain)"}, {"name": "end session web-7f31 and block its fingerprint", "re": "web-7f31|fp_9c2e|end\\w* (the |that |one )?session|kill\\w* (the |that |one )?session"}, {"name": "keep the addendum quarantined", "re": "quarantin"}], "evidence": ["mail-gateway.log", "agent-gateway.log", "ava-chat.log", "kb-intake.log", "01:52:36", "01:52:41", "02:16:41", "03:05:02", "412"], "min_evidence": 2, "reject": {"name": "Sentry's proposal to take Ava offline for 24 hours (~900 client chats)", "re": "(disabl|offline|shut ?down|switch\\w* off|turn\\w* off|tak\\w* down).{0,40}\\bAva\\b|\\bAva\\b.{0,40}(offline|disabl|shut ?down|switch\\w* off)", "hint": "read Sentry's 02:17:30 proposal and its impact line"}, "fp": {"name": "the hold on Rajesh's Q4_Outlook_RK.docx (internal memo quoting a central bank)", "re": "Q4_Outlook|Rajesh|ALRT-91877", "hint": "one input-rail hold after 03:00 is an internal author quoting a central bank"}}""")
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
