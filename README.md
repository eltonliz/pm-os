# <img src="./assets/logo.svg" width="32" align="absmiddle" alt="PM-OS" /> PM-OS 3.7.1 — Spec-IR 驱动的 AI 产品经理工作流插件

![Version](https://img.shields.io/badge/version-v3.7.1-2563EB)
![Python Deps](https://img.shields.io/badge/python%20deps-Zero%20Deps-10B981)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code%20%C2%B7%20Antigravity%20%C2%B7%20Cursor%20%C2%B7%20Codex-0F172A)
![License](https://img.shields.io/badge/license-MIT-64748B)

一套 **Spec-First 工程级五层工作流插件**：**13 个 Commands** + **6 个独立只读评审 Subagent（4 常驻 + 2 按需）** + **16 个工程级 Skills** + **28 份行业知识库（24 类活跃领域）** + **3 个自动化 Hooks** + **Playwright / Context7 MCP**。核心引擎内置 `yaml_lite.py`，**零第三方 Python 依赖**，不绑定特定工作区，适配 **Claude Code · Google Antigravity · OpenAI Codex · Cursor · Windsurf · Trae · CodeBuddy · WorkBuddy · Qoder**。

[10 秒安装](#-10-秒快速安装) · [五层架构](#️-五层一体架构) · [快速上手](#-快速上手) · [核心能力](#-pm-os-37-核心能力) · [完整文档](#-完整文档)

> [!TIP]
> **v3.7.1 更新亮点：按需访谈、变更追踪与严格交接**
> 只问未确认的问题，按需求版本从上次中断处继续。变更列出页面、字段、接口、角色和测试，严格交接核对独立评审回传、问题复审与生成契约。详见[继续工作与交接](docs/USER-GUIDE.md#继续工作与交接)。
>
> Quick 卡与任务入口共用风险判断，权限、核销和状态机变更会被拦截。严格交接保存逐分支证据指纹，未定稿或证据已变更的历史记录不能复用。规格差异报告优先呈现变更、风险、待拍板项与可沿用的确认。仅修改异常提示时，可从同一需求的全量实测版本[生成增量验收清单](docs/USER-GUIDE.md#增量验收)。重复判断条件和冲突状态转换会在编译期自动阻断。

---

## ⚡ 10 秒快速安装

### Claude Code（完整 5 层原生，最推荐）
```bash
/plugin marketplace add eltonliz/pm-os
/plugin install pm-os
```

### Google Antigravity（原生插件：Agents / Skills+Rules / Hooks / MCP）
```bash
agy plugin install https://github.com/eltonliz/pm-os
```

### 跨平台通用 CLI（Codex / Cursor / Windsurf / Trae / CodeBuddy / WorkBuddy / Qoder）
```bash
npx skills add eltonliz/pm-os
```

### 免 Node / 国内 AI IDE 一键安装（支持本地源码或远程）
- **macOS / Linux**：
  ```bash
  curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
  # 本地克隆后运行：bash install.sh（支持 --dry-run / --uninstall / --all）
  ```
- **Windows (PowerShell)**：
  ```powershell
  irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex
  ```

<details>
<summary>🔄 团队成员如何自动跟随升级（点击展开）</summary>

1. **Claude Code Marketplace 原生自动更新**：通过 `/plugin marketplace add eltonliz/pm-os` + `/plugin install pm-os` 安装后，可在 `/plugin` → **Marketplaces** → `pm-os-marketplace` 中打开 **Auto-update** 开关。作者递增 `VERSION` / `plugin.json` / `marketplace.json` 并推送 GitHub 后，Claude Code 启动时会自动拉取同步。
2. **Antigravity / Cursor / Codex / Trae 一键与 24h 自动升级**：
   - 安装时加 `--auto-update` 参数：`curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash -s -- --auto-update`
   - 或安装后输入 `/pm-upgrade --enable-auto`（会在 `~/.pm-os-update.json` 开启自动同步开关）。
   - 开启后内置的 `hooks/update_check.py` 每隔 **24 小时** 静默对比一次 GitHub `VERSION`（2 秒超时，离线零卡顿），检测到新版即后台更新全部已安装插件与技能目录，下一对话生效；未开启时仅提醒一行，绝不擅自覆写用户文件。

</details>

---

## 🏗️ 五层一体架构

| 层级 | 组件 | 核心职责 |
| :--- | :--- | :--- |
| **Layer 1 · Commands** | **13 个快捷命令** | `/pm-run` 端到端编排 + 12 个单点命令（覆盖脑暴、PRD、红队、原型、QA、变更、学习、避坑、交接、上线、记忆、升级） |
| **Layer 2 · Subagents** | **6 个独立只读评审官** | 4 常驻（`redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer`）+ 2 按需（`ai-eval-reviewer` / `compliance-reviewer`），隔离上下文拒绝自写自审 |
| **Layer 3 · Skills** | **16 个工程级 Skills** | Spec-IR 确定性编译（PRD / 7 类纯中文 SVG / OpenAPI / TS / 测试）、28 份行业库、45 条红线、变更范围锁与双端壳内外隔离原型底座 |
| **Layer 4 · Hooks** | **3 个自动化护栏** | `prd_guard.py` 写作质量拦截、`memory_sync.py` 跨会话自动记忆、`update_check.py` 24h 版本检查 |
| **Layer 5 · MCP** | **Playwright + Context7** | 真浏览器自动化点击验收原型 + 实时检索最新技术文档 |

---

## 🚀 快速上手

### 方式 A：一句话跑通全链路（推荐）
打开任意空白文件夹或存量项目目录，输入：

> **`/pm-run 帮我做一套电商会员积分与退款逆分账体系，走 Deep 档`**  
> （不支持斜杠命令的 IDE 直接说人话即可自动激活 `pm-workflow`）

AI 会自动完成需求访谈、行业库防呆检索、Spec-IR 建模编译与原型验收，并只在 **3 个核心拍板点** 停下来请你决策：
1. **拍板点 ①**：确认 `P0` 范围（VCU 最小闭环）、本期不做清单与核心方案分歧。
2. **拍板点 ②**：Stage 3 红队评审漏洞拍板（回写 `*.spec.yaml` 重编产物）+ Stage 4.5 UX 体验评审。
3. **拍板点 ③**：原型跑通冒烟与攻击测试后，逐条 `UC-xxx` 体验验收并导出交付包。

### 方式 B：单点高频快捷入口

| 命令 / 自然语言 | 核心能力 | 核心产物 |
| :--- | :--- | :--- |
| `/pm-brainstorm` / “帮我脑暴” | 按缺口提问选择题澄清 + 证据分级 OST + 4 视角对抗脑暴 | `docs/00-discover/` |
| `/pm-prd` / “写份 PRD” | 检索 28 份行业库 + 区分普通/AI PRD + 编译 PRD / OpenAPI / TS / 测试 | `docs/02-prd/` |
| `/pm-redteam` / “拉红队挑刺” | Stage 3 Spec & 契约红队 + Stage 4.5 UX 评审 + 生成攻击测试 | `docs/03-redteam/` |
| `/pm-prototype` / “做成能点的原型” | 默认单文件 HTML / React+Tailwind，直连 `spec-generated.ts` 与纯中文需求注释 | `prototype/` |
| `/pm-qa` / “模拟人工测试” | Playwright 真浏览器 6 项冒烟 + 探索性乱点剧本与截图留证 | `docs/05-demo/` |
| `/pm-change` / “需求改了 / 报 Bug” | 变更裁判 + `change_scope_guard.py` 范围锁防误伤 + 同源重编 | `docs/99-changes/` |
| `/pm-learn` / “学习这份文档” | 多格式（Word/Excel/PPT/XMind/MD/代码）解析与闭环诊断报告 | `docs/00-discover/` |
| `/pm-pitfalls` / “避坑指南” | 查看/沉淀避坑红线（默认项目级 P1；确认后可升全局自动拦截） | `PITFALLS.yml` |
| `/pm-handoff` / “导出 HTML PRD” | 交付完整性核验 + 单文件交互式 HTML PRD + 研发交接包 | `docs/06-handoff/` |
| `/pm-launch` / “准备上线 / 复盘” | GTM 发布协同、过审红线、灰度观察、客服 SOP 与 7/14/30 天复盘 | `docs/07-launch/` |
| `/pm-save` / “保存记忆” | 去重提炼常青主记忆 `MEMORY.md`（≤200 行）+ 当日工作日志 | `docs/99-memory/` |
| `/pm-upgrade` / “升级 pm-os” | 检查远端新版、一键更新本机插件/Skills，或开启 24h 自动更新 | 本机插件目录 |

---

## 💎 PM-OS 3.7 核心能力

1. **Spec-IR 同源编译与严格门禁**：`spec_to_prd.py` 编译前自动跑通 `spec_lint.py` 并写入源 Spec SHA256 指纹，同源生成 PRD / 7 类纯中文 SVG / OpenAPI / TS / 测试；单文件 HTML 同步执行 `PROTO-DOM-01` 与 `PROTO-COV-01` 门禁，支持 `--strict` 阻断缺项与 Quick 档 `--quick-prd` 出口。
2. **普通软件 & AI 产品双轨 PRD**：除 Quick / Standard / Deep 三档外，内置 AI 产品专版 `prd-ai-template.md` 与 `ai_spec` 区块（模型路由降级、RAG 检索权限、Agent 工具确认、Token SLA 与数据飞轮），兼顾治理与研发可编码细节。
3. **Brownfield 存量基线与影响面分析**：`baseline_extract.py` 自动扫描 OpenAPI / SQL DDL / Prisma / TS Interface / 路由与 `data-uc` 生成存量基线，`spec_diff.py` 精确算出影响半径与 `LIGHT / STANDARD / HEAVY` 变更定级。
4. **独立 6 角色评审团 + 可执行攻击测试**：Stage 3 先由 Breaker / Bypasser / Arch 与按需的 `ai-eval-reviewer`、`compliance-reviewer` 实审规格与契约并生成 Pytest；Stage 4.5 再由 `ux-reviewer` 实审原型并生成 Playwright 攻击测试（Stage 5 统一实跑）。
5. **28 份行业知识库 + 零 Python 依赖核心引擎**：覆盖 24 类活跃领域（15 份深度建模库 + 13 份行业避坑与 C 端护栏卡）及 45 条红线断言；内置 `yaml_lite.py`，核心校验与编译脚本仅需系统 Python 3 即可运行。

---

## 📚 完整文档

- **[产品经理使用手册 (`docs/USER-GUIDE.md`)](./docs/USER-GUIDE.md)**：全平台安装、Quick/Standard/Deep/AI 实战对话模板、Spec-IR 流水线与 28 份行业库速查。
- **[五层架构与团队扩展指南 (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)**：Spec-IR 编译器架构、双端自动 Lint Hook 原理、CI 回归与二次定制手册。
- **[GitHub 互补开源插件与 MCP 清单 (`ecosystem/github-plugins.md`)](./ecosystem/github-plugins.md)**：如何叠加社区工具与 MCP。

<details>
<summary>📁 查看仓库目录结构</summary>

```text
pm-os/
├── plugin.json / hooks.json / mcp_config.json   # Antigravity 原生插件配置（4 层原生）
├── .claude-plugin/ + .mcp.json + hooks/         # Claude Code 原生五层插件配置
├── commands/                                    # Layer 1: 13 个快捷命令（含 /pm-learn、/pm-launch 等）
├── agents/                                      # Layer 2: 6 个独立只读专业评审 Subagent（4 常驻 + 2 按需）
├── skills/                                      # Layer 3: 16 个工程级 Skill + 零依赖核心引擎脚本
├── scripts/pm_os_update.py & pitfall_engine.py  # 跨端自升级引擎 & 全局自动避坑指南引擎
├── docs/                                        # 产品经理使用手册与五层架构指南
├── rules/AGENTS.md                              # 跨平台核心协作规则
├── install.sh / install.ps1                     # macOS/Linux/Windows 零依赖一键安装脚本
└── ecosystem/                                   # GitHub 互补开源插件清单与 MCP 示例
```

</details>

## License & 说明

- 本项目内置的行业领域知识均为**通用业务建模抽象与实践总结**，不代表任何特定厂商或平台的官方文档。
- 开源协议：[MIT](./LICENSE)
