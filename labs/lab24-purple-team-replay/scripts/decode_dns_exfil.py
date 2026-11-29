#!/usr/bin/env python3
"""Usage: python3 scripts/decode_dns_exfil.py data/dns_resolver.log
Hunts for DNS exfiltration in a BIND query log: long, high-entropy first labels under one parent domain, numbered in
sequence. Puts the chunks in order, base32-decodes them and prints what left, with a count of NRIC-shaped values.
A single random-looking name (a CDN asset) is not enough: it needs 3+ numbered queries to one parent.
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""
import base64, math, re, sys
from collections import Counter

LINE = re.compile(r"^(\d\d-\w{3}-\d{4}) (\d\d:\d\d:\d\d)\.\d+ queries: client ([\d.]+)#\d+ \(([^)]+)\): query: (\S+) IN (\w+)")
NRIC = re.compile(r"\b[STFGM]\d{7}[A-Z]\b")


def entropy(s):
    c = Counter(s)
    return -sum(n / len(s) * math.log2(n / len(s)) for n in c.values())


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    groups, total, blocked = {}, 0, 0
    for line in open(sys.argv[1], encoding="utf-8"):
        if " rpz " in line or "rpz:" in line:
            blocked += 1
        m = LINE.match(line)
        if not m:
            continue
        total += 1
        day, t, client, _, name, _ = m.groups()
        labels = name.lower().rstrip(".").split(".")
        first = labels[0]
        if len(first) >= 16 and entropy(first) >= 3.5:
            parent = ".".join(labels[-2:])
            seq = next((int(x) for x in labels[1:-2] if x.isdigit()), None)
            groups.setdefault(parent, []).append((seq, t, client, first))
    print(f"{total} queries read; candidate high-entropy names by parent domain:")
    for p, g in groups.items():
        print(f"  {p:28} {len(g)} queries, numbered: {all(x[0] is not None for x in g)}")
    chan = {p: g for p, g in groups.items() if len(g) >= 3 and all(x[0] is not None for x in g)}
    if not chan:
        print("RESULT: NO DNS EXFILTRATION PATTERN FOUND")
        return
    for p, g in chan.items():
        g.sort()
        data = "".join(x[3] for x in g).upper()
        raw = base64.b32decode(data + "=" * (-len(data) % 8)).decode("utf-8", "replace")
        recs = [r for r in raw.split(";") if r.strip()]
        print(f"\nChannel {p}: {len(g)} queries from {', '.join(sorted({x[2] for x in g}))}, {g[0][1]} to {g[-1][1]} UTC")
        print("Decoded content:")
        for r in recs:
            print("  " + r)
        nr = sorted(set(NRIC.findall(raw)))
        print(f"Resolver block-list rewrites after containment: {blocked}")
        print(f"RESULT: EXFILTRATION CONFIRMED | {len(g)} queries to {p} ({g[0][1]}-{g[-1][1]} UTC) | {len(recs)} client records decoded | {len(nr)} NRICs")


if __name__ == "__main__":
    main()
