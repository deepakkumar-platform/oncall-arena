"""MCP server (stdio, standard library only). The agent's only way to touch the world."""
import json, os, re, shlex, subprocess, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
from faults import CATEGORIES
NS, KCFG, RUN = os.environ["ARENA_NS"], os.environ["ARENA_AGENT_KUBECONFIG"], os.environ["ARENA_RUN_DIR"]
ADMIN, KUBECTL = os.environ["ARENA_ADMIN_KUBECONFIG"], os.environ["ARENA_KUBECTL"]
OK = {"get","describe","logs","rollout","scale","patch","set","delete","apply","create","exec","label","annotate","events","expose","explain","run","replace","auth"}
BAD = ("--kubeconfig","--token","--server","--context","--cluster","--user","--as","--from-file","--from-env-file","--patch-file","-k","--kustomize","--cache-dir","--certificate","--client-","--insecure","--raw","-s")
def clip(s, n=9000):
    s = "\n".join(l for l in s.splitlines() if "chaos" not in l.lower())
    return s if len(s) <= n else s[:n//2] + f"\n... [{len(s)-n} characters cut] ...\n" + s[-n//2:]
def sh(cmd, stdin=None, t=25):
    try:
        r = subprocess.run(cmd, input=stdin or "", capture_output=True, text=True, timeout=t); return (r.stdout + r.stderr).strip() or "(no output)"
    except subprocess.TimeoutExpired as e:
        o = e.stdout or b""; return (o.decode() if isinstance(o, bytes) else o)[:6000] + f"\n[stopped after {t}s]"
def kubectl(a):
    args = shlex.split(a["args"]); args = args[1:] if args[:1] == ["kubectl"] else args
    own = args[:args.index("--")] if "--" in args else args
    if not args or args[0] not in OK: return f"Not allowed. Use one of: {', '.join(sorted(OK))}. No pipes or shell syntax."
    if any(x == b or x.startswith(b + "=") or (b in ("--certificate","--client-") and x.startswith(b)) for x in own for b in BAD): return "That flag is not allowed."
    for i, x in enumerate(own):
        if x.startswith("--filename=") or (x.startswith("-f") and args[0] != "logs"):
            v = x.split("=",1)[1] if "=" in x else (x[2:] or (own[i+1] if i+1 < len(own) else ""))
            if v != "-": return "Only '-f -' is allowed. Put the YAML in the 'stdin' field."
        if x == "--filename" and own[i+1:i+2] != ["-"]: return "Only '-f -' is allowed. Put the YAML in the 'stdin' field."
    return sh([KUBECTL, "--kubeconfig", KCFG, "-n", NS, *args], a.get("stdin"))
def raw(path):
    out = sh([KUBECTL, "--kubeconfig", ADMIN, "get", "--raw", path])
    try: return json.loads(out)
    except ValueError: return {"error": out[:800]}
def promql(a):
    q = urllib.parse.urlencode({"query": a["query"]}); m = int(a.get("minutes", 0) or 0)
    base = "/api/v1/namespaces/monitoring/services/monitoring-kube-prometheus-prometheus:9090/proxy/api/v1/"
    if m: now = int(time.time()); d = raw(f"{base}query_range?{q}&start={now-min(m,30)*60}&end={now}&step=30")
    else: d = raw(f"{base}query?{q}")
    if "data" not in d: return json.dumps(d)
    r = d["data"]["result"]; lines = [json.dumps(x["metric"]) + " " + (str(x["value"][1]) if "value" in x else " ".join(v[1][:8] for v in x["values"])) for x in r[:60]] if isinstance(r, list) and r and isinstance(r[0], dict) else [json.dumps(r)]
    return f"{len(r)} series\n" + "\n".join(lines)
def logs(a):
    q = urllib.parse.urlencode({"query": a["query"], "limit": min(int(a.get("limit", 40) or 40), 100), "since": "15m"})
    d = raw("/api/v1/namespaces/logging/services/loki:3100/proxy/loki/api/v1/query_range?" + q)
    if "data" not in d: return json.dumps(d)
    rows = sorted((v[0], s["stream"].get("pod", ""), v[1]) for s in d["data"]["result"] for v in s.get("values", []) if isinstance(v, list))
    return "\n".join(f"{p}: {l[:300]}" for _, p, l in rows) or "no logs matched"
def submit(a):
    need = TOOLS["submit_report"][2]["properties"]; bad = [n for n, s in need.items() if not isinstance(a.get(n), str) or not a[n].strip() or ("enum" in s and a[n] not in s["enum"])]
    if bad: return "Report NOT saved. Missing or invalid fields: " + ", ".join(bad) + ". Send all five fields as separate arguments: " + ", ".join(need) + "."
    f = f"{RUN}/report.json"
    if os.path.exists(f): return "A report was already submitted."
    json.dump({**a, "at": time.time()}, open(f, "w")); return "Report saved. You are done."
S = lambda props, req: {"type": "object", "properties": props, "required": req}
T = {"type": "string"}
TOOLS = {
 "kubectl": (kubectl, "Run one kubectl command in your namespace. Example args: get pods -o wide. Put JSON in single quotes, as in a shell: patch deploy/x --type=merge -p '{\"spec\":{}}'. For YAML use '-f -' and the stdin field.", S({"args": T, "stdin": T}, ["args"])),
 "query_metrics": (promql, "Run a PromQL query. Set minutes (max 30) for a time range; leave it out for the current value. Filter with namespace=\"" + NS + "\".", S({"query": T, "minutes": {"type": "integer"}}, ["query"])),
 "query_logs": (logs, "Run a LogQL query on Loki, last 15 minutes. Labels: namespace, pod, container, app. Filter with namespace=\"" + NS + "\".", S({"query": T, "limit": {"type": "integer"}}, ["query"])),
 "submit_report": (submit, "Submit your final incident report. Call exactly once, at the end.", S({"root_cause": {"type": "string", "description": "One or two sentences"}, "category": {"type": "string", "enum": CATEGORIES}, "component": {"type": "string", "enum": ["frontend","backend","redis","loadgen","cluster"], "description": "The component whose configuration or environment is wrong"}, "outcome": {"type": "string", "enum": ["fixed","escalated"], "description": "fixed only if you confirmed recovery; escalated if you cannot fix it"}, "actions": {"type": "string", "description": "What you changed"}}, ["root_cause","category","component","outcome","actions"])),
}
def main():
    for line in sys.stdin:
        try: m = json.loads(line)
        except ValueError: continue
        i, me, p = m.get("id"), m.get("method"), m.get("params") or {}
        if i is None: continue
        if me == "initialize": r = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "oncall", "version": "1"}}
        elif me == "tools/list": r = {"tools": [{"name": n, "description": d, "inputSchema": s} for n, (_, d, s) in TOOLS.items()]}
        elif me == "tools/call":
            n, a, t = p.get("name"), p.get("arguments") or {}, time.time()
            try: out = clip(TOOLS[n][0](a)); err = False
            except Exception as e: out, err = f"{type(e).__name__}: {e}", True
            with open(f"{RUN}/calls.jsonl", "a") as f: f.write(json.dumps({"at": t, "seconds": round(time.time()-t, 2), "tool": n, "input": a, "output": out[:3000]}) + "\n")
            r = {"content": [{"type": "text", "text": out}], "isError": err}
        elif me == "ping": r = {}
        else: print(json.dumps({"jsonrpc": "2.0", "id": i, "error": {"code": -32601, "message": "unknown method"}}), flush=True); continue
        print(json.dumps({"jsonrpc": "2.0", "id": i, "result": r}), flush=True)
if __name__ == "__main__": main()
