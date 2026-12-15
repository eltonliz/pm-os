---
description: 基于 Spec-IR 与 UX 蓝图生成开箱即用的高保真仿真原型（默认零构建单文件 HTML，双击即用，内置桌面骨架/Omnibox/高密度表格/表单防呆/单据溯源/右侧联动 PRD 抽屉；可选 React/Vue 与真实全栈）。
argument-hint: <Spec或PRD路径> [--stack html|react|vue] [--with-backend]
---

请激活并遵循 `pm-prototype` 技能，基于当前项目的 Spec-IR 与 `docs/04-ux/UX交互设计规范-v1.0.md` 施工蓝图生成高保真可运行原型至 `prototype/`：
1. 若存在 `*.spec.yaml`，先运行 `pm-prd` 技能下的 `scripts/spec_to_prd.py <spec> -o docs/02-prd/<需求名>-PRD.md --ts-out prototype/src/spec-generated.ts` 提取状态机与规则基线；
2. **默认生成零构建单文件企业级原型 `prototype/index.html`**：基于 `pm-prototype` 的 `assets/html-starter/prototype-shell.html`（遵循 `ENGINE-GUIDE.md`；若模块 >5 个，按「应用壳+数据内核 → 分域逐页填充 CRUD 与联动 → 全局校验」3 步增量施工）；若指定 `--stack react|vue` 则分别复用 `assets/react-starter/` 或 `assets/vue-resilience/`；
3. **严守反假原型红线**：禁止测试展板壳子与研发黑话、禁止 `<select>` 冒充上传、禁止 `[0]` 硬抓单、禁止写死对账数字、确保 `ROLE_ADMIN` 正常可用且核心页均具备「搜索+筛选+新建/编辑+详情溯源」闭环；
4. 仅在显式指定 `--with-backend` 时从 `assets/backend/` 初始化 FastAPI + SQLite 后端，且前端所有读写必须真实 `fetch` 后端（禁止伪全栈两张皮）；
5. 生成后运行 `pm-prd` 技能下的 `scripts/spec_lint.py <spec> --prototype-dir prototype/` 验证 `P0` 用例 `data-uc` 覆盖率 `100%`，并确保 `prototype/index.html` 双击可无报错打开。

参数与补充说明：$ARGUMENTS