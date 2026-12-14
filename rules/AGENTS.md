# PM-OS 2.2 — 五层一体 AI 产品经理工作流协作规则

> 适用于 Antigravity、Claude Code、Codex、Cursor、Windsurf、Trae、CodeBuddy、Qoder。
> 开箱即用，无重型门禁负担——在任意项目目录直接用自然语言或 `/pm-run` 调用即可。

## 五层协同架构

1. **Commands（`commands/`）**：`/pm-run` 端到端全自动流水线（探索→规划→PRD→并行红队→原型→验收→HTML PRD）+ `/pm-brainstorm` `/pm-prd` `/pm-redteam` `/pm-prototype` `/pm-change` `/pm-handoff` `/pm-measure`。
2. **Subagents（`agents/`）**：4 个隔离上下文独立评审官（`redteam-breaker` 破坏者、`redteam-bypasser` 绕过者、`arch-reviewer` 首席架构官、`ux-reviewer` 体验总监），拒绝“自己写自己审”。
3. **Skills（`skills/`）**：13 个自包含标准 `SKILL.md`，按需渐进加载，内置 16 份行业知识库、3 档 PRD 模板、React/Vue 原型套件与零依赖 HTML PRD 渲染器。
4. **Hooks（`hooks/` & `hooks.json`）**：无感非阻塞质量护栏——写完 PRD 自动检测占位符与 Mermaid 围栏闭合，温和提醒、绝不卡死。
5. **MCP（`.mcp.json` & `mcp_config.json`）**：内置 Playwright 浏览器实测与 Context7 文档查询，让 AI 既能写文档又能真点击验收原型。

## 核心工作准则

- **三档自适应**：`Quick`（一页纸快闪）/ `Standard`（常规迭代，默认）/ `Deep`（复杂交易系统 7 环生命周期 + 时间驱动态 + 正逆联动矩阵）。
- **先查行业库再动笔**：写 PRD 前运行 `pm-prd/scripts/domain_match.py "<业务关键词>"` 命中电商、支付清结算、ERP、OMS、会员、直播、SCRM、SaaS、营销、物流等规则。
- **人管拍板，AI 管重活**：范围与档位、红队 `P0` 漏洞、Demo 验收反馈三处停下请 PM 决策，其余环节连贯自动推进。
