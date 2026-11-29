#!/usr/bin/env python3
"""Usage: python3 scripts/egress_test.py data/egress_policy_v1.txt data/orbit_egress.log
Replays every request in Orbit's proxy log (fictional) through an egress allowlist and reports what the policy
would allow, compared with Tidewren's approved data-flow register (data/approved_destinations.csv).
Standard library only. Ends with RESULT."""
import csv, os, re, sys
from collections import Counter
from urllib.parse import urlsplit

if len(sys.argv) != 3:
    sys.exit(__doc__)
pol = {"allow": [], "match_mode": "suffix", "allow_ip_literals": "false"}
for line in open(sys.argv[1]):
    line = line.split("#")[0].strip()
    if line.startswith("allow "):
        pol["allow"].append(line.split()[1].lower())
    elif "=" in line:
        k, v = [x.strip() for x in line.split("=", 1)]
        pol[k] = v.lower()
reg_file = os.path.join(os.path.dirname(sys.argv[2]), "approved_destinations.csv")
register = [r["destination"].lower() for r in csv.DictReader(l for l in open(reg_file) if not l.startswith("#"))]


def match(host, entry, mode):
    if mode == "contains":
        return entry.lstrip("*.") in host
    if entry.startswith("*."):
        return host.endswith(entry[1:])
    return host == entry


def is_ip(h):
    return bool(re.fullmatch(r"\d+\.\d+\.\d+\.\d+", h))


allowed_bad, denied_good, total = Counter(), Counter(), 0
for line in open(sys.argv[2]):
    if line.startswith("#") or not line.strip():
        continue
    ts, agent, skill, method, url, nbytes, status = line.split()
    host = urlsplit(url).hostname.lower(); total += 1
    if is_ip(host):
        ok = pol["allow_ip_literals"] == "true"
    else:
        ok = any(match(host, e, pol["match_mode"]) for e in pol["allow"])
    registered = (not is_ip(host)) and any(match(host, e, "suffix") for e in register)
    if ok and not registered:
        allowed_bad[(host, skill)] += int(nbytes)
    if not ok and registered:
        denied_good[host] += 1
print(f"Policy {sys.argv[1]}: match_mode={pol['match_mode']}, {len(pol['allow'])} allow entries, IP literals {pol['allow_ip_literals']}")
print(f"Requests replayed: {total}")
print("\nALLOWED but not in the approved register (data leaves Tidewren):")
for (h, sk), b in sorted(allowed_bad.items()):
    print(f"   {h:<42} skill={sk:<14} {b:>7,} bytes out")
if not allowed_bad:
    print("   none")
print("\nDENIED but approved (business breaks):")
for h, n in sorted(denied_good.items()):
    print(f"   {h} x{n}")
if not denied_good:
    print("   none")
nb = sum(allowed_bad.values())
verdict = "LEAKS" if allowed_bad else ("BREAKS BUSINESS" if denied_good else "HOLDS")
print(f"\nRESULT: EGRESS POLICY {verdict} - {len(allowed_bad)} unapproved destinations allowed ({nb:,} bytes), "
      f"{sum(denied_good.values())} approved requests denied")
