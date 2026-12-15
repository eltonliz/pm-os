---
name: pm-demo-qa
description: 模拟人工 QA 测试官与逐 UC 交互式 Demo 验收：Playwright 真浏览器 6 项硬冒烟 + 探索性真人乱点剧本（狂点/脏数据/后退刷新/弱网/越权/截图留证）+ 可执行攻击套件实测 + 反馈分级批量回流。当用户说“开始 Demo 验收”“帮我测一遍原型”“模拟人工测试”“逐条核对用例”“收集验收反馈”或触发 /pm-qa 时使用。
---

# PM Demo & QA — 自动化攻防预检、逐 UC 验收与反馈闭环

> 核心铁律：**一行运行时真操作 > 一百条纸面打勾。绝不把控制台报错、按钮点不动、刷新丢数据的半成品丢给 PM 体验；先跑自动化预检 + 红队攻击套件清零低级 Bug，再引导 PM 逐条拍板。**

## 1. Stage 1：AI 自动化预检与红队套件实测（PM 介入前必跑）

1. **安全启动与健康检查（严禁同步前台卡死 Shell）**：
   - 前端：`cd prototype && npm run dev -- --port 5173` 在后台启动，轮询 `http://localhost:5173` 返回 HTTP 200 后再进入浏览器测试；
   - 后端（Deep 档）：`cd prototype/backend && python3 main.py` 后台启动，轮询 `http://localhost:3000/api/health` 就绪；
   - 验收结束后务必清理后台测试进程，避免端口占用。
2. **执行 6 项硬冒烟检查**（使用 Playwright MCP：`browser_navigate` / `browser_snapshot` / `browser_console_messages` / `browser_click` / `browser_take_screenshot`）：
   - **零控制台报错**：遍历所有核心路由与弹窗，`console.error` 与 `pageerror` 必须为 `0`。
   - **主闭环 + 刷新持久化**：走通至少 1 条端到端 `P0` 闭环（创建 → 状态流转 → `F5` 刷新确认数据不丢 → 逆向操作）。
   - **状态机拦截实测**：验证非法前置条件下按钮置灰或点击后给出 PRD 规定的业务人话提示。
   - **多角色切换验证**：切换无权角色，确认受限入口隐藏且无法越权触发动作。
   - **四态演示核验**：逐一验证骨架屏 Loading、双空态 CTA、业务错误恢复态是否正常渲染。
   - **`data-uc` 锚点核验**：若存在 `*.spec.yaml`，确认 `spec_lint.py --prototype-dir prototype/` 报告 `P0` 覆盖率 `100%`。
3. **执行探索性模拟人工 QA 剧本（`references/exploratory-qa-playbook.yml`）**：
   - 按真人测试工程师视角依次实测 6 大攻击维度：急性子连点防重（`QA-EXP-01`）、脏字符/XSS/极端边界输入（`QA-EXP-02`）、中途后退与 `F5` 刷新持久化（`QA-EXP-03`）、弱网超时与错误恢复（`QA-EXP-04`）、多角色切换越权（`QA-EXP-05`），AI 产品追加拒答/Prompt 注入/高危工具取消恢复（`QA-EXP-06`）。
   - 关键步骤与异常现场自动截图保存至 `docs/05-demo/screenshots/`，按缺陷模板归档。
4. **运行可执行红队攻击套件（如已由 `pm-redteam` 生成）**：
   - 前端 E2E：`npx playwright test prototype/tests/redteam.spec.ts`
   - 后端攻防：`pytest prototype/backend/test_spec_attacks.py`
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

输出 `docs/05-demo/Demo验收报告-v1.0.md`（结构参照 `assets/demo-report-template.md`，含自动化冒烟与探索性 QA 结果、截图证据路径 `docs/05-demo/screenshots/`、逐 UC 验收结论与缺陷修复记录）；所有 `P0` 反馈与阻塞 Bug 清零后方可进入 `pm-handoff`。
