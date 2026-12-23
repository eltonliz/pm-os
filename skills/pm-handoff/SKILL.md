---
name: pm-handoff
description: 一键将 Markdown PRD 渲染为精美交互式单文件 HTML PRD（自带目录/搜索/Mermaid图表/深浅色/打印PDF），整理研发/测试可直接开干的交接说明包并沉淀防复发复盘规则。当用户说“导出 HTML PRD”“把 PRD 转成网页”“整理研发交接”“项目收尾归档”“沉淀本次经验”时使用。
---

# PM Handoff — 交付物门禁、一键 HTML PRD 与研发开干包

变更先读 spec_diff.py 的 PM 评审摘要，已确认且未受影响的需求保留来源和确认人。使用工作区时，可在 build_handoff.py 的 `--template demo --workspace .` 后加 `--reuse-from v1.0`（替换为指定的全量实测版本）。逐条执行 pending，保留工具生成的 reused 与原证据，分列本轮实测、复用和未通过数量。复用失败时去掉参数全测，不得人工改成通过。当前版本仍需红队与 UX 复评。

**3.7 多需求项目**　编译和交接从项目根目录传入 `--workspace .`，省略其他输出路径。以下文档、原型、报告、证据与基线均使用本轮 `pm-os-features/<meta.id>/<meta.version>/` 作为根目录。

**3.5 范围与验收**　核对交接表中的需求编号、页面、测试编号与验收证据。必测项包括 P0 和所有已关联必做需求的用例。按 case_id 逐分支核对浏览器结果和独立证据。

> 核心目标：不是把一堆零散文件打包甩给研发，而是交付一套**打开即看、契约零歧义、研发可直接拆 Task、测试可直接写用例**的完整交接包。

## 1. 交付前完整性核查与一键编译交接包

开工前先执行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage handoff --brief` 并读取 `docs/99-memory/MEMORY.md`（若存在）；整理交付包前运行 `scripts/build_handoff.py`（自动校验齐套性、源 Spec 指纹与目录洁净，并从 `*.spec.yaml` 提取研发/测试速查表生成 `docs/06-handoff/研发交接说明-v1.0.md`）：
```bash
# Standard / Deep 档（正式交接必须 --strict，缺项或脏目录非零阻断）
python3 <本Skill目录>/scripts/build_handoff.py docs/02-prd/<需求名>.spec.yaml \
  -o docs/06-handoff/研发交接说明-v1.0.md --project-root . --strict

# Quick 档无 Spec 一页纸 PRD 出口
python3 <本Skill目录>/scripts/build_handoff.py --quick-prd docs/02-prd/PRD-<需求名>-v1.0.md \
  -o docs/06-handoff/研发交接说明-v1.0.md --project-root . --strict
```
Standard / Deep 先执行 pm-prd 的编译命令，确认当期 Markdown、HTML、OpenAPI 和 `docs/03-redteam/test-cases.json` 均已生成。按 pm-redteam、pm-demo-qa 分别核对 `docs/03-redteam/review.json` 和 `docs/05-demo/acceptance.json`。过期或缺失时退回对应阶段。不得为放行填造结果。

Quick 仅需低风险卡，含「风险范围：低风险」独立行、一级标题和至少一条 `- [ ]` 验收项。严格模式自动渲染同名 HTML。不带 `--strict` 只能另存评审草稿。

Standard / Deep 核查清单
- [ ] **单一事实源**：`docs/02-prd/<需求名>.spec.yaml`（已通过 `spec_lint.py` 0 P0 报错）
- [ ] **可读与可分享 PRD**：Markdown PRD + 单文件交互式 HTML PRD（`docs/06-handoff/*.html`）
- [ ] **接口与类型契约**：OpenAPI 3.0.3（`openapi.yaml`）与 TypeScript 状态机 Guard（`spec-generated.ts`）
- [ ] **红队与测试资产**：红队评审报告（所有 `P0` 已闭环）+ `test-cases.json` / Playwright / Pytest 攻击套件
- [ ] **可运行原型**：`prototype/`（构建 0 报错且 `dist/index.html` 可离线双击预览，无残留 `backend/` 空壳，已通过 Demo 验收）
- [ ] **交付目录洁净**：根目录、`scripts/` 与 `docs/` 下无一次性 AI 过程补丁/绘图脚本残留（如 `apply_*.py` / `generate_*.py`），且 `docs/06-handoff/` 中所有图片与图表相对路径均有效无 404 断链

## 2. 一键渲染单文件交互式 HTML PRD

运行本 Skill 自带的零依赖 Python 渲染器（`<本Skill目录>` 即本 `SKILL.md` 所在的父目录）：
```bash
python3 <本Skill目录>/scripts/render_prd.py <PRD文件路径.md> -o docs/06-handoff/<输出名>.html
```
自动内置：左侧固定目录大纲与实时搜索、Mermaid 流程图/状态机/ER 图渲染、`P0/P1/P2` 与 `UC-/BR-/EVT-` 徽章高亮、深浅色切换及打印/PDF 排版优化。

## 3. 编写《研发与测试交接说明》（直接对标技术评审会）

输出至 `docs/06-handoff/研发交接说明-v1.0.md`（模板见 `assets/handoff-template.md`），**必须包含以下 5 个硬核板块**（禁止写空洞背景复述）：
1. **交付物路径与本地启动速查**：列出 HTML PRD、OpenAPI 契约、原型启动命令及默认测试角色。
2. **后端架构师必读清单**：
   - 关键表唯一索引与幂等键清单（`Idempotency-Key` / `uk_*`）。
   - 同步本地事务 vs 异步 MQ 边界、重试退避策略与死信告警。
   - 金额分精度（`bigint`）与 0.01 尾差归属、三数一致对账口径。
   - 服务端越权校验表达式（防 IDOR / 跨租户）。
3. **前端与设计必读清单**：
   - 状态机 → 横幅/按钮显隐映射表、权限“隐藏 vs 置灰”边界。
   - 异常错误码与前端人话文案/恢复动作对照表、四态兜底清单。
4. **QA 测试重点回归清单**：
   - 必须覆盖的 `P0` 正逆闭环与二维决策矩阵组合。
   - 红队已识别的高风险攻击面（并发重复提交、回调乱序、负分/超退、越权直调接口）。
5. **发布、灰度与明确不做（Out of Scope）**：
   - Feature Flag 放量节奏、在途老单兼容规则、1 分钟一键回滚预案，以及本期明确排除项（防研发过度设计）。

## 4. 复盘沉淀（只写可执行的防复发规则）

输出 `docs/06-handoff/项目复盘经验.md`，提炼 `3~5` 条可复用规则，**每条必须按固定格式书写**，禁止“加强沟通/提前对齐”类废话：
- **格式**：`[触发场景] → [本次踩坑/红队暴露根因] → [下次必查动作（可写进 Spec/Checklist）]`
- **出口记忆同步**：交接包归档后，将最终交付路径、版本号与上线前待办增量同步至 `docs/99-memory/MEMORY.md` 与 `docs/99-memory/daily/<YYYY-MM-DD>.md`。
