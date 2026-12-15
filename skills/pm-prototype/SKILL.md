---
name: pm-prototype
description: 基于 PRD 与 UX 规范生成可运行的高保真交互仿真原型，双栈兼容（默认 React + Tailwind + Vite，B 端/存量团队可选 Vue 3 + Element Plus），内置 Spec 编译状态机 Guard、单向持久化数据流、多角色切换器与页面 [?] 用例验收卡，Deep 档可选配 FastAPI + SQLite 仿真后端。当用户说“做成能点的原型”“做高保真原型”“生成交互演示”“把 PRD 变成网页”时使用。
---

# PM Prototype — Spec 驱动的双栈高保真仿真原型

> 核心铁律：**原型不是只会弹窗的静态贴图，而是直接导入 `spec_to_prd.py` 编译出的 TypeScript 状态机 Guard、具备持久化存储、角色越权拦截和 `[?]` 用例验收卡的可运行仿真系统。**

## 1. 双栈技术选型与 Spec 直连

1. **优先直连 Spec-IR 产物**：若存在 `*.spec.yaml`，先执行 `../pm-prd/scripts/spec_to_prd.py <spec> -o ... --ts-out prototype/src/spec-generated.ts`，原型中的所有实体类型与 `canTransition*()` 状态机校验**必须直接 `import` 自 `spec-generated.ts`**，严禁前端手写一套与 PRD 脱节的假状态逻辑。
2. **默认推荐栈（视觉与交互上限最高）**：`React 18 + TypeScript + Vite + Tailwind CSS + Lucide Icons`，直接复制本 Skill `assets/react-starter/` 最小可运行底座（已内置 `index.html`、`tailwind.config.js`、`UseCaseBadge.tsx`、`ErrorBoundary.tsx`、`DemoControlBar.tsx`、`createPersistedStore.ts` 与 `playwright.config.ts`；若向已有 React 项目单独引入验收卡/错误边界，可复用 `assets/react-kit/`）。
3. **可选 B 端 / Vue 栈**：若团队使用 Vue 生态 → `Vue 3 + TypeScript + Vite + Element Plus`，直接复用 `assets/vue-resilience/` 中的 `components/UseCaseBadge.vue`、`components/ErrorBoundary.vue`、`composables/useSafeAsync.ts`、`utils/error-translator.ts`、`utils/graceful-fallback.ts`。
4. **数据仿真层**：
   - **前端持久化仿真（默认）**：`Seed 种子数据 → localStorage/IndexedDB → 单向 Store → UI`，顶部演示栏强制提供**一键重置演示数据**。
   - **全栈仿真（Deep 档/涉及并发与接口攻防）**：复制本 Skill `assets/backend/`（`main.py`、`requirements.txt`、`README.md`）启动 **FastAPI + SQLite 仿真后端**（按需参考 `references/backend-sim-standards.yml`）。

## 2. 必须落地的 6 项仿真硬标准

1. **真实状态机 Guard 与幂等防重**：按钮点击前校验 `canTransition*()` 与前置业务规则；提交过程按钮强制 Loading 锁定防连点；不满足条件时展示与 PRD 异常四元组一致的错误码和业务人话。
2. **逼真多状态种子数据**：内置 `5~8` 条贴近行业的真实业务记录，**必须覆盖状态机的主要状态**（待处理/处理中/预警态/终态/异常态），严禁出现 `Lorem ipsum`、`测试123`、`张三李四`。
3. **顶部演示控制栏（角色切换 + 异常模拟器 + 数据重置）**：
   - **多角色切换器**：切换角色后按 `pm-ux` 权限矩阵实时隐藏无权入口或置灰受限按钮。
   - **四态/异常演示开关**：支持一键触发 `Loading 骨架屏`、`空态`、`接口错误态` 供评审演示。
4. **页面 `[?]` 用例验收卡与 `data-uc` 锚点**：顶部提供“PRD 验收模式”开关；所有 `P0` 用例对应的核心按钮/区块必须挂载 `data-uc="UC-xxx"` 与 `[?]` 验收卡（参考 `references/use-case-card-standards.yml`）。
5. **优雅降级零白屏**：全局包裹 `ErrorBoundary`，严禁未捕获 Promise 异常或控制台红字报错。
6. **多终端壳层**：涉及 H5/小程序时内置移动端视口壳层与 PC/移动端一键切换。

## 3. 反模式黑名单（发现即返工）

| ❌ 假原型反模式 | ✅ 合格仿真原型 |
| :--- | :--- |
| 点击按钮直接 `alert("操作成功")` 且页面数据不变 | 走 `canTransition*()` 校验 → 更新 Store 并写入 `localStorage`/SQLite → 刷新页面状态不丢失 |
| 只有正常列表态，点筛选/异常全靠嘴说 | 支持真实筛选、空结果带“重置筛选”CTA、可一键切换模拟接口报错与恢复 |
| 按钮随便摆，PRD 里的 `UC-001` 找不到对应入口 | 所有 `P0` 用例均绑定 `data-uc="UC-xxx"`，并通过 `spec_lint.py --prototype-dir` 覆盖率校验 |

## 4. 构建与覆盖率出口门禁（Exit Criteria）

代码输出至 `prototype/` 后，进入 `pm-demo-qa` 前必须全部通过：
- [ ] `npm install && npm run build` 退出码 `0`（零 TypeScript/Vite 构建报错）；若尚未配置 `@playwright/test`，同步初始化 `playwright.config.ts` 并保留 Stage 3 已生成的 `prototype/tests/` 与 `prototype/backend/test_spec_attacks.py`。
- [ ] 若存在 `*.spec.yaml`，运行 `python3 ../pm-prd/scripts/spec_lint.py <spec> --prototype-dir prototype/`，确认 `P0` 用例 `data-uc` 覆盖率 `100%`。
- [ ] 向 PM 说明本地启动命令、默认演示账号/角色及关键可演示路径。
