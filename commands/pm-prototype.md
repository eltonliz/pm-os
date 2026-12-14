---
description: 基于 Spec-IR（spec-generated.ts）、PRD 与 UX 规范生成可运行的双栈高保真仿真原型（默认 React+Tailwind+Vite，可选 Vue3+Element），内置真实状态机 Guard、角色切换器、四态演示开关与 [?] 用例验收卡。
argument-hint: <Spec或PRD路径> [--stack react|vue] [--with-backend]
---

请激活并遵循 `pm-prototype` 技能，基于当前项目的 Spec-IR / PRD 与 UX 规范生成可运行的高保真仿真原型至 `prototype/`：
1. 若存在 `*.spec.yaml`，先运行 `pm-prd/scripts/spec_to_prd.py` 编译 `--ts-out prototype/src/spec-generated.ts`，原型中直接导入其类型定义与 `canTransition*()` 状态机 Guard；
2. 默认使用 React + TypeScript + Tailwind + Vite（复用 `assets/react-kit/` 中的 `UseCaseBadge.tsx` 与 `ErrorBoundary.tsx`）；若指定 `--stack vue` 则切换 Vue 3 + Element Plus（复用 `assets/vue-resilience/`）；
3. 若指定 `--with-backend` 或属 Deep 档全栈场景，同时从 `assets/backend/` 初始化 FastAPI + SQLite 仿真后端；
4. 生成后执行 `npm run build` 验证 0 报错，并运行 `pm-prd/scripts/spec_lint.py <spec> --prototype-dir prototype/` 确认 `P0` 用例 `data-uc` 覆盖率 `100%`。

参数与补充说明：$ARGUMENTS
