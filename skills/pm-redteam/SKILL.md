---
name: pm-redteam
description: 独立视角红队对抗审查（Stage 3 做 Spec 与契约红队，UX 于 Stage 4.5 对真实 UX 与原型实审）与可执行对抗测试生成（Playwright E2E + Pytest 状态机非法跳转/幂等/越权攻击套件）。当用户说“帮我挑刺”“红队评审”“审一下这份 PRD”“研发和设计会怎么挑战”“找漏洞”时使用。
---

# PM Redteam — 独立对抗审查与可执行攻击测试引擎

> 多需求 `--workspace .`、四档与评审模式约定统一参见 `docs/COMMON-PROTOCOLS.md`。

> 核心纪律：**拒绝“自己写自己夸”，更拒绝“只写嘴炮建议”。Stage 3 先跑确定性图论/红线校验 → 并行拉起只读隔离 Spec & 契约红队（Breaker / Bypasser / Arch + 按需 AI/合规）实审 `*.spec.yaml`、PRD 与轻量 `openapi.yaml` 草案；仅当启用 `--with-backend` 或已有真实后端服务时生成 Pytest 在线攻击套件，纯前端原型无需空跑 `pytest.skip`；Stage 4.5 再由 `ux-reviewer` 对 `docs/04-ux/` 与真实原型做体验实审。**


## 3.8.0 业务结果校验

race_strategy 支持 exclusive 互斥、idempotent 去重、reject_all 双拒绝、parallel 并行、merge 合并。互斥和去重沿用主路径变化量，双拒绝不得产生变动，并行与合并单列最终变化或状态。异常预先声明 expected_effect，默认 blocked。rollback 要恢复原值，compensated、retry、manual 单列最终变化或状态。response 对照 user_message。

读取 outcome_rule，检查归属错配、前置事件未完成、数量错误、他人数据被改、重复入账及逆向释放。涉及竞争时为两页签配置 race.first / second 与 submit，不同按钮可用 second_submit。成功和冲突提示需可见且有文本，steps 中刷新并断言胜出结果。正常页面断言不能代替上述检查。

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

## 3. 按需生成可执行对抗测试套件（仅针对真实可测目标）

基于 `*.spec.yaml` 按实际架构按需生成可执行测试代码：
```bash
# 仅在启用 --with-backend 或已有真实后端服务时生成 Pytest 在线攻击套件（无后端时 spec_lint 已覆盖离线模型断言，无需空跑 pytest.skip）
python3 <本Skill目录>/scripts/gen_attack_tests.py docs/02-prd/<需求名>.spec.yaml \
  --pytest-out docs/03-redteam/test_spec_attacks.py
# Stage 4 原型落地后：生成 Playwright E2E，并在 Stage 5 统一实跑
python3 <本Skill目录>/scripts/gen_attack_tests.py docs/02-prd/<需求名>.spec.yaml \
  --playwright-out prototype/tests/redteam.spec.ts
```

## 4. 分级输出与评审记录（单点落盘，禁止冗余双写）

- 输出 `docs/03-redteam/红队评审报告-v1.0.md`（当期仅保留一份，单独一行写「交接结论：待确认 / 未通过 / 通过」），所有 `P0` 交由 PM 拍板并回写 `*.spec.yaml` 重跑 `spec_lint.py`。
- 通过 `build_handoff.py "$SPEC" --workspace . --template redteam`（单需求用 `--project-root .`）生成 `docs/03-redteam/review.json`，在 `members` 中单点汇总各评审员的 `status`、`summary` 与 `issues`（不再强制双写 `receipts/<成员ID>.json` 镜像文件；`message_id` 为可选溯源项）。单代理模式显式使用 `--mode single-agent`。
- 对高风险操作须覆盖正常与拒绝分支；涉及并发审批时可用 `race` 声明双端竞争验证。
- 将本轮拍板结论增量同步至 `docs/99-memory/MEMORY.md` 与 `docs/99-memory/daily/<YYYY-MM-DD>.md`。

## v3.8.0 增量红队必查项：业务闭环与“僵尸规则”猎杀

1. **多级阈值真伪核查**：`decision_matrices` 或 `configs` 中声明的金额/审批阈值是否在状态机与原型中真实生效，严禁变成配置摆设。
2. **僵尸规则排查**：P0 `business_rules`（如触达频控、冷却期、唯一判重）是否都有对应实体字段、校验步骤与异常提示。
3. **驳回死锁排查**：订单/合同/审批类状态机严禁把 `rejected`/`returned` 误设为死终态，必须允许修改重提。
4. **反向阻断与边界归属**：检查存在未结清订单/生效合同的客户是否仍可被移入公海、离职交接前后业绩与在途工单归属是否写清、产品下架/发票红冲是否影响历史单据。
