---
name: pm-redteam
description: 独立视角红队对抗审查（Stage 3 做 Spec 与契约红队，UX 于 Stage 4.5 对真实 UX 与原型实审）与可执行对抗测试生成（Playwright E2E + Pytest 状态机非法跳转/幂等/越权攻击套件）。当用户说“帮我挑刺”“红队评审”“审一下这份 PRD”“研发和设计会怎么挑战”“找漏洞”时使用。
---

# PM Redteam — 独立对抗审查与可执行攻击测试引擎

**多需求项目**　Standard / Deep 从项目根目录用 `--workspace .` 编译、生成评审模板与交接，不加 `-o`、`--project-root` 或其他输出参数。Quick 在独立需求目录用显式路径，禁止传 `--workspace`。多需求规格的文档、原型、报告、证据与基线均使用本轮 `pm-os-features/<meta.id>/<meta.version>/` 作为根目录。

> 核心纪律：**拒绝“自己写自己夸”，更拒绝“只写嘴炮建议”。Stage 3 先跑确定性图论/红线校验 → 并行拉起只读隔离 Spec & 契约红队（Breaker / Bypasser / Arch + 按需 AI/合规）实审 `*.spec.yaml`、PRD 与轻量 `openapi.yaml` 草案，生成 Pytest；Stage 4.5 再由 `ux-reviewer` 对 `docs/04-ux/` 与真实原型做体验实审，Playwright 在原型落地后生成并在 Stage 5 实跑。**

## 1. 确定性预检 + 4 视角攻防剧本

1. **启动检查与静态/契约取证**：开工前先执行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage redteam --brief` 读取本项目避坑红线；若存在 `*.spec.yaml`，运行 `../pm-prd/scripts/spec_lint.py` 暴露状态机死锁/孤岛、中间态无超时、行业红线违例；Stage 3 必须同时读取 Stage 2 已产出的轻量 `docs/06-handoff/openapi.yaml` 草案核对路径/请求字段/响应码（不再等到原型完成后才第一次看到契约）。
2. **行业盲区核对**：按需查阅 `references/expert-checklists.yml`（30 专家 × 21 常见盲区）补充垂直行业攻击面。
3. **Stage 3 · Spec & 契约红队**（只读隔离：并行调用 `redteam-breaker` / `redteam-bypasser` / `arch-reviewer`，若为 AI 需求再按需拉起 `ai-eval-reviewer`，若命中金融/医疗/政务/跨境/业财税票/教培预收款/隐私数据等强监管领域再按需拉起 `compliance-reviewer`；单会话环境仅提供初筛，标注未独立评审，不得代签通过）：
   - **`Red-Breaker`（破坏者剧本）**：
     - 并发双点/双端同时提交（同单重复退款、同时扣减同一库存/优惠券）。
     - 异步回调乱序或重复到达（如“取消订单”与“支付成功回调”同时到达）。
     - 中间态卡死（第三方支付/物流长期无回调，是否永远停在 `processing`）。
   - **`Red-Bypasser`（绕过者剧本）**：
     - 跳过前端直接调后端接口：篡改金额为 `0`/负数/超额、篡改 `order_id` 越权操作他人数据（IDOR）、跨租户读取。
     - 逆向套利：先领满减券/积分再拆单部分退款，反复利用 `0.01` 尾差或负分漏洞薅羊毛。
     - 极值与时间边界：跨日/跨月/闰年、优惠券到期前 1 秒下单后支付、超大数组/超长字符串输入。
   - **`Arch-Reviewer`（首席架构官剧本）**：
     - 金额字段是否误用浮点、写操作是否缺失幂等键与唯一索引。
     - 外部 HTTP 调用是否误包在本地 DB 长事务里（拖垮连接池）。
     - 对账三数一致（业务单据 = 资金流水 = 汇总账簿）与存量历史数据迁移/回滚是否可行。
   - **`AI-Eval-Reviewer`（按需：AI 需求必拉）**：深审 AI 必要性与确定性边界、RAG Pre-filtering ACL 与低分拒答、Agent Human-in-the-loop 与间接注入、黄金评测集门禁与 Token 成本熔断。
   - **`Compliance-Reviewer`（按需：强监管 B 端必拉）**：深审三权/三员分离、Append-Only 不可篡改账本、金融/医疗/政务/跨境/财税法规红线与 PII/PHI 脱敏及水印导出审计。

> **Stage 4.5 · UX 与原型独立体验评审**：Stage 4 完成 `docs/04-ux/` 与 `prototype/index.html` 或 `prototype/src/` 后，再独立拉起 `ux-reviewer` 按状态机→界面映射、权限与高危防呆、四态兜底、壳内外隔离、需求注释纯净度逐条出 `RT-UX-*` 缺陷；不得在 Stage 3 对尚未落地页面空评，也不得用 UX 意见替代 Stage 3 的 Spec/契约红队。

## 2. 强制缺陷报告格式（禁止空洞点评）

每一条发现必须包含以下 5 项，缺项视为无效评审：
- **编号与级别**：按角色前缀统一编号（`RT-BRK-01` 破坏者 / `RT-BYP-01` 绕过者 / `RT-ARCH-01` 架构 / `RT-UX-01` 体验 / `RT-AI-01` AI 评测 / `RT-COMP-01` 合规）｜`P0（上线即资损/死锁/越权，必须阻断）` / `P1（重要缺口，建议本期修）` / `P2（体验优化）`
- **攻击/复现路径**：`前置条件 → Step 1 → Step 2 → 触发点`（必须具体到接口、字段或操作时序）
- **破坏结果/风险量化**：会造成什么具体错误（如“重复退款 2 次导致资损”或“订单永久卡死在退款中”）
- **命中锚点**：对应 `*.spec.yaml` 或 PRD 的具体章节 / `SM_*` / `UC-*` / `BR-*`
- **可落地修复方案**：给出可直接回写 Spec/PRD 的规则、字段或状态迁移修补方案

### Bad vs Good 评审对照
- ❌ **无效点评**：“建议考虑并发退款情况，增强系统安全性。”
- ✅ **合格红队缺陷**：“`[RT-BRK-01][P0]`｜路径：订单 `paid` 状态下，用户在 App 与小程序同时发起全额退款（2 个请求并发进入）→ 若仅靠 `SELECT` 校验可退余额而无 `(order_id, refund_req_no)` 唯一约束与行级乐观锁，两次校验均通过导致重复打款｜锚点：`UC-001`、`ENT_REFUND`｜修复：为 `ENT_REFUND` 增加幂等键 `refund_req_no` 与订单表 `refundable_amount_fen` 乐观锁扣减（`WHERE refundable_amount_fen >= ?`）。”

## 3. 生成可执行对抗测试套件（从“写报告”到“真攻击”）

基于 `*.spec.yaml` 自动生成非法状态跳转、幂等键契约与 `P0` UI 验收测试代码：
```bash
# Stage 3：生成 Pytest 状态机/幂等/越权契约攻击套件（docs/03-redteam/）
python3 <本Skill目录>/scripts/gen_attack_tests.py docs/02-prd/<需求名>.spec.yaml \
  --pytest-out docs/03-redteam/test_spec_attacks.py
# Stage 4 原型落地后：再生成 Playwright E2E，并在 Stage 5 统一实跑
python3 <本Skill目录>/scripts/gen_attack_tests.py docs/02-prd/<需求名>.spec.yaml \
  --playwright-out prototype/tests/redteam.spec.ts
```
> 注：`gen_attack_tests.py` 在 Stage 3 必须先生成 Pytest 至 `docs/03-redteam/`；Playwright E2E 在 Stage 4 原型落地后生成并可在 Stage 5 统一实跑。仅当显式启用 `--with-backend` 真实全栈联调时才把 Pytest 输出至 `prototype/backend/test_spec_attacks.py`。

## 4. 分级输出与闭环回写

- 输出 `docs/03-redteam/红队评审报告-v1.0.md`。
- 将所有 `P0` 问题逐条交由 PM 拍板；确认后回写 `*.spec.yaml`（或 PRD），重新运行 `spec_lint.py`、`spec_to_prd.py` 与 `gen_attack_tests.py` 验证 0 P0 阻断项并刷新攻击测试套件，并将本轮拍板结论增量同步至 `docs/99-memory/MEMORY.md` 与 `docs/99-memory/daily/<YYYY-MM-DD>.md`。

## 严格交接记录

当期仅保留一份 `docs/03-redteam/红队评审报告*.md`，历史版本另行归档。单独写一行「交接结论：待确认」「交接结论：未通过」或「交接结论：通过」。仅在应参加的角色完成评审、所有 P0 已关闭并复评后可写通过。

在项目根目录按模式运行。多需求用 `python3 "<技能集合目录>/pm-handoff/scripts/build_handoff.py" "$SPEC" --workspace . --template redteam`，单需求改用 `--project-root .` 替换 `--workspace .`，将输出保存至 `docs/03-redteam/review.json`。保留指纹，填写真实 `status`（pending、failed、skipped、passed）和未关闭的 `open_p0` 整数。规格或报告有变动时重新复核。

## 独立评审回传

从当期 `--template redteam` 或 `--template demo` 输出的 `members` 取出各成员对象。红队至少需破坏者、绕过者和架构官，AI 与强监管按规格追加评审员。涉及额外合规风险时设置 `meta.requires_compliance: true`。原型需 UX 评审员。所有角色必须能追溯到本轮独立回复，没有真实回传仅出草稿。

协调人核对原回复，保留模板的成员、需求、版本、阶段及指纹，填写真实 `message_id`（宿主消息或可定位的评审记录编号）、`summary`、`status` 与 `issues`。将每人完整对象原样另存到本阶段报告旁的 `receipts/<成员ID>.json`，并保留在 `review.json` 或 `acceptance.json` 的 `members`。两处必须一致。仅在独立复评确认后写 `passed`。不能自编编号或把单会话扮演当作独立回复。

`issues` 无问题时填空数组。每条记录包含 `id`、`severity`（P0/P1/P2）、`summary`、`owner`、`decision`、`status`、`fix`、`recheck`、`residual`。修复后由原评审员核对，`status` 为 `fixed` 且 `recheck` 为 `passed`。仅 P1/P2 可明确接受风险，此时两项都填 `accepted`，写清 `approved_by`、缓解措施和剩余影响。未复审或尚有 P0 均阻断。更改规格后按新版本重编并重新评审。

## v3.8.0 增量红队必查项：业务闭环与“僵尸规则”猎杀

1. **多级阈值真伪核查**：`decision_matrices` 或 `configs` 中声明的金额/审批阈值是否在状态机与原型中真实生效，严禁变成配置摆设。
2. **僵尸规则排查**：P0 `business_rules`（如触达频控、冷却期、唯一判重）是否都有对应实体字段、校验步骤与异常提示。
3. **驳回死锁排查**：订单/合同/审批类状态机严禁把 `rejected`/`returned` 误设为死终态，必须允许修改重提。
4. **反向阻断与边界归属**：检查存在未结清订单/生效合同的客户是否仍可被移入公海、离职交接前后业绩与在途工单归属是否写清、产品下架/发票红冲是否影响历史单据。
