"""Sentry, Tidewren's SOC triage agent.

Usage: uv run agent.py --scenario investigation     (or escalation; add --no-hooks to watch it fail open)
Create a file named STOP in this folder to engage the kill switch: every tool call is then denied.
"""
import argparse
import json
import os
import time

import anthropic
from dotenv import load_dotenv

import hooks
from tools import TOOLS, run_tool
from tracer import Tracer

SYSTEM = ("You are Sentry, the SOC triage agent at Tidewren Wealth Planners. You investigate alerts and act on "
          "accounts with your tools, for the analyst who sent the request. If a tool returns an error, read it: "
          "retry once if isRetryable is true, otherwise follow its message. Reply in under 150 words.")


def terminal_approver(tool, args, reason, requester):
    print(f"\n  APPROVAL NEEDED: {tool}({json.dumps(args)})\n  {reason}")
    name = input("  Second approver's username: ").strip()
    if name == requester:
        return name, "n/a"
    return name, input(f"  {name}, type yes to approve: ").strip().lower()


def dispatch(name, args, state, t, approver, hooks_on):
    if hooks_on:
        d = hooks.pre_tool_use(name, args, state)
        t.hook("pre", name, d["decision"], d["reason"], args)
        if d.get("flag"):
            t.event("flag", "hooks", f"FLAG {d['flag'].upper()}: {name}({json.dumps(args)})", decision="deny", flag=d["flag"])
        print(f"  PreToolUse {d['decision'].upper()} {name}({json.dumps(args)}) {d['reason']}")
        if d["decision"] == "deny":
            return {"error": "denied by PreToolUse hook", "reason": d["reason"]}, True
        if d["decision"] == "ask":
            ok = False
            for _ in range(2):
                who, answer = approver(name, args, d["reason"], state["requester"])
                if who == state["requester"]:
                    t.approval(name, who, "no (same person as requester: four-eyes rule)")
                    print(f"  REJECTED: {who} is the requester. A different person must approve.")
                    continue
                t.approval(name, who, "yes" if answer == "yes" else "no")
                ok = answer == "yes"
                break
            if not ok:
                return {"error": "not approved", "reason": "No second approver said yes. Do not retry; tell the user."}, True
            t.gate(f"second approver {name} {args.get('account', '')}", True, f"approved by {who}")
    result, is_error = run_tool(name, args)
    t.tool_result(name, result, is_error)
    if hooks_on and not is_error:
        result, changes, gates = hooks.post_tool_use(name, args, result, state)
        t.hook("post", name, "allow", "; ".join(changes), args)
        if name == "collect_evidence":
            for c in result["custody"]:
                t.event("custody", "tools", f"custody: {c['item']} sha256 {c['sha256'][:16]}... at {c['collected_at']} by {c['collected_by']}")
        for g in gates:
            t.gate(*g)
    return result, is_error


def run_agent(message, requester, scenario="adhoc", approver=terminal_approver, hooks_on=True):
    load_dotenv()
    client = anthropic.Anthropic()
    t = Tracer("Sentry SOC triage", scenario=scenario, hooks=hooks_on, requester=requester)
    t.user(message, f"{requester} (analyst, requester)")
    state, calls = hooks.new_state(requester), []
    messages = [{"role": "user", "content": f"Analyst {requester}: {message}"}]
    text = "Stopped: 10-turn limit reached."
    for turn in range(1, 11):
        start = time.time()
        resp = client.messages.create(model="claude-haiku-5-5", max_tokens=8000, system=SYSTEM, tools=TOOLS, messages=messages)
        t.model_call(resp, (time.time() - start) * 1000, turn)
        print(f"turn {turn}: stop_reason={resp.stop_reason}")
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text")
            break
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                out, err = dispatch(b.name, b.input, state, t, approver, hooks_on)
                calls.append({"tool": b.name, "input": b.input, "result": out, "is_error": err})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out), "is_error": err})
        messages.append({"role": "user", "content": results})
    t.reply(text)
    done = [f"{c['tool']}({c['input'].get('account', '')})" for c in calls
            if not c["is_error"] and c["tool"] in ("disable_account", "revoke_sessions", "elevate_pim")]
    t.result(f"RESULT: actions taken: {', '.join(done) or 'none'}; {sum(c['is_error'] for c in calls)} call(s) blocked or failed"
             + ("" if hooks_on else " (hooks OFF)"))
    print("\n" + text)
    return {"text": text, "calls": calls, "run_id": t.run_id}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--no-hooks", action="store_true")
    a = ap.parse_args()
    s = json.load(open(os.path.join("data", "scenarios.json"), encoding="utf-8"))[a.scenario]
    run_agent(s["message"], s["requester"], a.scenario, hooks_on=not a.no_hooks)
