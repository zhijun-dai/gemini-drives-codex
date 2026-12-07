# Gemini Drives Codex (`gemini-drives-codex`)

让 **Gemini（Antigravity）** 负责人类友好对话、需求澄清、结构化 Spec 编写与本地测试验收；让 **OpenAI Codex CLI（默认 `gpt-6.2-sol`，`medium` 推理）** 负责重型后端开发、科研计算实现与严格/对抗式代码审查。

> 设计参考了社区 `GuDaStudio/skills`（`collaborating-with-codex`）与 `openai/codex-plugin-cc` 的审查模式，并针对 **Codex CLI ≥ 0.154.0** 与 **Windows + WSL** 实际踩坑做了专门适配。

---

## 为什么不用官方 `codex mcp-server`？

- OpenAI 已在 **Codex CLI v0.154.0** 中移除了 `codex mcp-server` 子命令，旧教程中的 MCP Server 挂法在新版 CLI 上会直接退回交互模式并报 `stdin is not a terminal`。
- 本仓库改用 **标准 `SKILL.md` + `codex exec --json` / `codex exec resume` Python 桥接脚本**，零第三方依赖、跨平台通用，且同时解决了 Windows/Antigravity 环境下的 4 个常见问题：
  1. **绕开桌面 MCP 管道 120s 挂起**：默认传入 `--ignore-user-config`（仍会读取 `$CODEX_HOME` 认证信息）与 `-c approval_policy="never"`，避免 `config.toml` 中桌面端 MCP（如 `node_repl`）拖死无头调用。
  2. **绕开 Windows `stdin` 阻塞**：通过标准输入（`-`）传入 prompt 并立即关闭 EOF，避免卡在 `Reading additional input from stdin...`。
  3. **`--attach <file[:start-end]>` 与 `--git-diff` 精准上下文压缩**：Antigravity 沙箱可能拦截 Codex 子进程再次拉起 `pwsh`/`cmd` 读文件；通过 `--attach` 精确切片附带行号，或 `--git-diff` 直传变更，省去重试并大幅降低 Input Token。
  4. **多轮会话与非 Git 目录兼容**：自动提取 `thread_id` 作为 `session_id`，并在 `codex exec resume` 时透传 `--skip-git-repo-check`。
  5. **防浪费路由门禁**：简单查读与 `< 3` 个文件的小修由 Gemini 直接完成；复杂算法、对抗性方法论审查、以及本地连修 2 次未果的 Rescue 再路由给 `gpt-6.2-sol`，并按场景动态选择 `low` / `medium` / `high` + `--ephemeral`。

---

## 目录结构

```text
gemini-drives-codex/
├── README.md
├── .gitignore
├── skills/
│   └── collaborating-with-codex/
│       ├── SKILL.md                 # Antigravity / Agent Skills 规范工作流定义
│       └── scripts/
│           └── codex_bridge.py      # codex exec / resume 跨平台桥接脚本（仅标准库）
├── tools/                           # 可选：Windows <-> WSL 纯文本规则与技能同步工具
│   ├── sync-wsl-configs.sh          # WSL 侧打包同步脚本（绝不同步 .sqlite / 会话）
│   └── apply-win-bundle.ps1         # Windows NTFS UTF-8 解压分发脚本
└── examples/
    └── GEMINI.template.md           # Antigravity 全局规则参考模板
```

---

## 快速安装

### 1. 安装 Skill 到 Antigravity

将 `skills/collaborating-with-codex` 复制到全局 `.agents/skills/`（或单项目 `.agents/skills/`）：

```powershell
Copy-Item -Recurse ".\skills\collaborating-with-codex" "$env:USERPROFILE\.agents\skills\collaborating-with-codex"
```

*(注意：在 Windows 下请使用实体目录拷贝，不要用 Junction 软链接，否则 Antigravity 的目录扫描器会跳过。)*

### 2. 前置条件

- 已安装并登录 `codex` CLI（`codex login`）
- Python 3.10+

---

## 四阶段工作流与参数

1. **Clarify**：Gemini 先与用户澄清输入/输出、目标文件范围与验收标准。
2. **Spec**：生成明确、有边界的任务交办单写入临时 UTF-8 文件。
3. **Delegate**：调用 `codex_bridge.py` 派发给 `gpt-6.2-sol`：

```powershell
python "$HOME/.agents/skills/collaborating-with-codex/scripts/codex_bridge.py" `
  --cd "D:\path\to\project" `
  --mode review `
  --attach "src/target.py" `
  --prompt-file "spec.md"
```

- **`--model`**：默认 `gpt-6.2-sol`
- **`--reasoning`**：默认 `medium`，支持 `low | medium | high | xhigh | max | ultra`
- **`--mode`**：
  - `discuss`：防锚定独立提案（用于实验设计/方案探讨第 1 轮，建议配合 `--reasoning high` 且不加 `--ephemeral`）
  - `critique`：议事会第 2–3 轮交叉质询（复用 `--session-id`，以证据反驳盲从）
  - `review`：只读代码与统计/科研正确性审查
  - `adversarial-review`：对抗式方法论审查（数据泄漏、数值稳定性、边界失效、并发风险）
  - `patch`：只输出 Unified Diff Patch，不直接改盘
  - `implement`：在 `--sandbox workspace-write` 下直接落地修改
  - `custom`：通用诊断与第二意见
- **`--session-id <id>`**：复用上一轮返回的 `session_id` 多轮续聊（注意首轮不要传 `--ephemeral`）

4. **Verify**：Gemini 在本地应用补丁并运行测试/脚本，验证通过后再用简明中文向用户汇报。

---

## Windows + WSL 跨端同步工具（可选）

如果同时在 Windows 桌面端（Antigravity / Codex App）和 WSL 里工作，可使用 `tools/sync-wsl-configs.sh` 仅同步纯文本规则（`AGENTS.md` / `CLAUDE.md` / `GEMINI.md`）与 `skills/`（采用单包 `.tar` + Windows 原生 UTF-8 解压，避免 `/mnt/c/` 9P 协议大量小文件卡顿与 `bsdtar` 中文编码问题）：

```bash
# 从 WSL 同步回 Windows
bash sync-wsl-configs.sh --from-wsl

# 从 Windows 推回 WSL
bash sync-wsl-configs.sh --from-win
```
