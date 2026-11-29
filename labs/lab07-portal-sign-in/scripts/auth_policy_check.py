#!/usr/bin/env python3
"""Usage: python3 scripts/auth_policy_check.py data/portal_auth_current.conf
       python3 scripts/auth_policy_check.py data/portal_auth_patch_draft.conf
Checks a Tidewren portal authentication policy (INI format, fictional) against the baseline Daniel Wong signed
off for the client portal. Each line is PASS or FAIL with the reason. Standard library only. Ends with RESULT."""
import configparser, sys

if len(sys.argv) != 2:
    sys.exit(__doc__)
c = configparser.ConfigParser(inline_comment_prefixes=("#",))
c.read(sys.argv[1])
g = lambda s, k, d="": c.get(s, k, fallback=d).strip().lower()
num = lambda s, k: int(g(s, k, "0") or 0)
methods = {m.strip() for m in g("mfa", "methods").split(",") if m.strip()}
checks = [
    ("MFA required for every account", g("mfa", "required") == "all", "a stolen password alone must never open the portal"),
    ("MFA methods are TOTP and/or passkey", bool(methods & {"totp", "passkey"}), "SMS alone can be SIM-swapped"),
    ("SMS codes switched off", g("mfa", "sms_allowed") == "false", "SIM swap and SMS phishing"),
    ("Passkeys offered", g("mfa", "passkeys") == "true", "phishing-resistant sign-in for advisers"),
    ("TOTP 6 digits, 30-second period", num("mfa", "totp_digits") == 6 and num("mfa", "totp_period_seconds") == 30, "RFC 6238 defaults that every authenticator app expects"),
    ("TOTP valid window at most 1 step (+/-30 s)", num("mfa", "totp_valid_window") <= 1, "a wide window lets a stolen code be replayed for minutes"),
    ("Remembered devices at most 30 days", num("mfa", "remember_device_days") <= 30, "long trust keeps a stolen session cookie useful"),
    ("Account lockout is progressive", g("lockout", "mode") == "progressive", "back-off slows guessing without locking people out for good"),
    ("Lockout threshold 5 to 20 failures", 5 <= num("lockout", "threshold") <= 20, "too low lets anyone lock out every adviser on purpose"),
    ("No permanent lockout", g("lockout", "permanent") == "false", "permanent lockout turns the control into a denial-of-service tool"),
    ("Per-account limit set (1-10 per 15 min)", 1 <= num("ratelimit", "per_account_per_15min") <= 10, "stops slow guessing spread over many IPs"),
    ("Per-/24 failure limit set (1-60 per min)", 1 <= num("ratelimit", "per_subnet24_failures_per_minute") <= 60, "catches a botnet that paces each IP"),
    ("Passwords at least 12 characters", num("passwords", "min_length") >= 12, "Tidewren baseline"),
    ("Breached-password check on", g("passwords", "breached_password_check") == "true", "credential stuffing uses passwords from other breaches"),
    ("Custom banned words set", g("passwords", "custom_banned_list") not in ("", "none"), "blocks company names, slogans and local words"),
    ("AI login-anomaly scoring on", g("anomaly", "ai_scoring") == "on", "scores each sign-in on subnet failure rate, new device, country"),
    ("AI auto-revoke only at score >= 90", num("anomaly", "auto_revoke_score") >= 90, "a low threshold lets the model lock out real clients by itself"),
    ("Human review queue for scores in between", g("anomaly", "human_review_queue") == "true", "a person decides the grey zone, not the model"),
]
fails = 0
for name, ok, why in checks:
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   <- {why}"))
print(f"\n{len(checks) - fails} of {len(checks)} checks pass for {sys.argv[1]}")
print(f"RESULT: {'PASS' if not fails else 'FAIL'} - {fails} of {len(checks)} checks fail")
