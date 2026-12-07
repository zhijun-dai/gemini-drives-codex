# 全局工作偏好（参考模板）

## 工作文件与环境分工

- 工作文件（项目、文档、数据）放在 Windows 侧，WSL 通过 `/mnt/...` 访问
- 开发命令与科研 Python 环境优先在 WSL 运行；Windows 侧 Antigravity 代理默认使用 `pwsh`，需要 Bash 时可显式调用 Git Bash

## 数据与规则同步

- Windows 与 WSL 的 Codex 数据目录（`.codex/`）各自独立，不共用 `.sqlite` 数据库与会话目录
- 仅同步纯文本规则（`AGENTS.md` / `CLAUDE.md` / `GEMINI.md`）和 `skills/`

## 协作模式

- 需求澄清、Spec 编写、结果验收与人话总结由 Antigravity（Gemini）负责
- 重型实现、复杂算法与严格/对抗式审查通过 `collaborating-with-codex` 委派给 `gpt-6.2-sol`
- 跨端或跨会话的科研计划与交接记录落在项目目录的 `.planning/<task-id>/`
