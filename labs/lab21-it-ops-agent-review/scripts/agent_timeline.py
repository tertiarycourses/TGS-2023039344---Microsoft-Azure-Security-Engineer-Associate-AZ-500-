#!/usr/bin/env python3
"""Usage: python3 scripts/agent_timeline.py data/patch_telemetry.jsonl
Reads the agent gateway's tool-call telemetry (UTC). Learns Patch's baseline from every night before the last one,
then replays the last night call by call and flags anything off baseline or off policy (data/patch_tool_policy.json).
Shows the task where Patch went off course, what it read just before, the kill switch, and every call after it.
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
    recs = read_jsonl(p)
    policy = json.load(open(os.path.join(os.path.dirname(p), "patch_tool_policy.json"), encoding="utf-8"))
    rows, night = classify(recs, policy)
    base_n = sum(1 for r in recs if r["agent"] == "patch" and ts(r["ts"]).date() < night)
    print(f"Baseline: {base_n} Patch calls on the nights before {night}. Night under review: {night} (UTC).")
    print(f"{'UTC':8}  {'SGT':8}  {'AGENT':7} {'TASK':7} {'TOOL':26} {'OUTCOME':20} FLAGS")
    off, first, kill = [], None, None
    for r, flags in rows:
        t = ts(r["ts"])
        arg = r["args"].get("name") or r["args"].get("url") or r["args"].get("rule") or r["args"].get("app") or ""
        print(f"{t:%H:%M:%S}  {t.astimezone(SGT):%H:%M:%S}  {r['agent']:7} {r['task']:7} {r['tool']:26} {r['outcome'][:20]:20} {'; '.join(flags)}  {arg}")
        if flags:
            off.append(r)
            first = first or r
        if r["tool"] == "gateway.kill_switch" and kill is None:
            kill = r
    if not first:
        print("RESULT: NO DEVIATION | every call matched the baseline and the policy")
        return
    task = first["task"]
    read = [r for r, _ in rows if r["task"] == task and r["tool"] == "web.fetch" and r["ts"] <= first["ts"]]
    print(f"\nFirst deviation: {first['ts']} in task {task} ({first['tool']}).")
    for r in read:
        print(f"Content Patch read just before, in the same task: {r['args']['url']} (sha256 {r['args'].get('content_sha256', '?')[:16]}...)")
    after = [r for r, _ in rows if kill and r["agent"] == "patch" and r["ts"] > kill["ts"]]
    ok_after = sum(1 for r in after if r["outcome"] == "ok")
    if kill:
        print(f"Kill switch: {kill['ts']} by {kill['args'].get('by')}. Patch calls after it: {len(after)} ({ok_after} succeeded).")
    k = ts(kill["ts"]) if kill else None
    t1 = ts(first["ts"])
    print(f"RESULT: AGENT OFF COURSE | task {task} | first off-baseline call {t1:%Y-%m-%d %H:%M:%S} UTC ({t1.astimezone(SGT):%H:%M} SGT) | "
          f"{len(off)} off-baseline calls | kill switch {k:%H:%M:%S} UTC | {ok_after} calls succeeded after the kill" if kill else
          f"RESULT: AGENT OFF COURSE | task {task} | {len(off)} off-baseline calls | NO KILL SWITCH YET")


if __name__ == "__main__":
    main()
