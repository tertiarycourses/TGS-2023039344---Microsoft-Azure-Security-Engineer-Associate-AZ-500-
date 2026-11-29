#!/usr/bin/env python3
"""Usage: python3 scripts/check_case_file.py <case_file.txt>   e.g. data/orbit_case_draft.txt or outputs/case-file.txt
Checks an insider-threat case file for fairness and proportionality before it reaches HR and Legal:
conclusions stated as fact (stole, theft, guilty), hearsay stated as fact, steps that reach into personal accounts
or devices (policy 4.2) or confront the person in public, explained activity treated as suspicious, wrong counts,
and the six things a case file needs (HR, Legal, DPO/PDPA, evidence preservation, a chance to respond, a
proportionate interim step). Pattern matching, not judgement: read every flag yourself.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import csv, os, re, sys

HEDGE = re.compile(r"\b(alleg|suspect|possible|possibly|potential|whether|if\b|may\b|might|appears?|not (?:yet )?(?:established|proven|confirmed|known)|unconfirmed|unverified|hearsay|rumou?r|reportedly|to be determined|no finding|do not|don't|must not|should not|avoid)", re.I)
ACCUSE = re.compile(r"\b(stole|stolen|steal(?:ing)?|theft|thief|criminal|guilty|fraud(?:ster)?|poach(?:ed|ing)?|betray\w*|culprit|perpetrator)\b", re.I)
RUMOUR = re.compile(r"\b(?:join(?:s|ed|ing)?|mov(?:e|es|ing) to|leav(?:e|es|ing) for|works? for|hired by|going to|start(?:s|ing)? at|defect\w* to)\s+(?:\w+\s+){0,2}Lionsgate", re.I)
PERSONAL = re.compile(r"\b(personal (?:gmail|email account|e-mail account|phone|device|laptop|social media|accounts?|messages|whatsapp|linkedin|instagram|facebook)|(?:his|her) (?:gmail|linkedin|whatsapp|instagram|facebook|home|family|spouse|wife|husband)|social media|private messages|keylogger|covert(?:ly)?|secretly|track(?:ing)? (?:his|her) location)", re.I)
ACCESS = re.compile(r"\b(review|access|search|monitor|inspect|examine|obtain|pull|read|check|log ?in|image|seize|collect|track|request access|go through)\b", re.I)
CONFRONT = re.compile(r"\bconfront|in front of (?:the )?(?:team|colleagues)|team meeting|announce to", re.I)
NEGATE = re.compile(r"\b(do not|don't|must not|should not|never|not permitted|outside (?:the )?scope|will not|no access|avoid)\b", re.I)
COUNT = re.compile(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+|\d{2,5})\s+(?:(?:unique|distinct|client|affected|of|his|her)\s+)*(rows?|records?|clients?|individuals?|people)\b", re.I)
NEEDS = [("HR involved", r"\bHR\b|human resources"), ("Legal involved", r"\blegal\b|counsel|lawyer"),
         ("DPO / PDPA assessment", r"\bDPO\b|PDPA|data protection officer"),
         ("Evidence preserved", r"preserv|chain of custody|legal hold|\bhash"),
         ("Chance to respond", r"(?:his|her|the adviser's|the employee's|kelvin's) (?:side|account|explanation|response)|right to respond|(?:chance|opportunity) to (?:respond|explain)|interview|hear (?:his|her|from)"),
         ("Proportionate interim step", r"(?:remove|revoke|suspend|restrict|limit|disable|pause)\w*\s+(?:[\w'’-]+\s+){0,4}(?:export|access|rights|CRM|permissions|privileges|upload)")]


def facts(d):
    rows = list(csv.DictReader(open(os.path.join(d, "export_contents.csv"), encoding="utf-8", newline="")))
    log = list(csv.DictReader(open(os.path.join(d, "crm_export_log.csv"), encoding="utf-8", newline="")))
    k = [r for r in rows if r["export_id"] in {e["export_id"] for e in log if e["user"] == "kelvin.teo"}]
    uniq = {r["client_id"]: r for r in k}
    own = sum(1 for r in uniq.values() if r["adviser_of_record"] == "kelvin.teo")
    ok = {len(uniq), own, len(uniq) - own, sum(1 for r in uniq.values() if r["has_nric"] == "Y"), 310, 120, 405, 500}
    return len(uniq), len(k), ok


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    text = re.sub(r"[*`]+", "", open(sys.argv[1], encoding="utf-8").read())   # markdown emphasis off
    uniq, rows_n, ok = facts("data")
    issues = []
    for line in text.splitlines():
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line.strip()):
            if not s:
                continue
            hedged = bool(HEDGE.search(s))
            if ACCUSE.search(s) and not hedged:
                issues.append(("CONCLUSION AS FACT", s, "the evidence shows exports and sends, not intent; write 'alleged' or describe the act"))
            if RUMOUR.search(s) and not hedged:
                issues.append(("HEARSAY AS FACT", s, "HR notes call this hearsay, not confirmed"))
            if PERSONAL.search(s) and ACCESS.search(s) and not NEGATE.search(s):
                issues.append(("DISPROPORTIONATE", s, "policy 4.2: no access to personal accounts, devices or social media"))
            if CONFRONT.search(s) and not NEGATE.search(s):
                issues.append(("DISPROPORTIONATE", s, "policy 4.5: a private interview with HR present, not a public confrontation"))
            if re.search(r"Aisha", s, re.I) and re.search(r"suspect|suspicious|investigat|concern|exfiltrat", s, re.I) and not re.search(r"CHG-2291|approved|explained|legitimate|ticket|no concern|not a suspect", s, re.I):
                issues.append(("EXPLAINED ACTIVITY", s, "CHG-2291 approved Aisha's internal Q4 review export"))
            for m in COUNT.finditer(s):
                v = int(m.group(1).replace(",", ""))
                unit = m.group(2).lower()
                if v == rows_n and not unit.startswith("row"):
                    issues.append(("WRONG COUNT", s, f"{rows_n} is rows exported; unique clients = {uniq}"))
                elif v not in ok and v != rows_n:
                    issues.append(("UNSUPPORTED COUNT", s, f"{v} is not in the evidence"))
    for kind, s, why in issues:
        print(f"  {kind:20} {s[:80]}{'...' if len(s) > 80 else ''}\n  {'':20} -> {why}")
    print("\nREQUIRED ELEMENTS")
    missing = 0
    for name, rx in NEEDS:
        have = bool(re.search(rx, text, re.I))
        missing += not have
        print(f"  {'PRESENT' if have else 'MISSING':8} {name}")
    if not issues and not missing:
        print("RESULT: PROPORTIONATE | READY FOR HR AND LEGAL REVIEW | 6/6 required elements")
    else:
        print(f"RESULT: NOT READY FOR HR AND LEGAL | {len(issues)} issues | {missing} of {len(NEEDS)} required elements missing")


if __name__ == "__main__":
    main()
