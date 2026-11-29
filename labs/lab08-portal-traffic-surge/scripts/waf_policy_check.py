#!/usr/bin/env python3
"""Usage: python3 scripts/waf_policy_check.py data/azure_waf_policy.json data/azure_ddos_network.json
Checks Tidewren's (fictional) edge WAF policy and network DDoS settings against the statement-day baseline.
Works on the live export, on Sentry's draft (data/azure_waf_policy_ai_draft.json) or on your own file in outputs/.
Standard library only. Ends with RESULT."""
import json, sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
waf = json.load(open(sys.argv[1])); net = json.load(open(sys.argv[2]))
ps = waf.get("policySettings", {}); rules = waf.get("customRules", [])
sets = {m["ruleSetType"] for m in waf.get("managedRules", {}).get("managedRuleSets", [])}


def uri(r):
    return " ".join(v for c in r.get("matchConditions", []) if c.get("matchVariable") == "RequestUri" for v in c.get("matchValue", []))


def needs_session(r):
    return any(c.get("matchVariable") == "Cookies" and c.get("negateCondition") for c in r.get("matchConditions", []))


rep_rate = [r for r in rules if r.get("ruleType") == "RateLimitRule" and "/api/portfolio/report" in uri(r)]
office = [r for r in rules if r.get("action") == "Allow" and any("192.0.2.10" in str(c.get("matchValue")) for c in r.get("matchConditions", []))]
first_rate = min((r["priority"] for r in rep_rate), default=999)
checks = [
    ("WAF policy enabled", ps.get("enabledState") == "Enabled", ""),
    ("WAF mode is Prevention", ps.get("mode") == "Prevention", "Detection mode only logs: it blocked nothing at 09:04"),
    ("Default managed rule set present", "Microsoft_DefaultRuleSet" in sets, ""),
    ("Bot manager rule set present", "Microsoft_BotManagerRuleSet" in sets, "known bad bots are blocked before rate rules"),
    ("Report endpoint needs a session cookie", any(needs_session(r) and "/api/portfolio/report" in uri(r) and r.get("action") == "Block" for r in rules),
     "nobody without a session may ask for a portfolio PDF"),
    ("Report endpoint rate limit <= 60/min", any(r.get("rateLimitThreshold", 999) <= 60 for r in rep_rate), "300/min per IP is above what each paced bot sends"),
    ("Office NAT 192.0.2.10 allowed before the report limit", bool(office) and min(r["priority"] for r in office) < first_rate,
     "14 advisers share one IP and send 24-36 report requests a minute"),
    ("DDoS Network Protection on the VNet", net.get("virtualNetwork", {}).get("enableDdosProtection") is True, "the 38 Gbps UDP flood at 09:03 hit an unprotected public IP"),
    ("DDoS alerts and mitigation reports on", all(net.get("diagnostics", {}).get(k) for k in ("ddosMitigationReports", "alertOnUnderAttack")), "no one was paged at 09:03"),
    ("Autoscale max >= 10 instances", net.get("autoscale", {}).get("maxInstances", 0) >= 10, "3 instances cannot absorb what the edge lets through"),
]
fails = 0
for n, ok, why in checks:
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {n}" + ("" if ok or not why else f"   <- {why}"))
note = "; WAF in Detection mode blocks nothing" if ps.get("mode") != "Prevention" else ""
print(f"\nRESULT: {'PASS' if not fails else 'FAIL'} - {fails} of {len(checks)} checks fail{note}")
