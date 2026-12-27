# PM-OS 3.8 — Spec-IR 驱动的五层一体 AI 产品经理工作流协作规则

> 适用于 Antigravity、Claude Code、Codex、Cursor、Windsurf、Trae、CodeBuddy、WorkBuddy、Qoder。
> 开箱即用，零第三方 Python 依赖（内置 `yaml_lite.py`），在任意项目目录用自然语言直达 `pm-workflow` 等 15 个 Skills（Claude Code 亦支持 `/pm-run` 等 13 个斜杠命令）。

## 五层协同架构

1. **Commands（`commands/`，13 个 · Claude Code 原生快捷命令）**：`/pm-run`（直达 `pm-workflow` 全链路总控）+ `/pm-brainstorm` `/pm-prd` `/pm-redteam` `/pm-prototype` `/pm-qa` `/pm-change` `/pm-handoff` `/pm-learn` `/pm-launch` `/pm-pitfalls` `/pm-save` `/pm-upgrade`；Antigravity / Codex / Cursor 等全平台统一通过自然语言或 15 个 Skills 直接触发。
2. **Subagents（`agents/`，6 个）**：6 个只读隔离上下文评审官——4 常驻（`redteam-breaker` 破坏者、`redteam-bypasser` 绕过者、`arch-reviewer` 首席架构官、`ux-reviewer` 体验总监）+ 2 按需（`ai-eval-reviewer` AI 评测安全官、`compliance-reviewer` 行业合规审计官），拒绝“自己写自己审”。
3. **Skills（`skills/`，15 个）**：15 个自包含工程级 `SKILL.md`（内置需求体检纠偏、发布运营复盘 `pm-launch`、自动避坑指南 `pm-pitfalls` 与多格式学习报告 `pm-domain-learn`），自带 28 份行业知识库、45 条行业红线断言库、Spec-IR 同源校验/编译引擎（含动态场景泳道图与结构数据纯中文 `.svg`、React `inline-dist` 单文件离线、`FilterBar`/`PaginationBar`/`BlueprintGalleryPage`/`MobilePhoneFrame`、`PROTO-*` 门禁）、`change_scope_guard.py` 外科手术范围锁与快照回滚、`doc_ingest.py` 多格式解析引擎、路由跳转级攻击测试生成器与研发交接编译器。
4. **Hooks（`hooks/` & `hooks.json`，3 个）**：三护栏无感运行——`prd_guard.py` 在写完 PRD/`*.spec.yaml` 后自动查占位符、Mermaid 围栏与 `spec_lint.py`（Antigravity 轮首节流防单轮内重复刷屏）；`memory_sync.py` 在回合结束/退出（`Stop`/`SessionEnd`）时自动将变动产物按日期追加写入 `docs/99-memory/daily/YYYY-MM-DD.md`；`update_check.py` 在会话启动/结束（`SessionStart`/`Stop`）每 24h 静默比对 GitHub `VERSION` 并配合 `scripts/pm_os_update.py` 支持自动升级。
5. **MCP（`.mcp.json` & `mcp_config.json`）**：内置 Playwright 浏览器实测与 Context7 文档查询，让 AI 既能编译规格又能真点击验收原型。

## 核心工作准则

- **先访谈、后定制（选择题优先 + 自动带“其他”自由输入）**：接到新项目或模糊需求（如“我想做 SCRM”）时，**严禁直接套知识库模板，也严禁一上来拷问“北极星指标/止损线”**。必须先在 **Stage 0** 使用宿主原生选择题工具（Antigravity `ask_question` / Claude Code `AskUserQuestion`，自动提供「其他」自由输入，勿在选项中重复手写“其他”；无原生组件时用编号列表+末项“其他：请直接输入”）发起 最多 4 道单选/多选题（仅问缺失项，已确认则跳过），问清：**具体场景痛点、最想做的核心/个性化功能、定制模式（垂直极简 / 行业底座+局部定制 / 先看标杆再勾选）、边界与对接**。后续 3 个拍板点同样优先用选择题呈现。
- **三层定制优先级（知识库当护栏，不当死模板）**：始终遵守 **`P0 用户个性化定制` > `P1 行业知识库防呆红线（只防资损/越权/死锁，不替用户定产品形态）` > `P2 竞品标杆参考（按需借鉴，绝不强塞）`**。用户明确裁剪的标准模块写入 `excluded_standard_modules`，下游 `pm-prd` / `pm-prototype` 严禁擅自加回。
- **四档自适应与原型选型分水岭**：`Quick`（≤3 人日单点展示微调）/ **`Lite`（≤3 人日无资金/权限/库存/多租户/审批/AI 写风险的轻敏捷迭代，轻量 Spec + 至少 1 类异常 + 单 Pass 原型）** / `Standard`（常规迭代，默认，强制 Spec-IR）/ `Deep`（复杂交易/清结算/ERP/多租户系统，7 环生命周期 + 时间驱动态 + 二维逆向矩阵 + 三数一致对账）。≤ 5 页轻量原型默认零构建单文件 HTML，**> 5 页中大型 B 端原型优先用 React 工程栈（按页拆文件 + `inline-dist.mjs` 离线单文件打包）**。公共协议与单点评审/统一 QA 日志底线统一收口于 `docs/COMMON-PROTOCOLS.md`。
- **算力重心理念（双端分流工程流水线 + 默认零依赖引擎）**：先由 `pm-discover` 完成 Stage 0 个性化访谈与合理性体检 → `pm-prd` 冻结 Spec-IR（含 `business_flows` 五层闭环与 `FLOW-CLOSURE-01/02` 门禁）、生成 **纯中文 `.svg` 视图（`DIAG-00` 业务闭环/场景泳道图排第一 + 结构与数据图）** 并同步输出轻量 `openapi.yaml` 契约草案 → Stage 3 独立 Spec & 契约红队（Breaker/Bypasser/Arch + 按需 AI/合规；轻量无 Subagent 宿主支持 `--mode single-agent` 分级交付）与 Pytest 攻击生成 → `pm-ux` 优先激活可选增强 `ui-ux-pro-max`（未安装则回退内置 `ux-standards.yml` Design Token）并冻结页面总账 → 按 B 端（`prototype-shell.html`，顶栏无全局搜索、居中并排 Modal）/ C 端（`mobile-shell.html`，壳内外严格隔离 + 壳外左侧「功能树」+ 顶栏「流程图」大画布）+ **白底平铺纵滑 ①~⑥ 四级上下文「需求注释」抽屉** 分 Pass 1 闭环施工 + Pass 2 视觉精修 → Stage 4.5 由 `ux-reviewer` 对真实 UX 与原型做独立体验评审 → Stage 5 真浏览器 + Playwright 实测验收 → Stage 6 全量重编 HTML PRD / OpenAPI / TS 与研发交接包。
- **先查行业库与存量基线，再动笔**：完成 Stage 0 个性化需求访谈后，运行 `pm-prd/scripts/domain_match.py "<业务关键词>"` 仅作为防呆护栏与积木参考；存量项目改版先运行 `pm-change/scripts/baseline_extract.py` 提取 `baseline.spec.yaml`。
- **单一事实源（Spec-IR）同源编译**：Standard/Deep 档先写 `*.spec.yaml` → `spec_to_prd.py` 编译前自动运行 `spec_lint.py`（0 P0 才放行），并为所有编译产物写入源 Spec SHA256 指纹；**React 栈直接 `import spec-generated.ts` 消费 `GENERATED_PAGE_SPECS` 与 `ACCEPTED_RISKS`，单文件 HTML 同步内嵌状态机与页面规格**。
- **人管拍板，AI 管重活（Stage 0 + 3 个拍板点）**：仅在 **Stage 0 访谈建档** 及 ① P0 范围与方案分歧、② 红队 P0 漏洞、③ Demo 验收反馈这 3 个阶段拍板点停下请 PM 决策，工程边界给默认建议并入拍板点一次确认。
- **长久记忆与自动避坑双铁律**：新会话开场优先读取 `docs/99-memory/MEMORY.md` 与 `pitfall_engine.py --brief`；踩坑修复后默认写入**项目级 P1 避坑库**（`docs/99-memory/PITFALLS.yml`），**仅经用户明确确认后才加 `--scope global --confirm-global` 或 `--severity P0 --confirm-p0`**；修改已有原型前先打快照并用 `change_scope_guard.py verify` 锁死变更白名单（防改 A 误伤 B/C）；严禁将密钥、密码、Token 等敏感信息写入记忆、避坑库或快照。
- **插件自身升级文档同步铁律**：每次对 `pm-os` 仓库进行功能升级或发版时，**必须同步更新** `VERSION`、`plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`、`README.md` 与 `.github/workflows/validate.yml`（含命令/技能计数与 `VERSION` 一致性断言），推送后同步更新本机插件与 IDE 目录，严禁只改代码或只升版本号而遗漏 `docs/` 手册与架构文档。
