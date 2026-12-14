# Changelog

## 2.1.0 — 2026-12-14

### 新增
- `pm-measure` Skill 与 `/pm-measure` 命令：上线复盘、埋点验收、A/B 实验、AI 功能评测。
- AI 智能客服领域知识库（会话/工单 SLA/知识库/RAG/转人工），修复“AI客服 工单”被误匹配为 ERP 制造工单。
- `agents-claude/`：Claude Code 格式的 4 个评审 Subagent（`tools: Read, Grep, Glob`），与 Antigravity 格式 `agents/` 分开维护。
- `scripts/validate.py` 本地一键校验、`evals/cases.yml` 行为评测用例、`examples/` 示例说明。
- `CONTRIBUTING.md`、`SECURITY.md`、`.gitignore`。

### 修复与收紧
- MCP 包版本锁定（Playwright 0.0.87 / Context7 4.9.9），移除 `@latest` 漂移。
- 安装脚本支持 `--dry-run` / `-DryRun`，覆盖已有 Skill 前自动备份，不再直接 `rm -rf`。
- PRD 护栏 Hook 忽略代码块内引用的占位符示例，减少误报。
- 原型后端模板默认仅监听本机、CORS 仅允许本地开发域名、依赖加版本上界。
- 文案校准：Skills 12 个、命令 8 个、行业知识文件 16 份；移除无实测依据的百分比与时效宣称。
