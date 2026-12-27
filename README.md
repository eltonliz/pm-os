# <img src="./assets/logo.svg" width="32" align="absmiddle" alt="PM-OS" /> PM-OS 3.8.0 — 输入一句话，产出研发能直接接的 PRD、流程图与可点原型

![Version](https://img.shields.io/badge/version-v3.8.0-2563EB)
![Python Deps](https://img.shields.io/badge/python%20deps-Zero%20Deps-10B981)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code%20%C2%B7%20Antigravity%20%C2%B7%20Cursor%20%C2%B7%20Codex%20%2B5-0F172A)
![License](https://img.shields.io/badge/license-MIT-64748B)

给产品经理用的 **AI 工程级工作流插件**：先拉 **6 个独立只读评审专家** 帮你挑刺防漏坑，再同源产出 **交互式 HTML PRD + 多张纯中文 SVG 矢量流程图（7 类基础图 + 场景泳道图）+ 真可点的单文件原型 + 研发接口契约与测试**。零第三方 Python 依赖，支持 **Claude Code · Google Antigravity · Cursor · Windsurf · Trae · Codex · CodeBuddy · WorkBuddy · Qoder**。

[先看成品](#-先看成品3-秒感受效果) · [对比普通 AI](#-为什么不直接问-chatgpt--deepseek-写-prd) · [10 秒安装](#-10-秒安装按习惯任选) · [快速上手](#-快速上手) · [完整文档](#-完整文档)

> [!IMPORTANT]
> **官方免费开源声明**：本项目唯一官方仓库为 [github.com/eltonliz/pm-os](https://github.com/eltonliz/pm-os)，**基础核心版永久免费、持续更新**，谨防第三方打包倒卖旧版。

---

## 👀 先看成品，3 秒感受效果

不用先装环境，直接点开 **[在线成品展厅（GitHub Pages）](https://eltonliz.github.io/pm-os/)** 就能体验（克隆仓库后双击 `showcase/index.html` 同样离线秒开）：

| 镇店标杆（纯净 B2B 销售转化型 SCRM · Deep 档） | 商业级交互原型 | 交互式 HTML PRD（含 10 图） | 研发契约与红队测试 |
| :--- | :--- | :--- | :--- |
| **云效 SCRM — B2B 客户与销售管理平台**（深藏青侧栏 + 靛蓝主色 + 冰灰画布） | [试玩原型](https://eltonliz.github.io/pm-os/b2b-scrm/prototype.html) | [在线看 PRD](https://eltonliz.github.io/pm-os/b2b-scrm/prd.html) | [OpenAPI + 攻击测试](https://eltonliz.github.io/pm-os/b2b-scrm/artifacts.html) |

<table>
  <tr>
    <th width="50%">经营驾驶舱（6 KPI + Donut / 细柱 / 趋势面积图）</th>
    <th width="50%">客户 360° 详情 + 居中跟进弹窗 + 白底需求注释</th>
  </tr>
  <tr>
    <td><img src="./assets/showcase/v380-dashboard.png" width="100%" alt="云效 SCRM 经营驾驶舱" /></td>
    <td><img src="./assets/showcase/v380-customer-360.png" width="100%" alt="云效 SCRM 客户 360 详情、居中跟进弹窗与白底需求注释" /></td>
  </tr>
  <tr>
    <th>商机横向 Chevron 6 阶段 + 报价清单 + 白底需求注释</th>
    <th>同源编译交互式 HTML PRD + 10 张分组纯中文 SVG</th>
  </tr>
  <tr>
    <td><img src="./assets/showcase/v380-opportunity.png" width="100%" alt="云效 SCRM 商机阶段推进与白底需求注释抽屉" /></td>
    <td><img src="./assets/showcase/v380-prd.png" width="100%" alt="云效 SCRM 交互式 HTML PRD 与 10 张纯中文 SVG 流程图" /></td>
  </tr>
</table>

---

## ⚖️ 为什么不直接问 ChatGPT / DeepSeek 写 PRD？

| 常见痛点 | 直接问通用 AI | 用 PM-OS 跑全链路 |
| :--- | :--- | :--- |
| **漏异常 / 漏资损边界** | 写一堆正确但空洞的口水话，超时、并发、越权全漏掉 | **6 个独立评审官先挑刺**（破坏者/绕过者/架构/UX/AI 评测/合规），补齐状态机与异常处理 |
| **流程图没人看得懂** | 吐英文代码或乱码 Mermaid，业务方评审直接跳过 | **同源编译纯中文 SVG**（核心业务闭环与场景泳道图 / 功能树 / 时序图 / 架构图 / ER 图 / 状态机图） |
| **原型不能点、改不动** | 只有静态文字或死页面，角色权限和流转全靠脑补 | **真可点的单文件 HTML 原型**，内置角色切换、状态拦截、居中并排弹窗与白底四级上下文「需求注释」抽屉 |
| **研发和测试接不住** | 研发要重新翻译接口和表结构，测试自己憋边界用例 | **同步产出 OpenAPI 3.0.3、TS 状态机 Guard、Pytest/Playwright 攻击测试** |

---

## ⚡ 10 秒安装（按习惯任选）

### 新手 / 图形化 AI 工具（Antigravity · Cursor · Windsurf · Trae · Codex 等）
装完之后**不用记命令**，直接在对话框里说人话（如：*“帮我写一份会员退款 PRD，并做成能点的原型”*）：

```bash
# Google Antigravity（原生插件：Agents / Skills+Rules / Hooks / MCP）
agy plugin install https://github.com/eltonliz/pm-os

# 跨平台通用 CLI（Cursor / Windsurf / Trae / Codex / CodeBuddy / WorkBuddy / Qoder）
npx skills add eltonliz/pm-os
```

- **免 Node 一键脚本（macOS / Linux）**：
  ```bash
  curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
  # 本地克隆后运行：bash install.sh（支持 --dry-run / --uninstall / --all）
  ```
- **免 Node 一键脚本（Windows PowerShell）**：
  ```powershell
  irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex
  ```

### 极客 / Claude Code（完整 5 层原生，最推荐）
解锁 **13 个快捷命令**、6 个独立只读评审官、自动 Hooks 与 Playwright 实测验收：
```bash
/plugin marketplace add eltonliz/pm-os
/plugin install pm-os
```

<details>
<summary>🔄 团队成员如何自动跟随升级（点击展开）</summary>

1. **Claude Code Marketplace 原生自动更新**：通过 `/plugin marketplace add eltonliz/pm-os` + `/plugin install pm-os` 安装后，可在 `/plugin` → **Marketplaces** → `pm-os-marketplace` 中打开 **Auto-update** 开关。作者递增 `VERSION` / `plugin.json` / `marketplace.json` 并推送 GitHub 后，Claude Code 启动时会自动拉取同步。
2. **Antigravity / Cursor / Codex / Trae 一键与 24h 自动升级**：
   - 安装时加 `--auto-update` 参数：`curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash -s -- --auto-update`
   - 或安装后在 Claude Code 输入 `/pm-upgrade --enable-auto`（Antigravity / Cursor / Codex 等工具直接说“开启 pm-os 自动升级”即可触发 `pm-upgrade` Skill，会在 `~/.pm-os-update.json` 开启自动同步开关）。
   - 开启后内置的 `hooks/update_check.py` 每隔 **24 小时** 静默对比一次 GitHub `VERSION`（2 秒超时，离线零卡顿），检测到新版即后台更新全部已安装插件与技能目录，下一对话生效；未开启时仅提醒一行，绝不擅自覆写用户文件。

</details>

---

## 🏗️ 五层一体架构

内置 **13 个 Commands** + **6 个独立只读评审 Subagent（4 常驻 + 2 按需）** + **15 个工程级 Skills** + **28 份行业知识库（24 类活跃领域）** + **3 个自动化 Hooks** + **Playwright / Context7 MCP**，核心引擎自带 `yaml_lite.py`，零第三方 Python 依赖。

| 层级 | 组件 | 核心职责 |
| :--- | :--- | :--- |
| **Layer 1 · Commands** | **Claude Code 原生 13 个快捷命令** | `/pm-run`（指向 `pm-workflow` 全链路总控）+ 12 个单点斜杠命令；Antigravity / Codex / Cursor 等工具通过 15 个 Skills 与自然语言直接触发 |
| **Layer 2 · Subagents** | **6 个独立只读评审官** | 4 常驻（`redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer`）+ 2 按需（`ai-eval-reviewer` / `compliance-reviewer`），隔离上下文拒绝自写自审 |
| **Layer 3 · Skills** | **15 个工程级 Skills** | 以 `pm-workflow` 为全链路总控（原冗余 `skills/pm-run/` 已于 v3.8.0 合并收敛），内置 Spec-IR 确定性编译、28 份行业库、45 条红线、变更范围锁与双端壳内外隔离原型底座 |
| **Layer 4 · Hooks** | **3 个自动化护栏** | `prd_guard.py` 写作质量拦截、`memory_sync.py` 跨会话自动记忆、`update_check.py` 24h 版本检查 |
| **Layer 5 · MCP** | **Playwright + Context7** | 真浏览器自动化点击验收原型 + 实时检索最新技术文档 |

---

## 🚀 快速上手

### 方式 A：一句话跑通全链路（推荐）
打开任意空白文件夹或存量项目目录，输入：

> **Claude Code**：`/pm-run 帮我做一套电商会员积分与退款逆分账体系，走 Deep 档`  
> **OpenAI Codex**：`$pm-workflow 帮我做一套电商会员积分与退款逆分账体系，走 Deep 档`  
> **Antigravity / Cursor / Trae / WorkBuddy 等**：直接用中文说需求即可自动激活 `pm-workflow`（无需记命令）

AI 会自动完成需求访谈、行业库防呆检索、Spec-IR 建模编译与原型验收，并只在 **3 个核心拍板点** 停下来请你决策：
1. **拍板点 ①**：确认 `P0` 范围（VCU 最小闭环）、本期不做清单与核心方案分歧。
2. **拍板点 ②**：Stage 3 红队评审漏洞拍板（回写 `*.spec.yaml` 重编产物）+ Stage 4.5 UX 体验评审。
3. **拍板点 ③**：原型跑通冒烟与攻击测试后，逐条 `UC-xxx` 体验验收并导出交付包。

### 方式 B：15 个核心 Skills 与命令全量速查

| Skill（全平台） | Claude Code 命令 | 自然语言触发示例 | 核心能力 | 核心产物 |
| :--- | :--- | :--- | :--- | :--- |
| **`pm-workflow`** | `/pm-run` | “跑完整产品流程 / 从 0 到 1 做个产品” | 端到端全链路总控编排（Stage 0 访谈 + 6 阶段门禁） | 全套项目产物 |
| `pm-discover` | `/pm-brainstorm` | “帮我脑暴 / 梳理想法” | 按缺口提问选择题澄清 + 证据分级 OST + 4 视角对抗脑暴 | `docs/00-discover/` |
| `pm-plan` | — | “切个 MVP / 排优先级” | VCU 价值闭环切片 + RICE/MoSCoW 排序 + 迭代路线图 | `docs/01-plan/` |
| `pm-prd` | `/pm-prd` | “写份 PRD / 做业务建模” | 检索 28 份行业库 + 普通/AI PRD + 编译 PRD/SVG/OpenAPI/TS | `docs/02-prd/` |
| `pm-redteam` | `/pm-redteam` | “拉红队挑刺 / 审一下 PRD” | Stage 3 Spec & 契约红队 + Stage 4.5 UX 评审 + 攻击测试生成 | `docs/03-redteam/` |
| `pm-ux` | — | “出交互方案 / 做 UX 规范” | C/B 端设计语言、信息架构、四态兜底与 UC-页面锚点映射 | `docs/04-ux/` |
| `pm-prototype` | `/pm-prototype` | “做成能点的原型” | 默认单文件 HTML / React+Tailwind，直连白底四级上下文注释 | `prototype/` |
| `pm-demo-qa` | `/pm-qa` | “模拟人工测试 / 验收原型” | Playwright 真浏览器 6 项冒烟 + 探索性乱点剧本与截图留证 | `docs/05-demo/` |
| `pm-change` | `/pm-change` | “需求改了 / 报 Bug” | 变更裁判 + `change_scope_guard.py` 范围锁防误伤 + 同源重编 | `docs/99-changes/` |
| `pm-domain-learn` | `/pm-learn` | “学习这份文档 / 沉淀知识库” | 多格式（Word/Excel/PPT/XMind/MD/代码）解析与闭环诊断报告 | `docs/00-discover/` |
| `pm-pitfalls` | `/pm-pitfalls` | “避坑指南 / 记住这个坑” | 查看/沉淀避坑红线（默认项目级 P1；确认后可升全局拦截） | `PITFALLS.yml` |
| `pm-handoff` | `/pm-handoff` | “导出 HTML PRD / 研发交接” | 交付完整性核验 + 单文件交互式 HTML PRD + 研发交接包 | `docs/06-handoff/` |
| `pm-launch` | `/pm-launch` | “准备上线 / 上线复盘” | GTM 发布协同、过审红线、灰度观察、客服 SOP 与 7/14/30 天复盘 | `docs/07-launch/` |
| `pm-memory` | `/pm-save` | “保存记忆 / 今天先到这” | 去重提炼常青主记忆 `MEMORY.md`（≤200 行）+ 当日工作日志 | `docs/99-memory/` |
| `pm-upgrade` | `/pm-upgrade` | “升级 pm-os / 开启自动升级” | 检查远端新版、一键更新本机插件/Skills，或开启 24h 自动更新 | 本机插件目录 |

---

## 💎 PM-OS 3.8 核心能力

**3.8.0 验收与边界说明**　单代理和多代理按同一份必测清单检查证据。缺测、失败、证据过期或存在未关闭 P0 时停止正式交接。按 [验收说明](docs/USER-GUIDE.md#继续工作与交接) 区分入口冒烟、业务断言和人工验收。仓库内可用装有 Playwright 和 Chromium 的 Node 环境运行 `python3 tests/run_browser_checks.py`，覆盖 SCRM、仓库出库和备注保存。

> [!TIP]
> **v3.8.0 更新亮点：工程级同源编译、场景泳道图与四级上下文原型**
> - **白底平铺纵滑 ①~⑥ 四级上下文「需求注释」**：自动追踪 `一级页 › 详情 › Tab › 弹窗` 并支持面包屑回跳，弹窗采用居中 Modal 与右侧注释并排不遮挡。
> - **场景化跨角色泳道流程图**：动态分组展示「业务场景流程 + 结构与数据图」，`DIAG-00 ~ DIAG-06` 全链路纯中文 SVG 同源输出。
> - **工程级收敛与真校验**：合并冗余技能（`16 → 15`，保留 `/pm-run` 命令直达 `pm-workflow`），新增 **`Lite` 轻敏捷迭代档** 与无 Subagent 宿主 **`--mode single-agent` 分级交付**，统一顶栏无全局搜索、台账筛选分页与反假原型闭环规范；公共协议收口于 [`docs/COMMON-PROTOCOLS.md`](docs/COMMON-PROTOCOLS.md)。
> - 延续按需访谈、增量验收（`evidence.lock.json`）、`spec_diff` 变更追踪与严格交接，详见[继续工作与交接](docs/USER-GUIDE.md#继续工作与交接)。

1. **Spec-IR 同源编译与严格门禁**：`spec_to_prd.py` 编译前自动跑通 `spec_lint.py` 并写入源 Spec SHA256 指纹，同源生成 PRD / 7 类基础图 + 独立场景泳道纯中文 SVG / OpenAPI / TS / 测试；单文件 HTML 同步执行 `PROTO-DOM-01` 与 `PROTO-COV-01` 门禁，支持 `--strict` 阻断缺项与 Quick 档 `--quick-prd` 出口。
2. **普通软件 & AI 产品双轨 PRD**：除 Quick / Lite / Standard / Deep 四档外，内置 AI 产品专版 `prd-ai-template.md` 与 `ai_spec` 区块（模型路由降级、RAG 检索权限、Agent 工具确认、Token SLA 与数据飞轮），兼顾治理与研发可编码细节。
3. **Brownfield 存量基线与影响面分析**：`baseline_extract.py` 自动扫描 OpenAPI / SQL DDL / Prisma / TS Interface / 路由与 `data-uc` 生成存量基线，`spec_diff.py` 精确算出影响半径与 `LIGHT / STANDARD / HEAVY` 变更定级。
4. **独立 6 角色评审团 + 可执行攻击测试**：Stage 3 先由 Breaker / Bypasser / Arch 与按需的 `ai-eval-reviewer`、`compliance-reviewer` 实审规格与契约并生成 Pytest；Stage 4.5 再由 `ux-reviewer` 实审原型并生成 Playwright 攻击测试（Stage 5 统一实跑）。
5. **28 份行业知识库 + 零 Python 依赖核心引擎**：覆盖 24 类活跃领域（15 份深度建模库 + 13 份行业避坑与 C 端护栏卡）及 45 条红线断言；内置 `yaml_lite.py`，核心校验与编译脚本仅需系统 Python 3 即可运行。

---

## 📚 完整文档

- **[产品经理使用手册 (`docs/USER-GUIDE.md`)](./docs/USER-GUIDE.md)**：全平台安装、15 个核心能力对照、Quick/Lite/Standard/Deep/AI 实战对话模板、增量验收与 28 份行业库速查。
- **[五层架构与团队扩展指南 (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)**：Spec-IR 编译器、15 Skills / 13 Commands 双轨架构、三 Hooks 与跨平台 Node 启动器、16 组共享镜像与二次扩展指南。
- **[PM-OS 公共协议 (`docs/COMMON-PROTOCOLS.md`)](./docs/COMMON-PROTOCOLS.md)**：四档自适应分流、多需求工作区、单代理分级交付与白底四级上下文注释统一协议。
- **[GitHub 互补开源插件与 MCP 清单 (`ecosystem/github-plugins.md`)](./ecosystem/github-plugins.md)**：如何叠加社区工具与 MCP。

<details>
<summary>📁 查看仓库目录结构</summary>

```text
pm-os/
├── plugin.json / hooks.json / mcp_config.json   # Antigravity 原生插件配置（4 层原生）
├── .claude-plugin/ + .mcp.json + hooks/         # Claude Code 原生五层插件配置
├── commands/                                    # Layer 1: 13 个快捷命令（含 /pm-learn、/pm-launch 等）
├── agents/                                      # Layer 2: 6 个独立只读专业评审 Subagent（4 常驻 + 2 按需）
├── skills/                                      # Layer 3: 15 个工程级 Skill + 零依赖核心引擎脚本
├── showcase/                                    # GitHub Pages 在线成品展厅（B2B SCRM 完整案例 PRD / 原型 / 契约）
├── assets/showcase/                             # README 展示用高清成品截图
├── scripts/                                     # build_showcase.py / pm_os_update.py / pitfall_engine.py
├── docs/                                        # 产品经理使用手册与五层架构指南
├── rules/AGENTS.md                              # 跨平台核心协作规则
├── install.sh / install.ps1                     # macOS/Linux/Windows 零依赖一键安装脚本
└── ecosystem/                                   # GitHub 互补开源插件清单与 MCP 示例
```

</details>

## License & 说明

- 本项目内置的行业领域知识均为**通用业务建模抽象与实践总结**，不代表任何特定厂商或平台的官方文档。
- 开源协议：[MIT](./LICENSE)
