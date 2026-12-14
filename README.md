# PM-OS 2.3 — 五层一体开源跨平台 AI 产品经理工作流插件

> **免配置直接安装、没有繁琐门禁卡死、不绑定特定工作区。**  
> 不是零散的 Prompt 合集，而是一套完整的 **五层架构 AI 产品经理工作流插件（Commands + 独立 Subagent 评审团 + 13 个自包含 Skills & 16 份行业知识库 + 无感质量护栏 Hooks + Playwright/Context7 MCP）**。  
> 原生支持 **Claude Code · Google Antigravity · OpenAI Codex · Cursor · Windsurf · 字节 Trae · 腾讯 CodeBuddy · 阿里 Qoder**。

---

## 🏗️ 五层一体工作流架构

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ Layer 1: Commands（9 个一键快捷入口）                                     │
│   /pm-run（一句话先追问澄清确认，再端到端流水线，拍板点 ⓪①②③）                 │
│   /pm-intake（需求澄清追问）· /pm-brainstorm · /pm-prd · /pm-redteam · /pm-prototype · /pm-change   │
│   /pm-handoff · /pm-measure（上线复盘）                                  │
├─────────────────────────────────────────────────────────────────────────┤
│ Layer 2: Subagents（4 个真正隔离上下文的独立评审官）                      │
│   redteam-breaker(破坏者) · redteam-bypasser(绕过者)                     │
│   arch-reviewer(首席架构官) · ux-reviewer(体验总监)                       │
├─────────────────────────────────────────────────────────────────────────┤
│ Layer 3: Skills（13 个 AAIF 标准自包含 Skill，按需渐进加载按需加载） │
│   内置 16 份行业领域知识库 · 3 档实体 PRD 模板 · React/Vue 原型套件       │
│   内置零依赖 domain_match.py（领域检索）与 render_prd.py（HTML PRD 渲染）│
├─────────────────────────────────────────────────────────────────────────┤
│ Layer 4: Hooks（无感非阻塞质量护栏）                                     │
│   写完 PRD 自动检测占位符与 Mermaid 闭合，温和提醒、绝不卡死流程          │
├─────────────────────────────────────────────────────────────────────────┤
│ Layer 5: MCP（让工作流长出手和眼）                                       │
│   Playwright MCP（真浏览器点击验收原型）+ Context7 MCP（实时查文档）     │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## ⚡ 安装（任选一种）

### 方式 1：Claude Code 完整五层原生插件（最推荐）
```bash
/plugin marketplace add eltonliz/pm-os
/plugin install pm-os
```

### 方式 2：Google Antigravity 完整五层原生插件
```bash
agy plugin install https://github.com/eltonliz/pm-os
```

### 方式 3：跨平台通用 CLI（Codex / Cursor / Windsurf / Trae / CodeBuddy / Qoder）
```bash
npx skills add eltonliz/pm-os
```

### 方式 4：免 Node / 国内 AI IDE 一键远程安装
**macOS / Linux：**
```bash
curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
```
**Windows (PowerShell)：**
```powershell
irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex
```

---

## 🚀 怎么用？（一条指令跑全链，或按需单点调用）

### 1. 一句话跑通全链路（总控编排）
打开任意空白文件夹或业务目录，直接输入：
> **`/pm-run 帮我做一套电商会员积分与等级保级体系，走 Deep 档`**  
> （不支持斜杠命令的 IDE 直接说人话即可自动激活 `pm-workflow` 端到端编排）

AI 会自动展示进度条并串行推进，只在 **3 个核心决策点** 停下来请你拍板：
1. **拍板点 ①**：确认 `P0` 范围、本期不做清单与脑暴分歧
2. **拍板点 ②**：4 个独立 Subagent 并行红队挑刺完成后，对 `P0` 漏洞拍板回写 PRD
3. **拍板点 ③**：高保真原型生成并自动浏览器冒烟后，逐条 UC 体验验收 → 一键导出单文件交互式 HTML PRD

### 2. 单点高频快捷入口

| 命令 / 自然语言 | 作用 | 核心产物 |
| :--- | :--- | :--- |
| `/pm-intake` / “我想做个记账APP” | 8 维完整度评分 + 选择题连续追问，确认稿把关后才脑暴 | `docs/00-intake/` |
| `/pm-brainstorm` / “帮我脑暴” | 多视角脑暴 + 机会树 OST + 竞品拆解 | `docs/00-discover/` |
| `/pm-prd` / “写份 PRD” | 自动检索 16 份行业库 + Quick/Standard/Deep 三档建模 | `docs/02-prd/` |
| `/pm-redteam` / “拉红队挑刺” | 并行拉起 4 个独立 Subagent 深度找死锁/越权/套利漏洞 | `docs/03-redteam/` |
| `/pm-prototype` / “做成能点的原型” | React+Tailwind（可选 Vue3 / FastAPI），带角色切换与 `[?]` 用例卡 | `prototype/` |
| `/pm-change` / “需求改了 / 报 Bug” | OpenSpec 风格轻量 Delta 变更包 + 影响面扫描三方同步 | `docs/99-changes/` |
| `/pm-handoff` / “导出 HTML PRD” | 一键渲染单文件交互式 HTML PRD（目录/搜索/Mermaid/PDF）+ 研发交接 | `docs/06-handoff/` |
| `/pm-measure` / “上线后复盘” | 指标口径对齐、埋点验收、A/B 实验与 AI 评测、放量/回滚决策 | `docs/07-measure/` |

---

## 💎 内置核心硬实力

1. **16 份实战行业领域知识库（非通用水词）**：内嵌在 `skills/pm-prd/references/domains/`，涵盖 **电商、直播电商、OMS、ERP 进销存、支付清结算/备付金/资金三权分离/9 象限逆分账、会员生命周期六环、SCRM、SaaS 多租户、营销秒杀、物流快递 100**，`domain_match.py` 秒级精准命中。
2. **三档复杂度自适应 + 实体模板**：自带 `prd-quick / prd-standard / prd-deep` 三档模板，从 10 分钟一页纸到 7 环生命周期/正逆联动矩阵全覆盖，国产轻量模型也能稳定不跑偏。
3. **真·独立多角色并行评审**：4 个只读 Subagent 隔离上下文攻击 PRD，根治“自己写自己夸”。
4. **双栈高保真原型套件**：默认 React + Tailwind + Vite（内置 `UseCaseBadge.tsx` `[?]` 验收卡与 `ErrorBoundary.tsx`），B 端存量团队可一键切 Vue 3 + Element Plus，复杂全栈带 FastAPI + SQLite 后端模板。
5. **无感护栏 + 浏览器真测**：`hooks/prd_guard.py` 自动检查 PRD 占位符与 Mermaid 闭合，绝不阻断操作；搭配 Playwright MCP 真点击验收原型。

---

## 📚 完整说明文档

- **[产品经理保姆级使用手册 (`docs/USER-GUIDE.md`)](./docs/USER-GUIDE.md)**：各 AI IDE 分步上手、Quick/Standard/Deep 实战对话模板、16 份行业知识库速查与 FAQ。
- **[五层架构与团队扩展指南 (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)**：五层插件兼容矩阵、非阻塞 Hook 与双端协议原理、新增公司专属领域库/Skill 扩展手册。
- **[示例与在线原型 (`examples/README.md`)](./examples/README.md)**：作者自有 AI 客服与 ERP 高保真原型演示（演示数据）。
- **[GitHub 互补开源插件与 MCP 清单 (`ecosystem/github-plugins.md`)](./ecosystem/github-plugins.md)**：如何叠加 `pm-skills`、`superpowers`、`OpenSpec` 等社区工具。

## 📁 仓库结构

```text
pm-os/
├── plugin.json / hooks.json / mcp_config.json   # Antigravity 原生五层插件配置
├── .claude-plugin/ + .mcp.json + hooks/         # Claude Code 原生五层插件配置
├── commands/                                    # Layer 1: 9 个快捷命令（含 /pm-run 总控）
├── agents/ + agents-claude/                     # Layer 2: 4 个评审 Subagent（Antigravity / Claude Code 双格式）
├── skills/                                      # Layer 3: 13 个自包含 AAIF 标准 Skill
├── docs/                                        # 产品经理使用手册 & 五层架构扩展指南
├── rules/AGENTS.md                              # 跨平台核心协作规则
├── install.sh / install.ps1                     # macOS/Linux/Windows 零依赖一键安装脚本
└── ecosystem/                                   # GitHub 互补开源插件清单（pm-skills/superpowers 等）
```

## License & 说明

- 本项目内置的行业领域知识均为**通用业务建模抽象与实践总结**，不代表任何特定厂商或平台的官方文档。
- 开源协议：[MIT](./LICENSE)
