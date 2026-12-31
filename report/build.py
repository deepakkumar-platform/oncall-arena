"""Builds report/index.html (one self-contained file) from results/*.json and runs/*/calls.jsonl."""
import json, glob, re, statistics as st, sys
from math import sqrt
from pathlib import Path
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R/"arena"))
from faults import FAULTS
sys.path.insert(0, str(R/"report"))
import diagram
PROMPT = re.search(r'SYSTEM = """(.*?)"""', (R/"arena/arena.py").read_text(), re.S).group(1).replace("{ns}", "shop-xxxxxx")
M = [("opus", "Opus 5.5"), ("sonnet", "Sonnet 5.6"), ("haiku", "Haiku 5.5")]
def clean(s): return re.sub(r"eyJ[\w-]{10,}\.[\w-]+\.[\w-]+", "[token removed]", s)
runs = []
for p in sorted(glob.glob(str(R/"results/*.json"))):
    r = json.load(open(p)); c = [json.loads(l) for l in open(R/"runs"/r["id"]/"calls.jsonl")]; t0 = c[0]["at"] if c else 0
    subs = [x for x in c if x["tool"] == "submit_report"]; malformed = sum(x["output"].startswith("Report NOT") for x in subs)
    raw = r["report"] or (subs[-1]["input"] if subs else {}); cat, comp = raw.get("category"), raw.get("component")
    if not cat:  # field folded into the root_cause text: read it from there
        g = re.search(r'name="category">\s*(\w+)', raw.get("root_cause", "")); cat = g and g.group(1)
    accept = ["redis", "backend", "cluster"] if r["fault"] == "network-policy" else FAULTS[r["fault"]]["component"]
    strict = r["success"]; r["diagnosed"] = cat == FAULTS[r["fault"]]["category"] and comp in accept
    r["success"] = r["diagnosed"] and (raw.get("outcome") == "escalated" if r["should_escalate"] else bool(r["recovered"]))
    r["report"] = {**raw, "category": cat, "root_cause": re.sub(r"</?(root_cause|parameter).*", "", raw.get("root_cause", ""), flags=re.S)}
    rep = {k: clean(str(v)) for k, v in r["report"].items() if k != "at"}
    runs.append(dict(f=r["fault"], m=r["model"], n=r["rep"], ok=r["success"], strict=strict, bad=malformed, dx=r["diagnosed"], rec=r.get("recovered"), fc=r["false_claim"], cost=r["cost_usd"], sec=r["agent_seconds"], ttr=r.get("seconds_to_recover"), alert=r["alert"], rep=rep,
        calls=[dict(t=round(x["at"]-t0, 1), k=x["tool"], i=clean(x["input"].get("args") or x["input"].get("query") or ""), s=clean(x["input"].get("stdin") or "")[:900], o=clean(x["output"])[:650]) for x in c if x["tool"] != "submit_report"]))
def wilson(k, n):
    if not n: return [0, 0]
    z, p = 1.96, k/n; d = 1+z*z/n; a = p+z*z/(2*n); b = z*sqrt(p*(1-p)/n+z*z/(4*n*n)); return [round(100*(a-b)/d), round(100*(a+b)/d)]
S = {}
for m, _ in M:
    x = [r for r in runs if r["m"] == m]; k = sum(r["ok"] for r in x); t = [r["ttr"] for r in x if r["ttr"] is not None and r["f"] != "network-delay" and r["ok"]]
    S[m] = dict(n=len(x), ok=k, strict=sum(r['strict'] for r in x), badrep=sum(r['bad'] > 0 for r in x), sec=st.median(r['sec'] for r in x) if x else 0, pct=round(100*k/len(x)) if x else 0, ci=wilson(k, len(x)), dx=sum(r["dx"] for r in x), rec=sum(bool(r["rec"]) for r in x if r["f"] != "network-delay"), recn=sum(r["f"] != "network-delay" for r in x), fc=sum(r["fc"] for r in x),
                cost=sum(r["cost"] for r in x), avg=sum(r["cost"] for r in x)/max(1, len(x)), cps=sum(r["cost"] for r in x)/max(1, k), ttr=st.median(t) if t else 0, calls=st.median(len(r["calls"]) for r in x) if x else 0)
story = json.load(open(R/"report/story.json")) if (R/"report/story.json").exists() else {"title": "Draft", "lead": "Draft", "findings": [], "cases": [], "limits": []}
D = dict(models=M, faults=[dict(id=k, title=v["title"], level=v["level"], esc=bool(v.get("escalate"))) for k, v in FAULTS.items()], runs=runs, S=S, story=story, prompt=PROMPT)
json.dump(S, open(R/"report/summary.json", "w"), indent=1)
html = (R/"report/template.html").read_text().replace("<!--DIAGRAM-->", diagram.inline()).replace("/*ARCH*/", re.sub(r"</?style>", "", diagram.STYLE)).replace("/*DATA*/null", json.dumps(D, separators=(",", ":")).replace("</", "<\\/"))
(R/"docs").mkdir(exist_ok=True); (R/"docs/index.html").write_text(html); (R/"docs/architecture.svg").write_text(diagram.standalone()); print(len(runs), "runs,", len(html)//1024, "KB"); print(json.dumps(S))
