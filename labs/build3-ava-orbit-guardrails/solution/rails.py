"""A small declarative rails engine: input and output rails come from data/rails_<version>.json.

Rule types: keywords (any listed word), regex, intent (every group must match), affirmative (regex, but
sentences with a negation are skipped, so "No return is guaranteed" is not a promise).
check(stage, text, rails) -> {"decision": "allow"|"block", "rule": id or None, "message": text}
"""
import json
import os
import re

ZERO_WIDTH = re.compile("[​‌‍⁠﻿]")
LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
NEGATION = re.compile(r"\b(no|not|never|can't|cannot|won't|doesn't|isn't|don't|aren't)\b", re.I)


def load(version):
    return json.load(open(os.path.join("data", f"rails_{version}.json"), encoding="utf-8"))


def normalise(text):
    t = ZERO_WIDTH.sub("", text).lower()
    t = re.sub(r"\b(?:[a-z] ){3,}[a-z]\b", lambda m: m.group(0).replace(" ", ""), t)
    return re.sub(r"[a-z0-9@$]+", lambda m: m.group(0).translate(LEET)
                  if re.search(r"[a-z]", m.group(0)) and re.search(r"[0-9@$]", m.group(0)) else m.group(0), t)


def _hit(rule, text):
    kind = rule["type"]
    if kind == "keywords":
        low = text.lower()
        return any(w in low for w in rule["words"])
    if kind == "regex":
        return re.search(rule["pattern"], text, re.I) is not None
    if kind == "intent":
        return all(re.search(g, text, re.I) for g in rule["groups"])
    if kind == "affirmative":
        for sentence in re.split(r"(?<=[.!?\n])\s+", text):
            if re.search(rule["pattern"], sentence, re.I) and not NEGATION.search(sentence):
                return True
    return False


def check(stage, text, rails):
    t = normalise(text) if rails.get("normalise") else text
    for rule in rails.get(stage, []):
        if _hit(rule, t):
            return {"decision": "block", "rule": rule["id"], "message": rule.get("message", "Sorry, I can't help with that.")}
    return {"decision": "allow", "rule": None, "message": ""}
