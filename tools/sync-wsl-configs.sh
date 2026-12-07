#!/usr/bin/env bash
set -euo pipefail

# Fast pure-text sync between WSL and Windows agent configs/skills.
# Packs skills into a single tar bundle on native FS to avoid slow 9P small-file I/O.
# NEVER syncs .sqlite, locks, sessions/, memories/, auth.json, or config.toml.

if [[ -z "${WIN_HOME:-}" ]]; then
  if command -v wslpath >/dev/null 2>&1 && command -v cmd.exe >/dev/null 2>&1; then
    WIN_USERPROFILE="$(cmd.exe /c "echo %USERPROFILE%" 2>/dev/null | tr -d '\r')"
    WIN_HOME="$(wslpath -u "$WIN_USERPROFILE")"
  else
    WIN_HOME="/mnt/c/Users/${USER}"
  fi
fi

WSL_HOME="${HOME}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

WIN_AGENTS_DIR="${WIN_HOME}/.agents"
WIN_AGENTS_SKILLS="${WIN_AGENTS_DIR}/skills"
WIN_CODEX_SKILLS="${WIN_HOME}/.codex/skills"
WIN_CLAUDE_SKILLS="${WIN_HOME}/.claude/skills"

WIN_AGENTS_MD="${WIN_HOME}/.codex/AGENTS.md"
WIN_CLAUDE_MD="${WIN_HOME}/.claude/CLAUDE.md"
WIN_GEMINI_MD="${WIN_HOME}/.gemini/config/GEMINI.md"

WSL_AGENTS_SKILLS="${WSL_HOME}/.agents/skills"
WSL_CODEX_SKILLS="${WSL_HOME}/.codex/skills"
WSL_CLAUDE_SKILLS="${WSL_HOME}/.claude/skills"

WSL_AGENTS_MD="${WSL_HOME}/.codex/AGENTS.md"
WSL_CLAUDE_MD="${WSL_HOME}/.claude/CLAUDE.md"

BUNDLE_WSL_TO_WIN="${WIN_AGENTS_DIR}/_wsl_skills_bundle.tar"
APPLY_PS1_WIN="${WIN_AGENTS_DIR}/apply-win-bundle.ps1"

MODE=""
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage:
  bash sync-wsl-configs.sh --from-wsl [--dry-run]
  bash sync-wsl-configs.sh --from-win [--dry-run]

Environment:
  WIN_HOME   Optional override for Windows user home inside WSL (e.g. /mnt/c/Users/Alice)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --from-wsl) MODE="from-wsl"; shift ;;
    --from-win) MODE="from-win"; shift ;;
    --dry-run)  DRY_RUN=1; shift ;;
    -h|--help)  usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ -z "${MODE}" ]]; then
  usage
  exit 1
fi

if [[ ! -d "${WIN_HOME}" ]]; then
  echo "Error: ${WIN_HOME} not found. Set WIN_HOME=/mnt/c/Users/<Name> and run inside WSL." >&2
  exit 1
fi

TS="$(date +%Y%m%d_%H%M%S)"

backup_if_changed() {
  local src="$1"
  local dst="$2"
  if [[ -f "$dst" ]] && ! cmp -s "$src" "$dst"; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[dry-run] backup $dst -> ${dst}.bak_${TS}"
    else
      cp -f "$dst" "${dst}.bak_${TS}"
    fi
  fi
}

stage_dir_ext4() {
  local src="$1"
  local dst="$2"
  [[ -d "$src" ]] || return 0
  if command -v rsync >/dev/null 2>&1; then
    rsync -aL \
      --exclude='.system' \
      --exclude='.git' \
      --exclude='__pycache__' \
      --exclude='node_modules' \
      --exclude='.venv' \
      --exclude='*.pyc' \
      "$src/" "$dst/"
  else
    for d in "$src"/*/; do
      [[ -d "$d" ]] || continue
      local b
      b="$(basename "$d")"
      [[ "$b" == ".system" ]] && continue
      rm -rf "${dst:?}/${b}"
      cp -aL "$d" "${dst}/${b}"
    done
  fi
}

write_gemini_md_from() {
  local src_agents="$1"
  local dst_gemini="$2"
  [[ -f "$src_agents" ]] || return 0
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] update GEMINI.md from $src_agents -> $dst_gemini"
    return 0
  fi
  mkdir -p "$(dirname "$dst_gemini")"
  local tmp_g
  tmp_g="$(mktemp)"
  cp -f "$src_agents" "$tmp_g"
  backup_if_changed "$tmp_g" "$dst_gemini"
  mv -f "$tmp_g" "$dst_gemini"
}

if [[ "$MODE" == "from-wsl" ]]; then
  echo "=== Syncing WSL -> Windows ($WIN_HOME) ==="

  SRC_MD=""
  if [[ -f "$WSL_AGENTS_MD" ]]; then
    SRC_MD="$WSL_AGENTS_MD"
  elif [[ -f "$WSL_CLAUDE_MD" ]]; then
    SRC_MD="$WSL_CLAUDE_MD"
  fi

  if [[ -n "$SRC_MD" ]]; then
    for dst in "$WIN_AGENTS_MD" "$WIN_CLAUDE_MD"; do
      if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "[dry-run] sync $SRC_MD -> $dst"
      else
        backup_if_changed "$SRC_MD" "$dst"
        mkdir -p "$(dirname "$dst")"
        cp -f "$SRC_MD" "$dst"
      fi
    done
    write_gemini_md_from "$SRC_MD" "$WIN_GEMINI_MD"
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] pack skills -> $BUNDLE_WSL_TO_WIN and unpack on Windows NTFS"
    exit 0
  fi

  STAGE_TMP="$(mktemp -d)"
  trap 'rm -rf "$STAGE_TMP"' EXIT
  for src in "$WSL_CLAUDE_SKILLS" "$WSL_CODEX_SKILLS" "$WSL_AGENTS_SKILLS"; do
    stage_dir_ext4 "$src" "$STAGE_TMP"
  done

  mkdir -p "$WIN_AGENTS_DIR"
  tar -cf "$BUNDLE_WSL_TO_WIN" -C "$STAGE_TMP" .

  PS_TARGET="$APPLY_PS1_WIN"
  if [[ ! -f "$PS_TARGET" ]] && [[ -f "${SCRIPT_DIR}/apply-win-bundle.ps1" ]]; then
    PS_TARGET="${SCRIPT_DIR}/apply-win-bundle.ps1"
  fi

  if command -v powershell.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1 && [[ -f "$PS_TARGET" ]]; then
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w "$PS_TARGET")" -BundlePath "$(wslpath -w "$BUNDLE_WSL_TO_WIN")"
  else
    echo "Bundle ready at $BUNDLE_WSL_TO_WIN; run apply-win-bundle.ps1 on Windows."
  fi

elif [[ "$MODE" == "from-win" ]]; then
  echo "=== Syncing Windows ($WIN_HOME) -> WSL ==="

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] sync $WIN_AGENTS_MD and $WIN_AGENTS_SKILLS -> WSL"
    exit 0
  fi

  if [[ -f "$WIN_AGENTS_MD" ]]; then
    for dst in "$WSL_AGENTS_MD" "$WSL_CLAUDE_MD"; do
      backup_if_changed "$WIN_AGENTS_MD" "$dst"
      mkdir -p "$(dirname "$dst")"
      cp -f "$WIN_AGENTS_MD" "$dst"
    done
  fi

  WIN_BUNDLE="${WIN_AGENTS_DIR}/_win_skills_bundle.tar"
  tar --exclude='.system' --exclude='.git' --exclude='__pycache__' --exclude='node_modules' \
    -cf "$WIN_BUNDLE" -C "$WIN_AGENTS_SKILLS" .

  STAGE_TMP="$(mktemp -d)"
  trap 'rm -rf "$STAGE_TMP"' EXIT
  tar -xf "$WIN_BUNDLE" -C "$STAGE_TMP"
  rm -f "$WIN_BUNDLE"

  for dst in "$WSL_AGENTS_SKILLS" "$WSL_CODEX_SKILLS" "$WSL_CLAUDE_SKILLS"; do
    mkdir -p "$dst"
    stage_dir_ext4 "$STAGE_TMP" "$dst"
  done

  echo "Done (Windows -> WSL)."
fi
