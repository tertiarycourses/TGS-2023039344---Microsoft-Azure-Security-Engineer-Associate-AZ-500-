#!/usr/bin/env python3
"""Usage: python3 scripts/dns_tunnel_check.py data/orbit_dns.log
Looks for data hidden in DNS names (tunnelling) in Orbit's container DNS log (fictional): many unique names
under one domain, long labels, high character entropy. Standard library only. Ends with RESULT."""
import math, sys
from collections import Counter, defaultdict

if len(sys.argv) != 2:
    sys.exit(__doc__)
by = defaultdict(list)
for line in open(sys.argv[1]):
    if line.startswith("#") or not line.strip():
        continue
    ts, client, q, qtype, rc = line.split()
    by[".".join(q.split(".")[-2:])].append(q)


def entropy(s):
    c = Counter(s); n = len(s)
    return -sum(v / n * math.log2(v / n) for v in c.values()) if n else 0


print(f"{'domain':<34}{'queries':>8}{'unique':>8}{'max label':>10}{'entropy':>9}  verdict")
flag = []
for d, qs in sorted(by.items(), key=lambda kv: -len(kv[1])):
    longest = [max(q[:-len(d) - 1].split("."), key=len) if q != d else "" for q in qs]
    ml = sum(map(len, longest)) / len(longest)
    ent = sum(entropy(x) for x in longest) / len(longest)
    uniq = len(set(qs))
    sus = uniq >= 50 and ml >= 30 and ent >= 3.5
    if sus:
        enc = sum(map(len, longest)) * 5 // 8
        flag.append((d, len(qs), uniq, ml, enc))
    print(f"{d:<34}{len(qs):>8}{uniq:>8}{ml:>10.0f}{ent:>9.2f}  {'TUNNEL?' if sus else 'ok'}")
if flag:
    d, n, u, ml, enc = flag[0]
    print(f"\nRESULT: DNS TUNNEL SUSPECTED - {d}: {n} queries, {u} unique names, mean label {ml:.0f} chars, about {enc / 1024:.1f} KB encoded")
else:
    print("\nRESULT: NO DNS TUNNEL PATTERN")
