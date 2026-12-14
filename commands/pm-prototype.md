---
description: 基于 PRD/UX 规范生成可运行的双栈高保真仿真原型（默认 React+Tailwind+Vite，可选 Vue3+Element），内置角色切换器与 [?] 用例验收卡。
argument-hint: <PRD路径或需求描述> [--stack react|vue] [--with-backend]
---

请激活并遵循 `pm-prototype` 技能，基于当前项目的 PRD 与 UX 规范生成可运行的高保真仿真原型至 `prototype/`：
- 默认使用 React + TypeScript + Tailwind + Vite（复用 `assets/react-kit/` 中的 `UseCaseBadge.tsx` 与 `ErrorBoundary.tsx`）；若指定 `--stack vue` 则切换 Vue 3 + Element Plus（复用 `assets/vue-resilience/`）；
- 若指定 `--with-backend` 或属 Deep 档全栈场景，同时从 `assets/backend/` 初始化 FastAPI + SQLite 仿真后端；
- 生成后执行构建验证，确保零报错可立即演示。

参数与补充说明：$ARGUMENTS
