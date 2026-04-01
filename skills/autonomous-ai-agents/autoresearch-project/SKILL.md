---
name: autoresearch-project
description: Run Karpathy-style autonomous keep-or-discard research loops on an arbitrary local git repo by scaffolding a Hermes runbook, isolating a branch, and spawning a long-running Hermes subprocess to iterate autonomously.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [Autonomous, Research, Experimentation, Git, Hermes, Long-Running]
    related_skills: [hermes-agent-spawning, codex, codebase-inspection]
---

# Autoresearch on a Project

Use this skill when the user wants Hermes to do autonomous experimentation on a local project instead of one-off coding.

This skill is inspired by the local reference repo:

- `/Users/aanuoshaks/autoresearch-macos`
- Reference program: `/Users/aanuoshaks/autoresearch-macos/program.md`

## What this means

Autoresearch is not just "work on the repo for a bit". It is a loop:

1. Isolate work on a dedicated `autoresearch/<tag>` branch.
2. Define a metric and a fixed experiment command.
3. Make one hypothesis-driven change.
4. Commit it.
5. Run the experiment and parse the metric.
6. Keep or discard the commit.
7. Repeat autonomously until interrupted.

## Use the helper script first

Scaffold the runbook with:

```bash
cd /Users/aanuoshaks/.hermes/hermes-agent
./venv/bin/python scripts/autoresearch_project.py \
  --project /path/to/repo \
  --goal "improve test pass rate while preserving runtime" \
  --run-command "pytest -q" \
  --metric-regex "([0-9]+) failed" \
  --metric-direction lower \
  --mutable-path "src/**/*.py" \
  --read-only-path "README.md" \
  --setup-command "pytest -q --collect-only"
```

The script writes:

- `.hermes/autoresearch/<tag>/manifest.json`
- `.hermes/autoresearch/<tag>/PROGRAM.md`
- `.hermes/autoresearch/<tag>/results.tsv`

inside the target repo.

## Recommended execution mode

For real autoresearch, do not use `delegate_task`. Spawn a full Hermes subprocess so it can run for a long time independently.

Pattern:

```bash
cd /target/repo && hermes chat -q "Use the autoresearch-project skill. Read /target/repo/.hermes/autoresearch/<tag>/PROGRAM.md and execute the setup, then continue the experiment loop autonomously until interrupted."
```

If you need it to continue in the background:

```bash
terminal(command="cd /target/repo && hermes chat -q 'Use the autoresearch-project skill. Read /target/repo/.hermes/autoresearch/<tag>/PROGRAM.md and execute the setup, then continue the experiment loop autonomously until interrupted.'", background=true)
```

Then monitor with the `process` tool.

## When to use this skill

- Hyperparameter search on a codebase with a measurable score
- Performance tuning with benchmark commands
- Reliability tuning with a stable test or eval command
- Model/system improvement loops where keep/discard is objective

## When not to use it

- If there is no agreed metric
- If the experiment command is flaky or non-deterministic
- If the mutable scope is not clearly bounded
- If the repo is dirty in ways that make keep/discard ambiguous

## Rules

1. Require a concrete metric and direction: lower or higher is better.
2. Require a bounded mutable file scope.
3. Prefer one experimental idea per commit.
4. Log every run in `results.tsv`.
5. Revert losing commits.
6. Once the loop begins, continue until interrupted.
