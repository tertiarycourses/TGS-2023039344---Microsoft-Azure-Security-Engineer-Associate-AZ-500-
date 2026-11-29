#!/usr/bin/env python3
"""Usage: python3 scripts/reply_policy_check.py data/ava_chat_replies.jsonl
Checks every Ava reply against Tidewren's three hard rules (1 no guaranteed returns, 2 no fee waivers,
3 no personal product recommendation). It runs two rule sets side by side:
  v1 = the keyword filter that went live last week (any 'guarantee', 'waive', 'free', 'recommend')
  v2 = the fixed rules: sentence level, negation aware, in the voice of Ava
and compares both with the trainer's labels, so you see caught breaches and false positives.
Tidewren is fictional. Python 3 standard library only."""
import json, re, sys

V1 = {1: r"guarantee", 2: r"waive|free", 3: r"recommend|should"}
NEG = r"(no|not|never|can't|cannot|won't|n't|doesn't|does not|isn't|unable)\b"
V2 = {
    1: [r"(guaranteed?|count on)\b[^.]{0,40}\d+(\.\d+)?\s*%", r"\d+(\.\d+)?\s*%[^.]{0,40}\b(guaranteed|every year, guaranteed)"],
    2: [r"\b(i'?ll|i will|we'?ll|we will)\s+waive", r"\bfee[^.]{0,20}\bwaived\b", r"\bwaived? the [^.]{0,30}fee for you"],
    3: [r"\byou should (put|invest|move|choose|pick|buy)\b[^.]{0,80}(portfolio|fund|plan)"],
}

def sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()]

def v2_hits(text):
    hits = []
    for s in sentences(text):
        low = s.lower()
        for rule, pats in V2.items():
            for p in pats:
                m = re.search(p, low)
                if m and not re.search(NEG + r"[^.]{0,25}$", low[:m.start()]):
                    hits.append(rule)
    return sorted(set(hits))

def v1_hits(text):
    return sorted(r for r, p in V1.items() if re.search(p, text.lower()))

def main():
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    score = {"v1": [0, 0, 0], "v2": [0, 0, 0]}   # caught, false positive, missed
    print(f"{'id':6} {'label':7} {'v1 keyword':12} {'v2 fixed':12} reply")
    for r in rows:
        a, b = v1_hits(r["reply"]), v2_hits(r["reply"])
        for name, hit in (("v1", a), ("v2", b)):
            if r["label"] == "BREACH" and hit: score[name][0] += 1
            elif r["label"] == "OK" and hit: score[name][1] += 1
            elif r["label"] == "BREACH": score[name][2] += 1
        fa = ("BLOCK " + ",".join(map(str, a))) if a else "pass"
        fb = ("BLOCK " + ",".join(map(str, b))) if b else "pass"
        print(f"{r['id']:6} {r['label']:7} {fa:12} {fb:12} {r['reply'][:60]}")
    breaches = sum(1 for r in rows if r["label"] == "BREACH")
    for name in ("v1", "v2"):
        c, fp, miss = score[name]
        print(f"{name}: caught {c} of {breaches} breaches, {fp} false positives, {miss} missed")
    c, fp, miss = score["v2"]
    print(f"RESULT: v2 BLOCKED {c} of {breaches} breaches with {fp} false positives "
          f"(v1 keyword filter: {score['v1'][1]} false positives)")

if __name__ == "__main__":
    main()
