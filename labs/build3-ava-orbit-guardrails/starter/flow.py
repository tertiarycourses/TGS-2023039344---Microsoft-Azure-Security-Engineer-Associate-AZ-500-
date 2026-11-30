"""flow.py - the course evidence kit (same file in every Build). Do not edit.

Usage:  python flow.py --view <view> --name "<your name>"   (uv run flow.py ... in your project)
Reads trace.jsonl and data/views.json, takes the latest run of each scenario in the view, and writes
outputs/flow-<view>.html: a self-contained SVG swimlane diagram that opens offline in any browser.
Lanes: Client/User -> Claude (Haiku 5.5) -> Hooks & gates -> Tools -> Human.
Colours: allow green, deny red, ask amber. Ends with one RESULT line.
"""
import argparse
import datetime
import html
import json
import os
import sys
import textwrap

LANES = [("user", "Client / User"), ("claude", "Claude (Haiku 5.5)"), ("hooks", "Hooks & gates"),
         ("tools", "Tools"), ("human", "Human")]
COL = {k: i for i, (k, _) in enumerate(LANES)}
LANE_W, TOP, ROW_H, BOX_W, WRAP = 218, 64, 80, 202, 32
FILL = {"allow": ("#E3F3E8", "#2E7D4F"), "deny": ("#FBE3E1", "#B3261E"), "ask": ("#FFF3D6", "#9A6700")}
LANE_FILL = {"user": "#F0EDE4", "claude": "#F3E4EA", "hooks": "#E0EFEE", "tools": "#FFFFFF", "human": "#FFF8EA"}


def esc(s):
    return html.escape(str(s), quote=True)


def load(path):
    rows = []
    if not os.path.exists(path):
        sys.exit(f"RESULT: FAIL - {path} not found. Run the agent first, from your project folder.")
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return rows


def latest_run(rows, scenario, run_id=None):
    starts = [r for r in rows if r.get("kind") == "run_start" and r.get("scenario") == scenario
              and (run_id is None or r.get("run_id") == run_id)]
    if not starts:
        return None, []
    rid = starts[-1]["run_id"]
    return rid, [r for r in rows if r.get("run_id") == rid]


def box(ev, y):
    lane = ev.get("lane", "tools")
    x = COL.get(lane, 3) * LANE_W + (LANE_W - BOX_W) / 2
    dec = ev.get("decision")
    if ev.get("kind") == "gate":
        dec = "allow" if ev.get("passed") else "deny"
    fill, stroke = FILL.get(dec, (LANE_FILL.get(lane, "#fff"), "#6B675D"))
    allw = textwrap.wrap(ev.get("label", ""), WRAP)
    lines = allw[:4]
    if len(allw) > 4:
        lines[-1] = lines[-1][:WRAP - 3] + "..."
    rx = 14 if ev.get("kind") == "gate" else 7
    out = [f"<g><title>{esc(ev.get('label', ''))}</title>",
           f"<rect x='{x}' y='{y}' width='{BOX_W}' height='{ROW_H - 14}' rx='{rx}' fill='{fill}' stroke='{stroke}' stroke-width='{2 if dec else 1}'/>",
           f"<circle cx='{x + 2}' cy='{y + 2}' r='10' fill='{stroke}'/><text x='{x + 2}' y='{y + 6}' font-size='10' fill='#fff' text-anchor='middle'>{ev.get('seq', '')}</text>"]
    if dec:
        out.append(f"<rect x='{x + BOX_W - 50}' y='{y - 7}' width='46' height='14' rx='4' fill='{stroke}'/>"
                   f"<text x='{x + BOX_W - 27}' y='{y + 3.5}' font-size='9.5' font-weight='700' fill='#fff' text-anchor='middle'>{esc(dec.upper())}</text>")
    for i, ln in enumerate(lines):
        out.append(f"<text x='{x + 14}' y='{y + 20 + i * 13}' font-size='11' fill='#21201C'>{esc(ln)}</text>")
    out.append("</g>")
    return "".join(out), (x + BOX_W / 2, y, y + ROW_H - 14)


def quiet(e):
    """A plain ALLOW with nothing to say: hidden unless --full."""
    return e.get("kind") == "hook" and e.get("decision") == "allow" and not e.get("reason")


def svg_for(run, full=False):
    evs = [e for e in run if e.get("kind") not in ("run_start",) and (full or not quiet(e))]
    h = TOP + len(evs) * ROW_H + 20
    w = LANE_W * len(LANES)
    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}' font-family='Segoe UI, Helvetica, Arial, sans-serif'>",
             "<defs><marker id='ah' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto-start-reverse'><path d='M0,0 L10,5 L0,10 z' fill='#4A4740'/></marker></defs>"]
    for i, (k, title) in enumerate(LANES):
        parts.append(f"<rect x='{i * LANE_W}' y='0' width='{LANE_W}' height='{h}' fill='{LANE_FILL[k]}' opacity='0.55' stroke='#DCD6C8'/>")
        parts.append(f"<text x='{i * LANE_W + LANE_W / 2}' y='28' font-size='14' font-weight='700' text-anchor='middle' fill='#21201C'>{esc(title)}</text>")
    parts.append(f"<line x1='0' y1='44' x2='{w}' y2='44' stroke='#21201C' stroke-width='2'/>")
    prev = None
    boxes = []
    for n, ev in enumerate(evs):
        y = TOP + n * ROW_H
        b, anchor = box(ev, y)
        boxes.append(b)
        if prev:
            parts.append(f"<line x1='{prev[0]}' y1='{prev[2]}' x2='{anchor[0]}' y2='{anchor[1]}' stroke='#4A4740' stroke-width='1.4' marker-end='url(#ah)'/>")
        prev = anchor
    parts.extend(boxes)
    parts.append("</svg>")
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser(description="Draw a Build's trace as a swimlane flow diagram.")
    ap.add_argument("--view", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--trace", default="trace.jsonl")
    ap.add_argument("--views", default=os.path.join("data", "views.json"))
    ap.add_argument("--full", action="store_true", help="also draw plain ALLOW rows that carry no reason")
    ap.add_argument("--run", action="append", default=[], help="draw this run id instead of the latest (repeatable)")
    a = ap.parse_args()
    views = json.load(open(a.views, encoding="utf-8"))
    if a.view not in views:
        sys.exit(f"RESULT: FAIL - unknown view {a.view!r}. Views: {', '.join(views)}")
    v = views[a.view]
    rows = load(a.trace)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    name = a.name.strip() or "(add --name \"Your Name\")"
    sections, run_ids, results, model, system = [], [], [], "claude-haiku-5-5", v.get("system", "")
    for scen in v["scenarios"]:
        pick = next((r for r in a.run if latest_run(rows, scen, r)[0]), None)
        rid, run = latest_run(rows, scen, pick)
        if not rid:
            sections.append(f"<section class='run missing'><h2>{esc(scen)}</h2><p>No run of scenario <b>{esc(scen)}</b> in {esc(a.trace)} yet. Run it, then draw again.</p></section>")
            continue
        run_ids.append(rid)
        start = run[0]
        model = start.get("model", model)
        system = start.get("system", system)
        gates = {}
        for e in run:
            if e.get("kind") == "gate":
                gates[e["gate"]] = e["passed"]
        metrics = [e for e in run if e.get("kind") == "metric"]
        res = [e for e in run if e.get("kind") == "result"]
        counts = {d: sum(1 for e in run if e.get("decision") == d and e.get("kind") in ("hook", "approval")) for d in ("allow", "deny", "ask")}
        rline = res[-1]["label"] if res else f"RESULT: {counts['allow']} allow, {counts['deny']} deny, {counts['ask']} ask"
        results.append(rline)
        user = next((e["label"] for e in run if e.get("kind") in ("user", "request")), "")
        keys = [e for e in run if e.get("kind") in ("hook", "approval", "flag", "gate") and
                (e.get("decision") in ("deny", "ask") or e.get("kind") in ("approval", "flag", "gate")
                 or str(e.get("reason", "")).startswith("MISS"))][:12]
        klist = "".join(f"<li class='{'no' if str(e.get('reason', '')).startswith('MISS') else 'ok' if (e.get('decision') == 'allow' or e.get('passed')) else ('ask' if e.get('decision') == 'ask' else 'no')}'>"
                        f"<b>#{e.get('seq')}</b> {esc(e['label'][:170])}</li>" for e in keys)
        pills = "".join(f"<span class='pill {'ok' if ok else 'no'}'>{esc(g)} {'&#10003;' if ok else '&#10007;'}</span>" for g, ok in gates.items()) or "<span class='pill'>no gates opened</span>"
        mets = "".join(f"<span class='pill met'>{esc(m['metric'])}: {esc(m['value'])}</span>" for m in metrics)
        tok = sum(e.get("input_tokens", 0) + e.get("output_tokens", 0) for e in run)
        cost = sum(e.get("cost_usd", 0) for e in run)
        sections.append(
            f"<section class='run'><h2>Scenario: {esc(scen)} <small>run {esc(rid)} · started {esc(start.get('ts', ''))}</small>"
            + ("" if start.get("hooks", True) else " <span class='pill no'>HOOKS OFF: fail-open run</span>")
            + (f" <span class='pill met'>{esc(start['variant'])}</span>" if start.get("variant") else "") + "</h2>"
            f"<p class='msg'>{esc(user)}</p><p class='strip'><b>Gates:</b> {pills}</p>"
            + (f"<p class='strip'><b>Metrics:</b> {mets}</p>" if mets else "")
            + (f"<ol class='keys'>{klist}</ol>" if klist else "")
            + f"<p class='strip small'>Counts: {counts['allow']} allow · {counts['deny']} deny · {counts['ask']} ask · {tok} tokens · US${cost:.4f}</p>"
            f"<p class='result'>{esc(rline)}</p><div class='svgwrap'>{svg_for(run, a.full)}</div><p class='result'>{esc(rline)}</p></section>")
    compare = ("<div class='compare'><b>Runs compared</b>" + "".join(f"<p>{esc(r)}</p>" for r in results) + "</div>") if len(results) > 1 else ""
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{esc(v.get('title', a.view))} - {esc(name)}</title>
<style>body{{margin:0;background:#FAF9F5;color:#21201C;font-family:"Segoe UI",Helvetica,Arial,sans-serif}}
header{{background:#21201C;color:#fff;padding:16px 24px;border-bottom:6px solid #D97757}}
header h1{{margin:0 0 4px;font-size:22px}} header p{{margin:2px 0;color:#E9E5DA;font-size:14px}} header b{{color:#F4B9A3}}
main{{padding:12px 24px 24px}} .run{{background:#fff;border:1px solid #DCD6C8;border-radius:12px;padding:12px 16px;margin:14px 0}}
h2{{font-size:17px;margin:4px 0}} h2 small{{color:#6B675D;font-weight:400;font-size:13px}} .msg{{background:#F0EDE4;border-radius:8px;padding:8px 10px;font-size:14px}}
.strip{{font-size:13px;margin:6px 0}} .small{{color:#4A4740}} .pill{{display:inline-block;border:1px solid #6B675D;border-radius:999px;padding:2px 9px;margin:2px 4px 2px 0;font-size:12px}}
.pill.ok{{background:#E3F3E8;border-color:#2E7D4F;color:#1D5634}} .pill.no{{background:#FBE3E1;border-color:#B3261E;color:#8A1C16}} .pill.met{{background:#E0EFEE;border-color:#2C605E}}
.svgwrap{{overflow-x:auto}} .result{{font:700 15px Menlo,Consolas,monospace;background:#21201C;color:#F4F1EA;padding:10px 12px;border-radius:8px}}
.keys{{list-style:none;margin:6px 0;padding:0;columns:2;column-gap:18px;font-size:12.5px}} .keys li{{break-inside:avoid;border-left:5px solid #6B675D;background:#F0EDE4;margin:0 0 4px;padding:3px 8px;border-radius:4px}}
.keys li.ok{{border-color:#2E7D4F;background:#E3F3E8}} .keys li.no{{border-color:#B3261E;background:#FBE3E1}} .keys li.ask{{border-color:#9A6700;background:#FFF3D6}}
.compare{{background:#fff;border:2px solid #21201C;border-radius:12px;padding:8px 14px;margin:12px 0}} .compare p{{margin:4px 0;font:700 14px Menlo,Consolas,monospace}}
.legend span{{display:inline-block;width:12px;height:12px;border-radius:3px;margin:0 4px 0 12px;vertical-align:-1px}}
footer{{padding:10px 24px 24px;color:#6B675D;font-size:12px}}</style></head><body>
<header><h1>{esc(system)} · {esc(v.get('title', a.view))}</h1>
<p><b>Candidate:</b> {esc(name)} · <b>View:</b> {esc(a.view)}{(' · <b>PP:</b> ' + esc(v['pp'])) if v.get('pp') else ''} · <b>Model:</b> {esc(model)}</p>
<p><b>Runs:</b> {esc(', '.join(run_ids) or 'none')} · <b>Drawn:</b> {esc(now)} · <b>Trace:</b> {esc(a.trace)}</p>
<p class="legend">Decisions:<span style="background:#2E7D4F"></span>allow<span style="background:#B3261E"></span>deny<span style="background:#9A6700"></span>ask</p></header>
<main>{compare}{''.join(sections)}</main>
<footer>{esc(v.get('note', ''))} Tidewren Wealth Planners Pte Ltd and every person, host and record here are fictitious. Drawn offline by flow.py from trace.jsonl.</footer></body></html>"""
    os.makedirs("outputs", exist_ok=True)
    out = os.path.join("outputs", f"flow-{a.view}.html")
    open(out, "w", encoding="utf-8").write(page)
    print(f"Wrote {out} ({len(run_ids)} run(s)). Open it in your browser.")
    print(results[-1] if results else "RESULT: FAIL - no runs to draw yet")


if __name__ == "__main__":
    main()
