# Changelog

## 2.3.0 — 2026-12-14

- `pm-intake` 作答方式：优先原生可点击选择 UI，互斥决策单选、可叠加范围多选、保留自由补充，整轮一次提交；无选择 UI 才退回文本。

### 变更
- `pm-intake` 追问下限升级：至少 3 轮、每轮至少 5 题、总计约 20 题才可收敛（完整文档或用户明确跳过除外），每轮汇报追问进度与完整度变化；题库扩充至 3 轮完整题组。

### 新增
- `prd-b2b-template.md`：对照大厂 PRD 补齐文档信息、价值论证、范围版本、页面交互、字段字典、接口集成、埋点验收、异常风控、上线回滚、运营配置、验收汇总与完整性自检。
- `prd-ai-template.md`：AI 产品专用模板，含能力边界与拒答、置信分级、评测集与通过线、失败路径兜底表、成本预算与熔断、模型变更灰度校准。
- `pm-prd` 增加模板选择逻辑：先分 B 端确定性 / AI 概率性 / 混合型，再定 Quick/Standard/Deep 深度。

## 2.2.0 — 2026-12-14

### 新增
- `pm-intake` 需求澄清追问 Skill 与 `/pm-intake` 命令：一句话想法先做 D1-D8 完整度评分，信息不足时选择题连续追问（每轮至多 4 题、推荐项+自由补充、自适应分支），产出《需求澄清确认稿》并经拍板点 ⓪ 确认后才允许脑暴；附题库与记账 APP 追问示例。
- `pm-workflow` / `/pm-run` 增加 Stage 0 硬门禁；`pm-discover` 增加前置门禁，脑暴发现关键未知退回补问。

### 变更
- Skills 13 个、命令 9 个；校验脚本与 CI 计数同步。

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
