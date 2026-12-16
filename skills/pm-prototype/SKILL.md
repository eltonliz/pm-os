---
name: pm-prototype
description: 基于 Spec-IR 与 UX 蓝图生成开箱即用的高保真仿真产品原型：默认产出零构建单文件企业级 HTML（双击直接打开，内置桌面骨架/Omnibox/高密度表格/表单防呆/单据溯源/右侧联动 PRD 抽屉），可选 React/Vue 工程栈或真实全栈后端。当用户说“做成能点的原型”“做高保真原型”“生成交互演示”“把 PRD 变成网页”时使用。
---

# PM Prototype — 企业级迷你内核与开箱即用仿真原型

> 核心铁律：**原型不是“贴满测试浮标的框架展板”，而是双击即可打开、数据真实联动、业务人员一眼能用的高保真迷你产品内核。**

## 1. 技术栈选型（默认单文件零构建，可选 React / Vue / 全栈）

1. **优先直连 Spec-IR 状态机**：若存在 `*.spec.yaml`，先执行 `../pm-prd/scripts/spec_to_prd.py <spec> -o docs/02-prd/<需求名>-PRD.md --ts-out prototype/src/spec-generated.ts`，将提取的 `STATE_MACHINES` 与规则条款同步注入原型（严禁手写与 PRD 脱节的假状态）。
2. **默认推荐栈：`html-singlefile`（零构建单文件企业级 HTML，首选）**：
   - 直接基于 `assets/html-starter/prototype-shell.html`（及规范 `assets/html-starter/ENGINE-GUIDE.md`）生成 `prototype/index.html`：
   - **双击 `file://` 直接可用**（Tailwind 3.4 + Lucide + Chart.js UMD，零 ES Module / CORS 白屏，自带 `localStorage` 持久化与顶栏一键重置）。
   - **内置企业级内核、多端显式切换、流程图页与工程级 4-Tab 内嵌 PRD 抽屉**：`64px` 桌面顶栏（Omnibox 万能搜索、多系统/端切换器 `meta.systems.length >= 2` 时强制显式显现、Scope 自动锁定、待办角标、RBAC 角色切换）+ `248px` 3级菜单树（`data-nav-id` 锚点，工作台下包含 `blueprint` 交互流程图）+ 多页签面包屑 + 统一高密度表格（防换行挤压、搜索焦点保留、脱敏 CSV 导出）+ 表单防连点（写按钮带 `data-uc-action="UC-xxx"`）+ 单据双向溯源（`openDocTrace`）+ **工程级 4-Tab 内嵌 PRD 抽屉**（深色标题栏、`宽屏/窄屏`、`导出 MD`、7 角色 RBAC 矩阵与可勾选 AC Checklist）。
   - **禁止测试控件泄露到主界面**：`四态模拟下拉（normal/loading/empty/error）` 与按钮旁蓝色 `?` 调试徽标 **严禁常驻企业顶栏或默认工作区**，仅允许通过 `?pm_qa=1` URL 参数或收进右侧 PRD 抽屉底部折叠调试区展示。
   - **黄金分步施工（防缺地基、防旧骨架偷懒）**：严禁遇到已有原型时“只修 Bug 不补页面与交互”。按「先冻结业务基线与账务守恒公式 → 对标标杆冻结完整页面总账（含 `blueprint`、基础资料、主单据增删改与报表配置）→ 搭全局框架 → 按业务闭环分批补齐每页完整 CRUD（含编辑更新、多 SKU 加行、真 `<input type="file">` 与多行校验）→ 补异常与四维权限 → 多角色走查 → 用 `ui-ux-pro-max` 高保真打磨」依次落地。
3. **可选工程栈（保证 `dist/index.html` 双击可离线打开）**：
   - `--stack react`：复用 `assets/react-starter/`（已配 `base: './'`、内联打包脚本 `inline-dist.mjs`、`spec-generated.ts` 真实导入、以及完整企业级套件：**`PrdDrawer.tsx`**、**`BlueprintGalleryPage.tsx`**、**`FilterBar.tsx`**、**`PaginationBar.tsx`**、**`MobilePhoneFrame.tsx`**）。`npm run build` 必须将 JS/CSS 内联进单文件 `dist/index.html` 确保双击 `file://` 零 CORS 白屏。
   - `--stack vue`：提供 `assets/vue-resilience/` 异常兜底与用例锚点基础组件（`ErrorBoundary.vue`、`UseCaseBadge.vue`、`useSafeAsync.ts` 等），适用于已有 Vue 3 工程增量嵌入；如需开箱即用的完整企业套件（含 `PrdDrawer`/`FilterBar`/`PaginationBar`/`MobilePhoneFrame`），优先选用默认单文件 HTML 壳或 React 栈。
4. **诚实的全栈分流（禁止伪全栈与空壳 `backend/`）**：
   - **默认纯前端迷你内核**：在浏览器里跑真算法、真状态机与 `localStorage` 持久化，**严禁创建**空壳 `prototype/backend/`（红队 Pytest 放 `docs/03-redteam/test_spec_attacks.py`）。
   - **仅当显式指定 `--with-backend`**：才从 `assets/backend/`（参考 `references/backend-sim-standards.yml`）初始化 FastAPI + SQLite 后端，且**前端所有读写操作必须真实 `fetch` 后端 API**（严禁后端写个玩具表应付 `pytest` 而前端自顾自读 `localStorage`）。

## 2. 必须落地的 6 项企业级硬标准

1. **纯净中文企业级视觉（零技术黑话与测试壳泄露）**：主界面、面包屑、卡片标题、配置中心、Toast 与右侧 PRD 抽屉严禁出现英文路由 slug（`sop-templates`/`config-center`）、配置键（`customer.recycle_days`）、错误码（`ERR_*`）、事件号（`EVT-*`）、数据库字段（`external_userid`）或英文状态标签（`Normal 正常态`/`Skeleton`/`CTA`/`ErrorBoundary`）；视觉遵循国内一线中后台标杆（浅灰画布 + 纯白圆角卡片 + 清晰主次按钮层次）。
2. **完整企业级列表筛选、分页与 6 类可视化视图中心**：所有数据表格页必须复用 `FilterBar`（关键词搜索 + 多维筛选 + 显式「查询」与「重置」按钮）与 `PaginationBar`（总条数 + 每页条数 + 上下页）；「全链路业务视图」页必须嵌入全部 6 类纯中文 SVG 矢量图（功能树/泳道图/时序图/架构图/ER图/状态机）支持切换与缩放；文件导入必须用真实 `<input type="file">`。
3. **动态聚合与真实算法**：Dashboard KPI、待办角标、库存/余额/对账差异必须由 Store 实时聚合计算，**严禁写死静态数字或差异文案**；提交按钮带 Loading 防连点锁，状态转换走 `canTransition()` 并写审计日志。
4. **四维 RBAC 真实生效**：`ROLE_ADMIN` 拥有全局管理与可见权限（绝不可因硬编码被挡在门外）；切换不同角色时实时裁剪菜单、过滤 Scope、脱敏成本/隐私字段（含 CSV 导出）并拦截制审冲突。
5. **逼真业务种子数据**：每张核心表预置 `5~10` 条覆盖多状态的逼真记录（含关联上下游单据链），严禁 `Lorem ipsum`、`测试123`、`张三李四`。
6. **绑定 `data-uc` / `data-uc-action` / `data-nav-id` 与通过 `spec_lint.py` 全量门禁**：为所有 `P0` 用例绑定 `data-uc="UC-xxx"`，核心写按钮绑定 `data-uc-action="UC-xxx"`，左侧导航绑定 `data-nav-id="<pageId>"`，并确保通过 `spec_lint.py --prototype-dir prototype/`（`PROTO-DOM-01`、`PROTO-LEDGER-01`、`PROTO-FILE-01`、`PROTO-SYS-01`、`PROTO-PRD-01`、`PROTO-LANG-01`、`PROTO-FILTER-01`、`PROTO-DIAGRAM-01` 全部 0 错）。

## 3. 反假原型红线（触发即返工）

| ❌ 假原型反模式 | ✅ 合格产品内核 |
| :--- | :--- |
| 用 `<select>` 下拉选写死样本冒充 CSV/文件上传，点完硬编码插入同一条假订单 | 提供真实 `<input type="file">` 解析上传内容（可附下载模板），真实写入 Store 并校验每行错误 |
| 作业按钮永远硬编码抓取 `list[0]`（如波次永远抓第 1 单、收货数量写死） | 支持表格复选框多选或弹窗选择目标单据，由用户真实输入数量与参数 |
| 对账/汇总看板直接写死静态文案 `差异 = ¥0.00` | 由当前明细表实时聚合计算总账与差异，改一笔数据看板实时变化 |
| `dist/index.html` 绝对路径引用导致双击白屏，或 `<title>` 残留模板名 | 单文件 `prototype/index.html` 双击直接运行，标题与品牌完全业务化 |
