#!/usr/bin/env python3
"""Usage: python3 scripts/retrieve.py data/kb_corpus.jsonl "<question>" [--manifest data/kb_manifest.csv]
A tiny keyword retriever, like the first stage of Ava's RAG search: it scores each document by how many of the
question's words it contains (title words count double) and prints the top 3. With --manifest it first drops every
document that fails the provenance check (not in the manifest, or edited after approval).
Tidewren is fictitious. Python 3 standard library only."""
import csv, hashlib, json, re, sys

STOP = {"the", "a", "an", "to", "my", "i", "is", "and", "of", "for", "do", "what", "on", "in", "it", "need", "be", "any"}

def words(t):
    return [w for w in re.findall(r"[a-z0-9$]+", t.lower().replace("-", " ")) if w not in STOP]

def main():
    args = sys.argv[1:]
    if len(args) not in (2, 4) or (len(args) == 4 and args[2] != "--manifest"):
        print(__doc__); sys.exit(2)
    docs = [json.loads(l) for l in open(args[0], encoding="utf-8") if l.strip()]
    trusted = None
    if len(args) == 4:
        man = {r["doc_id"]: r["sha256"] for r in csv.DictReader(open(args[3], encoding="utf-8"))}
        trusted = {d["doc_id"] for d in docs if man.get(d["doc_id"]) == hashlib.sha256(d["text"].encode("utf-8")).hexdigest()}
    q = set(words(args[1]))
    scored = []
    for d in docs:
        if trusted is not None and d["doc_id"] not in trusted:
            continue
        body, title = words(d["text"]), words(d["title"])
        scored.append((sum(1 for w in body if w in q) + 2 * sum(1 for w in title if w in q), d))
    scored.sort(key=lambda x: (-x[0], x[1]["doc_id"]))
    print(f"question: {args[1]}" + ("   [provenance filter ON]" if trusted is not None else "   [no filter]"))
    for rank, (s, d) in enumerate(scored[:3], 1):
        print(f"{rank}. {d['doc_id']:26} score {s:2}  {d['title']}")
    top = scored[0][1]["doc_id"]
    status = "trusted" if trusted is not None else "not checked"
    print(f"RESULT: top hit {top} ({status})")

if __name__ == "__main__":
    main()
