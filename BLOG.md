# I built an AI on-call agent for Kubernetes and tested it 108 times

I am a DevOps engineer. I wanted to know one thing: if an alert fires, can an AI agent find the cause and fix it?

So I built an AI on-call agent and a test for it on my old laptop (i5, 16 GB RAM). I ran it 108 times with three Claude models. The model calls cost $8.23, including a small trial.

## The setup

The shop has a frontend, a backend, Redis and fake customers. The test breaks it in one of 12 ways: a wrong image, a memory limit that is too small, a bad network policy, a wrong DNS server and so on. Then it waits for a real Prometheus alert.

The agent gets only that alert and four tools: `kubectl`, metrics, logs and a report form. After it finishes, a separate check tests the shop. I do not trust the agent when it says "fixed".

## The results

| | Opus 5.5 | Sonnet 5.6 | Haiku 5.5 |
|---|---|---|---|
| Fixable incidents recovered | 33/33 | 33/33 | 33/33 |
| Solved (right cause and right result) | 36/36 | 36/36 | 34/36 |
| Average cost per run | $0.113 | $0.091 | $0.007 |

**Every fixable incident was fixed.** Most repairs took about 10 seconds. The agents changed the wrong setting and left the rest alone.

**The cheapest model was good enough to repair, but not to report.** Haiku cost about 17 times less than Opus. But in 21 of its 36 runs, my report tool rejected at least one report because the fields were mixed up. In three runs the shop was healthy, but no valid report was saved. If you connect an agent to a ticket system, check every field.

**When there was no fix, the agents said so.** One fault was a network delay that the agent had no access to fix. All nine runs escalated it, and none claimed success. Sonnet restarted the backend first in all three of its runs. Opus changed nothing.

## My test was wrong before the AI was

This was the most useful lesson.

- In my first fault tests, half of the alerts never fired. Prometheus was rejecting my metrics because of a missing header.
- My "impossible" fault was possible. In the trial, two models restarted the pods and the delay went away. My scoring called that a failure.
- My scoring was too strict. I accepted only "Redis" for a network policy problem, when "backend" is also a fair answer. I changed the rule for every model, and I publish the strict score too: 36, 36 and 29.

If I had looked only at the final score, I would have blamed the models for my own bugs. **Test the test before you test the AI.**

## What this does not prove

The faults were small, single and only seconds old. Real incidents are messier. Opus and Sonnet both got full marks, so this test is too easy to compare them. I would not give an agent write access to production because of this result.

## What I would do in a real team

1. Let the agent read everything, but let a person approve each change.
2. Limit its access with Kubernetes roles, not only with a prompt.
3. Check recovery with your own monitoring, not with the agent's words.
4. Give it a clear way to say "I cannot fix this".

Next, I want harder incidents: two faults at once, and faults that started hours ago.

The code, all 108 runs and an interactive report are in the repository. I built this project with Claude Code, which wrote most of the code and helped me write this post.
