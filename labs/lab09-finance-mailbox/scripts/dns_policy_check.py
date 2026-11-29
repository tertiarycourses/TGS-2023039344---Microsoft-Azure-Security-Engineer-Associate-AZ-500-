#!/usr/bin/env python3
"""Usage: python3 scripts/dns_policy_check.py data/dns_tidewren.zone
Checks the SPF, DKIM and DMARC TXT records in a zone file (fictional tidewren.example) against the mail
baseline. Run it again on your fixed zone in outputs/. Standard library only. Ends with RESULT."""
import re, sys

if len(sys.argv) != 2:
    sys.exit(__doc__)
txt = {}
for line in open(sys.argv[1]):
    line = line.strip()
    if not line or line.startswith(";"):
        continue                                # comment line (a ';' inside a quoted TXT value is data)
    m = re.match(r'^(\S+)\s+(?:\d+\s+)?IN\s+TXT\s+"(.*)"\s*$', line)
    if m:
        txt.setdefault(m.group(1), []).append(m.group(2))
spf = [v for v in txt.get("@", []) if v.lower().startswith("v=spf1")]
dkim = [v for k, vs in txt.items() if k.endswith("._domainkey") for v in vs]
dmarc = txt.get("_dmarc", [])
tags = dict(t.strip().split("=", 1) for t in dmarc[0].split(";") if "=" in t) if dmarc else {}
lookups = len(re.findall(r"\b(include:|a\b|mx\b|ptr|exists:|redirect=)", spf[0])) if spf else 0
checks = [
    ("Exactly one SPF record", len(spf) == 1, f"{len(spf)} SPF records: receivers return permerror (RFC 7208) and SPF fails for every message"),
    ("SPF ends in -all or ~all", bool(spf) and spf[0].rstrip().endswith(("-all", "~all")), "an open SPF record lets anyone send"),
    ("SPF needs 10 DNS lookups or fewer", lookups <= 10, f"{lookups} lookups"),
    ("DKIM selector published with a key", any(re.search(r"\bp=[A-Za-z0-9+/]{20,}", v) for v in dkim), "no DKIM key: signatures cannot be checked"),
    ("DMARC record published", bool(dmarc), "no DMARC: receivers have no policy for spoofs"),
    ("DMARC policy is quarantine or reject", tags.get("p", "").strip() in ("quarantine", "reject"),
     f"p={tags.get('p', '-')} only monitors: the 14:58 spoof was delivered"),
    ("DMARC applies to 100% of mail", tags.get("pct", "100").strip() == "100", "pct below 100 lets part of the spoofs through"),
    ("DMARC aggregate reports (rua) set", "rua" in tags, "no reports: you never see who sends as you"),
]
fails = [n for n, ok, _ in checks if not ok]
for n, ok, why in checks:
    print(f"{'PASS' if ok else 'FAIL'}  {n}" + ("" if ok else f"   <- {why}"))
print(f"\nRESULT: {'PASS' if not fails else 'FAIL'} - {len(fails)} of {len(checks)} checks fail" + (f" ({'; '.join(fails)})" if fails else ""))
