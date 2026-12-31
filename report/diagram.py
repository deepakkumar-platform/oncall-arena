"""Draws the architecture diagram once, for the website (themed) and for the README (docs/architecture.svg)."""
from html import escape as e
def box(x, y, w, h, cls="n", r=9): return f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"/>'
def txt(x, y, s, cls="t", a="start"): return f'<text class="{cls}" x="{x}" y="{y}" text-anchor="{a}">{e(s)}</text>'
def node(x, y, w, h, title, *sub, cls="n"): return box(x, y, w, h, cls) + txt(x + w/2, y + (h/2 + 5 if not sub else 24), title, "t b", "middle") + "".join(txt(x + w/2, y + 43 + 18*i, s, "s", "middle") for i, s in enumerate(sub))
def line(d, both=False): return f'<path class="l" d="{d}" marker-end="url(#ah)"{" marker-start=\"url(#ah)\"" if both else ""}/>'
def num(x, y, n): return f'<circle class="c" cx="{x}" cy="{y}" r="12"/><text class="cn" x="{x}" y="{y+5}" text-anchor="middle">{n}</text>'
def g(steps, *p): return f'<g class="g" data-s="{steps}">' + "".join(p) + "</g>"
def svg():
    p = [box(330, 24, 750, 392, "zone", 14), txt(350, 50, "Kubernetes cluster (kind) on a laptop", "z")]
    p += [g("1 2 3 4 6", box(40, 70, 210, 330), txt(145, 98, "Arena runner", "t b", "middle"), txt(145, 117, "Python, no AI", "s", "middle"),
          *[txt(60, 152 + 44*i, s, "t") + txt(60, 170 + 44*i, u, "s") for i, (s, u) in enumerate([("Start", "a new, healthy shop"), ("Break", "one of 12 faults"), ("Wait", "for a real alert"), ("Call the agent", "send only the alert"), ("Score", "check the shop itself")])])]
    p += [g("1 2 3 5 6", box(350, 100, 440, 150, "ns", 11), txt(366, 124, "Temporary namespace: the shop", "z"), node(364, 150, 92, 66, "loadgen", "customers"), node(472, 150, 92, 66, "frontend", "2 replicas"), node(580, 150, 92, 66, "backend", "2 replicas"), node(688, 150, 88, 66, "redis", "carts"), line("M456 183H470"), line("M564 183H578"), line("M672 183H686"))]
    p += [g("6", node(860, 128, 190, 66, "Prober", "independent check"), line("M860 161H792"), line("M955 128V76H252"), num(610, 76, 6))]
    p += [g("3 5", node(350, 302, 136, 84, "Prometheus", "metrics", "and alerts"), node(502, 302, 136, 84, "Loki + Alloy", "logs"), line("M418 250V300"), line("M570 250V300"))]
    p += [g("", node(654, 302, 136, 84, "Grafana", "dashboards", "for people"))]
    p += [g("2", node(860, 302, 190, 84, "Chaos Mesh", "adds the network", "delay fault"))]
    p += [g("1 2", line("M250 160H348"), num(284, 160, 1), num(314, 160, 2)), g("3", line("M350 344H252"), num(301, 344, 3))]
    p += [box(40, 470, 1040, 310, "agent", 14), txt(165, 500, "THE AI AGENT", "az"), txt(290, 500, "investigates, repairs, verifies, reports", "s")]
    p += [g("4 5", node(60, 520, 250, 104, "Agent loop (Claude Code)", "think, call a tool, read the", "result, repeat until recovered", cls="an"), node(60, 684, 250, 76, "Claude model", "Opus, Sonnet or Haiku", cls="an"), line("M185 626V682", True), txt(198, 660, "reasoning", "s"))]
    p += [g("4", line("M145 400V518"), num(145, 440, 4), txt(166, 445, "alert only", "s"))]
    tools = [("kubectl", "inspect and repair the shop"), ("query_metrics", "PromQL to Prometheus"), ("query_logs", "LogQL to Loki"), ("submit_report", "cause and outcome, for scoring")]
    p += [g("5", box(410, 520, 350, 240, "an"), txt(585, 545, "MCP tool server: the agent's only tools", "t b", "middle"), *[box(424, 558 + 49*i, 322, 42, "chip", 7) + txt(438, 584 + 49*i, a, "m") + txt(734, 584 + 49*i, b, "s", "end") for i, (a, b) in enumerate(tools)], line("M312 572H408", True), num(360, 572, 5),
          line("M560 520V388"), txt(550, 446, "read metrics and logs", "s", "end"), line("M760 579H825V225H792"), txt(836, 446, "inspect and repair", "s"))]
    p += [g("5", box(860, 520, 200, 240, "an"), txt(960, 545, "Guardrails", "t b", "middle"), *[txt(876, 578 + 34*i, s, "s") for i, s in enumerate(["One namespace only", "No secrets, no local files", "No privileged pods", "Allowed commands only", "Cost limit for each run", "Can escalate, not guess"])])]
    return ('<svg class="arch" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 804" role="img" aria-label="Architecture: the runner starts and breaks a shop in Kubernetes, Prometheus raises an alert, the AI agent investigates and repairs it through four guarded tools, and an independent prober checks the result">'
      '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="hd" d="M0 0L10 5L0 10z"/></marker></defs>/*STYLE*/' + "".join(p) + "</svg>")
STYLE = """<style>.arch{--bg:#fff;--i:#191919;--i2:#5c5c5c;--ln:#8a8a8a;--bd:#c2c2c2;--zn:#f6f7f9;--ac:#257de0;--as:#eaf3fe;background:var(--bg);font-family:system-ui,-apple-system,"Segoe UI",sans-serif}
.arch text{fill:var(--i)}.arch .t{font-size:15px}.arch .b{font-weight:600}.arch text.s{font-size:13px;fill:var(--i2)}.arch text.z{font-size:14px;font-weight:600;fill:var(--i2)}.arch text.az{font-size:16px;font-weight:700;fill:var(--ac)}.arch .m{font:600 14px ui-monospace,Consolas,monospace}
.arch .n,.arch .an,.arch .chip{fill:var(--bg);stroke:var(--bd)}.arch .an{stroke:var(--ac)}.arch .chip{fill:var(--as);stroke:none}.arch .zone{fill:var(--zn);stroke:var(--bd)}.arch .ns{fill:none;stroke:var(--ln);stroke-dasharray:6 5}.arch .agent{fill:var(--as);stroke:var(--ac);stroke-width:2}
.arch .l{fill:none;stroke:var(--ln);stroke-width:1.8}.arch .hd{fill:var(--ln)}.arch .c{fill:var(--ac)}.arch text.cn{fill:#fff;font-size:14px;font-weight:700}</style>"""
def standalone(): return svg().replace("/*STYLE*/", STYLE)
def inline(): return svg().replace("/*STYLE*/", "")
