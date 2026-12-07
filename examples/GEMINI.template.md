# 全局工作偏好（参考模板）

## 工作文件与环境分工

- 工作文件（项目、文档、数据）放在 Windows 侧，WSL 通过 `/mnt/...` 访问
- 开发命令与科研 Python 环境优先在 WSL 运行；Windows 侧 Antigravity 代理默认使用 `pwsh`，需要 Bash 时可显式调用 Git Bash

## 数据与规则同步

- Windows 与 WSL 的 Codex 数据目录（`.codex/`）各自独立，不共用 `.sqlite` 数据库与会话目录
- 仅同步纯文本规则（`AGENTS.md` / `CLAUDE.md` / `GEMINI.md`）和 `skills/`

## 协作与效率路由规则

- 需求澄清、Spec 编写、简单查读（< 3 个文件小修）、结果验收与人话总结由 Antigravity（Gemini）直接完成，不启动 Codex
- 重型科研算法实现、严苛/对抗性方法论审查（`adversarial-review`）或同一 Bug 本地连修 2 次未果时，激活 `collaborating-with-codex`，通过 `--attach path:start-end` / `--git-diff` 精准传上下文并按难度选用 `low` / `medium` / `high` 调用 `gpt-6.2-sol`
- 涉及实验设计、分析规划或要求“先和 Codex 讨论再做”时，先防锚定独立提案（`--mode discuss`），再 1–2 轮交叉质询（`--mode critique --session-id`），汇总共识与分歧交由用户拍板后再执行
- 跨端或跨会话的科研计划与交接记录落在项目目录的 `.planning/<task-id>/`
