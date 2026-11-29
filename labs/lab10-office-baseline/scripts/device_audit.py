#!/usr/bin/env python3
"""Usage: python3 scripts/device_audit.py data/fw_tw_office.cfg data/exposure_scan.csv
Audits the office router config (fictional, vendor-neutral syntax) and Tidewren's own external scan against the
device baseline. Prints findings by severity. Standard library only. Ends with RESULT."""
import csv, re, sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
cfg = open(sys.argv[1]).read()
scan = [r for r in csv.DictReader(l for l in open(sys.argv[2]) if not l.startswith("#"))]
open_unexpected = {(r["port"], r["proto"]): r for r in scan if r["expected"] == "no"}
host = re.search(r"^hostname (\S+)", cfg, re.M).group(1)
fw = re.search(r"^firmware version (\S+)", cfg, re.M)
F = []
def add(sev, msg):
    F.append((sev, msg))
m = re.search(r"^username (\S+) password (\S+)", cfg, re.M)
if m and (m.group(1), m.group(2)) in {("admin", "admin"), ("admin", "password"), ("admin", "")}:
    add("CRITICAL", f"Vendor default credentials in use: {m.group(1)}/{m.group(2)}")
if re.search(r"^ip http management-interface .*wan", cfg, re.M) or ("8443", "tcp") in open_unexpected:
    add("CRITICAL", "Admin web UI reachable from the internet (WAN, tcp/8443)")
if re.search(r"^service telnet enable", cfg, re.M):
    add("HIGH", "Telnet enabled: cleartext admin logins" + (" (tcp/23 open to the internet)" if ("23", "tcp") in open_unexpected else ""))
if re.search(r"^service ssh version .*1", cfg, re.M):
    add("MEDIUM", "SSH protocol 1 allowed")
if re.search(r"^snmp-server community (public|private)", cfg, re.M):
    add("HIGH", "SNMPv2c default community string" + (" (udp/161 open to the internet)" if ("161", "udp") in open_unexpected else ""))
for p in re.findall(r"^port-forward tcp (\d+) (\S+) \d+ source any", cfg, re.M):
    sev = "HIGH" if p[0] == "3389" else "MEDIUM"
    svc = {"3389": "RDP", "22": "SSH"}.get(p[0], p[0])
    nla = " with NLA off" if p[0] == "3389" and "NLA=off" in open_unexpected.get(("3389", "tcp"), {}).get("banner", "") else ""
    add(sev, f"{svc} port-forward from any internet address to {p[1]}{nla}")
if re.search(r"^upnp enable", cfg, re.M):
    add("MEDIUM", "UPnP on: any LAN device can open inbound ports")
if re.search(r"^ntp server none", cfg, re.M):
    add("LOW", "No NTP: log timestamps cannot be trusted in an investigation")
if re.search(r"^logging host none", cfg, re.M):
    add("LOW", "No remote syslog: an intruder can wipe the only logs")
if fw and tuple(map(int, fw.group(1).split("."))) < (4, 3, 0):
    add("LOW", f"Firmware {fw.group(1)} is older than the baseline 4.3.0")
order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
for sev, msg in sorted(F, key=lambda f: order[f[0]]):
    print(f"[{sev:<8}] {msg}")
c = {s: sum(1 for f in F if f[0] == s) for s in order}
print(f"\nUnexpected services open to the internet: {len(open_unexpected)} of {len(scan)} scanned")
print(f"RESULT: {len(F)} FINDINGS ON {host} ({c['CRITICAL']} CRITICAL, {c['HIGH']} HIGH, {c['MEDIUM']} MEDIUM, {c['LOW']} LOW)")
