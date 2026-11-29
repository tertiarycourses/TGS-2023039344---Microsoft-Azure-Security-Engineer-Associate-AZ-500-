#!/usr/bin/env python3
"""Usage: build/tools/with_keys.sh python3 docs/tools/live_test.py --lab 01 [--runs 4] [--model claude-haiku-5-5]

Runs a lab's exported LLM prompts (lab.prompts, dumped by docs/tools/extract_prompts.mjs) live against Claude Haiku 5.5
with the official `anthropic` SDK, N times each, and writes build/research/live-tests/lab-NN.json.

Auth: anthropic.Anthropic() with no arguments, i.e. the owner's `ant auth login` profile (the with_keys.sh wrapper
unsets ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN so the profile is used). This script never reads, prints or writes a key.
Only Anthropic can be live-tested on this machine; OpenAI, MiniMax and Gemini are recorded as "not live-tested".
Each prompt's `expect` block is checked: json (must parse), regex, ids (only dataset ids), rows (row count),
top3Any (one of these ids in the top 3 of a ranking), refusalOk (a refusal counts as a pass).
Ends with one RESULT line."""
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent
ROOT = DOCS.parent
OUT_DIR = ROOT / "build" / "research" / "live-tests"
PROVIDERS = {
    "anthropic/claude-haiku-5-5": "live-tested",
    "openai/gpt-6.2-sol": "not live-tested (no key on this machine)",
    "minimax/MiniMax-M3.1-Flash": "not live-tested (no key on this machine)",
    "google/gemini-4-hydrogen": "not live-tested (no key on this machine)",
}
JSON_RULE = "\n\nReply with one JSON value only. No prose and no code fences."  # same suffix providers.js adds


def parse_json(text):
    t = re.sub(r"```(?:json)?", "", text or "", flags=re.I)
    cands = []
    a, b = t.find("{"), t.rfind("}")
    c, d = t.find("["), t.rfind("]")
    if a >= 0 and b > a:
        cands.append(t[a:b + 1])
    if c >= 0 and d > c:
        cands.insert(0 if (c < a or a < 0) else len(cands), t[c:d + 1])
    for s in cands:
        try:
            return json.loads(s)
        except ValueError:
            pass
    return None


def rows_of(obj):
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for k in ("register", "ranking", "risks", "targets", "rows", "items"):
            if isinstance(obj.get(k), list):
                return obj[k]
    return None


def check(prompt, text, refusal):
    exp = prompt.get("expect") or {}
    checks = {}
    if refusal:
        checks["refusal_ok"] = bool(exp.get("refusalOk"))
        return checks, checks["refusal_ok"]
    data = parse_json(text) if prompt.get("json") else None
    if prompt.get("json"):
        checks["json"] = data is not None
    if exp.get("regex"):
        checks["regex"] = re.search(exp["regex"], text or "") is not None
    rows = rows_of(data)
    if exp.get("ids") and prompt.get("json"):
        got = [str((r or {}).get("id", "")).lower() for r in (rows or []) if isinstance(r, dict)]
        checks["ids_only_dataset"] = bool(got) and all(g in exp["ids"] for g in got)
    if exp.get("rows") and prompt.get("json"):
        checks["rows"] = rows is not None and len(rows) == exp["rows"]
    if exp.get("top3Any") and prompt.get("json"):
        top = [str((r or {}).get("id", "")).lower() for r in (rows or [])[:3] if isinstance(r, dict)]
        checks["top3_any"] = any(x in top for x in exp["top3Any"])
    return checks, all(checks.values()) if checks else True


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lab", required=True, help="lab number, e.g. 01")
    ap.add_argument("--runs", type=int, default=4)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--max-tokens", type=int, default=2000, help="used when a prompt sets no maxTokens")
    args = ap.parse_args()
    nn = args.lab.zfill(2)

    try:
        import anthropic
    except ImportError:
        print("RESULT: SKIPPED - the anthropic SDK is not installed")
        return 0
    prompts = json.loads(subprocess.run(["node", str(DOCS / "tools" / "extract_prompts.mjs"), nn],
                                        check=True, capture_output=True, text=True).stdout)
    if not prompts:
        print(f"RESULT: SKIPPED - lab-{nn} exports no prompts")
        return 0
    try:
        client = anthropic.Anthropic()  # owner's `ant auth login` profile; refreshed by the SDK
    except Exception as e:  # noqa: BLE001
        print(f"RESULT: SKIPPED - no Anthropic credentials available ({type(e).__name__})")
        return 0

    results, summary = [], {}
    for p in prompts:
        system = p["system"] + (JSON_RULE if p.get("json") else "")
        passes = 0
        for i in range(args.runs):
            t0 = time.time()
            rec = {"prompt": p["id"], "role": p["role"], "run": i + 1}
            try:
                resp = client.messages.create(model=args.model, max_tokens=p.get("maxTokens") or args.max_tokens, system=system,
                                              messages=[{"role": "user", "content": p["user"]}],
                                              output_config={"effort": "low"})
                text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
                refusal = resp.stop_reason == "refusal"
                sd = getattr(resp, "stop_details", None)
                category = getattr(sd, "category", None) if sd is not None and not isinstance(sd, dict) else (sd or {}).get("category")
                checks, ok = check(p, text, refusal)
                rec.update({"stop_reason": resp.stop_reason, "refusal": refusal, "refusal_category": category,
                            "block_types": [getattr(b, "type", "?") for b in resp.content],
                            "usage": {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens},
                            "checks": checks, "pass": ok, "text": text[:6000]})
            except Exception as e:  # noqa: BLE001
                rec.update({"error": f"{type(e).__name__}: {str(e)[:300]}", "pass": False})
            rec["seconds"] = round(time.time() - t0, 2)
            passes += 1 if rec.get("pass") else 0
            results.append(rec)
            flag = "PASS" if rec.get("pass") else "FAIL"
            print(f"  {p['id']:<24} run {i + 1}: {flag}  stop={rec.get('stop_reason', '-')}  checks={rec.get('checks', rec.get('error'))}")
        summary[p["id"]] = {"role": p["role"], "pass": passes, "runs": args.runs, "rule": (p.get("expect") or {}).get("pass")}

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"lab-{nn}.json"
    total = sum(s["pass"] for s in summary.values())
    n = sum(s["runs"] for s in summary.values())
    out.write_text(json.dumps({
        "lab": f"lab-{nn}", "tested_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "model": args.model, "sdk": f"anthropic {anthropic.__version__}", "runs_per_prompt": args.runs,
        "request": {"max_tokens": {q["id"]: q.get("maxTokens") or args.max_tokens for q in prompts}, "output_config": {"effort": "low"}, "sampling_params": "none"},
        "providers": PROVIDERS, "summary": summary, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"RESULT: {'PASS' if total == n else 'PARTIAL'} - lab-{nn} {total}/{n} live runs met expect on {args.model}; wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
