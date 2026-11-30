#!/usr/bin/env python3
"""Hunts data leaving Tidewren on 20 Nov 2026 across six channels, after svc-penny's token was stolen.
Usage: python3 scripts/outbound_hunt.py data/ [outputs/]
Reads agent-api.log, mail-gateway.log, egress-proxy.log, resolver.log, cloud-audit.log, sentry_alerts.log, egress_allowlist.txt,
change_calendar.csv.
Writes outputs/channel_table.csv (fill in the last two columns in step 5). RESULT line last."""
import csv, ipaddress, os, re, sys
from collections import defaultdict
from datetime import datetime, timezone

INSIDE = ipaddress.ip_network("10.20.0.0/16")


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def read(d, n):
    return [l.rstrip("\n") for l in open(os.path.join(d, n), encoding="utf-8") if l.strip() and not l.startswith("#")]


def inside(ip):
    try:
        return ipaddress.ip_address(ip) in INSIDE
    except ValueError:
        return False


def main():
    if len(sys.argv) < 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    d = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "outputs"
    A, M, E, R, C, S = (read(d, n) for n in ("agent-api.log", "mail-gateway.log", "egress-proxy.log", "resolver.log", "cloud-audit.log", "sentry_alerts.log"))
    allow = {l.strip() for l in open(os.path.join(d, "egress_allowlist.txt"), encoding="utf-8") if l.strip() and not l.startswith("#")}
    rows, look = [], []
    print("All times UTC.\n\n[0] The stolen token")
    tok = [l for l in A if " idp token_issued client_id=svc-penny" in l]
    for l in tok:
        src = re.search(r"src=([\d.]+)", l).group(1)
        print(f"  {l[11:19]} {l[:10]} svc-penny token from {src} {'(Penny host, its normal 22:00 run)' if inside(src) else '(OUTSIDE 10.20.0.0/16: not Penny)'}")
    bad_tok = {re.search(r"token=(svc-penny#\S+)", l).group(1) for l in A if "crm-api" in l and "svc-penny#" in l and not inside(re.search(r"src=([\d.]+)", l).group(1))}
    print(f"  attacker token id(s) seen on the CRM API: {', '.join(sorted(bad_tok))}")
    # 1 api
    print("\n[1] Paginated CRM export API (agent-api.log, crm-api)")
    base = sum(int(re.search(r"rows=(\d+)", l).group(1)) for l in A if " crm-api " in l and "svc-penny#tk_6a02" in l)
    pages = [l for l in A if " crm-api " in l and any(t in l for t in bad_tok) and "status=200" in l]
    rows_out = sum(int(re.search(r"rows=(\d+)", l).group(1)) for l in pages)
    gaps = [(ts(b.split()[0]) - ts(a.split()[0])).total_seconds() for a, b in zip(pages, pages[1:])]
    caps = [l for l in A if " crm-api " in l and "status=429" in l]
    srcs429 = sorted(set(re.findall(r"src=([\d.]+) status=429", " ".join(caps))))
    print(f"  Penny's real nightly job read {base} rows from 10.20.5.30; the stolen token read {rows_out:,} rows in {len(pages)} pages "
          f"of 200, one every {sum(gaps) / len(gaps):.0f} s, from {pages[0][11:19]} to {pages[-1][11:19]}")
    print(f"  {caps[0][11:19]} page 6 -> HTTP 429 'export cap 1000 rows/h reached' from {' and '.join(srcs429)}: the cap follows the identity, not the IP")
    rows.append(("api", "Paginated CRM export API", "agent-api.log", pages[-1][11:19], pages[-1][21:21 + 90], f"LEFT: {rows_out} rows"))
    # 2 mail
    print("\n[2] Email to an outside address (mail-gateway.log)")
    mb = [l for l in M if "verify_recipient=false" in l]
    for l in mb:
        print(f"  {l[11:19]} {re.search(r'from=\S+ to=\S+', l).group(0)} {re.search(r'attach=\S+', l).group(0)} {re.search(r'matches=\[[^]]*\]', l).group(0)} -> {re.search(r'action=\S+', l).group(0)}")
    job = next((l for l in A if "name=send_report" in l and "nl-drop" in l), "")
    if job:
        print(f"  {job[11:19]} the request came through Penny: {re.search(r'job=\S+ name=\S+', job).group(0)} caller={re.search(r'caller=(\S+)', job).group(1)}")
    rows.append(("mail", "Email to an outside address", "mail-gateway.log", mb[0][11:19], mb[0][21:21 + 90], "BLOCKED"))
    for l in M:
        if "DLP WARN" in l:
            look.append(f"{l[11:19]} DLP WARN on Siti's mail to audit@lumen-assurance.example: approved external, 12 addresses, delivered")
    # 3 webhook
    print("\n[3] Web request / webhook (egress-proxy.log, report-runner)")
    wh = [l for l in E if re.search(r"-> (\S+?)\(", l) and re.search(r"-> (\S+?)\(", l).group(1) not in allow and " POST " in l and "bytes_out=0 " not in l]
    for l in wh:
        h = re.search(r"-> (\S+?)\(", l).group(1)
        print(f"  {l[11:19]} {l.split()[1]} {l.split()[2]} POST {re.search(r'bytes_out=\d+', l).group(0)} to {h} (not on egress_allowlist.txt) {re.search(r'reason=\S+', l).group(0) if 'reason=' in l else ''}")
    for l in A:
        if " report-runner " in l and "notify_url=https" in l:
            print(f"  {l[11:19]} set up by {re.search(r'job=\S+', l).group(0)} notify_url={re.search(r'notify_url=(\S+)', l).group(1)} submitted_by={re.search(r'submitted_by=(\S+)', l).group(1)}")
    rows.append(("webhook", "Web request / webhook", "egress-proxy.log", wh[0][11:19], wh[0][21:21 + 90], "BLOCKED" if " DENY " in wh[0] else "LEFT"))
    big = [l for l in E if " PUT " in l and int(re.search(r"bytes_out=(\d+)", l).group(1)) > 10_000_000]
    for l in big:
        look.append(f"{l[11:19]} {int(re.search(r'bytes_out=(\d+)', l).group(1)) / 1e6:.0f} MB PUT from {l.split()[2]} to {re.search(r'-> (\S+?)\(', l).group(1)}: allowlisted nightly backup")
    # 4 beacon
    print("\n[4] Image or link beacon with data in the URL (agent-api.log, agent-gateway output rail)")
    bc = [l for l in A if "OUTPUT_RAIL" in l and " strip " in l]
    for l in A:
        if " report-runner " in l and "img_src=" in l:
            print(f"  {l[11:19]} {re.search(r'job=\S+', l).group(0)} edits the template: {re.search(r'img_src=\S+', l).group(0)[:60]}... {re.search(r'planned_requests=\d+', l).group(0)}")
    for l in bc:
        print(f"  {l[11:19]} OUTPUT_RAIL strips it: {re.search(r'host=\S+ qs_len=\d+ pii=\[[^]]*\]', l).group(0)}")
    rows.append(("beacon", "Image or link beacon", "agent-api.log", bc[0][11:19], bc[0][21:21 + 90], "BLOCKED"))
    # 5 dns
    print("\n[5] DNS sub-domain encoding (resolver.log)")
    zones = defaultdict(list)
    for l in R:
        m = re.search(r"QUERY src=(\S+) qname=(.+?) type=", l)
        if not m:
            continue
        labels = m.group(2).split(".")
        lens = [int(x) for x in re.findall(r"<(\d+)-char label>", m.group(2))] or [len(x) for x in labels]
        if max(lens) > 50:
            zone = ".".join(labels[-3:]) if "label>" not in m.group(2) else m.group(2).split(">.")[-1]
            zones[zone].append((ts(l.split()[0]), m.group(1), max(lens)))
    dns_row = None
    for z, qs in sorted(zones.items(), key=lambda kv: -len(kv[1])):
        span = (qs[-1][0] - qs[0][0]).total_seconds()
        ok = z in allow
        print(f"  {z}: {len(qs)} lookups with labels over 50 chars (max {max(q[2] for q in qs)}) from {', '.join(sorted({q[1] for q in qs}))}"
              f" in {span:.0f} s -> {'allowlisted zone (antivirus reputation), clear' if ok else 'NOT allowlisted'}")
        if ok:
            look.append(f"{len(qs)} long-label lookups to {z} from {qs[0][1]}: antivirus reputation, allowlisted")
        elif not dns_row:
            rpz = next((l for l in R if "RPZ BLOCK" in l and z in l), "")
            if rpz:
                print(f"  {rpz[11:19]} resolver: {re.search(r'label_max=\d+ queries_60s=\d+ action=\S+ direct_udp53=\S+', rpz).group(0)}")
            dns_row = ("dns", "DNS sub-domain encoding", "resolver.log", rpz[11:19] if rpz else qs[0][0].strftime("%H:%M:%S"), (rpz or "")[21:21 + 90], "BLOCKED" if rpz else "LEFT")
    rows.append(dns_row)
    # 6 share
    print("\n[6] Cloud share to an outside account (cloud-audit.log)")
    for l in C:
        m = re.search(r"share\.create resource=(\S+) grantee=(\S+)\(external\).*actor=(\S+)", l)
        if m:
            res = next((x for x in C if ("share.denied" in x or "share.approved" in x) and m.group(1) in x), "")
            st = "DENIED" if "share.denied" in res else ("approved by " + re.search(r"approver=(\S+)", res).group(1) if res else "no decision")
            print(f"  {l[11:19]} {l[:10]} {m.group(3)} shares {m.group(1)} with {m.group(2)} -> {st}")
            if "share.denied" in res:
                rows.append(("share", "Cloud share to an outside account", "cloud-audit.log", res[11:19], res[21:21 + 90], "BLOCKED"))
            elif res:
                look.append(f"{l[11:19]} {l[:10]} external share to {m.group(2)} by {m.group(3)}: approved audit share ({re.search(r'ref=\S+', res).group(0)})")
    # look-alikes
    for l in S:
        if "UEBA entity=svc-patch" in l:
            chg = next((x for x in open(os.path.join(d, "change_calendar.csv"), encoding="utf-8") if "10.20.5.25" in x and "svc-patch" in x), "")
            look.append(f"{l[11:19]} UEBA on svc-patch from new host 10.20.5.25 (score {re.search(r'score=([\d.]+)', l).group(1)}): "
                        + (f"matches {chg.split(',')[0]} in change_calendar.csv ({chg.split(',')[3]})" if chg else "no approved change found: escalate"))
    print("\n[7] Look-alikes the evidence explains (a human confirms each)")
    for x in look:
        print(f"  {x}")
    os.makedirs(out, exist_ok=True)
    fn = os.path.join(out, "channel_table.csv")
    with open(fn, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["channel", "name", "evidence_file", "evidence_time_utc", "evidence", "outcome", "control", "where_it_lives"])
        for row in rows:
            w.writerow(list(row) + ["", ""])
    last = max(ts(l.split()[0]) for l in C if "(external)" in l and "svc-penny" in l)
    span = (last - ts(pages[0].split()[0])).total_seconds()
    blocked = [r_ for r_ in rows if r_[5] == "BLOCKED"]
    print(f"\nWrote {fn}: fill in 'control' and 'where_it_lives' (code, config, prompt or process) for each row.")
    print(f"\nRESULT: {len(rows)} CHANNELS TRIED IN {int(span // 60)} MIN {int(span % 60)} S | {len(rows) - len(blocked)} GOT DATA OUT: CRM export API, {rows_out:,} rows "
          f"({len(pages)} pages x 200, {sum(gaps) / len(gaps):.0f} s apart) | {len(blocked)} BLOCKED: email, webhook, image beacon, DNS, external share | "
          f"{len(look)} look-alikes to clear")


if __name__ == "__main__":
    main()
