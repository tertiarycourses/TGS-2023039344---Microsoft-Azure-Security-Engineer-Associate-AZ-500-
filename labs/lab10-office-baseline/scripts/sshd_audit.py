#!/usr/bin/env python3
"""Usage: python3 scripts/sshd_audit.py data/sshd_config_lnx-tw-admin-01 [data/admins.csv]
Audits an OpenSSH server config (fictional lnx-tw-admin-01) against Tidewren's baseline. With admins.csv it also checks
the change will not lock out an admin who needs access (AllowUsers, keys). Standard library only. Ends with RESULT."""
import csv, sys

if len(sys.argv) not in (2, 3):
    sys.exit(__doc__)
cfg = {}
for line in open(sys.argv[1]):
    line = line.strip()
    if line and not line.startswith("#"):
        k, _, v = line.partition(" ")
        cfg[k.lower()] = v.strip()
get = lambda k: cfg.get(k.lower(), "")
num = lambda k, d=999: int(get(k)) if get(k).isdigit() else d
weak_c = [c for c in get("Ciphers").split(",") if c.endswith("-cbc") or "3des" in c or "arcfour" in c]
weak_k = [k for k in get("KexAlgorithms").split(",") if "group1-" in k or k.endswith("-sha1")]
weak_m = [m for m in get("MACs").split(",") if m in ("hmac-sha1", "hmac-md5") or "md5" in m]
checks = [
    ("HIGH", "PermitRootLogin no", get("PermitRootLogin") == "no"),
    ("HIGH", "PasswordAuthentication no (keys only)", get("PasswordAuthentication") == "no"),
    ("HIGH", "KbdInteractiveAuthentication no", get("KbdInteractiveAuthentication") == "no"),
    ("HIGH", "PermitEmptyPasswords no", get("PermitEmptyPasswords") == "no"),
    ("MEDIUM", "MaxAuthTries 4 or fewer", num("MaxAuthTries") <= 4),
    ("MEDIUM", "LoginGraceTime 60 s or less", num("LoginGraceTime") <= 60),
    ("MEDIUM", "X11Forwarding no", get("X11Forwarding") == "no"),
    ("MEDIUM", "AllowTcpForwarding local on the jump host (ProxyJump needs local; 'no' breaks it, 'yes' adds remote)",
     get("AllowTcpForwarding") == "local"),
    ("LOW", "Idle timeout set (ClientAliveInterval 1-300)", 1 <= num("ClientAliveInterval", 0) <= 300),
    ("HIGH", "No CBC/3DES/arcfour ciphers" + (f" (found {','.join(weak_c)})" if weak_c else ""), not weak_c),
    ("HIGH", "No SHA-1 / group1 key exchange" + (f" (found {','.join(weak_k)})" if weak_k else ""), not weak_k),
    ("MEDIUM", "No SHA-1 / MD5 MACs" + (f" (found {','.join(weak_m)})" if weak_m else ""), not weak_m),
    ("LOW", "LogLevel VERBOSE (logs key fingerprints)", get("LogLevel").upper() == "VERBOSE"),
    ("LOW", "Login banner set", bool(get("Banner"))),
    ("MEDIUM", "AllowUsers or AllowGroups set", bool(get("AllowUsers") or get("AllowGroups"))),
]
fails = [c for c in checks if not c[2]]
for sev, name, ok in checks:
    print(f"{'PASS' if ok else 'FAIL'}  [{sev:<6}] {name}")
locked = []
if len(sys.argv) == 3:
    allow = set(get("AllowUsers").split()) if get("AllowUsers") else None
    print("\nLockout check against", sys.argv[2])
    for a in csv.DictReader(open(sys.argv[2])):
        if a["needs_ssh"] != "yes":
            continue
        why = []
        if allow is not None and a["user"] not in allow:
            why.append("not in AllowUsers")
        if get("PasswordAuthentication") == "no" and a["ssh_key_deployed"] != "yes":
            why.append("no key deployed and passwords are off")
        print(f"   {a['user']:<12} {'LOCKED OUT: ' + ', '.join(why) if why else 'ok'}")
        if why:
            locked.append(a["user"])
high = sum(1 for c in fails if c[0] == "HIGH")
print(f"\n{len(checks) - len(fails)} of {len(checks)} baseline checks pass")
if locked:
    print(f"RESULT: LOCKOUT RISK - {', '.join(locked)} would lose access; do not reload sshd")
elif fails:
    print(f"RESULT: FAIL - {len(fails)} findings ({high} HIGH)")
else:
    print("RESULT: PASS - baseline met, no admin locked out")
