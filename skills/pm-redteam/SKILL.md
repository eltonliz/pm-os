---
name: pm-redteam
description: 独立视角红队对抗审查、跨角色联合评审（架构/UX/QA/风控）与可执行对抗测试生成（Playwright E2E + Pytest 状态机非法跳转/幂等/越权攻击套件）。当用户说“帮我挑刺”“红队评审”“审一下这份 PRD”“研发和设计会怎么挑战”“找漏洞”时使用。
---

# PM Redteam — 独立对抗审查与可执行攻击测试引擎

> 核心纪律：**拒绝“自己写自己夸”，更拒绝“只写嘴炮建议”。先跑确定性图论/红线校验 → 并行拉起只读隔离评审团（4 常驻 + 2 按需）按攻防剧本找漏洞 → 直接编译可执行的 Playwright 与 Pytest 攻击套件去真打原型。**

## 1. 确定性预检 + 4 视角攻防剧本

1. **确定性静态扫描**：若存在 `*.spec.yaml`，先运行 `../pm-prd/scripts/spec_lint.py` 暴露状态机死锁/孤岛、中间态无超时、行业红线违例。
2. **行业盲区核对**：按需查阅 `references/expert-checklists.yml`（20 专家 × 21 常见盲区）补充垂直行业攻击面。
3. **4 常驻 + 2 按需只读隔离审查**（多代理环境并行调用 `redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer` 四个常驻只读 Subagent；若为 AI 需求再按需拉起 `ai-eval-reviewer`，若命中金融/医疗/政务/跨境/业财税票/教培预收款/隐私数据等强监管领域再按需拉起 `compliance-reviewer`；单会话环境分节严格隔离角色输出）：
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
   - **`UX-Reviewer`（体验总监剧本）**：
     - 状态机与界面按钮是否脱节、是否存在静默状态变更（无预警直接降级/回收）。
     - 异常错误是否只会弹“系统繁忙”、高危操作是否缺二次确认、四态是否缺漏。
   - **`AI-Eval-Reviewer`（按需：AI 需求必拉）**：深审 AI 必要性与确定性边界、RAG Pre-filtering ACL 与低分拒答、Agent Human-in-the-loop 与间接注入、黄金评测集门禁与 Token 成本熔断。
   - **`Compliance-Reviewer`（按需：强监管 B 端必拉）**：深审三权/三员分离、Append-Only 不可篡改账本、金融/医疗/政务/跨境/财税法规红线与 PII/PHI 脱敏及水印导出审计。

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
python3 <本Skill目录>/scripts/gen_attack_tests.py docs/02-prd/<需求名>.spec.yaml \
  --playwright-out prototype/tests/redteam.spec.ts \
  --pytest-out docs/03-redteam/test_spec_attacks.py
```
> 注：默认将 Pytest 攻击套件生成到 `docs/03-redteam/test_spec_attacks.py`；仅当显式启用 `--with-backend` 真实全栈联调时才输出至 `prototype/backend/test_spec_attacks.py`。

## 4. 分级输出与闭环回写

- 输出 `docs/03-redteam/红队评审报告-v1.0.md`。
- 将所有 `P0` 问题逐条交由 PM 拍板；确认后回写 `*.spec.yaml`（或 PRD），重新运行 `spec_lint.py`、`spec_to_prd.py` 与 `gen_attack_tests.py` 验证 0 P0 阻断项并刷新攻击测试套件。
