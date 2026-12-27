# GitHub 精选 AI 产品经理生态插件与联动指南

PM-OS 3.8 已经自带了**28 份实战行业领域知识库（覆盖 24 类活跃领域，含 AI 大模型、金融信贷、跨境电商、供应链、业财税票、医疗、政务、电商、支付清结算、ERP/OMS、会员、直播与 SCRM 等）**、**Spec-IR 确定性建模与红队评审**和**零依赖 CLI 工具链**。在此基础上，你可以按需叠加以下 GitHub 高口碑开源生态，把工作流武装到牙齿：

---

## 1. 上游产品战略与探索技能库（与 PM-OS 3.8 高度互补）

### `phuryn/pm-skills`（产品发现、战略、调研与 GTM）
- **GitHub**：https://github.com/phuryn/pm-skills
- **核心价值**：包含 60+ 国际一线产品经理框架（Teresa Torres 机会解决方案树 OST、精益画布、定位与定价、用户访谈分析、假设测试、GTM 上市计划），正好补足 PM-OS 在“商业战略与产品发现”上游的广度。
- **安装方式（基于 `vercel-labs/skills` 标准 CLI）**：
  ```bash
  npx skills add phuryn/pm-skills
  ```

### `nextlevelbuilder/ui-ux-pro-max-skill`（设计智能引擎 · 可选增强，未安装自动回退）
- **GitHub**：https://github.com/nextlevelbuilder/ui-ux-pro-max-skill
- **核心价值**：内置 80 套视觉风格、194 份行业配色与推理规则、74 组字体配对、141 条 UX 准则及 23 种技术栈指南，配合 `pm-ux` 与 `pm-prototype` 可显著拉高原型视觉上限。**未安装时自动回退内置 `ux-standards.yml` Design Token，不阻断 PM-OS 3.8 任何流程。**
- **安装方式**：
  ```bash
  # Claude Code 插件市场
  /plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill
  /plugin install ui-ux-pro-max@ui-ux-pro-max-skill

  # 或跨平台 CLI（Cursor / Codex / Windsurf / Trae 等）
  npx skills add nextlevelbuilder/ui-ux-pro-max-skill
  ```

### `cathrynlavery/diagram-design`（出版级单文件 HTML+SVG 架构图 · 可选增强，未安装自动回退）
- **GitHub**：https://github.com/cathrynlavery/diagram-design
- **核心价值**：支持 54 种编辑级图表类型，直接输出高清晰度单文件 HTML + SVG（告别简陋 Mermaid 草图），非常适合与 `pm-prd`、`pm-handoff` 联动输出汇报级架构图与状态流程图。**未安装时无缝回退内置 `diagram_svg.py` 确定性纯中文 SVG 引擎，不装也能跑完完整流水线。**
- **安装方式**：
  ```bash
  # 跨平台 CLI（Claude Code / Cursor / Codex / Windsurf / Qoder 等）
  npx skills add cathrynlavery/diagram-design
  ```

### `vercel-labs/skills`（跨平台 Agent Skills 分发标准 CLI）
- **GitHub**：https://github.com/vercel-labs/skills
- **核心价值**：一键搜索、安装、更新来自社区的 `SKILL.md` 技能，并自动同步到 Claude Code / Codex / Cursor / Antigravity 等工具。
- **常用命令**：
  ```bash
  npx skills find product
  npx skills add <owner/repo>
  ```

---

## 2. 存量代码与规范驱动（SDD）搭档

### `Fission-AI/OpenSpec`（存量项目 Delta 规范驱动）
- **GitHub**：https://github.com/Fission-AI/OpenSpec
- **核心价值**：专门针对**已有代码库（Brownfield）**的轻量 Delta 规范管理，适合产品经理和研发在同一个代码仓库协作推进中小型迭代。
- **何时联用**：当你直接在真实业务代码仓里做迭代，而不仅是画独立原型时，可与 `pm-change` 配合使用。

### `github/spec-kit`（GitHub 官方 Spec-Driven Development 工具包）
- **GitHub**：https://github.com/github/spec-kit
- **核心价值**：`/constitution → /specify → /plan → /tasks → /implement` 工程落地链，把 PM-OS 产出的 PRD 无缝衔接到工程团队的编码流水线。

### `obra/superpowers`（严谨代码实现与 Subagent 双审纪律）
- **GitHub**：https://github.com/obra/superpowers
- **核心价值**：当产品经理用 AI 做复杂全栈原型或直接上线 MVP 时，引入严格的 TDD、独立工作区隔离和双阶段 Subagent 审查，大幅降低代码返工率。
- **安装方式**：
  ```bash
  npx skills add obra/superpowers
  ```

### `bmad-code-org/BMAD-METHOD`（多角色敏捷规模自适应方法论参考）
- **GitHub**：https://github.com/bmad-code-org/BMAD-METHOD
- **核心价值**：PM-OS 3.8 的 `Quick / Lite / Standard / Deep` 四档自适应设计吸收了其核心精髓，同时避免了其过重的角色文件开销。

---

## 3. 推荐 MCP 服务器（让 AI 真正“长出手和眼”）

参考本目录的 [`mcp.example.json`](./mcp.example.json)，强烈建议产品经理至少配置前 2 个：

1. **Playwright MCP (`@playwright/mcp`)**：让 AI 自动打开自己生成的原型网页，点击每个按钮、切换角色、检查控制台报错并自动截图嵌入验收报告（Antigravity 用户可直接使用内置 `browser` 子代理，无需额外装）。
2. **Context7 MCP (`@upstash/context7-mcp`)**：写原型或查第三方 SDK 时拉取最新官方文档，避免 AI 写出过时 API。
3. **Figma MCP**：直接读取设计师的 Figma 组件与 Token，让 `pm-ux` 和 `pm-prototype` 与团队设计系统 100% 对齐。
4. **Notion / 飞书 / GitHub / Linear MCP**：把 `pm-prd` 与 `pm-handoff` 产物一键同步进团队协作空间，彻底告别复制粘贴。
