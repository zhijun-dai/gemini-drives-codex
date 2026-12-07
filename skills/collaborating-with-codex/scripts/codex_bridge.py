#!/usr/bin/env python3
"""Cross-platform bridge to invoke OpenAI Codex CLI (codex exec / resume) safely.

Designed for Gemini/Antigravity -> Codex (gpt-6.2-sol) delegation on Windows & WSL:
- Avoids Windows stdin hang by piping prompt via stdin (`-`).
- Avoids headless startup timeout caused by desktop-only MCP servers (e.g. node_repl)
  via `--ignore-user-config` by default (auth is still read from CODEX_HOME).
- Parses `--json` JSONL events into a clean JSON summary with `session_id` for multi-turn resume.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_MODEL = "gpt-6.2-sol"

MODE_PREAMBLES = {
    "custom": "",
    "discuss": (
        "ROLE: Independent senior research scientist and systems architect.\n"
        "TASK: Propose an independent, rigorous design or experimental/analysis plan from first principles "
        "based ONLY on the stated goal and attached context.\n"
        "OUTPUT CONTRACT: Structure concisely as:\n"
        "1) Proposed Design / Protocol\n"
        "2) Key Assumptions, Controls & Metrics\n"
        "3) Risks & Pitfalls (leakage, confounders, numerical/statistical failure modes)\n"
        "4) Open Questions to Debate\n"
        "CONSTRAINT: Do NOT modify files. Do not run shell commands if <attached_files> or <git_diff> are provided.\n\n"
    ),
    "critique": (
        "ROLE: Rigorous peer-challenger in a joint Gemini-Codex design council.\n"
        "TASK: Evaluate the peer's proposal/counter-arguments against your prior analysis. "
        "Do NOT yield just to be polite; back disagreements with concrete technical or statistical evidence.\n"
        "OUTPUT CONTRACT: Structure concisely as:\n"
        "1) Agreements\n"
        "2) Disagreements & Evidence\n"
        "3) Falsification Check / Minimal Compromise\n"
        "4) Updated Recommendation\n"
        "CONSTRAINT: Do NOT modify files.\n\n"
    ),
    "review": (
        "ROLE: Strict code and scientific computation reviewer.\n"
        "TASK: Inspect the provided/target code. Report concrete bugs, "
        "numerical/statistical pitfalls, edge cases, and missing checks with file paths and line numbers.\n"
        "CONSTRAINT: Do not modify files. If <attached_files> or <git_diff> are provided, review them directly without running shell commands. Be concise, skip preamble, and stay evidence-based.\n\n"
    ),
    "adversarial-review": (
        "ROLE: Adversarial technical & methodology reviewer.\n"
        "TASK: Actively challenge assumptions, experimental/statistical validity, "
        "data leakage, race conditions, numerical stability, and silent failure modes.\n"
        "CONSTRAINT: Do not modify files. If <attached_files> or <git_diff> are provided, review them directly without running shell commands. Prioritize high-impact risks over style nits.\n\n"
    ),
    "patch": (
        "ROLE: Senior backend & scientific software engineer.\n"
        "TASK: Implement the requested spec cleanly.\n"
        "OUTPUT CONTRACT: Return ONLY a valid Unified Diff Patch (and a brief verification checklist). "
        "Do NOT write files directly and do not run shell commands if <attached_files> or <git_diff> are provided.\n\n"
    ),
    "implement": (
        "ROLE: Senior backend & scientific software engineer.\n"
        "TASK: Implement the requested spec directly in the workspace, keeping edits strictly scoped.\n"
        "OUTPUT CONTRACT: Summarize changed files, exact checks run, and any remaining edge cases.\n\n"
    ),
}


def resolve_codex_bin() -> str:
    """Resolve codex executable cleanly on Windows (.cmd/.exe) and POSIX."""
    for candidate in ("codex.cmd", "codex.exe", "codex"):
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError("Could not find 'codex' or 'codex.cmd' in PATH.")


def parse_attach_spec(spec: str) -> tuple[str, int | None, int | None]:
    """Parse 'path' or 'path:start-end' without breaking Windows drive letters like 'D:\\...'."""
    if ":" in spec:
        head, tail = spec.rsplit(":", 1)
        if "-" in tail:
            s_part, e_part = tail.split("-", 1)
            if s_part.isdigit() and e_part.isdigit():
                return head, int(s_part), int(e_part)
    return spec, None, None


def resolve_path(raw_path: str, cd: str) -> Path:
    p = Path(raw_path)
    if not p.is_absolute() and cd:
        candidate = Path(cd) / p
        if candidate.exists():
            return candidate
    return p


def read_git_diff(cd: str, diff_ref: str) -> str:
    cmd = ["git", "diff"]
    if diff_ref and diff_ref != "working":
        cmd.extend(diff_ref.split())
    proc = subprocess.run(
        cmd,
        cwd=cd or ".",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def read_prompt(args: argparse.Namespace) -> str:
    if args.prompt_file:
        base = Path(args.prompt_file).read_text(encoding="utf-8")
    elif args.prompt is not None:
        base = args.prompt
    elif not sys.stdin.isatty():
        base = sys.stdin.read()
    else:
        raise ValueError("No prompt provided. Use --prompt, --prompt-file, or pipe via stdin.")

    sections = [base.rstrip()]

    if args.attach:
        sections.extend(["", "<attached_files>"])
        for spec in args.attach:
            raw_path, start_line, end_line = parse_attach_spec(spec)
            p = resolve_path(raw_path, args.cd)
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            if start_line is not None and end_line is not None:
                lo = max(1, start_line)
                hi = min(len(lines), end_line)
                numbered = "\n".join(f"{i}: {lines[i - 1]}" for i in range(lo, hi + 1))
                sections.append(f'<file path="{raw_path}" lines="{lo}-{hi}">\n{numbered}\n</file>')
            else:
                numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(lines, start=1))
                sections.append(f'<file path="{raw_path}">\n{numbered}\n</file>')
        sections.append("</attached_files>")

    if args.git_diff is not None:
        diff_text = read_git_diff(args.cd, args.git_diff)
        sections.extend(["", f'<git_diff ref="{args.git_diff}">', diff_text or "(no changes)", "</git_diff>"])

    return "\n".join(sections)


def build_command(codex_bin: str, args: argparse.Namespace) -> list[str]:
    is_resume = bool(args.session_id)
    cmd = [codex_bin, "exec"]
    if is_resume:
        cmd.append("resume")

    if not args.keep_user_config:
        cmd.append("--ignore-user-config")

    cmd.extend(["-m", args.model])

    if args.reasoning:
        cmd.extend(["-c", f'model_reasoning_effort="{args.reasoning}"'])

    cmd.extend(["-c", 'approval_policy="never"'])

    if args.skip_git_repo_check:
        cmd.append("--skip-git-repo-check")

    if not is_resume:
        cmd.extend(["-s", args.sandbox])
        if args.cd:
            cmd.extend(["-C", str(Path(args.cd).resolve())])
        if args.ephemeral:
            cmd.append("--ephemeral")

    cmd.append("--json")

    if is_resume:
        cmd.append(args.session_id)

    cmd.append("-")
    return cmd


def parse_jsonl_events(stdout: str) -> tuple[str | None, list[str], dict | None, list[str]]:
    session_id: str | None = None
    messages: list[str] = []
    usage: dict | None = None
    errors: list[str] = []

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue

        etype = event.get("type")
        if etype == "thread.started" and event.get("thread_id"):
            session_id = event["thread_id"]
        elif etype == "item.completed":
            item = event.get("item") or {}
            if item.get("type") == "agent_message" and item.get("text"):
                messages.append(item["text"])
        elif etype == "turn.completed":
            usage = event.get("usage")
        elif etype == "error":
            errors.append(str(event.get("message") or event))
        elif etype == "turn.failed":
            err = event.get("error") or event
            errors.append(str(err))

    return session_id, messages, usage, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Bridge script for Codex CLI (codex exec/resume)")
    parser.add_argument("--prompt", help="Task prompt text")
    parser.add_argument("--prompt-file", help="Path to UTF-8 file containing the task prompt")
    parser.add_argument(
        "--attach",
        action="append",
        default=[],
        help="Attach a file or line slice (path or path:start-end) into the prompt (repeatable)",
    )
    parser.add_argument(
        "--git-diff",
        nargs="?",
        const="working",
        default=None,
        help="Include git diff output in the prompt (optionally pass ref/args like 'HEAD~1' or '--staged')",
    )
    parser.add_argument("--cd", default=".", help="Working directory for Codex")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Codex model slug (default: {DEFAULT_MODEL})")
    parser.add_argument(
        "--reasoning",
        choices=["low", "medium", "high", "xhigh", "max", "ultra"],
        default="medium",
        help="model_reasoning_effort override (default: medium)",
    )
    parser.add_argument(
        "--sandbox",
        choices=["read-only", "workspace-write", "danger-full-access"],
        default="read-only",
        help="Sandbox mode for new sessions (default: read-only)",
    )
    parser.add_argument(
        "--mode",
        choices=list(MODE_PREAMBLES.keys()),
        default="custom",
        help="Workflow role/output contract preamble",
    )
    parser.add_argument("--session-id", help="Resume an existing Codex thread_id")
    parser.add_argument("--ephemeral", action="store_true", help="Do not persist session file on disk")
    parser.add_argument(
        "--skip-git-repo-check",
        action="store_true",
        help="Allow running outside a Git repository",
    )
    parser.add_argument(
        "--keep-user-config",
        action="store_true",
        help="Load ~/.codex/config.toml instead of passing --ignore-user-config",
    )
    parser.add_argument("--timeout", type=int, default=240, help="Timeout in seconds (default: 240)")

    args = parser.parse_args()

    try:
        codex_bin = resolve_codex_bin()
        raw_prompt = read_prompt(args)
    except Exception as exc:
        print(json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    preamble = MODE_PREAMBLES.get(args.mode, "")
    full_prompt = f"{preamble}{raw_prompt}".rstrip() + "\n"
    cmd = build_command(codex_bin, args)

    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")

    try:
        proc = subprocess.run(
            cmd,
            input=full_prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=args.timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        print(
            json.dumps(
                {
                    "success": False,
                    "error": f"Codex timed out after {args.timeout}s",
                    "model": args.model,
                    "session_id": args.session_id,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 124

    session_id, messages, usage, json_errors = parse_jsonl_events(proc.stdout)
    final_session_id = session_id or args.session_id
    combined_message = "\n\n".join(messages).strip()
    success = proc.returncode == 0 and bool(combined_message) and not json_errors

    stderr_lines = [
        ln for ln in proc.stderr.splitlines()
        if ln.strip() and "failed to clean up stale arg0" not in ln and "could not create PATH aliases" not in ln
    ]

    result = {
        "success": success,
        "session_id": final_session_id,
        "model": args.model,
        "mode": args.mode,
        "message": combined_message,
        "usage": usage,
        "returncode": proc.returncode,
        "errors": json_errors,
        "stderr_tail": "\n".join(stderr_lines[-10:]) if stderr_lines else "",
    }
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if success else (proc.returncode or 1)


if __name__ == "__main__":
    raise SystemExit(main())
