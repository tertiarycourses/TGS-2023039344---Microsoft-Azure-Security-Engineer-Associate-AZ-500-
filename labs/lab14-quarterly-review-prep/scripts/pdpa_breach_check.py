#!/usr/bin/env python3
"""Usage: python3 scripts/pdpa_breach_check.py data/incident_quicksum.json
Applies the PDPA breach rules in data/pdpa_breach_rules.txt to one incident record and prints the decision:
notifiable or not, why, the PDPC deadline (3 calendar days; day 1 is the day after you determine it is notifiable),
whether the individuals must be told, and whether the assessment met the 30-day mark.
A person (Tidewren's DPO) still signs the decision. Fictitious data. Python 3 standard library only."""
import datetime as dt, json, sys

IDENTIFIERS = {"full_name", "alias", "nric", "identification_number"}
FINANCIAL = {"annual_income", "portfolio_value", "investments", "bank_account", "net_worth", "salary"}
ACCOUNT = {"account_identifier"}
SECRET = {"password", "security_code", "otp"}

def day(s):
    return dt.date.fromisoformat(s[:10])

def main():
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    inc = json.load(open(sys.argv[1], encoding="utf-8"))
    dc = set(inc["data_classes"]); n = inc["individuals_affected"]
    harm_why = []
    if dc & IDENTIFIERS and dc & FINANCIAL:
        harm_why.append("identifier (" + "/".join(sorted(dc & IDENTIFIERS)) + ") with financial data (" + "/".join(sorted(dc & FINANCIAL)) + ")")
    if dc & ACCOUNT and dc & SECRET:
        harm_why.append("account identifier with its password or code")
    harm = bool(harm_why)
    scale = n >= 500
    notifiable = harm or scale
    aware, decided = day(inc["first_aware_at"]), day(inc["assessment_concluded_at"])
    mark = aware + dt.timedelta(days=30)
    print(f"incident          {inc['incident_id']}  ({n} individuals)")
    print(f"significant harm  {'YES: ' + '; '.join(harm_why) if harm else 'no'}")
    print(f"significant scale {'YES' if scale else 'no'} ({n} {'>=' if scale else '<'} 500)")
    print(f"assessment        aware {aware}, concluded {decided}, 30-day mark {mark}: {'on time' if decided <= mark else 'LATE'}")
    if not notifiable:
        print("RESULT: NOT NOTIFIABLE - record the assessment and the reasons; the DPO signs it"); return
    due = decided + dt.timedelta(days=3)
    days = ", ".join(str(decided + dt.timedelta(days=k)) for k in (1, 2, 3))
    tell = harm and not (inc.get("encrypted_or_unreadable") or inc.get("retrieved_or_deleted"))
    print(f"notify PDPC       by {due} ({due.strftime('%A')}); day 1-3 = {days}; weekends count")
    print(f"notify clients    {'YES, all ' + str(n) + ', as soon as practicable, at the same time as or after PDPC' if tell else 'not required'}")
    print(f"RESULT: NOTIFIABLE - notify PDPC by {due}" + (f", then the {n} individuals" if tell else "") + " (DPO decides and signs)")

if __name__ == "__main__":
    main()
