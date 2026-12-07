---
name: collaborating-with-codex
description: >-
  Use when delegating heavy backend, algorithmic, or scientific computation implementation,
  code review, adversarial methodology review, or hard bug rescue to OpenAI Codex CLI
  (gpt-6.2-sol) while Gemini clarifies requirements, writes the structured Spec, verifies
  results locally, and communicates clearly with the user.
---

# Collaborating with Codex (Gemini Orchestrator + GPT-6.2-Sol Executor)

Use this skill to run a clean two-role workflow:
- **Gemini (Front-end Orchestrator)**: Clarifies intent with the user in plain language, writes a bounded Spec, audits diffs/results, runs local verification, and summarizes conclusions concisely.
- **Codex (`gpt-6.2-sol`, via `./scripts/codex_bridge.py`)**: Executes well-scoped coding, mathematical/scientific implementation, bug localization, and strict/adversarial reviews inside a controlled sandbox.

## 4-Stage Workflow

### 1. Clarify (Only What Is Ambiguous)
Before writing a Spec, confirm any genuine unknowns with the user:
- Research/engineering goal, input data format, and expected output/metrics
- Target files or directories (do not guess paths)
- Acceptance criteria (tests, numerical tolerances, runtime constraints)

Skip unnecessary questions when the intent is already unambiguous.

### 2. Write a Crisp Task Spec
Keep the Spec passed to Codex short, bounded, and self-contained:
- **Goal**: What problem to solve or check
- **Scope**: Exact files/functions to inspect or modify (and what NOT to touch)
- **Constraints**: Numerical/statistical requirements, language/environment, no unrelated refactors
- **Done Criteria**: Exact checks/tests or output format expected

For long-running or cross-environment tasks, optionally record shared state in `<project>/.planning/<task-id>/`.

### 3. Delegate via `scripts/codex_bridge.py`

Always invoke Codex through the bundled bridge script [codex_bridge.py](./scripts/codex_bridge.py) (default model: `gpt-6.2-sol`, default reasoning: `medium`). Write long Specs to a temp UTF-8 file and pass `--prompt-file`, and **use `--attach <file>` (repeatable)** to inline target source files with line numbers so Codex never gets blocked trying to spawn nested `pwsh`/`cmd` read commands inside a host sandbox.

```powershell
python "$env:USERPROFILE\.agents\skills\collaborating-with-codex\scripts\codex_bridge.py" `
  --cd "D:\path\to\project" `
  --mode review `
  --reasoning medium `
  --attach "relative\or\abs\file.py" `
  --prompt-file "path\to\spec.md"
```

#### Modes & Safety Defaults
- **`--mode review`** (`--sandbox read-only`, default): Standard code & scientific correctness review on target files/changes.
- **`--mode adversarial-review`** (`--sandbox read-only`): Challenges experimental assumptions, data leakage, numerical stability, concurrency, and silent failure modes.
- **`--mode patch`** (`--sandbox read-only`): Codex returns a **Unified Diff Patch ONLY** without touching files; Gemini inspects and applies the patch.
- **`--mode implement`** (`--sandbox workspace-write`): Codex edits files directly inside the workspace (use only for well-scoped implementation tasks; prefer a clean git state or worktree).
- **`--mode custom`** (`--sandbox read-only`): General diagnosis, algorithm design, or second opinions.

Add `--skip-git-repo-check` when running inside a directory without `.git`.

#### Multi-Turn Continuity (`session_id`)
The bridge outputs JSON containing `"session_id"`. Save it and pass `--session-id "<id>"` on follow-up turns (e.g., review -> refine -> patch) so Codex keeps its thread context:

```powershell
python "$env:USERPROFILE\.agents\skills\collaborating-with-codex\scripts\codex_bridge.py" `
  --session-id "<thread_id>" `
  --mode patch `
  --prompt-file "path\to\followup.md"
```

*(Note: Do NOT pass `--ephemeral` on turn 1 if you plan to resume the session.)*

### 4. Local Verification & User Report
Never relay Codex claims blindly:
1. Inspect any returned diff/code and apply only verified changes.
2. Run the actual local test, linter, or scientific script check.
3. Summarize the outcome to the user in plain language: conclusion first, verified test results, and any caveats or remaining risks.

## Operational Guardrails
- **Default model & reasoning**: `gpt-6.2-sol` with `--reasoning medium` (supports `low | medium | high | xhigh | max | ultra`; override with `--model` or `--reasoning` as needed).
- **Default sandbox**: `read-only`; never grant `danger-full-access` without explicit user approval.
- **No secrets**: Never include API keys, credentials, or private participant data in prompts sent to Codex.
- **Startup hang prevention**: The bridge passes `--ignore-user-config` and `-c approval_policy="never"` by default so headless calls do not stall waiting on desktop-only MCP pipes (like `node_repl`). Pass `--keep-user-config` only if desktop MCP tools from `config.toml` are explicitly required.
