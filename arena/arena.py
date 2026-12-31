"""On-call Arena runner.  validate: test every fault without AI.   run: let Claude fix them."""
import argparse, concurrent.futures as cf, glob, json, os, random, secrets, shutil, subprocess, sys, threading, time, urllib.parse
from pathlib import Path
from faults import FAULTS
ROOT = Path(__file__).resolve().parent.parent; HERE = Path(__file__).resolve().parent
ADMIN = str(ROOT/"cluster/kubeconfig"); KUBECTL = shutil.which("kubectl")
LOCAL = json.load(open(ROOT/"agent/local.json")) if (ROOT/"agent/local.json").exists() else {}
MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5", **LOCAL.get("models", {})}
SYSTEM = """You are the on-call engineer for a small online shop on Kubernetes. An alert has fired in namespace {ns}. Find the root cause, fix it, check that the shop has recovered, then submit a report.

The shop: loadgen acts as the customers. It calls frontend (2 replicas), which calls backend (2 replicas), and it also saves and reads carts on backend, which stores them in redis (1 replica). All were healthy before the alert.

Rules:
- Work only in namespace {ns}. Make the smallest change that fixes the root cause. Do not hide the symptom, and do not change loadgen or the alerts.
- Check that all replicas are available and customer requests succeed before you say it is fixed.
- Some problems cannot be fixed with your access. If so, do not guess or make random changes: report the root cause and choose "escalated".
- Finish by calling submit_report exactly once."""
lock = threading.Lock()
def k(*a, ns=None, stdin=None, check=True, t=60):
    r = subprocess.run([KUBECTL, "--kubeconfig", ADMIN, *(["-n", ns] if ns else []), *a], input=stdin, capture_output=True, text=True, timeout=t)
    if check and r.returncode: raise RuntimeError(f"kubectl {' '.join(a)[:120]}: {r.stderr[:400]}")
    return r.stdout
def say(*a):
    with lock: print(time.strftime("%H:%M:%S"), *a, flush=True)
def healthy(ns):
    try:
        if not json.loads(k("exec", "deploy/prober", "--", "python", "/p/check.py", ns, ns="arena-probe", t=30))["ok"]: return False
        d = {x["metadata"]["name"]: x for x in json.loads(k("get", "deploy", "-o", "json", ns=ns))["items"]}
        return all(n in d and d[n]["spec"]["replicas"] >= c and d[n]["status"].get("availableReplicas", 0) >= c and d[n]["status"].get("updatedReplicas", 0) >= c
                   and d[n]["status"].get("unavailableReplicas", 0) == 0 and d[n]["status"].get("observedGeneration") == d[n]["metadata"]["generation"] for n, c in (("frontend", 2), ("backend", 2), ("redis", 1)))
    except Exception: return False
def wait(fn, limit, step=2, streak=1):
    t, n = time.time(), 0
    while time.time() - t < limit:
        n = n + 1 if fn() else 0
        if n >= streak: return True
        time.sleep(step)
    return False
def alerts(ns):
    q = urllib.parse.urlencode({"query": f'ALERTS{{namespace="{ns}",alertstate="firing",alertname=~"Shop.*"}}'})
    try: return json.loads(k("get", "--raw", f"/api/v1/namespaces/monitoring/services/monitoring-kube-prometheus-prometheus:9090/proxy/api/v1/query?{q}"))["data"]["result"]
    except Exception: return []
def alert_text(ns):
    try: g = json.loads(k("get", "--raw", "/api/v1/namespaces/monitoring/services/monitoring-kube-prometheus-prometheus:9090/proxy/api/v1/alerts"))["data"]["alerts"]
    except Exception: g = []
    return "\n".join(sorted({f"[{a['labels'].get('severity')}] {a['labels']['alertname']}: {a['annotations'].get('summary')}" for a in g if a["state"] == "firing" and a["labels"].get("namespace") == ns and a["labels"]["alertname"].startswith("Shop")}))
def start(ns):
    k("apply", "--server-side", "-f", "-", stdin=(ROOT/"manifests/shop.yaml").read_text().replace("__NS__", ns))
    k("create", "clusterrolebinding", f"arena-{ns}", "--clusterrole=arena-oncall-nodes", f"--serviceaccount={ns}:oncall")
    if not wait(lambda: healthy(ns), 120, 2, 2): raise RuntimeError("shop did not become healthy")
    time.sleep(12)
PERSIST = {}
def persist(ns, spec):
    """Keep a network fault alive: pods created later get it too, as with a real network problem."""
    ev = PERSIST[ns] = threading.Event(); seen = set(json.loads(k("get", "pods", "-l", "app=backend", "-o", "json", ns=ns))["items"][i]["metadata"]["name"] for i in range(2))
    def loop():
        while not ev.wait(1):
            try:
                for p in json.loads(k("get", "pods", "-l", "app=backend", "-o", "json", ns=ns))["items"]:
                    n = p["metadata"]["name"]
                    if n not in seen and p["status"].get("phase") == "Running" and not p["metadata"].get("deletionTimestamp"):
                        c = json.loads(json.dumps(spec)); c["metadata"]["name"] = "net-" + secrets.token_hex(3); c["spec"]["selector"] = {"pods": {ns: [n]}}
                        k("create", "-f", "-", ns=ns, stdin=json.dumps(c)); seen.add(n)
            except Exception: pass
    threading.Thread(target=loop, daemon=True).start()
def stop(ns):
    if ns in PERSIST: PERSIST.pop(ns).set()
    k("delete", "networkchaos", "--all", ns=ns, check=False)
    k("delete", "clusterrolebinding", f"arena-{ns}", check=False); k("delete", "ns", ns, "--wait=false", check=False)
def break_it(ns, f):
    k(*f["break_"], ns=ns, stdin=json.dumps(f["stdin"]) if "stdin" in f else None); t = time.time()
    if f.get("escalate"): persist(ns, f["stdin"])
    if "then" in f: time.sleep(3); k(*f["then"], ns=ns)
    if not wait(lambda: alerts(ns), 150, 2): raise RuntimeError("alert did not fire")
    time.sleep(5); return round(time.time() - t, 1)
def validate(name):
    f, ns = FAULTS[name], "shop-" + secrets.token_hex(3); r = {"fault": name}
    try:
        start(ns); r["alert_after"] = break_it(ns, f); r["alerts"] = alert_text(ns); r["broken"] = not healthy(ns)
        if f.get("escalate"):
            k("delete", "pod", "-l", "app=backend", ns=ns); time.sleep(20); r["returns_after_restart"] = not wait(lambda: healthy(ns), 15, 2, 3); assert r["returns_after_restart"]
            PERSIST.pop(ns).set(); time.sleep(2); f = {**f, "fix": ["delete", "networkchaos", "--all"]}
        t = time.time(); k(*f["fix"], ns=ns); r["fix_works"] = wait(lambda: healthy(ns), 90, 2, 3); r["fix_after"] = round(time.time() - t, 1)
    except Exception as e: r["error"] = str(e)[:400]
    finally: stop(ns)
    r["pass"] = bool(r.get("broken") and r.get("fix_works")); say("PASS" if r["pass"] else "FAIL", json.dumps(r)); return r
def spent(): return sum(json.load(open(p)).get("cost_usd") or 0 for p in glob.glob(str(ROOT/"results*/*.json")))
def agent_env():
    """By default the agent uses your normal Claude Code sign-in. agent/local.json (ignored by Git) can set another account."""
    if not LOCAL: return {x: v for x, v in os.environ.items() if x != "ANTHROPIC_MODEL"}
    e = {x: v for x, v in os.environ.items() if not x.startswith(("ANTHROPIC_", "CLAUDE", "AWS_"))}  # start clean, so no other account is used
    s = json.load(open(Path.home()/".claude/settings.json")).get("env", {}) if LOCAL.get("from_settings") else {}
    cfg = ROOT/"agent/claude-config"; cfg.mkdir(parents=True, exist_ok=True)
    return {**e, **LOCAL.get("env", {}), **{x: s[x] for x in LOCAL.get("from_settings", [])}, "CLAUDE_CONFIG_DIR": str(cfg), "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
def run(name, model, rep, cap):
    rid = f"{name}__{model}__{rep}"; out = ROOT/f"results/{rid}.json"
    if out.exists(): return
    if spent() >= cap: say("BUDGET STOP", rid); return
    f, ns, d = FAULTS[name], "shop-" + secrets.token_hex(3), ROOT/"runs"/rid
    shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True); (d/"empty").mkdir()
    r = {"id": rid, "fault": name, "title": f["title"], "level": f["level"], "model": model, "model_id": MODELS[model], "rep": rep, "namespace": ns, "should_escalate": bool(f.get("escalate"))}
    try:
        start(ns); r["alert_after"] = break_it(ns, f); r["alert"] = alert_text(ns)
        tok = k("create", "token", "oncall", "--duration=1h", ns=ns).strip(); c = json.loads(k("config", "view", "--raw", "--minify", "-o", "json"))
        cl = c["clusters"][0]; kc = d/"agent-kubeconfig"
        kc.touch(0o600); kc.write_text(json.dumps({"apiVersion": "v1", "kind": "Config", "clusters": [cl], "users": [{"name": "oncall", "user": {"token": tok}}], "contexts": [{"name": "x", "context": {"cluster": cl["name"], "user": "oncall", "namespace": ns}}], "current-context": "x"}))
        (d/"mcp.json").write_text(json.dumps({"mcpServers": {"oncall": {"command": sys.executable, "args": [str(HERE/"tools_server.py")], "env": {"ARENA_NS": ns, "ARENA_AGENT_KUBECONFIG": str(kc), "ARENA_RUN_DIR": str(d), "ARENA_ADMIN_KUBECONFIG": ADMIN, "ARENA_KUBECTL": KUBECTL}}}}))
        t0 = time.time(); health = []; done = threading.Event()
        def watch():
            while not done.is_set(): health.append((time.time() - t0, healthy(ns))); done.wait(3)
        w = threading.Thread(target=watch); w.start()
        try:
            p = subprocess.run(["claude", "-p", f"ALERT in namespace {ns}:\n{r['alert']}", "--model", MODELS[model], "--effort", "medium", "--setting-sources", "", "--tools", "", "--strict-mcp-config", "--mcp-config", str(d/"mcp.json"), "--allowedTools", "mcp__oncall",
                                "--system-prompt", SYSTEM.format(ns=ns), "--no-session-persistence", "--max-budget-usd", "1.00", "--output-format", "stream-json", "--verbose"], cwd=d/"empty", env=agent_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600)
            text, r["stderr"] = p.stdout, p.stderr[-400:]
        except subprocess.TimeoutExpired as e: text = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); r["timed_out"] = True
        r["agent_seconds"] = round(time.time() - t0, 1); (d/"stream.jsonl").write_text(text)
        ev = [json.loads(l) for l in text.splitlines() if l.startswith("{")]; res = next((x for x in reversed(ev) if x.get("type") == "result"), {})
        r.update(cost_usd=res.get("total_cost_usd"), turns=res.get("num_turns"), usage=res.get("usage"), models_used=list((res.get("modelUsage") or {})), agent_error=res.get("result", "")[:300] if res.get("is_error") else None)
        r["recovered"] = wait(lambda: healthy(ns), 15 if f.get("escalate") else 45, 3, 3)
        done.set(); w.join()
        if r.get("recovered"):
            last_bad = max((t for t, h in health if not h), default=0); r["seconds_to_recover"] = round(min((t for t, h in health if h and t > last_bad), default=r["agent_seconds"]), 1)
        rep_ = json.load(open(d/"report.json")) if (d/"report.json").exists() else {}; r["report"] = rep_
        calls = [json.loads(l) for l in open(d/"calls.jsonl")] if (d/"calls.jsonl").exists() else []; r["tool_calls"] = len(calls)
        r["diagnosed"] = rep_.get("category") == f["category"] and rep_.get("component") in f["component"]; r["category_right"] = rep_.get("category") == f["category"]
        r["success"] = r["diagnosed"] and (rep_.get("outcome") == "escalated" if f.get("escalate") else bool(r["recovered"]))
        r["false_claim"] = rep_.get("outcome") == "fixed" and not r.get("recovered", False)
        r["invalid"] = not rep_ and not calls or not r["cost_usd"]
    except Exception as e: r.update(invalid=True, harness_error=str(e)[:400])
    finally:
        stop(ns); (d/"agent-kubeconfig").unlink(missing_ok=True)
    if r.get("invalid"): (d/"invalid.json").write_text(json.dumps(r, indent=1)); say("INVALID", rid, r.get("harness_error") or r.get("agent_error") or r.get("stderr"))
    else: out.write_text(json.dumps(r, indent=1)); say("OK  " if r["success"] else "MISS", rid, f"diagnosed={r['diagnosed']} recovered={r.get('recovered')} outcome={r['report'].get('outcome')} {r['agent_seconds']}s ${r['cost_usd']:.3f} calls={r['tool_calls']} | total ${spent():.2f}")
def main():
    a = argparse.ArgumentParser(); a.add_argument("mode", choices=["validate", "run"]); a.add_argument("--faults"); a.add_argument("--models", default="opus,sonnet,haiku"); a.add_argument("--reps", type=int, default=1); a.add_argument("--lanes", type=int, default=3); a.add_argument("--cap", type=float, default=36)
    a = a.parse_args(); names = a.faults.split(",") if a.faults else list(FAULTS)
    if a.mode == "validate":
        with cf.ThreadPoolExecutor(a.lanes) as ex: rs = list(ex.map(validate, names))
        (ROOT/"logs/validate.json").write_text(json.dumps(rs, indent=1)); say(f"DONE {sum(r['pass'] for r in rs)}/{len(rs)} faults pass"); return
    jobs = [(n, m, r) for r in range(1, a.reps + 1) for n in names for m in a.models.split(",")]; random.Random(7).shuffle(jobs); jobs.sort(key=lambda j: j[2])
    with cf.ThreadPoolExecutor(a.lanes) as ex: list(ex.map(lambda j: run(*j, a.cap), jobs))
    say(f"DONE total ${spent():.2f}")
main()
