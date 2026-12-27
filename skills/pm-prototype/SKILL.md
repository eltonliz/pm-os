---
name: pm-prototype
description: 基于 Spec-IR 与 UX 蓝图生成开箱即用的高保真仿真产品原型：≤ 5 页轻量原型产出零构建单文件企业级 HTML（双击直接打开，内置洁净桌面骨架/高密度筛选分页表格/居中并排 Modal/表单防呆/单据溯源/白底四级上下文「需求注释」抽屉），> 5 页中大型 B 端优先选用 React 工程栈（按页拆文件 + inline-dist.mjs 离线单文件打包），> 15 页单文件触发 PROTO-STACK-01 P0 拦截。当用户说“做成能点的原型”“做高保真原型”“生成交互演示”“把 PRD 变成网页”时使用。
---

# PM Prototype — 企业级迷你内核与开箱即用仿真原型

> 公共多需求 `--workspace .` 与技术栈分水岭见 `docs/COMMON-PROTOCOLS.md`；**≤ 5 页轻量原型首选零构建单文件 HTML，> 5 页中大型 B 端原型优先选用 `--stack react`（按页面拆文件 + `inline-dist.mjs` 离线单文件打包）以防单文件膨胀并让文件级范围锁生效。**

> 核心铁律：**原型不是“贴满测试浮标的框架展板”，而是双击即可打开、数据真实联动、业务人员一眼能用的高保真迷你产品内核。**


## 3.8.0 业务结果校验

HTML 和 React 载入编译产物后，操作成功并读回数据时调用 `window.dispatchEvent(new CustomEvent("pm-os:impact", {detail: {uc, before, after}}))`。uc 为用例 ID，快照只传当前角色可见的整数，用 impact_labels 注明名称和单位。缺数据不填样例。切换用户、对象或授权范围时调用 `window.dispatchEvent(new Event("pm-os:scope-change"))` 清除旧值。

用同一份关联数据渲染详情、列表、统计和审计。初始化逐条检查引用、归属、状态先后和数量守恒，将脱敏比对值留给 Demo 的 references。写入前先校验全部行，冲突整单拒绝并刷新。支持重复操作与逆向演示，按业务键去重。跨页签避免旧快照整份覆盖，模拟能力标注边界。

## 0. 启动检查与出口门禁

- **启动检查**：施工前运行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage prototype --brief`，并读取 `docs/04-ux/UX交互设计规范-v1.0.md` 与当前 `*.spec.yaml`；不得静默跳过避坑红线。
- **出口门禁**：原型通过 `spec_lint.py --prototype-dir` 全量 `PROTO-*` 门禁后，增量同步 `docs/99-memory/MEMORY.md`（≤200 行，新决策覆写旧决策）与 `docs/99-memory/daily/<YYYY-MM-DD>.md`，写清下一步验收入口。

## 1. 技术栈选型（按页面规模分流：≤ 5 页单文件 / > 5 页 React / > 15 页强拦截）

1. **优先直连 Spec-IR 状态机**：多需求时先在版本目录落地原型，再从项目根目录执行 `python3 "<技能集合目录>/pm-prd/scripts/spec_to_prd.py" "$SPEC" --workspace .`。仅单需求存在 `*.spec.yaml` 时执行 `../pm-prd/scripts/spec_to_prd.py <spec> -o docs/02-prd/PRD-<需求名>-v1.0.md --ts-out prototype/src/spec-generated.ts --js-out prototype/spec-bundle.js`（单文件 HTML 可用 `--inject-html prototype/index.html` 注入 `window.__PM_OS_SPEC__` 同源载荷），将提取的 `STATE_MACHINES` 与规则条款同步注入原型（严禁手写与 PRD 脱节的假状态）。
2. **轻量栈：`html-singlefile`（仅适用于 ≤ 5 页轻量原型或纯移动端）**：
   - **B 端桌面工作台**：基于 `assets/html-starter/prototype-shell.html`（及规范 `assets/html-starter/ENGINE-GUIDE.md`）生成 `prototype/index.html`——`56~64px` 洁净顶栏（无全局搜索框；含多端切换器、Scope 隔离、待办角标、**「流程图」大画布入口**、**「需求注释」抽屉开关**、RBAC 角色切换）+ `248px` 左侧 3 级菜单树 + 多页签面包屑 + 筛选分页高密度表格 + 居中不遮挡 Modal + 单据双向溯源。
   - **C 端小程序 / H5 / App**：基于 `assets/html-starter/mobile-shell.html` 生成 `prototype/index.html`——**壳内外严格隔离**：手机壳（392px）内 100% 只放终端用户真实界面（严禁塞入业务蓝图、重置演示数据或拍板风险提示）；壳外顶栏平铺 **`功能树` / `流程图` / `需求注释`** + `更多`（导出文档、范围边界、重置数据），**C 端 `accepted_risks` 统一只在壳外顶栏「更多 → 范围与边界」弹窗展示**，壳外左侧默认提供可折叠 **「功能树 / 页面地图」** 一键直达全量页面，点「流程图」在**壳外全宽可缩放画布**展示场景化纯中文 SVG（默认首显 `00-DIAG-00-核心业务闭环流程图.svg`）。
   - **双击 `file://` 直接可用**，零 ES Module / CORS 白屏，自带 `localStorage` 持久化。
   - **白底平铺纵滑 ①~⑥ 四级上下文「需求注释」抽屉**：统一命名为「需求注释」，内置 `resolvePrdContextKey()`（`modal > page:tab > page`）自动追踪并支持面包屑回跳，取消深黑顶栏与 6 个横向 Tab，按 ① 页面定位与默认态 / ② 三列细边框字段表 / ③ 操作与交互规范（含联动影响）/ ④ 业务规则与状态流转 / ⑤ 异常与兜底 / ⑥ 权限范围与验收要点（单用户 C 端隐藏权限）纵滑展示；**空项自动隐藏绝不写 `—`**，**严禁出现 `onclick`、`UC-xxx`、`openid`、`ERR_*`、`deleted_undo`、`拍板点 ①`、`盲区扫描` 等技术或过程黑话**。`applySpecBundle()` 必须非空保护合并，严禁用编译产物空数组覆盖精修注释。
   - **两阶段施工与视觉精修分离（防第一版界面粗糙）**：按「**Pass 1 骨架 + 五层业务闭环施工**（先跑通全量页面、上下游承接、真 CRUD 与 `spec_lint` 门禁）→ **Pass 2 独立 `ui-ux-pro-max` 视觉精修**（专注 Design Token、线性 SVG 图标、留白层级、移动端触控区与窄屏适配）」分两轮落地，严禁把复杂业务逻辑与精细视觉揉在一次生成里敷衍了事。
3. **可选工程栈（保证 `dist/index.html` 双击可离线打开）**：
   - `--stack react`：复用 `assets/react-starter/`（已配 `base: './'`、内联打包脚本 `inline-dist.mjs`、`spec-generated.ts` 真实导入、以及完整企业级套件：**`PrdDrawer.tsx`**、**`BlueprintGalleryPage.tsx`**、**`FilterBar.tsx`**、**`PaginationBar.tsx`**、**`MobilePhoneFrame.tsx`**）。`npm run build` 必须将 JS/CSS 内联进单文件 `dist/index.html` 确保双击 `file://` 零 CORS 白屏。
   - `--stack vue`：提供 `assets/vue-resilience/` 异常兜底与用例锚点基础组件（`ErrorBoundary.vue`、`UseCaseBadge.vue`、`useSafeAsync.ts` 等），适用于已有 Vue 3 工程增量嵌入；如需开箱即用的完整企业套件（含 `PrdDrawer`/`FilterBar`/`PaginationBar`/`MobilePhoneFrame`），优先选用默认单文件 HTML 壳或 React 栈。
4. **诚实的全栈分流（禁止伪全栈与空壳 `backend/`）**：
   - **默认纯前端迷你内核**：在浏览器里跑真算法、真状态机与 `localStorage` 持久化，**严禁创建**空壳 `prototype/backend/`（红队 Pytest 放 `docs/03-redteam/test_spec_attacks.py`）。
   - **仅当显式指定 `--with-backend`**：才从 `assets/backend/`（参考 `references/backend-sim-standards.yml`）初始化 FastAPI + SQLite 后端，且**前端所有读写操作必须真实 `fetch` 后端 API**（严禁后端写个玩具表应付 `pytest` 而前端自顾自读 `localStorage`）。

## 2. 必须落地的 6 项企业级硬标准

1. **壳内外隔离与纯净中文体验（零技术/过程黑话）**：主界面、手机壳内部、面包屑、卡片标题、Toast 与右侧「需求注释」抽屉严禁出现英文路由 slug、配置键（`customer.recycle_days`）、错误码（`ERR_*`）、事件号（`EVT-*`）、数据库字段（`external_userid`/`openid`）、事件句柄（`onclick`）、状态枚举（`deleted_undo`）或工作流内部过程话术（`拍板点 ①`/`盲区扫描`）。
2. **双端适配与 7 类可视化视图中心**：B 端数据表格页复用 `FilterBar`（查询/重置）与 `PaginationBar`（分页）；C 端移动端豁免 PC 分页条，强制配备壳外左侧 **「功能树 / 页面地图」**；顶栏「流程图」按钮在壳外大画布嵌入全部 **7 类纯中文 SVG 矢量图（核心业务闭环流程图排第一 + 功能树/泳道图/时序图/架构图/ER图/状态机）** 支持切换与缩放；文件导入必须用真实 `<input type="file">`。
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
| 页面标题下方贴大段“PRD 页面定位说明书”，或满屏写“交互演示 / 测试拦截 / 点击第一笔” | 主界面保持 100% 商用 SaaS 纯净度（`| 模块名` 简洁标题），说明文字一律收进右侧「需求注释」抽屉 |
| 看板卡片/待办每行平铺刺眼实心主按钮，或胶囊标签撑破卡片右边框 | 看板卡片分层克制，操作收进右上角菜单或详情抽屉；待办使用左侧色条 + 状态圆点 + 轻量文字链 |
| 用粗 `<div>` 进度条凑统计图、白字落在浅灰底上、或把 360° 详情塞进 5 行小弹窗 | 采用 SVG 环形图 / 细柱图 / 面积折线图（保证对比度）；360° 详情用整页或 720px+ 多 Tab 居中弹窗 + 时间轴 |
| PC 后台左侧导航渲染了标记 `mobileOnly` 的企微侧边栏/移动端页面 | 严格按端隔离导航树，绝不让移动端侧边栏页面泄入 PC 桌面后台菜单 |
| `dist/index.html` 绝对路径引用导致双击白屏，或 `<title>` 残留模板名 | 单文件 `prototype/index.html` 双击直接运行，标题与品牌完全业务化 |
| 审批/回款/开票/合同/工单只改单表不反写关联状态，或无反向阻断、无行内字段校验 | 关键动作真实反写关联状态、多级阈值驱动流转、未结清订单/生效合同反向阻断移入公海与删单，弹窗具备 `.field.invalid` + `.field-msg` 与附件格式/大小校验 |
