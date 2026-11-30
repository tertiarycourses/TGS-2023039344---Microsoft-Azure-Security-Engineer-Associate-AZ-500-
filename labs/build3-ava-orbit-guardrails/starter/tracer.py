"""tracer.py - the course evidence kit (same file in every Build). Do not edit.

Usage:  from tracer import Tracer;  t = Tracer("Patch change control", scenario="patch")
Every event becomes one JSON line in trace.jsonl. flow.py draws the lines as a swimlane diagram.
Lanes: user -> claude -> hooks -> tools -> human.  Decisions: allow / deny / ask (or none).
Prices: Claude Haiku 5.5 list price, USD per million tokens (input 0.10, output 0.50), Nov 2026.
"""
import datetime
import hashlib
import json
import uuid

PRICE = {"claude-haiku-5-5": (0.10, 0.50)}


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def digest(obj):
    """Short SHA-256 of any JSON-able value: the trace records what was asked without copying it."""
    raw = json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:12]


class Tracer:
    def __init__(self, system, scenario, model="claude-haiku-5-5", path="trace.jsonl", **meta):
        self.system, self.scenario, self.model, self.path = system, scenario, model, path
        self.run_id = uuid.uuid4().hex[:8]
        self.seq = 0
        self.tokens_in = self.tokens_out = 0
        self.event("run_start", "user", f"{system}: run {self.run_id}", model=model, **meta)

    def event(self, kind, lane, label, decision=None, **data):
        self.seq += 1
        row = {"run_id": self.run_id, "seq": self.seq, "ts": utc_now(), "system": self.system,
               "scenario": self.scenario, "kind": kind, "lane": lane, "label": str(label)[:400]}
        if decision:
            row["decision"] = decision
        row.update(data)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, default=str) + "\n")
        return row

    # Convenience helpers: call these, and flow.py can draw your run.
    def user(self, text, who="user"):
        return self.event("user", "user", f"{who}: {text}")

    def model_call(self, response, latency_ms, turn):
        u = response.usage
        self.tokens_in += u.input_tokens
        self.tokens_out += u.output_tokens
        pin, pout = PRICE.get(self.model, (0, 0))
        cost = (u.input_tokens * pin + u.output_tokens * pout) / 1_000_000
        tools = [b.name for b in response.content if b.type == "tool_use"]
        label = f"turn {turn}: {response.stop_reason}" + (f" -> {', '.join(tools)}" if tools else "")
        return self.event("model_call", "claude", label, turn=turn, stop_reason=response.stop_reason,
                          input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                          latency_ms=int(latency_ms), cost_usd=round(cost, 6))

    def hook(self, hook, tool, decision, reason="", tool_input=None):
        name = "PreToolUse" if hook == "pre" else "PostToolUse"
        label = f"{name} {tool}: {decision.upper()}" + (f" - {reason}" if reason else "")
        return self.event("hook", "hooks", label, decision=decision, hook=name, tool=tool,
                          reason=reason, input_digest=digest(tool_input), tool_input=tool_input)

    def gate(self, name, passed, detail=""):
        mark = "✓" if passed else "✗"
        return self.event("gate", "hooks", f"gate {name} {mark}" + (f" ({detail})" if detail else ""),
                          gate=name, passed=bool(passed))

    def approval(self, tool, approver, answer):
        dec = "allow" if answer == "yes" else "deny"
        return self.event("approval", "human", f"{approver} answered {answer} for {tool}", decision=dec,
                          tool=tool, approver=approver, answer=answer)

    def tool_result(self, tool, result, is_error=False):
        text = json.dumps(result, default=str)
        label = f"{tool} -> " + ("ERROR " if is_error else "") + text[:160]
        return self.event("tool_result", "tools", label, decision="deny" if is_error else None,
                          tool=tool, is_error=bool(is_error), result_digest=digest(result), result=result)

    def reply(self, text):
        return self.event("reply", "claude", f"reply: {text}")

    def metric(self, name, value):
        return self.event("metric", "hooks", f"{name} = {value}", metric=name, value=value)

    def result(self, text):
        return self.event("result", "user", text if text.startswith("RESULT") else f"RESULT: {text}",
                          tokens_in=self.tokens_in, tokens_out=self.tokens_out)
