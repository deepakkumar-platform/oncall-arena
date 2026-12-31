# On-call Arena

Can an AI agent fix a broken Kubernetes shop? This project breaks a small shop in 12 ways, gives Claude only the alert, and checks if the shop really recovers.

**[Open the interactive report](https://deepakkumar-platform.github.io/oncall-arena/)** to see every command the agents ran.

## Results (108 runs, 31 December 2026)

| | Opus 5.5 | Sonnet 5.6 | Haiku 5.5 |
|---|---|---|---|
| Fixable incidents recovered | 33/33 | 33/33 | 33/33 |
| Solved (right cause and right result) | 36/36 | 36/36 | 34/36 |
| Solved, strict report format | 36/36 | 36/36 | 29/36 |
| Runs with a rejected report | 0 | 0 | 21 |
| Average cost per run | $0.113 | $0.091 | $0.007 |
| Median recovery time | 10 s | 10 s | 12 s |

The faults were too easy to separate Opus from Sonnet. Please read the limits in the report before you use these numbers.

## How it works

1. Start a new copy of the shop: frontend, backend, Redis and fake customers.
2. Add one fault and wait for a real Prometheus alert.
3. Give Claude the alert and four tools: `kubectl`, metrics, logs and a report form.
4. Check the shop from outside. The agent's own report is never trusted.

## Safety

The agent runs through Claude Code with all built-in tools turned off. Its `kubectl` works only in one temporary namespace. It cannot read secrets, other namespaces or local files, and it cannot start privileged pods.

## Run it

You need Docker, kind, kubectl, Helm, Python 3, Claude Code and Amazon Bedrock access. **`run` costs money.** On Linux, kind may also need `fs.inotify.max_user_instances=1024`.

> **Note:** `setup.sh` was written from the steps used for this experiment, but it has not been tested from zero yet. If it fails, please open an issue.

```bash
./setup.sh
. ./env.sh
python3 arena/arena.py validate              # test all faults, no AI, free
export AWS_REGION=... AWS_BEARER_TOKEN_BEDROCK=...
rm -r results runs                           # remove the published results first
python3 arena/arena.py run --reps 1 --cap 5  # starts no new runs after about $5
python3 report/build.py
```

Remove everything with `kind delete cluster --name oncall-arena`.

## Files

- `arena/faults.py`: the 12 faults and the right answers
- `arena/tools_server.py`: the agent's tools (MCP server)
- `arena/arena.py`: the runner and the scoring
- `results/`, `runs/`: original scores and every tool call. `report/build.py` applies the final scoring rules

Built with Claude Code.
