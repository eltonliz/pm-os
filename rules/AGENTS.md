# PM-OS 3.2 — Spec-IR 驱动的五层一体 AI 产品经理工作流协作规则

> 适用于 Antigravity、Claude Code、Codex、Cursor、Windsurf、Trae、CodeBuddy、Qoder。
> 开箱即用，零第三方 Python 依赖（内置 `yaml_lite.py`），在任意项目目录用自然语言或 `/pm-run` 调用即可。

## 五层协同架构

1. **Commands（`commands/`，10 个）**：`/pm-run` 端到端全自动流水线 + `/pm-brainstorm` `/pm-prd` `/pm-redteam` `/pm-prototype` `/pm-qa` `/pm-change` `/pm-handoff` `/pm-save` `/pm-upgrade`。
2. **Subagents（`agents/`，6 个）**：6 个只读隔离上下文评审官——4 常驻（`redteam-breaker` 破坏者、`redteam-bypasser` 绕过者、`arch-reviewer` 首席架构官、`ux-reviewer` 体验总监）+ 2 按需（`ai-eval-reviewer` AI 评测安全官、`compliance-reviewer` 行业合规审计官），拒绝“自己写自己审”。
3. **Skills（`skills/`，14 个）**：14 个自包含工程级 `SKILL.md`（内置澄清门禁、反水词黑名单与出口门禁），自带 27 份行业知识库（覆盖 23 类活跃领域含 B 端全行业与 AI 产品）、19 条可执行行业/AI/合规红线断言库、Spec-IR 校验/编译引擎（含 6 类纯中文独立 SVG 矢量图直显、React `inline-dist` 单文件离线、`FilterBar`/`PaginationBar`/`BlueprintGalleryPage`/`MobilePhoneFrame`、`PROTO-FILE-01`/`PROTO-SYS-01`/`PROTO-PRD-01`/`PROTO-LANG-01`/`PROTO-FILTER-01`/`PROTO-DIAGRAM-01` 门禁）、Brownfield 基线提取与 Diff 引擎、路由跳转级攻击测试生成器、React/Vue 原型套件、零依赖 HTML PRD 渲染器与研发交接编译器。
4. **Hooks（`hooks/` & `hooks.json`，3 个）**：三护栏无感运行——`prd_guard.py` 在写完 PRD/`*.spec.yaml` 后自动查占位符、Mermaid 围栏与 `spec_lint.py`；`memory_sync.py` 在会话暂停/退出（`Stop`/`SessionEnd`/`PostInvocation`）时自动将变动产物按日期追加写入 `docs/99-memory/daily/YYYY-MM-DD.md`；`update_check.py` 每 24h 静默比对 GitHub `VERSION` 并配合 `scripts/pm_os_update.py` 支持自动升级。
5. **MCP（`.mcp.json` & `mcp_config.json`）**：内置 Playwright 浏览器实测与 Context7 文档查询，让 AI 既能编译规格又能真点击验收原型。

## 核心工作准则

- **先访谈、后定制（选择题优先 + 自动带“其他”自由输入）**：接到新项目或模糊需求（如“我想做 SCRM”）时，**严禁直接套知识库模板，也严禁一上来拷问“北极星指标/止损线”**。必须先在 **Stage 0** 使用宿主原生选择题工具（Antigravity `ask_question` / Claude Code `AskUserQuestion`，自动提供「其他」自由输入，勿在选项中重复手写“其他”；无原生组件时用编号列表+末项“其他：请直接输入”）发起 3~4 道单选/多选题，问清：**具体场景痛点、最想做的核心/个性化功能、定制模式（垂直极简 / 行业底座+局部定制 / 先看标杆再勾选）、边界与对接**。后续 3 个拍板点同样优先用选择题呈现。
- **三层定制优先级（知识库当护栏，不当死模板）**：始终遵守 **`P0 用户个性化定制` > `P1 行业知识库防呆红线（只防资损/越权/死锁，不替用户定产品形态）` > `P2 竞品标杆参考（按需借鉴，绝不强塞）`**。用户明确裁剪的标准模块写入 `excluded_standard_modules`，下游 `pm-prd` / `pm-prototype` 严禁擅自加回。
- **三档自适应**：`Quick`（≤3 人日一页纸快闪）/ `Standard`（常规迭代，默认，强制 Spec-IR）/ `Deep`（复杂交易/清结算/ERP/多租户系统，7 环生命周期 + 时间驱动态 + 二维逆向矩阵 + 三数一致对账）。
- **算力重心理念（黄金 7 步工程流水线 + 外部引擎联动）**：先由 `pm-discover` 完成个性化需求访谈（并按用户选择的定制模式按需联网对标标杆命名）→ `pm-prd` 冻结完整 Spec-IR（主数据/主子表/算法/分录/SLA）并用 `diagram-design` 默认精绘 5 类图 → `pm-ux` 用 `ui-ux-pro-max` 冻结页面总账 → 基于 `html-starter/prototype-shell.html` 按「搭全局框架 → 按业务闭环分批出原型 → 补异常与四维权限 → 多角色真浏览器走查 → 高保真打磨」施工，内嵌完整 4-Tab 页面级 PRD 抽屉；重型 OpenAPI 与交接包在 Stage 6 由脚本确定性编译。
- **先查行业库与存量基线，再动笔**：完成 Stage 0 个性化需求访谈后，运行 `pm-prd/scripts/domain_match.py "<业务关键词>"` 仅作为防呆护栏与积木参考；存量项目改版先运行 `pm-change/scripts/baseline_extract.py` 提取 `baseline.spec.yaml`。
- **单一事实源（Spec-IR）确定性编译**：Standard/Deep 档先写 `*.spec.yaml` → 跑通 `spec_lint.py`（0 P0 阻断项）→ 用 `spec_to_prd.py` 一次性编译 Markdown/HTML PRD、OpenAPI 3.0.3、TypeScript 状态机 Guard 与测试用例集，原型必须直接 `import spec-generated.ts`。
- **人管拍板，AI 管重活**：仅在 ① P0 范围与方案分歧、② 红队 P0 漏洞、③ Demo 验收反馈三处停下请 PM 拍板，其余环节按过关门禁连贯推进。
- **长久记忆双层铁律**：新会话开场优先读取 `docs/99-memory/MEMORY.md` 恢复上下文；每完成一个阶段门禁或 PM 拍板时自动更新 `MEMORY.md`（≤200 行，新决策覆写旧决策）并按日期追加 `docs/99-memory/daily/YYYY-MM-DD.md`；退出前可用 `/pm-save` 收尾（`hooks/memory_sync.py` 自动兜底文件变更快照）。严禁将密钥、密码、Token 等敏感信息写入记忆。
- **插件自身升级文档同步铁律**：每次对 `pm-os` 仓库进行功能升级或发版时，**必须同步更新** `VERSION`、`plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`、`README.md` 与 `.github/workflows/validate.yml`（含命令/技能计数与 `VERSION` 一致性断言），推送后同步更新本机插件与 IDE 目录，严禁只改代码或只升版本号而遗漏 `docs/` 手册与架构文档。
