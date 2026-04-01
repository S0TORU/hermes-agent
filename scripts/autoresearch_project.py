#!/usr/bin/env python3
"""
Scaffold an autoresearch runbook for an arbitrary local project.

This adapts the local `autoresearch-macos` operating model into a generic
Hermes-friendly workflow: isolate a branch, define mutable/read-only scope,
run a fixed experiment command, parse a metric, and keep/discard commits.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import List


REFERENCE_PROGRAM = Path("/Users/aanuoshaks/autoresearch-macos/program.md")


@dataclass
class RunConfig:
    project_root: str
    run_tag: str
    branch_name: str
    goal: str
    run_command: str
    metric_regex: str
    metric_direction: str
    mutable_paths: List[str]
    read_only_paths: List[str]
    setup_commands: List[str]
    platform_target: str
    platform_preflight: List[str]
    baseline_value: str
    notes: str
    created_at: str


def _git_root(path: Path) -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=path,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"Not a git repository: {path}")
    return Path(result.stdout.strip())


def _git_branch_exists(repo: Path, branch: str) -> bool:
    result = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=repo,
        check=False,
    )
    return result.returncode == 0


def _default_tag() -> str:
    return datetime.now().strftime("%Y%m%d")


def _reference_excerpt() -> str:
    if not REFERENCE_PROGRAM.exists():
        return ""
    text = REFERENCE_PROGRAM.read_text(encoding="utf-8", errors="replace")
    return text[:4000]


def _results_header() -> str:
    return "timestamp\tcommit\tmetric\tstatus\tnotes\n"


def _detect_platform_target() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "darwin" and machine in {"arm64", "aarch64"}:
        return "macos-apple-silicon"
    if system == "darwin":
        return "macos"
    if system == "linux":
        return "linux"
    return f"{system}-{machine}" if machine else system


def _default_platform_preflight(platform_target: str, project_root: Path) -> List[str]:
    commands = [
        "command -v uv",
        "python3 --version",
        "git status --short",
    ]
    if platform_target == "macos-apple-silicon":
        commands.extend(
            [
                "uname -s",
                "uname -m",
                "python3 - <<'PY'\nimport torch\nprint('torch', torch.__version__)\nprint('mps_available', torch.backends.mps.is_available())\nprint('mps_built', torch.backends.mps.is_built())\nPY",
                f"cd {project_root} && uv sync",
            ]
        )
    return commands


def _program_md(cfg: RunConfig, run_dir: Path) -> str:
    mutable = "\n".join(f"- `{item}`" for item in cfg.mutable_paths) or "- None specified"
    readonly = "\n".join(f"- `{item}`" for item in cfg.read_only_paths) or "- None specified"
    setup = "\n".join(f"- `{item}`" for item in cfg.setup_commands) or "- None"
    preflight = "\n".join(f"- `{item}`" for item in cfg.platform_preflight) or "- None"
    reference = _reference_excerpt()

    metric_rule = "lower is better" if cfg.metric_direction == "lower" else "higher is better"
    baseline_line = cfg.baseline_value or "not recorded yet"

    return f"""---
name: autoresearch-run-{cfg.run_tag}
description: Hermes autoresearch runbook for {Path(cfg.project_root).name}
---

# Hermes Autoresearch Run

This runbook adapts the local `autoresearch-macos` pattern to this project.

## Run Metadata

- Project root: `{cfg.project_root}`
- Run tag: `{cfg.run_tag}`
- Branch name: `{cfg.branch_name}`
- Goal: {cfg.goal}
- Platform target: `{cfg.platform_target}`
- Experiment command: `{cfg.run_command}`
- Metric regex: `{cfg.metric_regex}`
- Metric direction: {metric_rule}
- Baseline metric: {baseline_line}
- Results file: `{run_dir / "results.tsv"}`
- Manifest: `{run_dir / "manifest.json"}`

## Scope

Mutable paths:
{mutable}

Read-only paths:
{readonly}

Setup commands to verify before starting:
{setup}

Platform preflight:
{preflight}

## Setup Procedure

1. `cd {cfg.project_root}`
2. Confirm the working tree is in a safe state before starting.
3. Run every platform preflight command and every setup command before the first experiment.
4. Create and switch to branch `{cfg.branch_name}` if it does not already exist.
5. Read the mutable files and any directly relevant read-only context.
6. If `{run_dir / "results.tsv"}` only has the header row, add a baseline row once you have a valid baseline measurement.

## What Autoresearch Is

Autoresearch is not generic coding automation. It is a bounded experimental control loop:

- a fixed or stable experiment command
- a parsable metric
- an explicit mutable scope
- keep/discard decisions at the commit level
- indefinite autonomous iteration until interrupted

The local `autoresearch-macos` reference uses exactly this pattern:

- `prepare.py` is read-only infrastructure and evaluation
- `train.py` is the only mutable experiment surface
- a fixed 5-minute budget makes runs directly comparable
- `results.tsv` records every decision

When adapting this pattern to a new project, preserve the structure even if the files or metric change.

## macOS Notes

This runbook was generated on a machine with a local macOS-optimized autoresearch reference.

If the platform target is `macos-apple-silicon`, prefer these assumptions unless the project clearly requires otherwise:

- use `uv` for environment management and execution
- expect `Darwin` + `arm64`
- verify MPS before long runs for PyTorch projects
- do not assume CUDA, FlashAttention, or Linux-only profiling/tooling
- be conservative with memory growth because MPS limits can be tighter than CUDA
- if the project has a one-time prepare step, run it before entering the loop

## Experiment Loop

Loop autonomously until interrupted:

1. Inspect current git state and choose one concrete idea.
2. Modify only the mutable paths.
3. Commit the experiment.
4. Run:

```bash
cd {cfg.project_root}
{cfg.run_command} > {run_dir / "run.log"} 2>&1
```

5. Extract the metric from the log using this regex:

```text
{cfg.metric_regex}
```

6. Compare to the previous best using the rule: {metric_rule}.
7. Append a row to `results.tsv` with status `keep`, `discard`, or `crash`.
8. Keep the commit only if the metric improved enough to justify the added complexity. Otherwise revert to the previous kept commit.

## Guardrails

- Do not modify files outside the mutable paths unless the human explicitly expands scope.
- Do not add new dependencies unless the human explicitly approves it.
- Prefer simpler winning changes over equally-performing complex ones.
- If a run crashes, inspect the log, decide whether the idea is fixable, and either retry or discard.
- Once the loop starts, do not stop to ask whether to continue.

## Hermes Execution Pattern

Use a full Hermes subprocess for long-running execution, not `delegate_task`.

Recommended launch command:

```bash
cd {cfg.project_root} && hermes chat -q "Use the autoresearch-project skill. Read {run_dir / "PROGRAM.md"} and execute the setup, then continue the experiment loop autonomously until interrupted."
```

## Notes

{cfg.notes or "None"}

## Local Reference

This runbook was derived from the local reference program at:
`{REFERENCE_PROGRAM}`

Reference excerpt:

```md
{reference}
```
"""


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scaffold a Hermes autoresearch run for a project.")
    parser.add_argument("--project", required=True, help="Path to the target git repository.")
    parser.add_argument("--goal", required=True, help="Research objective.")
    parser.add_argument("--run-command", required=True, help="Command Hermes should run for each experiment.")
    parser.add_argument("--metric-regex", required=True, help="Regex used to extract the metric from the run log.")
    parser.add_argument("--metric-direction", choices=("lower", "higher"), default="lower")
    parser.add_argument("--mutable-path", action="append", default=[], help="Path/glob Hermes may modify. Repeatable.")
    parser.add_argument("--read-only-path", action="append", default=[], help="Path/glob Hermes may read but not modify. Repeatable.")
    parser.add_argument("--setup-command", action="append", default=[], help="Preflight command to verify before starting. Repeatable.")
    parser.add_argument("--platform-target", default="", help="Override detected platform target, e.g. macos-apple-silicon.")
    parser.add_argument("--platform-preflight", action="append", default=[], help="Extra platform preflight command. Repeatable.")
    parser.add_argument("--baseline-value", default="", help="Optional known baseline metric.")
    parser.add_argument("--run-tag", default="", help="Run tag. Defaults to YYYYMMDD.")
    parser.add_argument("--notes", default="", help="Extra instructions for the runbook.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    project = _git_root(Path(args.project).expanduser())
    run_tag = args.run_tag or _default_tag()
    branch_name = f"autoresearch/{run_tag}"
    platform_target = args.platform_target or _detect_platform_target()
    platform_preflight = _default_platform_preflight(platform_target, project) + args.platform_preflight

    if _git_branch_exists(project, branch_name):
        raise SystemExit(f"Branch already exists: {branch_name}")

    run_dir = project / ".hermes" / "autoresearch" / run_tag
    run_dir.mkdir(parents=True, exist_ok=True)

    cfg = RunConfig(
        project_root=str(project),
        run_tag=run_tag,
        branch_name=branch_name,
        goal=args.goal,
        run_command=args.run_command,
        metric_regex=args.metric_regex,
        metric_direction=args.metric_direction,
        mutable_paths=args.mutable_path,
        read_only_paths=args.read_only_path,
        setup_commands=args.setup_command,
        platform_target=platform_target,
        platform_preflight=platform_preflight,
        baseline_value=args.baseline_value,
        notes=args.notes,
        created_at=datetime.utcnow().isoformat() + "Z",
    )

    manifest_path = run_dir / "manifest.json"
    results_path = run_dir / "results.tsv"
    program_path = run_dir / "PROGRAM.md"

    manifest_path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    if not results_path.exists():
        results_path.write_text(_results_header(), encoding="utf-8")
    program_path.write_text(_program_md(cfg, run_dir), encoding="utf-8")

    payload = {
        "success": True,
        "project_root": str(project),
        "run_tag": run_tag,
        "branch_name": branch_name,
        "run_dir": str(run_dir),
        "manifest": str(manifest_path),
        "program": str(program_path),
        "results": str(results_path),
        "launch_hint": (
            f'cd "{project}" && hermes chat -q '
            f'"Use the autoresearch-project skill. Read {program_path} and execute the setup, '
            f'then continue the experiment loop autonomously until interrupted."'
        ),
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return

    print(f"Project:      {project}")
    print(f"Run tag:      {run_tag}")
    print(f"Branch:       {branch_name}")
    print(f"Run dir:      {run_dir}")
    print(f"Manifest:     {manifest_path}")
    print(f"Program:      {program_path}")
    print(f"Results TSV:  {results_path}")
    print()
    print("Launch hint:")
    print(payload["launch_hint"])


if __name__ == "__main__":
    main()
