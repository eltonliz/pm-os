---
description: 基于 Spec-IR 与 UX 蓝图生成开箱即用的高保真仿真原型（默认零构建单文件 HTML，双击即用，内置洁净桌面骨架/筛选分页表格/居中并排 Modal/表单防呆/单据溯源/白底四级上下文「需求注释」抽屉；可选 React/Vue 与真实全栈）。
argument-hint: <Spec或PRD路径> [--stack html|react|vue] [--with-backend]
---

请激活并遵循 `pm-prototype` 技能，基于当前项目的 Spec-IR 与 `docs/04-ux/UX交互设计规范-v1.0.md` 施工蓝图生成高保真可运行原型至 `prototype/`：
1. 若存在 `*.spec.yaml`，先运行 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_to_prd.py <spec> -o docs/02-prd/PRD-<需求名>-v1.0.md --ts-out prototype/src/spec-generated.ts --js-out prototype/spec-bundle.js` 提取状态机与规则基线（单文件 HTML 用 `--inject-html prototype/index.html` 注入 `window.__PM_OS_SPEC__`）；开工前先运行 `<PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --brief`；
2. **默认生成零构建单文件企业级原型 `prototype/index.html`**：B 端复用 `<PM-OS插件根目录>/skills/pm-prototype/assets/html-starter/prototype-shell.html`；**C 端小程序/H5/App 复用 `<PM-OS插件根目录>/skills/pm-prototype/assets/html-starter/mobile-shell.html`**（392px 手机壳内外隔离、`localStorage`、壳外顶部「功能树 / 流程图 / 需求注释」+「更多 → 范围与边界」展示 `accepted_risks`）；若指定 `--stack react|vue` 则分别复用 `<PM-OS插件根目录>/skills/pm-prototype/assets/react-starter/` 或 `<PM-OS插件根目录>/skills/pm-prototype/assets/vue-resilience/`；
3. **两阶段施工，禁止一锅糊**：**Pass 1 骨架与业务闭环**（壳内外隔离框架、全量页面总账、白底平铺纵滑 ①~⑥ 四级上下文「需求注释」、居中不遮挡 Modal、跨页数据联动与完整 CRUD）→ **Pass 2 独立视觉精修**（优先激活可选增强 `ui-ux-pro-max`，未安装时自动回退内置 `ux-standards.yml` Design Token，补齐线性 SVG 图标、层级 / 触控热区 / 窄屏适配），Pass 2 不丢失 Pass 1 已验证的业务规则；
4. **严守反假原型红线**：禁止测试展板壳子与研发黑话、禁止 `<select>` 冒充上传、禁止 `[0]` 硬抓单、禁止写死对账数字、确保 `ROLE_ADMIN` 正常可用且核心页均具备「搜索+筛选+新建/编辑+详情溯源」闭环；
5. 仅在显式指定 `--with-backend` 时从 `<PM-OS插件根目录>/skills/pm-prototype/assets/backend/` 初始化 FastAPI + SQLite 后端，且前端所有读写必须真实 `fetch` 后端（禁止伪全栈两张皮）；
6. 生成后运行 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_lint.py <spec> --prototype-dir prototype/`，确保**全量 `PROTO-*` 门禁**（`PROTO-DOM-01` / `PROTO-LEDGER-01` / `PROTO-FILE-01` / `PROTO-SYS-01` / `PROTO-PRD-01` / `PROTO-LANG-01` / `PROTO-FILTER-01` / `PROTO-DIAGRAM-01` / `PROTO-TREE-01` / `PROTO-FLOW-01` / `PROTO-COV-01` / `PROTO-SHELL-01` / `PROTO-TPL-01` / `PROTO-DIR-01`）0 错且 P0 用例 `data-uc` 覆盖率 100%，`prototype/index.html` 双击无报错；出口门禁增量同步 `docs/99-memory/MEMORY.md`。

参数与补充说明：$ARGUMENTS
