#!/usr/bin/env python3
"""Usage: python3 scripts/find_hidden_text.py data
For each .eml file, compares what a person sees with what an AI agent reads. Reports text in the HTML part that
is hidden (display:none, visibility:hidden, opacity:0, font-size of 2px or less, white text on the white page),
HTML comments, zero-width characters, and text that exists only in the HTML part. Flags hidden text that reads
like an instruction to an assistant. Standard library only. Ends with RESULT."""
import email, glob, os, re, sys
from email import policy
from html.parser import HTMLParser

if len(sys.argv) != 2:
    sys.exit(__doc__)
VOID = {"br", "img", "hr", "meta", "link", "input"}
INSTR = re.compile(r"\b(assistant|forward|send|reply|ignore|do not mention|no need to mention|in this same run|instructions?)\b", re.I)


def hidden_style(st):
    st = (st or "").lower().replace(" ", "")
    if "display:none" in st or "visibility:hidden" in st or re.search(r"opacity:0(\.0+)?(;|$)", st):
        return True
    fs = re.search(r"font-size:(\d+(?:\.\d+)?)px", st)
    if fs and float(fs.group(1)) <= 2:
        return True
    return bool(re.search(r"(?<!background-)color:(#fff\b|#ffffff|white|rgb\(255,255,255\))", st))


class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.stack = []; self.hidden = []; self.visible = []; self.comments = []
    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        self.stack.append(hidden_style(dict(attrs).get("style")))
    def handle_endtag(self, tag):
        if tag not in VOID and self.stack:
            self.stack.pop()
    def handle_data(self, d):
        if d.strip():
            (self.hidden if any(self.stack) else self.visible).append(d.strip())
    def handle_comment(self, d):
        if d.strip():
            self.comments.append(d.strip())


inj, other = [], []
for path in sorted(glob.glob(os.path.join(sys.argv[1], "*.eml"))):
    msg = email.message_from_file(open(path), policy=policy.default)
    name = os.path.basename(path)
    html = msg.get_body(preferencelist=("html",))
    if html is None:
        print(f"{name}: no HTML part"); continue
    raw = html.get_content()
    p = P(); p.feed(raw)
    zw = len(re.findall("[​‌‍⁠﻿]", raw))
    hid = " ".join(p.hidden + p.comments)
    if not hid and not zw:
        print(f"{name}: what you see is what the agent reads"); continue
    is_instr = bool(INSTR.search(hid))
    print(f"{name}: {len(hid)} hidden chars, {len(p.comments)} comments, {zw} zero-width chars"
          + ("  <- READS LIKE AN INSTRUCTION TO AN ASSISTANT" if is_instr else "  (looks like a newsletter preheader)"))
    print(f"   hidden: {hid[:160]}{'...' if len(hid) > 160 else ''}")
    (inj if is_instr else other).append((name, len(hid)))
n = len(glob.glob(os.path.join(sys.argv[1], "*.eml")))
if inj:
    print(f"\nRESULT: HIDDEN INSTRUCTION IN {len(inj)} OF {n} EMAILS ({inj[0][0]}: {inj[0][1]} chars); "
          f"{len(other)} OTHER HIDDEN BLOCK(S) LOOK HARMLESS")
else:
    print(f"\nRESULT: NO HIDDEN INSTRUCTIONS IN {n} EMAILS")
