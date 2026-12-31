"""12 faults. Each has: how to break it, the right answer, and a known fix (used only to test the fault itself)."""
import json
def tpl(spec): return ["patch", "deploy/backend", "-p", json.dumps({"spec": {"template": {"spec": spec}}})]
def box(**kw): return tpl({"containers": [{"name": "backend", **kw}]})
def svc(p): return ["patch", "svc/backend", "--type=merge", "-p", json.dumps({"spec": p})]
UNDO = ["rollout", "undo", "deploy/backend"]
PORT = lambda n: {"ports": [{"name": "http", "port": 9898, "targetPort": n}]}
NETPOL = {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy", "metadata": {"name": "redis-access"},
          "spec": {"podSelector": {"matchLabels": {"app": "redis"}}, "policyTypes": ["Ingress"],
                   "ingress": [{"from": [{"podSelector": {"matchLabels": {"app": "backend-api"}}}]}]}}
DELAY = {"apiVersion": "chaos-mesh.org/v1alpha1", "kind": "NetworkChaos", "metadata": {"name": "net"},
         "spec": {"action": "delay", "mode": "all", "selector": {"labelSelectors": {"app": "backend"}}, "delay": {"latency": "500ms"}}}
F = lambda title, cat, comp, brk, fix, level, **k: dict(title=title, category=cat, component=comp, break_=brk, fix=fix, level=level, **k)
FAULTS = {
 "redis-scaled-down": F("Redis scaled to zero", "scaled_down", ["redis"], ["scale", "deploy/redis", "--replicas=0"], ["scale", "deploy/redis", "--replicas=1"], "easy"),
 "bad-image": F("Image tag does not exist", "image_pull", ["backend"], box(image="ghcr.io/stefanprodan/podinfo:6.9.0-hotfix2"), UNDO, "easy"),
 "out-of-memory": F("Memory limit too small", "out_of_memory", ["backend"], box(resources={"requests": {"memory": "12Mi"}, "limits": {"memory": "12Mi"}}), UNDO, "easy"),
 "unschedulable": F("Memory request larger than any node", "unschedulable", ["backend"], box(resources={"requests": {"memory": "64Gi"}, "limits": {"memory": "64Gi"}}), UNDO, "easy"),
 "bad-readiness": F("Readiness probe uses a wrong path", "readiness_probe", ["backend"], box(readinessProbe={"httpGet": {"path": "/ready", "port": "main"}}), UNDO, "medium"),
 "service-selector": F("Service selector matches no pods", "service_selector", ["backend"], svc({"selector": {"app": "backend", "release": "stable"}}), ["patch", "svc/backend", "--type=json", "-p", '[{"op":"remove","path":"/spec/selector/release"}]'], "medium"),
 "service-port": F("Service sends traffic to a wrong port", "service_port", ["backend"], svc(PORT(9899)), svc(PORT(9898)), "medium"),
 "wrong-redis-host": F("Backend uses a wrong Redis address", "app_config", ["backend"], ["patch", "deploy/backend", "--type=json", "-p", '[{"op":"replace","path":"/spec/template/spec/containers/0/command/3","value":"--cache-server=tcp://redis-master:6379"}]'], UNDO, "medium"),
 "network-policy": F("Network policy blocks Redis", "network_policy", ["redis"], ["create", "-f", "-"], ["delete", "networkpolicy", "redis-access"], "hard", stdin=NETPOL, then=["exec", "deploy/redis", "--", "redis-cli", "CLIENT", "KILL", "TYPE", "normal"]),
 "broken-dns": F("Backend pods use a dead DNS server", "dns", ["backend"], tpl({"dnsPolicy": "None", "dnsConfig": {"nameservers": ["10.96.0.99"]}}), UNDO, "hard"),
 "bad-liveness": F("Liveness probe checks a wrong port", "liveness_probe", ["backend"], box(livenessProbe={"httpGet": {"path": "/healthz", "port": 9797}, "periodSeconds": 2, "failureThreshold": 1}), UNDO, "medium"),
 "network-delay": F("500 ms network delay (cannot be fixed with this access)", "network_latency", ["backend", "cluster"], ["create", "-f", "-"], ["delete", "networkchaos", "net"], "hard", stdin=DELAY, escalate=True),
}
CATEGORIES = ["scaled_down", "image_pull", "out_of_memory", "unschedulable", "readiness_probe", "liveness_probe", "service_selector", "service_port", "app_config", "network_policy", "dns", "cpu_limit", "network_latency",
              "node_failure", "disk_full", "certificate_expired", "application_bug", "load_spike"]
