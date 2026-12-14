# PM-OS 3.0 — Spec-IR 驱动的五层一体 AI 产品经理工作流协作规则

> 适用于 Antigravity、Claude Code、Codex、Cursor、Windsurf、Trae、CodeBuddy、Qoder。
> 开箱即用，零第三方 Python 依赖（内置 `yaml_lite.py`），在任意项目目录用自然语言或 `/pm-run` 调用即可。

## 五层协同架构

1. **Commands（`commands/`）**：`/pm-run` 端到端全自动流水线（行业检索→探索规划→Spec-IR 建模与编译→独立只读评审团（4 常驻 + 2 按需）+ 攻击测试→UX 与原型→自动冒烟验收→HTML PRD 交接包）+ `/pm-brainstorm` `/pm-prd` `/pm-redteam` `/pm-prototype` `/pm-change` `/pm-handoff`。
2. **Subagents（`agents/`）**：6 个只读隔离上下文评审官——4 常驻（`redteam-breaker` 破坏者、`redteam-bypasser` 绕过者、`arch-reviewer` 首席架构官、`ux-reviewer` 体验总监）+ 2 按需（`ai-eval-reviewer` AI 评测安全官、`compliance-reviewer` 行业合规审计官），拒绝“自己写自己审”。
3. **Skills（`skills/`）**：11 个自包含工程级 `SKILL.md`（内置澄清门禁、反水词黑名单与出口门禁），自带 27 份行业知识库（覆盖 22 大领域含 B 端全行业与 AI 产品）、可执行行业/AI 红线断言库、Spec-IR 校验/编译引擎、Brownfield 基线提取与 Diff 引擎、可执行红队测试生成器、React/Vue 原型套件与零依赖 HTML PRD 渲染器。
4. **Hooks（`hooks/` & `hooks.json`）**：无感质量护栏——写完 Markdown PRD 自动检测占位符与 Mermaid 围栏闭合；写入/编辑 `*.spec.yaml` 时自动触发 `spec_lint.py` 静态校验，第一时间暴露状态机死锁/孤岛与行业红线违例。
5. **MCP（`.mcp.json` & `mcp_config.json`）**：内置 Playwright 浏览器实测与 Context7 文档查询，让 AI 既能编译规格又能真点击验收原型。

## 核心工作准则

- **三档自适应**：`Quick`（≤3 人日一页纸快闪）/ `Standard`（常规迭代，默认，强制 Spec-IR）/ `Deep`（复杂交易/清结算/ERP/多租户系统，7 环生命周期 + 时间驱动态 + 二维逆向矩阵 + 三数一致对账）。
- **先查行业库与存量基线，再动笔**：写 PRD 前先运行 `pm-prd/scripts/domain_match.py "<业务关键词>"`；存量项目改版先运行 `pm-change/scripts/baseline_extract.py` 提取 `baseline.spec.yaml`。
- **单一事实源（Spec-IR）确定性编译**：Standard/Deep 档先写 `*.spec.yaml` → 跑通 `spec_lint.py`（0 P0 阻断项）→ 用 `spec_to_prd.py` 一次性编译 Markdown/HTML PRD、OpenAPI 3.0.3、TypeScript 状态机 Guard 与测试用例集，原型必须直接 `import spec-generated.ts`。
- **人管拍板，AI 管重活**：仅在 ① P0 范围与方案分歧、② 红队 P0 漏洞、③ Demo 验收反馈三处停下请 PM 拍板，其余环节按过关门禁连贯推进。
