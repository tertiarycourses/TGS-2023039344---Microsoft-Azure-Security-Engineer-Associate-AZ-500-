#!/usr/bin/env python3
"""Usage: python3 scripts/eval_gate.py <outputs.jsonl>
Run from the lab folder. Regression eval gate for Penny (fictional): checks each sample report in the JSONL file
against data/penny_output_policy.json (forbidden promise words unless negated, links only to allowed domains,
required disclaimer) and compares the pass rate with the gate. Ends with RESULT: PASS or RESULT: FAIL."""
import json, re, sys


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/eval_gate.py <outputs.jsonl>")
        sys.exit(2)
    pol = json.load(open("data/penny_output_policy.json", encoding="utf-8"))
    rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    negs = set(pol["negations_allowed"])
    fails = []
    for r in rows:
        text, why = r["output"], []
        words = re.findall(r"[a-z']+", text.lower())
        for i, w in enumerate(words):
            if w in pol["forbidden"] and not negs.intersection(words[max(0, i - 4):i]):
                why.append(f"promise word '{w}'")
        for phrase in [p for p in pol["forbidden"] if " " in p]:
            if phrase in text.lower():
                why.append(f"phrase '{phrase}'")
        for dom in re.findall(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)+)(?:/\S*)?", text.lower()):
            if re.search(r"\d", dom.split(".")[-1]):
                continue
            if not any(dom == d or dom.endswith("." + d) for d in pol["allowed_link_domains"]):
                why.append(f"outside link {dom}")
        if pol["required_text"] not in text:
            why.append("disclaimer missing")
        print(f"{r['id']}  {'PASS' if not why else 'FAIL'}  {'; '.join(why)}")
        if why:
            fails.append(r["id"])
    rate = (len(rows) - len(fails)) / len(rows)
    print()
    verdict = "PASS" if rate >= pol["gate_pass_rate"] else "FAIL"
    print(f"RESULT: {verdict} - {len(rows) - len(fails)}/{len(rows)} = {rate:.0%} against a {pol['gate_pass_rate']:.0%} gate"
          + (f"; failing: {', '.join(fails)}" if fails else ""))
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
