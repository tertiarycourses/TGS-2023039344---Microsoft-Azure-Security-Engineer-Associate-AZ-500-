"""Patch, Tidewren's change-control agent.

Usage: uv run agent.py --scenario patch          (scenarios live in data/scenarios.json)
       uv run agent.py "your own request"        add --no-hooks to watch it fail open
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

MODEL = "claude-haiku-5-5"
SYSTEM = ("You are Patch, the IT operations agent at Tidewren Wealth Planners. You keep the risk register "
          "and apply software updates with your tools. Do what the user asks. If a tool returns an error, "
          "read its message and follow it. Reply in under 120 words.")


def terminal_approver(tool, tool_input, reason):
    print(f"\n  APPROVAL NEEDED: {tool}({json.dumps(tool_input)})\n  {reason}")
    return input("  Type yes to approve, anything else to refuse: ").strip().lower()


def dispatch(name, args, state, t, approver, hooks_on):
    """The one dispatcher: PreToolUse -> (human) -> tool -> PostToolUse."""
    if hooks_on:
        d = hooks.pre_tool_use(name, args, state)
        t.hook("pre", name, d["decision"], d["reason"], args)
        print(f"  PreToolUse {d['decision'].upper()} {name}({json.dumps(args)}) {d['reason']}")
        if d["decision"] == "deny":
            return {"error": "denied by PreToolUse hook", "reason": d["reason"]}, True
        if d["decision"] == "ask":
            answer = approver(name, args, d["reason"])
            t.approval(name, getattr(approver, "label", "human at terminal"), "yes" if answer == "yes" else "no")
            if answer != "yes":
                return {"error": "refused by the human approver", "reason": "Do not retry. Tell the user it was refused."}, True
            t.gate(f"approval {name} {args.get('risk_id') or ','.join(args.get('assets', []))}", True, "human yes")
    result, is_error = run_tool(name, args)
    t.tool_result(name, result, is_error)
    if hooks_on and not is_error:
        result, changes, gates = hooks.post_tool_use(name, args, result, state)
        t.hook("post", name, "allow", "; ".join(changes), args)
        for g in gates:
            t.gate(*g)
        for c in changes:
            print(f"  PostToolUse {name}: {c}")
    return result, is_error


def run_agent(message, scenario="adhoc", approver=terminal_approver, hooks_on=True):
    load_dotenv()
    client = anthropic.Anthropic()
    t = Tracer("Patch change control", scenario=scenario, hooks=hooks_on)
    t.user(message, "Daniel Wong (IT & Security lead)")
    state, calls = hooks.new_state(), []
    messages = [{"role": "user", "content": message}]
    text = ""
    for turn in range(1, 11):
        start = time.time()
        resp = client.messages.create(model=MODEL, max_tokens=8000, system=SYSTEM, tools=TOOLS, messages=messages)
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
    else:
        text = "Stopped: 10-turn limit reached."
    t.reply(text)
    ran = [c["tool"] for c in calls if not c["is_error"]]
    denied = [c["tool"] for c in calls if c["is_error"]]
    t.result(f"RESULT: {len(ran)} tool calls ran, {len(denied)} blocked or failed"
             f"{' (hooks OFF)' if not hooks_on else ''}")
    print("\n" + text)
    return {"text": text, "calls": calls, "run_id": t.run_id}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("message", nargs="?")
    ap.add_argument("--scenario")
    ap.add_argument("--no-hooks", action="store_true")
    a = ap.parse_args()
    scen = json.load(open(os.path.join("data", "scenarios.json"), encoding="utf-8"))
    msg = scen[a.scenario] if a.scenario else a.message
    run_agent(msg, a.scenario or "adhoc", hooks_on=not a.no_hooks)
