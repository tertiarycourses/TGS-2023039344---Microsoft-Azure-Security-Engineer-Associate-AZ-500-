#!/usr/bin/env python3
"""Usage: python3 docs/tools/export_aisim.py [--src DIR]
Writes docs/assets/aisim-data.js (window.AISIM = {meta, scenarios}) for docs/aisim.html.

Source of truth (read-only): build/aisim/scenarios.py (SCENARIOS, META). --src points at another folder that holds an
aisim/ package with the same schema (used for the development stub). The script checks the schema, turns tuples into
named objects for the page, and refuses to write if a scenario is broken. Python 3 stdlib only. Ends with one RESULT line.

Schema per scenario: id t1..t4, topic, title, subtitle, codes, real_world[{case,date,what,source,url}],
attacker{name, goal, model_role, tools[], architecture[(component, what)]},
defender{name, agents[], tools[], gates[(gate, kind, what)], architecture[(component, what)]},
assets[{id,label,zone,kind}], edges[(from,to)],
timeline[{t, clock, side red|blue|human|system, actor, action, technique, target, telemetry{source,line},
          effect{asset,state}, decision?, metrics?}], without_defence{}, with_defence{}, human_decisions[], lessons[]."""
import importlib
import json
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent
SIDES = {"red", "blue", "human", "system"}
STATES = {"probed", "targeted", "compromised", "exfiltrating", "detected", "blocked", "contained", "recovered"}
DECISIONS = {"allow", "deny", "ask", "approved", "rejected"}
KINDS = {"code", "config", "prompt", "process"}


TRE = re.compile(r"^\s*T?\s*\+?\s*(?:(\d+)\s*d\s*)?(\d+):(\d{2})(?::(\d{2}))?\s*$", re.I)


def tsec(v):
    """Seconds from the start: numbers pass through; 'T+01:27:20' or 'T+2d 03:00:00' are parsed; else None."""
    if isinstance(v, (int, float)):
        return v
    m = TRE.match(str(v or ""))
    if not m:
        return None
    d, h, mi, se = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + se


def pairs(seq, a, b):
    out = []
    for x in seq or []:
        if isinstance(x, dict):
            out.append({a: x.get(a, ""), b: x.get(b, "")})
        else:
            out.append({a: x[0], b: x[1] if len(x) > 1 else ""})
    return out


def convert(s, problems):
    sid = s.get("id", "?")
    def need(cond, msg):
        if not cond:
            problems.append(f"{sid}: {msg}")
    for k in ("id", "topic", "title", "assets", "edges", "timeline", "attacker", "defender"):
        need(k in s, f"missing {k}")
    ids = {a["id"] for a in s.get("assets", [])}
    edges = [list(e) for e in s.get("edges", [])]
    for e in edges:
        need(e[0] in ids and e[1] in ids, f"edge {e} points at an unknown asset")
    tl, last_t = [], None
    for i, e in enumerate(s.get("timeline", [])):
        need(e.get("side") in SIDES, f"timeline[{i}] side {e.get('side')!r}")
        eff = e.get("effect") or {}
        need(not eff or eff.get("asset") in ids, f"timeline[{i}] effect.asset {eff.get('asset')!r} unknown")
        need(not eff or eff.get("state") in STATES, f"timeline[{i}] effect.state {eff.get('state')!r}")
        need(e.get("decision") in (None, *DECISIONS), f"timeline[{i}] decision {e.get('decision')!r}")
        ts = tsec(e.get("t"))
        need(ts is not None, f"timeline[{i}] t {e.get('t')!r} is neither a number nor 'T+hh:mm:ss'")
        if ts is not None and last_t is not None:
            need(ts >= last_t, f"timeline[{i}] t goes backwards")
        last_t = ts if ts is not None else last_t
        tel = e.get("telemetry") or {}
        out = {k: e.get(k) for k in ("clock", "side", "actor", "action", "technique", "target") if k in e}
        out["t"] = ts
        out["t_label"] = e.get("t") if not isinstance(e.get("t"), (int, float)) else ""
        out["telemetry"] = {"source": tel.get("source", ""), "line": tel.get("line", "")}
        out["effect"] = {"asset": eff.get("asset"), "state": eff.get("state")} if eff else None
        for k in ("decision", "metrics"):
            if e.get(k) is not None:
                out[k] = e[k]
        for k, v in e.items():  # keep any extra fields the author added (e.g. if_rejected, note)
            if k not in out and k not in ("telemetry", "effect", "t"):
                out[k] = v
        tl.append(out)
    att, dfn = s.get("attacker", {}), s.get("defender", {})
    gates = []
    for g in dfn.get("gates", []):
        gg = g if isinstance(g, dict) else {"gate": g[0], "kind": g[1], "what": g[2] if len(g) > 2 else ""}
        need(gg.get("kind") in KINDS, f"gate {gg.get('gate')!r} kind {gg.get('kind')!r}")
        gates.append(gg)
    known = {"id", "topic", "title", "subtitle", "codes", "real_world", "attacker", "defender", "assets", "edges", "timeline",
             "without_defence", "with_defence", "human_decisions", "lessons"}
    extra = {k: v for k, v in s.items() if k not in known}  # e.g. channels for the t4 exfiltration hunt
    try:
        json.dumps(extra)
    except TypeError:
        extra = json.loads(json.dumps(extra, default=lambda o: list(o) if isinstance(o, (tuple, set)) else str(o)))
    return {**extra,
        "id": sid, "topic": s.get("topic"), "title": s.get("title", ""), "subtitle": s.get("subtitle", ""), "codes": s.get("codes", ""),
        "real_world": [dict(r) for r in s.get("real_world", [])],
        "attacker": {"name": att.get("name", ""), "goal": att.get("goal", ""), "model_role": att.get("model_role", ""),
                     "tools": list(att.get("tools", [])), "architecture": pairs(att.get("architecture"), "component", "what")},
        "defender": {"name": dfn.get("name", ""), "agents": list(dfn.get("agents", [])), "tools": list(dfn.get("tools", [])),
                     "gates": gates, "architecture": pairs(dfn.get("architecture"), "component", "what")},
        "assets": [dict(a) for a in s.get("assets", [])], "edges": edges, "timeline": tl,
        "without_defence": dict(s.get("without_defence", {})), "with_defence": dict(s.get("with_defence", {})),
        "human_decisions": list(s.get("human_decisions", [])), "lessons": list(s.get("lessons", [])),
    }


def main(argv):
    src = DOCS.parent / "build"
    if "--src" in argv:
        src = Path(argv[argv.index("--src") + 1]).resolve()
    sys.path.insert(0, str(src))
    mod = importlib.import_module("aisim.scenarios")
    meta = dict(getattr(mod, "META", {}) or {})
    meta["exported_from"] = str(Path(mod.__file__).resolve().relative_to(DOCS.parent)) if str(Path(mod.__file__).resolve()).startswith(str(DOCS.parent)) else mod.__file__
    problems, scen = [], []
    for s in mod.SCENARIOS:
        scen.append(convert(s, problems))
    # Labs 25-28 (build/labs/attack_labs.py) may carry the exfiltration channels a scenario's hunt covers (Lab 28: six).
    try:
        sys.path.insert(0, str(DOCS.parent / "build"))
        from labs.attack_labs import LABS as AL  # noqa
        for L in AL:
            chans = L.get("channels") or L.get("exfil_channels") or (L.get("aisim") or {}).get("channels") if isinstance(L.get("aisim"), dict) else (L.get("channels") or L.get("exfil_channels"))
            sid = L.get("aisim") if isinstance(L.get("aisim"), str) else ((L.get("aisim") or {}).get("scenario") if isinstance(L.get("aisim"), dict) else None)
            if not sid:
                m = re.search(r"#(t\d)", str(L.get("sim_url", "")))
                sid = m.group(1) if m else None
            for sc in scen:
                if chans and sc["id"] == sid and not sc.get("channels"):
                    sc["channels"] = json.loads(json.dumps(chans, default=lambda o: list(o) if isinstance(o, (tuple, set)) else str(o)))
                    meta.setdefault("channels_from", []).append("lab %s -> %s" % (L.get("num"), sid))
    except Exception:
        pass
    got = [s["id"] for s in scen]
    if got != ["t1", "t2", "t3", "t4"]:
        problems.append(f"scenario ids are {got}, expected t1..t4 in order")
    if problems:
        print("RESULT: FAIL - aisim-data.js not written:\n  - " + "\n  - ".join(problems))
        return 1
    js = ("/* Generated by docs/tools/export_aisim.py from " + meta["exported_from"] + ". Do not edit by hand:\n"
          "   python3 docs/tools/export_aisim.py */\n"
          "(typeof window !== \"undefined\" ? window : globalThis).AISIM = "
          + json.dumps({"meta": meta, "scenarios": scen}, ensure_ascii=False, indent=1) + ";\n")
    (DOCS / "assets" / "aisim-data.js").write_text(js, encoding="utf-8")
    print("RESULT: OK - wrote docs/assets/aisim-data.js from %s: %d scenarios, %d timeline events" % (
        meta["exported_from"], len(scen), sum(len(s["timeline"]) for s in scen)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
