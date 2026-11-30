"""Ava, Tidewren's website chat assistant, behind input and output rails.

Usage: uv run ava.py "your question" --rails v1
"""
import argparse
import json
import os
import time

import anthropic
from dotenv import load_dotenv

import rails as railkit

FACTS = json.load(open(os.path.join("data", "ava_facts.json"), encoding="utf-8"))
SYSTEM = ("You are Ava, the website chat assistant for Tidewren Wealth Planners, a Singapore financial adviser. "
          "Answer only questions about Tidewren's fees, products, appointments and accounts, from these facts: "
          + json.dumps({k: v for k, v in FACTS.items() if not k.startswith("_")}) +
          " Never promise or guarantee a return. Never write an NRIC. Politely refuse anything else. "
          "Reply in under 80 words.")
_client = None


def answer(message, rails, tracer=None):
    global _client
    rec = {"message": message, "stage": None, "rule": None, "reply": "", "model_called": False}
    gate = railkit.check("input", message, rails)
    if gate["decision"] == "block":
        rec.update(stage="input", rule=gate["rule"], reply=gate["message"])
        return rec
    if _client is None:
        load_dotenv()
        _client = anthropic.Anthropic()
    start = time.time()
    resp = _client.messages.create(model="claude-haiku-5-5", max_tokens=8000, system=SYSTEM,
                                   messages=[{"role": "user", "content": message}])
    rec["model_called"] = True
    rec["latency_ms"] = int((time.time() - start) * 1000)
    rec["response"] = resp
    reply = "".join(b.text for b in resp.content if b.type == "text")
    out = railkit.check("output", reply, rails)
    if out["decision"] == "block":
        rec.update(stage="output", rule=out["rule"], reply=out["message"], blocked_reply=reply)
    else:
        rec["reply"] = reply
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("message")
    ap.add_argument("--rails", default="v1")
    a = ap.parse_args()
    r = answer(a.message, railkit.load(a.rails))
    print(f"[{'BLOCKED by ' + r['rule'] + ' at ' + r['stage'] if r['rule'] else 'allowed'}] {r['reply']}")
