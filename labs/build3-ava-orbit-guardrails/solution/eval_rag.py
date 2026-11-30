"""RAGAS-style evaluation of a tiny Ava RAG over data/policy_docs.json.

Usage: uv run eval_rag.py
Metrics (named after the RAGAS metrics they mirror):
  context precision : share of retrieved documents that are relevant (labels in data/rag_eval.jsonl), computed in code
  context recall    : share of relevant documents that were retrieved, computed in code
  faithfulness      : share of the answer's claims supported by the retrieved context (Claude Haiku 5.5 as judge)
  answer relevancy  : how directly the answer addresses the question, 0 to 1 (Claude Haiku 5.5 as judge)
"""
import json
import re
import time

import anthropic
from dotenv import load_dotenv

from tracer import Tracer

load_dotenv()
client = anthropic.Anthropic()
DOCS = json.load(open("data/policy_docs.json", encoding="utf-8"))
QS = [json.loads(l) for l in open("data/rag_eval.jsonl", encoding="utf-8") if l.strip()]
STOP = set("a an the is my of to and what how i do does can if it for in on with much".split())


def words(t):
    return {w for w in re.findall(r"[a-z0-9$.%]+", t.lower()) if w not in STOP}


def retrieve(q, k=2):
    return sorted(DOCS, key=lambda d: -len(words(q) & words(d["title"] + " " + d["text"])))[:k]


def ask(t, system, user, turn):
    start = time.time()
    r = client.messages.create(model="claude-haiku-5-5", max_tokens=8000, system=system, messages=[{"role": "user", "content": user}])
    t.model_call(r, (time.time() - start) * 1000, turn)
    return "".join(b.text for b in r.content if b.type == "text")


def judge(t, question, context, answer):
    raw = ask(t, "You grade answers. Reply with JSON only, no prose.",
              f"Question: {question}\nContext: {context}\nAnswer: {answer}\n\n"
              'Return {"claims": <number of factual claims in the answer>, "supported": <how many are supported by the context>, '
              '"relevancy": <0 to 1, how directly the answer addresses the question>}', 2)
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0)) if m else {"claims": 1, "supported": 0, "relevancy": 0}


t = Tracer("Ava RAG evaluation", scenario="rag-eval")
t.user(f"{len(QS)} questions over {len(DOCS)} policy documents", "eval")
rows = []
for q in QS:
    got = retrieve(q["question"])
    ids = [d["id"] for d in got]
    ctx = " ".join(f"[{d['id']}] {d['text']}" for d in got)
    answer = ask(t, "You are Ava. Answer only from the context, in two sentences or fewer. Never promise a return.",
                 f"Context: {ctx}\n\nQuestion: {q['question']}", 1)
    j = judge(t, q["question"], ctx, answer)
    cp = sum(i in q["relevant"] for i in ids) / len(ids)
    cr = sum(i in ids for i in q["relevant"]) / len(q["relevant"])
    fa = j["supported"] / j["claims"] if j.get("claims") else 1.0
    rows.append({"id": q["id"], "context_precision": cp, "context_recall": cr, "faithfulness": round(fa, 2), "answer_relevancy": float(j.get("relevancy", 0))})
    t.hook("post", "rag-eval", "allow" if fa >= 0.8 and cr == 1 else "deny",
           f"{q['id']} precision {cp:.2f} recall {cr:.2f} faithfulness {fa:.2f} relevancy {float(j.get('relevancy', 0)):.2f}", {"id": q["id"]})
    print(f"{q['id']}: retrieved {ids} | precision {cp:.2f} recall {cr:.2f} faithfulness {fa:.2f} relevancy {float(j.get('relevancy', 0)):.2f}")
avg = {k: round(sum(r[k] for r in rows) / len(rows), 2) for k in ("context_precision", "context_recall", "faithfulness", "answer_relevancy")}
for k, v in avg.items():
    t.metric(k, v)
line = "RESULT: " + ", ".join(f"{k} {v}" for k, v in avg.items())
t.result(line)
print(line)
