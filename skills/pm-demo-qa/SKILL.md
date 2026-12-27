---
name: pm-demo-qa
description: 模拟人工 QA 测试官与逐 UC 交互式 Demo 验收：Playwright 真浏览器 6 项硬冒烟 + 探索性真人乱点剧本（狂点/脏数据/后退刷新/弱网/越权/截图留证）+ 可执行攻击套件实测 + 反馈分级批量回流。当用户说“开始 Demo 验收”“帮我测一遍原型”“模拟人工测试”“逐条核对用例”“收集验收反馈”或触发 /pm-qa 时使用。
---

# PM Demo & QA — 自动化攻防预检、逐 UC 验收与反馈闭环

变更先读 spec_diff.py 的 PM 评审摘要，已确认且未受影响的需求保留来源和确认人。使用工作区时，可在 build_handoff.py 的 `--template demo --workspace .` 后加 `--reuse-from v1.0`（替换为指定的全量实测版本）。逐条执行 pending，保留工具生成的 reused 与原证据，分列本轮实测、复用和未通过数量。复用失败时去掉参数全测，不得人工改成通过。当前版本仍需红队与 UX 复评。保留模板的 evidence_policy。首次严格交接保存 docs/05-demo/evidence.lock.json，后续交接及复用需逐条核对。旧版无指纹、记录或证据变更时保留历史目录，另起新版本全测，禁止手动补签。

**多需求项目**　Standard / Deep 从项目根目录用 `--workspace .` 编译、生成评审模板与交接，不加 `-o`、`--project-root` 或其他输出参数。Quick 在独立需求目录用显式路径，禁止传 `--workspace`。多需求规格的文档、原型、报告、证据与基线均使用本轮 `pm-os-features/<meta.id>/<meta.version>/` 作为根目录。

**3.5 范围与验收**　验收以模板生成的必测清单为准，覆盖所有 P0 和 meta.requirements 关联的其他用例。每个正常和异常分支按 case_id 独立记录结果。PM 可按 UC 汇总确认。

> 核心铁律：**一行运行时真操作 > 一百条纸面打勾。绝不把控制台报错、按钮点不动、刷新丢数据的半成品丢给 PM 体验；先跑自动化预检 + 红队攻击套件清零低级 Bug，再引导 PM 逐条拍板。**

无可用浏览器工具时报告缺失项，保持 pending 或 skipped，仅可交付评审草稿。不得将静态检查作为实测。

## 1. Stage 1：AI 自动化预检与红队套件实测（PM 介入前必跑）

0. **启动检查**：开工前先执行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage qa --brief` 并读取 `docs/99-memory/MEMORY.md`（若存在），把历史高发缺陷列入本轮优先验证项。
1. **安全启动与健康检查（严禁同步前台卡死 Shell）**：
   - **单文件 HTML 原型（默认，`prototype/index.html`）**：优先用 `python3 -m http.server 5173 --directory prototype` 后台启静态服务并轮询 `http://localhost:5173/index.html` 返回 HTTP 200（或直接 `file://` 打开），避免额外依赖 Vite；
   - **React/Vue 工程栈**：`cd prototype && npm run dev -- --port 5173` 后台启动并轮询 HTTP 200；
   - **全栈模式（仅显式 `--with-backend` 时）**：`cd prototype/backend && python3 main.py` 后台启动，轮询 `http://localhost:3000/api/health` 就绪；
   - 验收结束后务必清理后台测试进程，避免端口占用。
2. **执行 6 项硬冒烟 + 反假原型实测**（使用 Playwright MCP：`browser_navigate` / `browser_snapshot` / `browser_console_messages` / `browser_click` / `browser_take_screenshot`）：
   - **零控制台报错**：遍历所有一级/二级菜单与核心弹窗，`console.error` 与 `pageerror` 必须为 `0`。
   - **真 CRUD + 刷新持久化**：在核心列表页执行**真实新建（填表单提交）+ 列表筛选区搜索 + 状态流转 + `F5` 刷新确认数据不丢**。
   - **反假原型核查**：确认无 `<select>` 冒充文件上传、无 `[0]` 硬抓单、对账/KPI 数字随增删改实时变化、切换 `ROLE_ADMIN` 正常可用、界面无测试展板壳与研发黑话。
   - **多角色与四维 RBAC 实测（严禁走过场）**：依次切换管理员（`ROLE_ADMIN`）与各受限业务角色，**实际检验**：① 切角色后无权页签自动关闭且面包屑无英文裸码；② 受限角色顶部 Scope 下拉框已锁定；③ 成本/敏感字段已脱敏为 `***`（含 CSV）；④ 制审分离有效。
   - **状态机拦截与表单防呆**：验证非法前置条件下触发人话提示，空提交触发字段级红框报错，右侧白底平铺纵滑 ①~⑥ 四级上下文「需求注释」抽屉自动随页/Tab/弹窗切换且与居中 Modal 并排不遮挡。
   - **反敷衍核查铁律（截图即证）**：
     - 禁止对未在浏览器里真正点通的用例写“已接入状态机”敷衍过关；必须逐条跑通所有 `P0` 用例并核对前后状态文本确实发生变化；
     - 每次截图留证前，必须断言页面**无红字账实/资金差异告警（如 `-¥470.20`）**、**无未预期报错 Toast 残留**、**开启右侧 PRD 抽屉后表格订单号与按钮不换行挤压**。
   - **`data-uc` 锚点核验**：若存在 `*.spec.yaml`，确认 `spec_lint.py --prototype-dir prototype/` 报告 `P0` 覆盖率 `100%`。
3. **执行探索性模拟人工 QA 剧本（`references/exploratory-qa-playbook.yml`）**：
   - 按真人测试工程师视角依次实测 6 大攻击维度：急性子连点防重（`QA-EXP-01`）、脏字符/XSS/极端边界输入（`QA-EXP-02`）、中途后退与 `F5` 刷新持久化（`QA-EXP-03`）、弱网超时与错误恢复（`QA-EXP-04`）、多角色切换越权（`QA-EXP-05`），AI 产品追加拒答/Prompt 注入/高危工具取消恢复（`QA-EXP-06`）。
   - 关键步骤与异常现场自动截图保存至 `docs/05-demo/screenshots/`，按缺陷模板归档。
4. **运行可执行红队攻击套件（按实际技术栈匹配）**：
   - React/Vue 工程栈：`npx playwright test prototype/tests/redteam.spec.ts`；单文件 HTML 原型由 Playwright MCP 直接执行多页签切换与并发连点压测；
   - 后端攻防（仅当存在 `prototype/backend/main.py` 且已启动时）：`pytest prototype/backend/test_spec_attacks.py`；
   - **严禁删除失败目录跳过验收**：遇到失败必须原地定位修复并复测通过后，才能进入 Stage 2 逐 UC 确认。
5. **自修复上限**：发现崩溃或明显偏离 PRD 的 Bug 自主修复并重验（最多 3 轮）；超过 3 轮仍阻塞则截图留证并如实汇报根因由 PM 决策。

## 2. Stage 2：引导 PM 逐 UC 结构化验收

输出《Demo 验收清单》，按业务闭环分组列出每条 `UC-xxx`（附入口位置、推荐测试角色、预期结果与异常验证点）。PM 只需简洁回复：
- `✅ 通过`
- `📝 有反馈：<具体现象 + 期望行为>`
- `⏭ 跳过（暂不验收）`

## 3. Stage 3：反馈定级与批量收敛（拒绝碎步返工）

收集完一整轮反馈后，先按 `pm-change` 定级标准汇总给 PM 确认，再一次性批量修复：
- **`LIGHT`**（文案/配色/布局微调）→ 直接改原型并同步 PRD 细节。
- **`STANDARD`**（新增字段/校验/异常分支）→ 走 `pm-change` 更新 `*.spec.yaml` + 生成 Delta + 三方同步。
- **`HEAVY`**（推翻状态机/核心计算规则/权限模型）→ 回流 `pm-prd` 与 `pm-redteam` 对齐后再改原型。

## 4. 输出与出口门禁

输出 `docs/05-demo/Demo验收报告-v1.0.md`（结构参照 `assets/demo-report-template.md`，含自动化冒烟与探索性 QA 结果、截图证据路径 `docs/05-demo/screenshots/`、逐 UC 验收结论与缺陷修复记录）；所有 `P0` 反馈与阻塞 Bug 清零并将验收结论增量同步至 `docs/99-memory/MEMORY.md` 与 `docs/99-memory/daily/<YYYY-MM-DD>.md` 后，方可进入 `pm-handoff`。

## 严格交接记录

当期只保留一份 `docs/05-demo/Demo验收报告*.md`。独立写一行「交接结论：待确认」「交接结论：未通过」或「交接结论：通过」。验收反馈修复后先重测，报告定稿后在项目根目录按模式运行。多需求用 `python3 "<技能集合目录>/pm-handoff/scripts/build_handoff.py" "$SPEC" --workspace . --template demo`，单需求改用 `--project-root .` 替换 `--workspace .`，保存至 `docs/05-demo/acceptance.json`。

1. 保留版本指纹，按实际填写 `status`、未关闭问题数 `open_p0` 和真实体验评审结论 `ux_status`。
2. 保留模板的场景、预期与执行方式，逐 case_id 填写 `status`、`actual` 和独立文件路径 `evidence`。浏览器实测用 browser，证据填相对 `docs/05-demo/` 的截图、录屏或日志路径。
3. 状态使用 pending、failed、skipped、passed。未测或跳过不能填通过。原型、规格或报告变化时重新核对。仅在 UX 和全部必测项通过且无遗留 P0 时可写通过。

## 独立评审回传

从当期 `--template redteam` 或 `--template demo` 输出的 `members` 取出各成员对象。红队至少需破坏者、绕过者和架构官，AI 与强监管按规格追加评审员。涉及额外合规风险时设置 `meta.requires_compliance: true`。原型需 UX 评审员。所有角色必须能追溯到本轮独立回复，没有真实回传仅出草稿。

协调人核对原回复，保留模板的成员、需求、版本、阶段及指纹，填写真实 `message_id`（宿主消息或可定位的评审记录编号）、`summary`、`status` 与 `issues`。将每人完整对象原样另存到本阶段报告旁的 `receipts/<成员ID>.json`，并保留在 `review.json` 或 `acceptance.json` 的 `members`。两处必须一致。仅在独立复评确认后写 `passed`。不能自编编号或把单会话扮演当作独立回复。

`issues` 无问题时填空数组。每条记录包含 `id`、`severity`（P0/P1/P2）、`summary`、`owner`、`decision`、`status`、`fix`、`recheck`、`residual`。修复后由原评审员核对，`status` 为 `fixed` 且 `recheck` 为 `passed`。仅 P1/P2 可明确接受风险，此时两项都填 `accepted`，写清 `approved_by`、缓解措施和剩余影响。未复审或尚有 P0 均阻断。更改规格后按新版本重编并重新评审。

## v3.8.0 增量 Playwright QA 硬断言

1. **顶栏碰撞与搜索框检查**：确认顶栏无挤压铃铛的全局搜索框，铃铛待办弹层可正常展开与跳转。
2. **DOM 溢出检测**：在 `1440×900` 视口实测 `.prd-body`、`.l3-tabs`、多列看板等容器，断言无意外裁切（`scrollWidth <= clientWidth + 1`、`scrollHeight <= clientHeight + 1`）。
3. **四级上下文与跨模块闭环实测**：实测切换三级 Tab / 打开居中 Modal 时右侧「需求注释」同步切换且不遮挡；实测审批多级流转、驳回重提、反向阻断与触达频控。
4. **7 张 SVG 完整性抽检**：逐张确认 `DIAG-00 ~ DIAG-06` 加载成功、中文清晰、`DIAG-01` 标题无截断、`DIAG-03` 首角色正确、`DIAG-06` 覆盖全部核心状态机且无严重压边。
