# PM-OS 4.0 单文件零构建企业级底座使用指南（`prototype-shell.html`）

> 目标：直接产出像标杆一样**双击即用、零 CORS 白屏、真数据联动、企业级桌面质感**的 `prototype/index.html`，彻底告别“测试展板式假原型”。

## 1. 已内置的 6 大企业级引擎

1. **企业级桌面骨架**：
   - `64px` 固定顶栏：品牌徽标、Omnibox 万能搜索（同时匹配三级菜单与单据编号直达，支持 `↑/↓/Enter/Esc`）、组织/仓店 Scope 隔离切换器、待办角标、右侧 PRD 抽屉开关、RBAC 角色切换器、一键重置演示数据。
   - `248px` 左侧 3 级可折叠菜单树（`MENU_TREE`）+ 角色可见页数徽章 + 移动端抽屉适配。
   - 多页签工作区 + `L1 > L2 > L3` 面包屑 + `Chart.js` 切换页自动销毁重绘（`destroyCharts()`）。
2. **统一高密度表格引擎（`renderDataTable`）**：
   - 自带吸顶表头（`sticky`）、关键词搜索、状态筛选、表头排序、分页、空态一键重置筛选、批量勾选与逐条回报、按当前角色权限自动脱敏的 UTF-8 BOM `exportCSV()`。
3. **统一表单与防呆引擎**：
   - 通用 Modal（`openModal`）、未保存脏表单关闭二次拦截（`#dirty-confirm-bar`）、字段级红框精确报错与聚焦（`showFieldErr`）、防连点提交锁（`withSubmitLock`）、堆叠 Toast（`showToast`）。
4. **真实持久化与跨模块联动内核**：
   - 每次 `render()` 自动写入 `localStorage`（`STORAGE_KEY`）；内置状态机守卫 `canTransition(smId, from, to)` 与操作审计日志 `addAudit()`。
5. **单据双向溯源引擎（`openDocTrace`）**：
   - 全站点击任意单据号弹窗展示明细及上下游单据跳转，消除信息孤岛。
6. **右侧停靠式实时联动 PRD 抽屉（原型即文档）**：
   - 通过捕获阶段事件监听主区 `[data-uc]` 元素，点击业务按钮时右侧抽屉自动高亮对应规则，并支持一键导出 Markdown 规格说明。

## 2. 复杂多域系统（> 5 模块）3 步增量施工规范

切勿在单个回合里把 10+ 页面的代码糊在一起！必须按以下顺序基于 `prototype/index.html` 增量扩展：
- **Step A（搭骨架与数据内核）**：复制 `prototype-shell.html` 到 `prototype/index.html`，替换占位符（`__PROJECT_TITLE__`、`__BRAND_SHORT__`、`__STORAGE_KEY__`），填满真实 `ROLES`、`SCOPES`、`MENU_TREE`、`STATE_MACHINES`、`PRD_RULES` 与 `buildInitialState()` 关联种子数据（每张核心表 `5~10` 条逼真记录）。
- **Step B（分业务域逐域填充）**：按 L1 业务域分批编写页面渲染函数与真实 CRUD / 审批 / 业务联动动作（每页必须用 `renderDataTable` 并包含真实新建/编辑表单或业务操作弹窗、详情溯源，禁止任何硬编码 `[0]` 自动抓单与 `<select>` 冒充上传）。
- **Step C（全站联动与自检）**：接通 Dashboard KPI 与待办扫描函数、核对 `openDocTrace` 覆盖全部单据类型，用 Playwright 打开 `prototype/index.html` 跑通冒烟测试。
