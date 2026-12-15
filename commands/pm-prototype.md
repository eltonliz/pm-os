---
description: 基于 Spec-IR（spec-generated.ts）、PRD 与 UX 规范生成可运行的双栈高保真仿真原型（默认 React+Tailwind+Vite，可选 Vue3+Element），内置真实状态机 Guard、角色切换器、四态演示开关与 [?] 用例验收卡。
argument-hint: <Spec或PRD路径> [--stack react|vue] [--with-backend]
---

请激活并遵循 `pm-prototype` 技能，基于当前项目的 Spec-IR / PRD 与 UX 规范生成可运行的高保真仿真原型至 `prototype/`：
1. 若存在 `*.spec.yaml`，先运行 `pm-prd` 技能下的 `scripts/spec_to_prd.py <spec> -o docs/02-prd/<需求名>-PRD.md --ts-out prototype/src/spec-generated.ts`，原型中直接导入其类型定义与 `canTransition*()` 状态机 Guard；若 `prototype/tests/` 或 `prototype/backend/test_spec_attacks.py` 已由红队阶段生成，注意保留勿覆盖；
2. 默认使用 React + TypeScript + Tailwind + Vite，直接复制 `pm-prototype` 的 `assets/react-starter/` 最小可运行底座（已内置 `UseCaseBadge.tsx`、`ErrorBoundary.tsx`、`DemoControlBar.tsx`、`createPersistedStore.ts` 与 `playwright.config.ts`；已有 React 项目可按需单独复用 `assets/react-kit/`）；若指定 `--stack vue` 则切换 Vue 3 + Element Plus（复用 `assets/vue-resilience/`）；
3. 若指定 `--with-backend` 或属 Deep 档全栈场景，同时从 `pm-prototype` 的 `assets/backend/` 初始化 FastAPI + SQLite 仿真后端；
4. 生成后执行 `npm run build` 验证 0 报错，并运行 `pm-prd` 技能下的 `scripts/spec_lint.py <spec> --prototype-dir prototype/` 确认 `P0` 用例 `data-uc` 覆盖率 `100%`。

参数与补充说明：$ARGUMENTS
