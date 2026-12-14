---
name: pm-prototype
description: 基于 PRD 与 UX 规范生成可运行的高保真交互仿真原型，双栈兼容（默认 React + Tailwind + Vite，B 端/存量团队可选 Vue 3 + Element Plus），内置真实状态机 Guard、单向持久化数据流、多角色切换器与页面 [?] 用例验收卡，Deep 档可选配 FastAPI + SQLite 仿真后端。当用户说“做成能点的原型”“做高保真原型”“生成交互演示”“把 PRD 变成网页”时使用。
---

# PM Prototype — 双栈高保真交互仿真原型

> 核心理念：**原型不是静态贴图，而是有真实状态流转、持久化数据、异常兜底和 `[?]` 用例验收卡的可运行演示系统。**

## 1. 双栈技术选型

1. **默认推荐栈（AI 生成视觉与交互上限最高）**：`React + TypeScript（版本以项目 lockfile 为准） + Vite + Tailwind CSS + Lucide Icons`（可直接复用本 Skill `assets/react-kit/` 中的 `UseCaseBadge.tsx` 用例验收卡与 `ErrorBoundary.tsx` 防白屏组件）。
2. **可选 B 端 / Vue 栈**：若用户要求 Vue 生态 → `Vue 3 + TypeScript + Vite + Element Plus`（可参考本 Skill `assets/vue-resilience/` 中的 `ErrorBoundary.vue`、`useSafeAsync.ts`、`error-translator.ts`、`graceful-fallback.ts`）。
3. **数据仿真层**：
   - 常规场景：前端单向持久化仿真层（`Seed → localStorage/IndexedDB → Read-only Store 快照 → UI` + 一键重置演示数据）。
   - 复杂全栈场景：可从本 Skill `assets/backend/` 复制 **FastAPI + SQLite 仿真后端**（按需参考 `references/backend-sim-standards.yml`、`references/arch-patterns-catalog.yml`）。

## 2. 必须内置的 5 项高保真体验标准

1. **真实状态机 Guard**：状态流转执行 PRD 前置校验，不满足时用业务人话解释原因，不做无脑假弹窗。
2. **逼真种子数据 + 多角色切换器**：内置 5~8 条贴近业务的多状态种子数据（禁用 `Lorem ipsum`/`测试123`）；顶部演示栏提供**角色切换器**和**重置演示数据**按钮。
3. **页面 `[?]` 用例验收卡**：顶部栏提供“PRD 验收模式”开关；开启后关键按钮/区块旁显示 `[?]`（带 `data-uc="UC-xxx"`），点击展开该用例的 PRD 摘要、规则与验收备注（参考 `references/use-case-card-standards.yml`）。
4. **优雅降级零白屏**：ErrorBoundary 兜底、按钮防重提交、空态/加载态/错误态均可直接演示。
5. **多终端壳层**：若含 H5/小程序，内置手机边框预览与 PC/移动端切换。

## 3. 输出与构建自检

- 代码输出到当前目录的 `prototype/`（或用户指定目录），执行 `npm install && npm run build` 确认 **0 错误可运行**，告知 PM 启动预览方式后即可进入 `pm-demo-qa`。
