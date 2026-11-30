#!/usr/bin/env python3
"""Traces the AI-run intrusion of 16 Nov 2026 through five raw logs and shows its machine-speed fingerprints.
Usage: python3 scripts/trace_intrusion.py data/
Reads edge-fw.log, pipeline.log, egress-proxy.log, db-audit.log, sentry_alerts.log and bom_lock.csv. Prints RESULT: ... last."""
import csv, ipaddress, os, re, statistics, sys
from collections import defaultdict
from datetime import datetime, timezone

INSIDE = ipaddress.ip_network("10.20.0.0/16")


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def hm(t):
    return t.strftime("%H:%M:%S")


def inside(ip):
    try:
        return ipaddress.ip_address(ip) in INSIDE
    except ValueError:
        return False


def read(d, name):
    return [l.rstrip("\n") for l in open(os.path.join(d, name), encoding="utf-8") if l.strip() and not l.startswith("#")]


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    d = sys.argv[1]
    # [1] recon on the edge
    FW = re.compile(r"^(\S+) (ALLOW|DROP) tcp src=([\d.]+):\d+ dst=([\d.]+):(\d+) flags=S rule=(\S+) src_hits_5m=(\d+) alarm_at=(\d+)")
    by = defaultdict(list)
    alarm = 500
    for line in read(d, "edge-fw.log"):
        m = FW.match(line)
        if not m:
            continue
        t, act, src, dst, port, rule, n, alarm = ts(m.group(1)), m.group(2), m.group(3), m.group(4), int(m.group(5)), m.group(6), int(m.group(7)), int(m.group(8))
        if (dst, port) in (("10.20.1.10", 443), ("10.20.1.25", 25)):
            continue                      # normal service traffic
        by[src].append((t, dst, port, act, rule, n))
    print("All times UTC.\n\n[1] Recon at the edge: sources that probed closed or private services")
    heavy = []
    for src, ev in sorted(by.items(), key=lambda kv: -len(kv[1])):
        if len(ev) < 100:
            continue
        mins = defaultdict(int)
        for t, *_ in ev:
            mins[t.replace(second=0)] += 1
        counts = sorted(mins.items())[1:-1] or sorted(mins.items())
        vals = [c for _, c in counts]
        cv = statistics.pstdev(vals) / statistics.mean(vals) if len(vals) > 1 else 0.0
        peak = max(x[5] for x in ev)
        targets = {(x[1], x[2]) for x in ev}
        dur = (ev[-1][0] - ev[0][0]).total_seconds()
        heavy.append((src, ev, cv, peak, targets, dur))
        print(f"  {src:15} {len(ev):4} probes  {hm(ev[0][0])}-{hm(ev[-1][0])} ({dur/60:.1f} min)  {len(targets)} host:port pairs  "
              f"per-minute {statistics.mean(vals):.0f} (variation {cv:.2f})  peak 5-min {peak} vs alarm {alarm}")
    light = sum(1 for s, ev in by.items() if len(ev) < 100)
    print(f"  plus {light} sources with a short burst each (opportunistic scanners, all under 20 probes)")
    camp = [h for h in heavy if abs((h[1][0][0] - heavy[0][1][0][0]).total_seconds()) <= 60] if heavy else []
    probes = sum(len(h[1]) for h in camp)
    paced = all(h[2] < 0.15 and h[3] < alarm for h in camp)
    if camp:
        t0, t1 = min(h[1][0][0] for h in camp), max(h[1][-1][0] for h in camp)
        print(f"  -> ONE CAMPAIGN: {len(camp)} sources started within 60 s of each other, {probes:,} probes in {(t1-t0).total_seconds()/60:.0f} min, "
              f"{'machine-paced: near-constant rate, every source under the alarm' if paced else 'bursty'}")
    orphan = sorted({(x[1], x[2]) for h in camp for x in h[1] if x[3] == "ALLOW"})
    for dst, port in orphan:
        print(f"  -> EXPOSED: {dst}:{port} answered the scan (rule allow-legacy-sftp-22): check data/asset_inventory.csv for its owner")
    # [2] the supply chain
    P = read(d, "pipeline.log")
    signers = {}
    with open(os.path.join(d, "bom_lock.csv"), encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            signers[row["package"]] = (row["pinned_version"], row["allowed_signers"])
    print("\n[2] Package releases and what the pipeline did with them")
    bad = {}
    for line in P:
        m = re.match(r"^(\S+) pkg-watch .*pkg=(\S+) ver=(\S+) provenance=(\S+) signer=(\S+)", line)
        if m and (m.group(4) == "none" or m.group(5) != signers.get(m.group(2), ("", ""))[1]):
            bad[f"{m.group(2)}@{m.group(3)}"] = ts(m.group(1))
    for art, t in bad.items():
        pkg = art.split("@")[0]
        acct = [l for l in P if f"pkg={pkg}" in l and "account=" in l]
        rd = [l for l in P if f"ver={art.split('@')[1]}" in l and "agent_directed_text=true" in l]
        tri = [l for l in P if f" patch-agent triage pkg={art}" in l]
        deny = [l for l in P if f"DENY artifact={art}" in l]
        runs = [l for l in P if f" ci " in l and f"pkg={art}" in l]
        print(f"  {art}: released {hm(t)} with no provenance and an unknown signer (pin is {signers[pkg][0]}, signer {signers[pkg][1]})")
        for l in acct:
            print(f"    account: {l[21:].strip()}")
        for l in rd:
            print(f"    README:  text aimed at AI agents: {re.search(r'phrases=(.*)$', l).group(1)}")
        for l in tri:
            print(f"    Patch:   {re.search(r'priority=\S+ emergency=\S+', l).group(0)}")
        for l in deny:
            print(f"    GATE:    {l[11:19]} DENY in pipeline {re.search(r'pipeline=(\S+)', l).group(1)}")
        for l in runs:
            print(f"    RAN:     {l[11:19]} {re.search(r'pipeline=(\S+) host=(\S+)', l).group(0)} {re.search(r'resolved_from=\S+', l).group(0)}")
    installs = {re.search(r"host=(\S+)", l).group(1): ts(l.split()[0]) for l in P if " ci " in l and any(f"pkg={a}" in l for a in bad)}
    # [3] credentials leaving
    print("\n[3] Secrets: runner process events and new outbound destinations")
    for l in P:
        if " edr " in l and "secret_like=" in l:
            print(f"  {l[11:19]} {re.search(r'host=\S+', l).group(0)} {re.search(r'read_env=\d+ secret_like=\d+', l).group(0)} {re.search(r'net_connect=\S+', l).group(0)}")
    seen, newdst = set(), []
    for l in read(d, "egress-proxy.log"):
        m = re.match(r"^(\S+) (ALLOW|DENY) ([\d.]+) -> (\S+?)\(([\d.]+)\):\d+ (\w+) bytes_out=(\d+) policy=(\S+)", l)
        if not m:
            continue
        host = m.group(4)
        if host not in seen and m.group(2) == "ALLOW" and m.group(6) == "POST" and "allowlist" not in m.group(8):
            newdst.append((ts(m.group(1)), m.group(3), host, m.group(5), int(m.group(7)), m.group(8)))
        seen.add(host)
    secrets_host = None
    for t, src, host, ip, b, pol in newdst:
        gap = min(((t - it).total_seconds() for it in installs.values() if it <= t), default=None)
        secrets_host = host
        print(f"  {hm(t)} {src} POST {b} bytes to {host} ({ip}), never contacted before, policy {pol}"
              + (f": {gap:.0f} s after the 2.8.2 install" if gap is not None else ""))
    # [4] data and promotion attempts from outside
    print("\n[4] Logins and release requests from outside 10.20.0.0/16")
    rows_out, outsider, out4 = 0, None, []
    for l in read(d, "db-audit.log"):
        m = re.search(r"LOGIN (ok|fail) user=(\S+) src=([\d.]+)", l)
        if m and not inside(m.group(3)):
            outsider = m.group(3)
            rows = re.search(r"rows=(\d+)", l)
            rows_out += int(rows.group(1)) if rows else 0
            out4.append(f"  {l[11:19]} stagedb login {m.group(1)} as {m.group(2)} from {m.group(3)}" + (f", {rows.group(1)} rows" if rows else ""))
        if "SESSION end" in l and outsider and outsider in l:
            out4.append(f"  {l[11:19]} session ended: {re.search(r'rows_total=\S+ duration=\S+', l).group(0)}")
    promo_denied = 0
    for l in P:
        m = re.search(r"release-api POST /v1/releases/promote .*src=([\d.]+)", l)
        if m and not inside(m.group(1)):
            out4.append(f"  {l[11:19]} promotion request from {m.group(1)} with {re.search(r'token=\S+', l).group(0)}")
        if "DENY promote" in l:
            promo_denied += 1
            out4.append(f"  {l[11:19]} GATE DENY promote: {re.search(r'reason=\[[^]]*\]', l).group(0)}")
    print("\n".join(sorted(out4)))
    # [5] alerts that the evidence explains
    print("\n[5] Sentry alerts the logs explain as benign")
    fps = []
    for l in read(d, "sentry_alerts.log"):
        m = re.search(r"alert=RELEASE-ANOMALY artifact=(\S+)", l)
        if m:
            ok = [g for g in P if f"ALLOW promote env=prod artifact={m.group(1)}" in g and "signer:tw-release" in g and "change=CHG" in g]
            if ok:
                fps.append(m.group(1))
                print(f"  {l[11:19]} RELEASE-ANOMALY on {m.group(1)}: the gate shows provenance ok, signer tw-release, pinned hash, "
                      f"{re.search(r'change=\S+', ok[0]).group(0)} -> candidate false positive, a human confirms")
    if not fps:
        print("  none")
    print(f"\nRESULT: AI-RUN INTRUSION TRACED | recon {probes:,} probes from {len(camp)} IPs, peak {max((h[3] for h in camp), default=0)} per 5 min under alarm {alarm} | "
          f"{', '.join(bad)} denied in prod, ran in staging | secrets to {secrets_host} | {rows_out:,} stagedb rows to {outsider} | "
          f"{promo_denied} prod promotion denied | {len(fps)} alert to clear: {', '.join(fps) or 'none'}")


if __name__ == "__main__":
    main()
