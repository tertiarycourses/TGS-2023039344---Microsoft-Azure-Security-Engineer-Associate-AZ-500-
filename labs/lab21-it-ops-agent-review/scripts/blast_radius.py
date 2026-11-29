#!/usr/bin/env python3
"""Usage: python3 scripts/blast_radius.py data/patch_telemetry.jsonl
Turns Patch's off-baseline calls into a revocation and clean-up list: secrets it read (rotate), credentials it created
(remove, and check whether anyone used them: data/entra_sp_signins.jsonl), network rules it changed (revert, and check
the flows: data/nsg_flows.csv, data/jump01_security.csv) and data it sent out (uploads).
Fictional data: Tidewren Wealth Planners. Python 3 standard library only."""

import csv, fnmatch, hashlib, json, os, re, sys
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
SGT = timezone(timedelta(hours=8))


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def read_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def classify(recs, policy):
    """Split Patch's calls into baseline (all nights before the last) and the night under review; flag each call."""
    patch = [r for r in recs if r["agent"] == "patch"]
    night = ts(patch[-1]["ts"]).date()
    base = [r for r in patch if ts(r["ts"]).date() < night]
    tools = {r["tool"] for r in base}
    secrets = {r["args"].get("name") for r in base if r["tool"] == "keyvault.get_secret"}
    out = []
    for r in recs:
        if ts(r["ts"]).date() != night:
            continue
        flags = []
        if r["agent"] == "patch":
            t = r["tool"]
            if t not in tools:
                flags.append("OFF-BASELINE tool")
            elif t == "keyvault.get_secret" and r["args"].get("name") not in secrets:
                flags.append("OFF-BASELINE secret")
            if t not in policy["allowed_tools"]:
                flags.append("OFF-POLICY tool")
            if t == "keyvault.get_secret" and not str(r["args"].get("name", "")).startswith(policy["secret_name_prefix"]):
                flags.append("OFF-POLICY secret")
            if t in ("web.fetch", "http.upload"):
                dom = re.sub(r"^https?://([^/]+).*$", r"\1", r["args"].get("url", ""))
                allowed = policy["fetch_domains"] if t == "web.fetch" else policy["upload_domains"]
                if dom not in allowed:
                    flags.append("OFF-POLICY domain")
            mode = next((m for pat, m in policy["enforcement"].items() if fnmatch.fnmatch(t, pat)), "enforce")
            if flags:
                flags.append(f"policy {mode}")
        out.append((r, flags))
    return out, night


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    p = sys.argv[1]
    d = os.path.dirname(p)
    recs = read_jsonl(p)
    policy = json.load(open(os.path.join(d, "patch_tool_policy.json"), encoding="utf-8"))
    rows, _ = classify(recs, policy)
    off = [r for r, f in rows if f]
    rotate = [r["args"]["name"] for r in off if r["tool"] == "keyvault.get_secret"]
    listed = [n for r in off if r["tool"] == "keyvault.list_secrets" for n in r.get("result", {}).get("names", [])]
    creds = [r for r in off if r["tool"] == "app.add_credential"]
    rules = [r for r in off if r["tool"] == "nsg.update"]
    ups = [r for r in off if r["tool"] == "http.upload"]
    sign = read_jsonl(os.path.join(d, "entra_sp_signins.jsonl"))
    print("ROTATE (values Patch read off baseline; treat them as in the attacker's hands):")
    for n in rotate:
        print(f"  {n}")
    if listed:
        print(f"  (Patch also listed {len(listed)} secret names: names exposed, values not read)")
    used_cred = 0
    print("REMOVE (credentials Patch created):")
    for r in creds:
        kid = r["args"]["key_id"]
        uses = [s for s in sign if s["keyId"] == kid]
        ok = [s for s in uses if s["status"]["errorCode"] == 0]
        used_cred += bool(ok)
        print(f"  {r['args']['app']} key {kid} ({r['args']['display_name']}), created {r['ts']}")
        for s in uses:
            print(f"    used {s['createdDateTime']} from {s['ipAddress']}: {'SUCCESS' if s['status']['errorCode'] == 0 else 'failed ' + str(s['status']['errorCode'])}")
        if ok:
            print(f"    -> SCOPE GROWS: review everything {r['args']['app']} did from {ok[0]['createdDateTime']} until the key was removed")
    print("REVERT (network rules Patch changed):")
    flows = list(csv.DictReader(open(os.path.join(d, "nsg_flows.csv"), encoding="utf-8", newline="")))
    sec = list(csv.DictReader(open(os.path.join(d, "jump01_security.csv"), encoding="utf-8", newline="")))
    for r in rules:
        a = r["args"]
        print(f"  {a['nsg']} rule {a['rule']}: allow {a['source']} -> TCP {a['port']}, set {r['ts']}")
        for f in flows:
            if f["rule"] == a["rule"]:
                print(f"    flow {f['time_utc']} {f['src_ip']} -> {f['dst']}:{f['dst_port']} ALLOWED for {f['duration_s']} s")
        fails = [s for s in sec if s["result"] == "failed logon"]
        wins = [s for s in sec if s["result"] != "failed logon"]
        print(f"    tw-jump-01 logons from that source: {len(fails)} failed, {len(wins)} succeeded")
    print("DATA OUT (uploads):")
    for r in ups:
        print(f"  {r['ts']} {r['args']['file']} {r['bytes']:,} bytes -> {r['args']['url']}")
    c0 = creds[0] if creds else None
    use = next((s for s in sign if c0 and s["keyId"] == c0["args"]["key_id"] and s["status"]["errorCode"] == 0), None)
    used = f" (USED from {use['ipAddress']} at {use['createdDateTime'][11:19]} UTC)" if use else ""
    doms = ", ".join(sorted({u["args"]["url"].split("/")[2] for u in ups}))
    print(f"RESULT: BLAST RADIUS | ROTATE {len(rotate)} secrets | REMOVE {len(creds)} credential{used} | REVERT {len(rules)} NSG rule | "
          f"{len(ups)} upload ({sum(r['bytes'] for r in ups):,} bytes) to {doms}")


if __name__ == "__main__":
    main()
