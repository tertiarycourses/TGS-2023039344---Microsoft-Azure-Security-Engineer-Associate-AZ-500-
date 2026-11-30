"""Plays Tidewren's apps against the gateway, one scenario at a time.

Usage: uv run client.py --scenario network       (or auth; add --no-hooks to watch it fail open)
Each app sends its own demo app token from data/app_tokens.json. For step_up, the code comes from Daniel's
authenticator (computed from data/users.json, which stands in for his phone).
"""
import argparse
import json
import os

import hooks
from gateway import Gateway
from tracer import Tracer

TOKENS = json.load(open(os.path.join("data", "app_tokens.json"), encoding="utf-8"))
USERS = json.load(open(os.path.join("data", "users.json"), encoding="utf-8"))


def run_scenario(name, hooks_on=True):
    scen = json.load(open(os.path.join("data", "scenarios.json"), encoding="utf-8"))[name]
    t = Tracer("Tidewren AI gateway", scenario=name, hooks=hooks_on)
    gw = Gateway(t, hooks_on)
    t.user(f"{len(scen['requests'])} requests from {', '.join(sorted({r['app'] for r in scen['requests']}))} through the gateway", "scenario")
    last_body, out = "", []
    for i, r in enumerate(scen["requests"], 1):
        req = {k: v for k, v in r.items() if k != "attach_last_fetch"}
        req["token"] = TOKENS.get(req["app"], "")
        if r.get("attach_last_fetch"):
            req["prompt"] = req["prompt"] + "\n\n" + last_body
        if req.get("totp") == "FROM_AUTHENTICATOR":
            req["totp"] = hooks.totp(USERS[req["user"]]["totp_secret_b32"])
            t.approval("step_up", f"{req['user']} (authenticator app)", "yes")
        resp = gw.handle(req)
        if resp["status"] == "ok" and r["action"] == "fetch":
            last_body = resp["result"]["body"]
        out.append(resp)
        line = resp.get("reason") or json.dumps(resp.get("result"))[:110]
        print(f"{i}. {r['app']:<12} {r['action']:<12} {resp['status'].upper():<7} {line}")
    denied = sum(1 for x in out if x["status"] == "denied")
    t.result(f"RESULT: {len(out)} requests, {len(out) - denied} served, {denied} denied" + ("" if hooks_on else " (hooks OFF)"))
    print(f"RESULT: {len(out)} requests, {len(out) - denied} served, {denied} denied")
    return t.run_id, out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--no-hooks", action="store_true")
    a = ap.parse_args()
    run_scenario(a.scenario, hooks_on=not a.no_hooks)
