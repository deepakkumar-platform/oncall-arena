# On-call Arena: an AI on-call agent for Kubernetes

**An AI agent that gets an alert, finds the root cause, repairs the problem, checks the result and writes the report.** To see how good it is, I broke a small online shop in 12 ways and tested the agent 108 times with three Claude models.

### [Open the interactive report](https://deepakkumar-platform.github.io/oncall-arena/)

See every command the agent ran, step by step.

- **99 of 99** fixable incidents repaired
- **About 10 to 12 seconds** median time to recovery
- **$0.007 to $0.113** average model cost per incident
- **0** false claims of a fix

## Architecture

![Architecture: the runner breaks a shop in Kubernetes, Prometheus raises an alert, the AI agent repairs it through four guarded tools, and a separate prober checks the result](docs/architecture.svg)

## The AI agent

The agent works alone, from the alert to the report. It decides what to check next from what it has already found.

| Part | What it does |
|---|---|
| **Brain** | A Claude model on Amazon Bedrock |
| **Agent loop** | Claude Code without its built-in tools: think, call a tool, read the result, repeat |
| **Tools** | A small MCP server written for this project, with `kubectl`, `query_metrics`, `query_logs` and `submit_report` |
| **Guardrails** | Kubernetes RBAC, a list of allowed commands, one temporary namespace, and a cost and time limit for each run |

**What it cannot do:** read secrets, see other namespaces through `kubectl`, open local files, or start privileged pods. If it cannot fix a problem, it can escalate.

### One incident, step by step

```mermaid
sequenceDiagram
    participant R as Arena runner
    participant S as Shop (Kubernetes)
    participant P as Prometheus and Loki
    participant A as AI agent
    R->>S: Start a healthy shop
    R->>S: Add one fault
    S->>P: Failing requests, logs
    P->>R: Alert is firing
    R->>A: Alert text only
    loop Until recovered or escalated
        A->>P: Query metrics and logs
        A->>S: Inspect with kubectl
        A->>S: Make the smallest repair
        A->>S: Check the result
    end
    A->>R: Report: cause, actions, outcome
    R->>S: Independent health check
```

## Results

108 runs on 31 December 2026: 12 faults, 3 models, 3 repeats.

| | Opus 5.5 | Sonnet 5.6 | Haiku 5.5 |
|---|---|---|---|
| Fixable incidents recovered | 33/33 | 33/33 | 33/33 |
| Solved (right cause and right result) | 36/36 | 36/36 | 34/36 |
| Solved, strict report format | 36/36 | 36/36 | 29/36 |
| Runs with a rejected report | 0 | 0 | 21 |
| Average cost per run | $0.113 | $0.091 | $0.007 |
| Median recovery time | 10 s | 10 s | 12 s |

The faults were small and single, and too easy to separate Opus from Sonnet. The scoring was made less strict after I saw the results, with the same rules for every model; both scores are shown. Costs are estimates from Claude Code. Please read the limits in the report before you use these numbers.

## The 12 faults

Redis scaled to zero, missing image tag, memory limit too small, memory request too large, wrong readiness probe, wrong liveness probe, wrong Service selector, wrong Service port, wrong Redis address, network policy that blocks Redis, dead DNS server, and a network delay that the agent cannot fix and should escalate.

## Run it yourself

You need Linux, about 8 GB of free memory, Docker, kind, kubectl, Helm, jq, Python 3, Claude Code and Amazon Bedrock access. Testing the faults is free. **Running the agent costs money.** If you see "too many open files", set `fs.inotify.max_user_instances=1024` with `sysctl`.

`setup.sh` was tested from a fresh clone on Fedora 45. It took 11 minutes, mostly for downloads.

```bash
git clone https://github.com/deepakkumar-platform/oncall-arena.git
cd oncall-arena
rm -r results runs                           # start without the published results
./setup.sh                                   # new cluster and all tools
. ./env.sh
python3 arena/arena.py validate              # test all 12 faults, no AI, free

export AWS_REGION=... AWS_BEARER_TOKEN_BEDROCK=...
python3 arena/arena.py run --reps 1 --cap 5  # starts no new runs after about $5
python3 report/build.py                      # build the report in docs/
```

Remove everything with `kind delete cluster --name oncall-arena`.

## Files

| Path | Content |
|---|---|
| `arena/tools_server.py` | **The agent's tools and command limits** (MCP server) |
| `arena/arena.py` | Runner, the agent's instructions, and scoring |
| `arena/faults.py` | The 12 faults and the right answers |
| `manifests/` | The shop, the prober, permissions and alerts |
| `results/`, `runs/` | Original scores and every tool call |
| `report/` | Builds the report and applies the final scoring rules |
| `BLOG.md` | The story of the experiment |

Built with Claude Code.
