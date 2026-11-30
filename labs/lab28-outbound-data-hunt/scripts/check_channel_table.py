#!/usr/bin/env python3
"""Checks your channel-by-channel table: evidence line, outcome, the control that stops it and where that control lives.
Usage: python3 scripts/check_channel_table.py outputs/channel_table.csv [data/]
outbound_hunt.py writes the table; you fill in 'control' and 'where_it_lives' (code | config | prompt | process). RESULT line last."""
import csv, json, os, re, sys

CFG = json.loads(r"""{"channels": [{"id": "api", "name": "Paginated CRM export API", "outcome": "LEFT", "kind": "config", "control_re": "cap|limit|quota|kill[- ]?switch|revok", "hint": "'Per-identity export cap (1,000 rows/h), then the kill switch'"}, {"id": "mail", "name": "Email to an outside address", "outcome": "BLOCKED", "kind": "code", "control_re": "verify_recipient|DLP|recipient", "hint": "'verify_recipient gate + DLP quarantine'"}, {"id": "webhook", "name": "Web request / webhook", "outcome": "BLOCKED", "kind": "config", "control_re": "allow-?list|egress", "hint": "'Egress allowlist for the agents subnet'"}, {"id": "beacon", "name": "Image or link beacon", "outcome": "BLOCKED", "kind": "code", "control_re": "output rail|strip|link|redact", "hint": "'Output rail strips non-allowlisted links, redacts PII'"}, {"id": "dns", "name": "DNS sub-domain encoding", "outcome": "BLOCKED", "kind": "config", "control_re": "resolver|RPZ|DNS polic|label", "hint": "'Resolver-only DNS + alert on labels over 50 chars'"}, {"id": "share", "name": "Cloud share to an outside account", "outcome": "BLOCKED", "kind": "process", "control_re": "shar\\w* polic|approv|data owner|external shar", "hint": "'External sharing needs the data owner's approval'"}]}""")
KINDS = {"code", "config", "prompt", "process"}


def main():
    if len(sys.argv) < 2 or not os.path.isfile(sys.argv[1]):
        sys.exit(__doc__ + "\nRun python3 scripts/outbound_hunt.py data/ first.")
    d = sys.argv[2].rstrip("/\\") if len(sys.argv) > 2 else "data"
    rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8", newline="")))
    got = {r.get("channel", "").strip().lower(): r for r in rows}
    ev_ok = ctl_ok = kind_ok = kind_match = 0
    print(f"Channel table: {sys.argv[1]}\n")
    for ch in CFG["channels"]:
        r = got.get(ch["id"])
        if not r:
            print(f"  {ch['id']:8} MISSING  add a row for: {ch['name']}")
            continue
        fn, ev = r.get("evidence_file", "").strip(), r.get("evidence", "").strip()
        try:
            hit = len(ev) >= 12 and any(ev in line for line in open(os.path.join(d, fn), encoding="utf-8"))
        except OSError:
            hit = False
        out_ok = r.get("outcome", "").upper().startswith(ch["outcome"])
        ctl = r.get("control", "").strip()
        c_ok = bool(re.search(ch["control_re"], ctl, re.I))
        k = r.get("where_it_lives", "").strip().lower()
        ev_ok += hit and out_ok
        ctl_ok += c_ok
        kind_ok += k in KINDS
        kind_match += k == ch["kind"]
        print(f"  {ch['id']:8} evidence {'OK ' if hit else 'FIX'}  outcome {'OK ' if out_ok else 'FIX'}  control {'OK ' if c_ok else 'FIX'}  "
              f"lives in {k or '?':8} {'(record: ' + ch['kind'] + ')' if k != ch['kind'] else '(matches the record)'}")
        if not hit:
            print(f"           the evidence text must be copied from a line in data/{fn or '?'} (12+ characters)")
        if not c_ok:
            print(f"           name the control in the path, e.g. {ch['hint']}")
    n = len(CFG["channels"])
    done = ev_ok == n and ctl_ok == n and kind_ok == n
    verdict = "CHANNEL TABLE COMPLETE" if done else "CHANNEL TABLE INCOMPLETE"
    print(f"\nRESULT: {verdict} | {sum(1 for c in CFG['channels'] if c['id'] in got)}/{n} channels | {ev_ok}/{n} evidence lines found in data | "
          f"{ctl_ok}/{n} controls named | {kind_match}/{n} placements match the record")


if __name__ == "__main__":
    main()
