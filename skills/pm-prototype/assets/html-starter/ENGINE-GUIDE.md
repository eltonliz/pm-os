# PM-OS 单文件零构建双端底座使用指南（`prototype-shell.html` + `mobile-shell.html`）

> 目标：直接产出**双击即用、零 CORS 白屏、真数据联动、壳内外严格隔离**的 `prototype/index.html`：B 端桌面工作台复用 `prototype-shell.html`，C 端小程序/H5 复用 `mobile-shell.html`（内置壳外左侧「功能树」+ 顶栏「功能树 / 流程图 / 需求注释 / 更多」+ 壳外全宽流程图弹层 + 产品人话版「需求注释」抽屉）。

使用移动端模板时，将 index.html 放进当前版本的 prototype 目录并重新执行工作区编译，或单需求编译时传入 `--inject-html prototype/index.html`。内置七张 SVG 随规格嵌入 HTML。若需展示自定义图，移除模板中的 `// PM_OS_INLINE_DIAGRAMS` 标记后重编，并随附 diagrams 目录。

## 1. 已内置的 6 大企业级引擎

1. **企业级桌面骨架**：
   - `56~64px` 固定白底顶栏：品牌徽标、组织/仓店 Scope 隔离切换器、待办角标、右侧「需求注释」抽屉开关、RBAC 角色切换器、一键重置演示数据（**无全局搜索框**，业务搜索下沉至各列表筛选区）。
   - `248px` 左侧 3 级可折叠菜单树（`MENU_TREE`）+ 角色可见页数徽章 + 移动端抽屉适配。
   - 多页签工作区 + `L1 > L2 > L3` 面包屑 + 离线状态条形图，使用当前角色可见数据重绘。桌面模板内嵌 Tailwind 3.4.17 编译样式和 Lucide 0.460.0 图标子集。新增样式请补到本地 style，新增图标补到 iconPaths，禁止依赖外部 CDN。
2. **统一高密度表格引擎（`renderDataTable`）**：
   - 自带吸顶表头（`sticky`）、关键词搜索、状态筛选、表头排序、分页、空态一键重置筛选、批量勾选与逐条回报、按当前角色权限自动脱敏的 UTF-8 BOM `exportCSV()`。
3. **统一表单与防呆引擎**：
   - 通用 Modal（`openModal`）、未保存脏表单关闭二次拦截（`#dirty-confirm-bar`）、字段级红框精确报错与聚焦（`showFieldErr`）、防连点提交锁（`withSubmitLock`）、堆叠 Toast（`showToast`）。
4. **真实持久化与跨模块联动内核**：
   - 每次 `render()` 自动写入 `localStorage`（`STORAGE_KEY`）；内置状态机守卫 `canTransition(smId, from, to)` 与操作审计日志 `addAudit()`。
5. **单据双向溯源引擎（`openDocTrace`）**：
   - 全站点击任意单据号弹窗展示明细及上下游单据跳转，消除信息孤岛。
6. **右侧停靠式白底平铺纵滑 ①~⑥ 四级上下文「需求注释」抽屉（原型即文档）**：
   - 自动追踪 `modal > page:tab > page` 四级上下文（支持面包屑回跳），居中 Modal 与右侧抽屉并排不遮挡；一屏纵滑展示：**① 页面定位与默认态、② 字段与数据来源、③ 操作与交互规范（含联动影响）、④ 业务规则与状态流转、⑤ 异常与兜底策略、⑥ 权限范围与验收要点（仅多角色）**；点击主区 `[data-uc]` 按钮高亮对应规则，并支持一键导出完整多页 Markdown PRD。
7. **底座内置 RBAC 隔离与排版守卫**：
   - `render()` 自动踢出切角色后无权的 `openTabs`，若 `role.scopeAccess !== 'ALL'` 则强制锁定顶部 Scope 下拉框，`navigateTo()` 禁止跨权穿透；
   - `.erp-tbl` 内置 `white-space: nowrap` 防窄屏挤压变形，柱状图强制 `stepSize: 1` 整数刻度。

## 2. 黄金 7 步工程施工与分域增量规范

切勿跳过地基直接在单个回合里糊整个系统！必须严格按以下顺序施工：
1. **冻结业务基线**：先核定业务规则、公式、状态机、主子表实体、账实/资金对账基数公式（**禁止硬编码魔法常量，必须按当前 Scope 动态算期初基数，跨库调拨不重复记净货值，退货质检同步记货值与流水**）。
2. **冻结页面总账**：按 `pm-discover` 对标结果锁定 `MENU_TREE` 与 `PRD_PAGE_SPECS`（含全部基础资料页、主单据 CRUD 与报表页）。
3. **搭建全局框架**：复制 `prototype-shell.html` 到 `prototype/index.html`，替换占位符并填满真实 `ROLES`、`SCOPES`、`MENU_TREE`、`STATE_MACHINES` 与初始关联数据。
4. **按业务闭环分批出原型**：按 L1 业务域分批补齐每页完整 CRUD（增/删/改/查/细节抽屉/单据溯源）、真实 `<input type="file">` 上传与批量状态流转（批量操作必须复用单笔库存释放/流水逻辑）。
5. **自动补异常与四维权限**：补齐 `PRD_PAGE_SPECS` 的四维字段字典、状态机、异常提示与多角色裁剪/脱敏/制审拦截。
6. **多角色场景真浏览器走查**：用 Playwright 逐角色实测新建、编辑、搜索、流转、刷新持久化，确认零红字账务差异、零越权残留与零报错 Toast。
7. **调用 `ui-ux-pro-max` 高保真打磨**：复核配色对比度、图表整数刻度、窄屏自适应（开 PRD 抽屉不挤压按钮）与微交互细节。
