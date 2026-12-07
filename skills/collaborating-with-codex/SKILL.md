---
name: collaborating-with-codex
description: >-
  Use when delegating heavy backend, algorithmic, or scientific computation implementation,
  code review, adversarial methodology review, or hard bug rescue to OpenAI Codex CLI
  (gpt-6.2-sol) while Gemini clarifies requirements, writes the structured Spec, verifies
  results locally, and communicates clearly with the user.
---

# Collaborating with Codex (Gemini Orchestrator + GPT-6.2-Sol Executor)

Use this skill for a high-efficiency two-role workflow:
- **Gemini (Orchestrator)**: Clarifies requirements, filters trivial work inline, packs minimal sliced context, invokes `gpt-6.2-sol`, runs local tests, and reports concisely.
- **Codex (`gpt-6.2-sol` via `./scripts/codex_bridge.py`)**: Handles deep algorithmic/scientific code, strict/adversarial reviews, and hard bug rescue.

## 1. Routing Gate (When to Delegate vs. Keep Inline)

Each `codex exec` call incurs ~27k input startup tokens (partially cached) plus round-trip latency. **Never delegate trivial work.**

| Task Type | Route | Why |
| :--- | :--- | :--- |
| Read/search files, < 3 file small edits, formatting, docs, UI/HTML | **Keep in Gemini** | Faster, zero dual-context overhead |
| Complex numerical/scientific algorithms, multi-file refactor design | **Codex (`patch` / `implement`)** | Stronger deep code synthesis |
| Pre-merge or post-experiment code & methodology audit | **Codex (`review` / `adversarial-review`)** | Independent second-model perspective |
| **Rescue rule**: Local fix failed **2 times** on the same bug | **Codex (`custom`, `high`)** | Breaks single-model tunnel vision |

## 2. Effort & Mode Matrix

Choose the lightest `--reasoning` level that fits the task (`gpt-6.2-sol` defaults to `medium`):

| Scenario | Recommended Flags | Notes |
| :--- | :--- | :--- |
| Blind design / experimental proposal (Turn 1) | `--mode discuss --reasoning high` | Omit `--ephemeral` to keep `session_id` |
| Cross-critique & debate (Turn 2–3) | `--mode critique --session-id <id> --reasoning high` | Converge without re-attaching files |
| Quick diff check / syntax & bug scan | `--mode review --reasoning low --ephemeral --git-diff` | Lowest latency & token cost |
| Standard algorithm / patch / feature | `--mode patch --reasoning medium` | Default balanced setting |
| Scientific methodology / data-leakage audit | `--mode adversarial-review --reasoning high --ephemeral` | Challenges assumptions & edge cases |
| Hard bug rescue / math-heavy kernel | `--mode custom --reasoning high` (or `xhigh` if asked) | Include exact traceback + minimal slice |

## 2B. Discuss-Before-Act Council (Gemini × Codex 双模型议事会)

Activate this flow when the user asks to **design or analyze an experiment**, evaluate competing architectures, or explicitly says **"先和 Codex 讨论再做"**:

1. **Independent Generation (Anti-Anchoring)**:
   - Gemini drafts its own independent experimental/analysis proposal FIRST before seeing Codex's output.
   - Simultaneously call `codex_bridge.py --mode discuss --reasoning high` (without `--ephemeral`) passing ONLY the user's goal and attached code/data slices—do **NOT** leak Gemini's proposal in Turn 1.
2. **Structured Cross-Critique (1–2 Rounds Max)**:
   - Compare Gemini's draft against Codex's proposal. Send agreements, concrete challenges, and edge-case questions via `--session-id <id> --mode critique`.
   - Cap debate at **at most 3 Codex turns total** (`discuss` + 1–2 `critique` turns) so it never loops endlessly.
3. **Human Decision Gate (Never Auto-Execute Unconfirmed Designs)**:
   - Present a concise Chinese **《讨论简报》** containing:
     - **达成共识的设计**（对照设置、指标、统计检验、边界保护）
     - **保留的分歧与取舍**（Gemini 观点 vs Codex 观点，及各自适用条件与利弊）
     - **待拍板事项 / 执行 Spec 草案**
   - Wait for user confirmation before switching to `--mode patch` / `--mode implement` (or writing to `.planning/<task-id>/` when `planning-with-files` applies).

## 3. Context Compression & Spec Discipline

Never dump entire large files or ask Codex to explore the repo itself (host sandboxes block Codex from spawning `pwsh`/`cmd` sub-shells):
- **Slice large files**: Use `--attach path:start-end` (e.g., `--attach train.py:120-210`) instead of full-file attachment whenever the relevant block is localized.
- **Use `--git-diff`**: Pass `--git-diff` (or `--git-diff HEAD~1` / `--git-diff --staged`) for review tasks instead of attaching unchanged code.
- **Keep Specs tight (4-line contract)**:
  - `Goal`: One-sentence objective
  - `Scope`: Exact files/functions and what NOT to touch
  - `Constraints`: Numerical tolerances, invariants, environment
  - `Output`: Exact format (`Concise bullets with line numbers` or `Unified Diff ONLY, no prose`)

```powershell
python "$env:USERPROFILE\.agents\skills\collaborating-with-codex\scripts\codex_bridge.py" `
  --cd "D:\path\to\project" `
  --mode review `
  --reasoning medium `
  --ephemeral `
  --attach "src\model.py:80-165" `
  --prompt-file "spec.md"
```

Add `--skip-git-repo-check` when `--cd` is not inside a Git repository.

## 4. Session Hygiene (`session_id` vs. `--ephemeral`)

- **One-shot checks/reviews**: Always pass `--ephemeral` so disposable reviews do not pollute disk history.
- **Iterative chains (`review -> patch -> refine`)**: Omit `--ephemeral` on turn 1, save `"session_id"`, and pass `--session-id "<id>"` on turns 2–3 (reusing ~75% cached context without re-attaching files).
- **Reset threshold**: Start a fresh session after **3 turns** or when switching to a different sub-task so context does not snowball.

## 5. Local Verification & Report

1. Inspect any returned diff/code; never apply unverified edits.
2. Run actual local tests/scripts (in Windows `pwsh` or WSL `~/miniconda3` as appropriate).
3. Report in plain Chinese: conclusion first, verified test outputs, and any remaining caveats.

## Guardrails

- **Default model & reasoning**: `gpt-6.2-sol`, `--reasoning medium` (supports `low | medium | high | xhigh | max | ultra`).
- **Default sandbox**: `read-only`; never pass `--sandbox danger-full-access` without explicit user consent.
- **No secrets**: Strip API keys, credentials, and private participant data before sending prompts.
- **Headless reliability**: Bridge uses `--ignore-user-config` + `-c approval_policy="never"` by default so desktop MCP pipes (like `node_repl`) do not stall execution.
