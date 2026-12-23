# PM-OS 3.7.0 — Spec-IR 驱动的五层一体 AI 产品经理工作流插件

> **Spec-IR 脚本零第三方 Python 依赖（内置 `yaml_lite.py`），不绑定特定工作区。**  
> 一套 **Spec-First 工程级五层工作流插件（13 个 Commands + 6 个独立只读评审 Subagent[4常驻+2按需] + 16 个工程级 Skills & 28 份行业知识库[15深度模型+13速查/C端护栏卡/24类活跃领域] + 3 个质量/记忆/自升级 Hooks + Playwright/Context7 MCP）**。
> 适配 **Claude Code（完整 5 层原生）· Google Antigravity（原生插件）· OpenAI Codex / Cursor / Windsurf / Trae / CodeBuddy / WorkBuddy / Qoder（Skills 跨端）**。

---

### 3.7.0 减少重复确认与重测

明确的小改动走 Quick，已有材料可直接评审。规格差异报告首先列出变化、风险、待拍板项和可沿用的确认。仅修改异常提示时，可从同一需求的全量实测版本[生成增量验收清单](docs/USER-GUIDE.md#增量验收)。重复判断条件和冲突状态转换会阻断编译。

### 3.6.0 多需求隔离与逐分支验收

同一项目并行做多个需求时，编译与交接统一使用 `--workspace .`。规格 ID 和版本决定独立目录。每个必测正常路径和异常分支按测试编号核对结果与独立证据。旧版 UC 汇总记录需[重新生成验收清单](docs/USER-GUIDE.md#升级已有项目)。

### 3.5.0 需求追溯与流程检查

从已确认需求追到页面、测试编号和原型验收证据。流程中无法到达的节点、无法退出的循环、缺失的 P0 异常处理和被重新引入的已排除页面都会阻断编译。旧项目先按[迁移示例](docs/USER-GUIDE.md#升级已有项目)核对规格，再重新生成交付物。

### 3.4.3 升级须知

- 严格交接会核对当期规格、原型、红队与逐条 P0 验收记录。旧项目请按[迁移步骤](docs/USER-GUIDE.md#升级已有项目)补齐证据。普通导出保留为评审草稿。
- Quick 需求卡需明确风险范围。角色授权、档位和豁免变更触发重新评审。退款示例按累计成功退款计算积分差额。
- 范围检查只报告差异。恢复需指定快照和文件，并自动备份现状。提取基线时排除历史快照。

## 🏗️ 五层一体工作流架构

```text
┌───────────────────────────────────────────────────────────────────────────┐
│ Layer 1: Commands（13 个一键快捷入口）                                      │
│   /pm-run（先选择题访谈+合理性体检，再端到端串联全链路）                     │
│   /pm-brainstorm · /pm-prd · /pm-redteam · /pm-prototype · /pm-qa         │
│   /pm-change（变更裁判+范围锁+快照） · /pm-learn（多格式学习诊断报告）       │
│   /pm-pitfalls（项目默认P1/确认升全局） · /pm-handoff（--strict/--quick-prd）│
│   /pm-launch（GTM 发布协同+7/14/30 复盘+下线迁移） · /pm-save · /pm-upgrade   │
├───────────────────────────────────────────────────────────────────────────┤
│ Layer 2: Subagents（6 个隔离上下文只读专家评审官：4 常驻 + 2 按需）          │
│   常驻：redteam-breaker · redteam-bypasser · arch-reviewer · ux-reviewer   │
│   按需：ai-eval-reviewer(AI评测/幻觉/注入) · compliance-reviewer(行业合规) │
├───────────────────────────────────────────────────────────────────────────┤
│ Layer 3: Skills（16 个 AAIF 标准工程级 Skill，按需渐进加载）                 │
│   • 单一事实源 Spec-IR：*.spec.yaml → spec_lint.py(含五层闭环) → spec_to_prd│
│     同源编译纯中文 PRD / 7类SVG(核心业务流程图排第一) / OpenAPI / TS / QA   │
│   • 变更控制与防误伤：change_scope_guard.py（快照回滚 + 范围白名单锁）       │
│   • 自动避坑与资料学习：pitfall_engine.py + doc_ingest.py（Word/Excel/PPT）│
│   • 双端壳内外隔离原型底座（B端工作台 / C端手机壳+功能树+流程图+需求注释）  │
│   • 28 份行业库（24 类活跃领域含B端与AI）+ 45 条红线断言 + AI PRD 专版模板 │
├───────────────────────────────────────────────────────────────────────────┤
│ Layer 4: Hooks（质量护栏 + 自动长久记忆快照 + 24h 自动跟版）               │
│   • prd_guard.py：写完 PRD / *.spec.yaml 自动查占位符、Mermaid 与 spec_lint │
│   • memory_sync.py：会话暂停/退出自动将变动产物按日写入 docs/99-memory/     │
│   • update_check.py：24h 静默比对 GitHub VERSION，支持后台自动同步更新     │
├───────────────────────────────────────────────────────────────────────────┤
│ Layer 5: MCP（让工作流长出手和眼）                                         │
│   Playwright MCP（真浏览器点击验收原型）+ Context7 MCP（实时查文档）       │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## ⚡ 10 秒直接安装（任选一种）

### 方式 1：Claude Code 完整五层原生插件（最推荐）
```bash
/plugin marketplace add eltonliz/pm-os
/plugin install pm-os
```

### 方式 2：Google Antigravity 原生插件（4 层原生：Agents / Skills+Rules / Hooks / MCP）
```bash
agy plugin install https://github.com/eltonliz/pm-os
```

### 方式 3：跨平台通用 CLI（Codex / Cursor / Windsurf / Trae / CodeBuddy / WorkBuddy / Qoder）
```bash
npx skills add eltonliz/pm-os
```

### 方式 4：免 Node / 国内 AI IDE 一键安装（支持本地源码或远程）
**macOS / Linux：**
```bash
curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
# 若已克隆到本地，直接运行：bash install.sh（支持 --dry-run / --uninstall / --all）
```
**Windows (PowerShell)：**
```powershell
irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex
```

---

## 🚀 怎么用？（一条指令跑全链，或按需单点调用）

### 1. 一句话跑通端到端 Spec-IR 流水线（总控编排）
打开任意空白文件夹或存量项目目录，直接输入：
> **`/pm-run 帮我做一套电商会员积分与退款逆分账体系，走 Deep 档`**  
> （不支持斜杠命令的 IDE 直接说人话即可自动激活 `pm-workflow`）

AI 会自动识别新项目/存量项目及普通软件/AI 产品形态、检索 28 份行业知识库（24 类活跃领域），并只在 **3 个核心决策点** 停下来请你拍板：
1. **拍板点 ①**：确认 `P0` 范围（VCU 最小闭环）、本期不做清单与核心方案分歧
2. **拍板点 ②**：Stage 3 Spec & 契约红队（Breaker / Bypasser / Arch + 按需 AI/合规）实审 Spec、PRD 与轻量 `openapi.yaml` 草案后，对 `P0` 漏洞拍板并自动回写 `*.spec.yaml` 重编产物；Stage 4 原型落地后再由 Stage 4.5 `ux-reviewer` 做独立体验评审
3. **拍板点 ③**：高保真原型直连 `spec-generated.ts` 并跑通冒烟 + 攻击测试后，逐条 `UC-xxx` 体验验收 → 一键导出交付包

### 2. 单点高频快捷入口

| 命令 / 自然语言 | 核心能力 | 核心产物 |
| :--- | :--- | :--- |
| `/pm-brainstorm` / “帮我脑暴” | 3~4 问选择题澄清 + 证据分级 OST + 4 视角对抗脑暴 | `docs/00-discover/` |
| `/pm-prd` / “写份 PRD” | 检索 28 份行业库 + 区分普通/AI PRD + `spec_lint` → 编译 PRD/OpenAPI/TS/测试 | `docs/02-prd/` |
| `/pm-redteam` / “拉红队挑刺” | Stage 3 Spec & 契约红队 + Stage 4.5 UX 体验评审 + 生成 Pytest / Playwright 攻击测试 | `docs/03-redteam/` |
| `/pm-prototype` / “做成能点的原型” | 默认单文件 HTML / React+Tailwind（可选 Vue3 / FastAPI），直连 `spec-generated.ts` 与纯中文「需求注释」抽屉 | `prototype/` |
| `/pm-qa` / “模拟人工测试 / 测一遍原型” | Playwright 真浏览器 6 项冒烟 + 探索性真人乱点剧本（狂点/脏数据/弱网/截图留证） | `docs/05-demo/` |
| `/pm-change` / “需求改了 / 报 Bug” | 变更裁判拦截破坏闭环 + `change_scope_guard.py` 范围锁防误伤 + 三端同源重编 | `docs/99-changes/` |
| `/pm-learn` / “学习这份文档” | 多格式（Word/Excel/PPT/XMind/MD/代码）解析 + 5 板块学习与闭环诊断报告 | `docs/00-discover/` |
| `/pm-pitfalls` / “避坑指南” | 查看/沉淀避坑红线（默认项目级 P1；确认后可升全局或正则自动拦截） | `PITFALLS.yml` / `~/.pm-os/` |
| `/pm-handoff` / “导出 HTML PRD” | 交付物完整性核验 + 单文件交互式 HTML PRD + 技术评审级研发交接包 | `docs/06-handoff/` |
| `/pm-launch` / “准备上线 / 发布复盘” | GTM 发布协同、应用商店/小程序过审红线、灰度观察窗口、客服 SOP、7/14/30 复盘、下线迁移 | `docs/07-launch/` |
| `/pm-save` / “保存记忆 / 今天先到这” | 去重提炼常青主记忆 `MEMORY.md`（≤200行）+ 按日期追加当日工作日志 | `docs/99-memory/` |
| `/pm-upgrade` / “升级 pm-os” | 检查远端新版、一键更新本机全端插件/Skills，或开启 24h 自动更新 | 本机插件与 IDE 目录 |

---

## 🔄 让团队/外部用户随作者自动升级

1. **Claude Code Marketplace 原生自动更新（最推荐）**：
   - 用户通过 `/plugin marketplace add eltonliz/pm-os` + `/plugin install pm-os` 安装后，可在 `/plugin` → **Marketplaces** → `pm-os-marketplace` 中打开 **Auto-update** 开关；
   - 作者每次发布新版时同步递增 `VERSION` / `plugin.json` / `marketplace.json` 的版本号并推送 GitHub，Claude Code 会在启动时自动拉取同步。
2. **Antigravity / Cursor / Codex / Trae 一键与 24h 自动升级**：
   - 安装时加 `--auto-update` 参数：`curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash -s -- --auto-update`
   - 或在已安装插件后对 AI 说一句 `/pm-upgrade --enable-auto`（会在 `~/.pm-os-update.json` 开启自动同步开关）。
   - 开启后内置的 `hooks/update_check.py` 会每隔 **24 小时** 静默对比一次 GitHub `VERSION`（2 秒超时，离线零卡顿），检测到新版即在后台自动更新全部已安装插件与技能目录，下一对话直接生效；未开启时仅在有新版本时提醒一行，绝不擅自覆写用户文件。

---

## 💎 PM-OS 3.7 核心硬实力

1. **Spec-IR 同源与严格门禁（告别 AI 写水词）**：`spec_to_prd.py` 编译前自动跑通 `spec_lint.py` 并为 PRD / OpenAPI / TS / JSON 写入源 Spec SHA256 指纹；React 栈直接 `import spec-generated.ts`，单文件 HTML 同步执行 `PROTO-DOM-01`（P0 标签配平）与 `PROTO-COV-01`（P0 锚点覆盖率），交付支持 `--strict` 阻断缺项与 Quick 档 `--quick-prd` 出口。
2. **普通软件 & AI 产品双轨 PRD 模板**：除 Quick/Standard/Deep 三档外，内置 AI 产品专版 `prd-ai-template.md` 与 `ai_spec` 工程区块（模型路由降级、RAG 检索权限、Agent 工具确认、Token SLA 与数据飞轮），兼顾大厂跨团队治理与研发可编码细节。
3. **Brownfield 存量改版不靠肉眼猜**：`baseline_extract.py` 自动扫描 OpenAPI / SQL DDL / Prisma / TS Interface / 路由与 `data-uc` 生成存量基线（复杂 Java/Go 存量项目配合 `pm-domain-learn` 人工语义补全），`spec_diff.py` 精确算出影响半径与 `LIGHT/STANDARD/HEAVY` 变更定级。
4. **真·独立 6 角色评审团（4 常驻 + 2 按需）+ 可执行攻击测试**：Stage 3 先由 Breaker / Bypasser / Arch 与按需的 `ai-eval-reviewer`、`compliance-reviewer` 实审 Spec/PRD/轻量 `openapi.yaml` 草案并生成 Pytest；Stage 4 原型落地后，Stage 4.5 再由 `ux-reviewer` 实审 UX 与原型并生成 Playwright（Stage 5 统一实跑）。
5. **28 份行业知识库（24 类活跃领域：15 份深度建模库 + 13 份行业避坑与 C 端 consumer 合规护栏卡）+ 45 条行业/AI/强监管红线断言 + 核心引擎零 Python 依赖**：内置 `yaml_lite.py`，Spec 校验与编译脚本仅需系统 Python 3 即可运行。

---

## 📚 完整说明文档

- **[产品经理使用手册 (`docs/USER-GUIDE.md`)](./docs/USER-GUIDE.md)**：全平台安装、Quick/Standard/Deep/AI 实战对话模板、Spec-IR 流水线与 28 份行业库（24 类活跃领域）速查。
- **[五层架构与团队扩展指南 (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)**：Spec-IR 编译器架构、双端自动 Lint Hook 原理、CI 回归与二次定制手册。
- **[GitHub 互补开源插件与 MCP 清单 (`ecosystem/github-plugins.md`)](./ecosystem/github-plugins.md)**：如何叠加社区工具与 MCP。

## 📁 仓库结构

```text
pm-os/
├── plugin.json / hooks.json / mcp_config.json   # Antigravity 原生插件配置（4 层原生）
├── .claude-plugin/ + .mcp.json + hooks/         # Claude Code 原生五层插件配置
├── commands/                                    # Layer 1: 13 个快捷命令（含 /pm-learn、/pm-launch 等）
├── agents/                                      # Layer 2: 6 个独立只读专业评审 Subagent（4 常驻 + 2 按需）
├── skills/                                      # Layer 3: 16 个工程级 Skill + 零依赖核心引擎脚本
├── scripts/pm_os_update.py & pitfall_engine.py  # 跨端自升级引擎 & 全局自动避坑指南引擎
├── docs/                                        # 产品经理使用手册 & 3.4 架构扩展指南
├── rules/AGENTS.md                              # 跨平台核心协作规则
├── install.sh / install.ps1                     # macOS/Linux/Windows 零依赖一键安装脚本
└── ecosystem/                                   # GitHub 互补开源插件清单与 MCP 示例
```

## License & 说明

- 本项目内置的行业领域知识均为**通用业务建模抽象与实践总结**，不代表任何特定厂商或平台的官方文档。
- 开源协议：[MIT](./LICENSE)
