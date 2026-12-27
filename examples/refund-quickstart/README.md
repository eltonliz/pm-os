# 10 分钟可复现最小示例：电商退款、积分逆扣与逆分账

> 这不是精调过的“成品展厅”，而是一份**含草稿漏洞、确认修复、改需求联动与误报说明**的脱敏最小实验包。你可以在不花任何 Token 的前提下，先用本地 Python 3 在 10 秒内验证 PM-OS 的确定性检查与同源编译是否真的有效。

## 本目录包含什么

| 文件 | 作用 |
| :--- | :--- |
| [`prompt-input.md`](./prompt-input.md) | 一段约 300 字的脱敏需求原文（可直接丢给裸用 AI 与 PM-OS 做同题对比） |
| [`v0-naive-draft.spec.yaml`](./v0-naive-draft.spec.yaml) | 模拟“裸用通用 AI 直接写初稿”的规格（YAML 语法严格合法，刻意保留多处资损与边界漏项） |
| [`v1-confirmed.spec.yaml`](./v1-confirmed.spec.yaml) | 经产品与研发确认后的精简闭环规格（4 实体 / 1 状态机 / 2 事件 / 1 二维矩阵 / 3 用例，0 P0 / 0 P1） |
| [`v2-change-request.spec.yaml`](./v2-change-request.spec.yaml) | 模拟“临时改 1 条需求”：新增 VIP 极速退款先退后审与风险冻结规则（`v1.1`） |

---

## 实验 A：零 Token、本地 10 秒可复现

在仓库根目录执行（所有临时产物都写入 `/tmp/pm-os-demo`，不污染你的仓库）：

### 1. 用 `spec_lint.py` 检出草稿漏洞（`v0`）

```bash
rm -rf /tmp/pm-os-demo && mkdir -p /tmp/pm-os-demo
python3 skills/pm-prd/scripts/spec_lint.py examples/refund-quickstart/v0-naive-draft.spec.yaml
```

实跑结果摘要（退出码 `1`，阻断后续编译）：

```text
🔍 PM-OS Spec Lint 报告：v0-naive-draft.spec.yaml (SPEC-REFUND-NAIVE-000 | deep 档)
   规模：3 实体 / 1 状态机 / 1 事件 / 0 二维矩阵 / 1 用例
   命中行业红线断言：DOM-PAY-01(命中词:支付), DOM-PAY-02(命中词:支付), DOM-PAY-03(命中词:分账),
                     DOM-MEM-01(命中词:积分, 二级词:退款), DOM-MEM-02(命中词:降级, 二级词:会员),
                     DOM-OMS-01(命中词:库存), DOM-ECOM-01(命中词:电商)
⚠️ 发现 26 个 P0 阻断项，13 个 P1 警告：
```

### 2. 人工确认补齐后同源编译（`v1`）

```bash
python3 skills/pm-prd/scripts/spec_lint.py examples/refund-quickstart/v1-confirmed.spec.yaml
python3 skills/pm-prd/scripts/spec_to_prd.py examples/refund-quickstart/v1-confirmed.spec.yaml \
  -o /tmp/pm-os-demo/prd-v1.md \
  --html /tmp/pm-os-demo/prd-v1.html \
  --openapi-out /tmp/pm-os-demo/openapi-v1.yaml \
  --ts-out /tmp/pm-os-demo/spec-v1.ts \
  --tests-out /tmp/pm-os-demo/tests-v1.json
python3 skills/pm-redteam/scripts/gen_attack_tests.py examples/refund-quickstart/v1-confirmed.spec.yaml \
  --playwright-out /tmp/pm-os-demo/attack.spec.ts \
  --pytest-out /tmp/pm-os-demo/test_attack.py
```

实跑输出摘要：

```text
✅ 校验通过：0 P0 阻断错误，0 P1 警告！
✅ 已编译 Markdown PRD: /tmp/pm-os-demo/prd-v1.md（源指纹: ee32f42ee433）
✅ 已生成交互式 HTML PRD: /tmp/pm-os-demo/prd-v1.html（共 33 个目录节点）
✅ 已编译 OpenAPI 3.0.3 契约: /tmp/pm-os-demo/openapi-v1.yaml（10 接口 / 5 Schema）
✅ 已生成 TypeScript 类型与状态机 Guard: /tmp/pm-os-demo/spec-v1.ts
✅ 已生成 QA/红队测试用例集: /tmp/pm-os-demo/tests-v1.json
✅ 已生成 Playwright 红队/E2E 测试: /tmp/pm-os-demo/attack.spec.ts
✅ 已生成 Pytest 状态机与边界攻击测试: /tmp/pm-os-demo/test_attack.py
```

同时在 `/tmp/pm-os-demo/diagrams/` 下生成 **8 张纯中文 SVG 矢量图**（业务闭环/泳道图 + 结构与数据图）。双击打开 `/tmp/pm-os-demo/prd-v1.html` 即可离线浏览。

### 3. 改 1 条需求，看影响面与源指纹联动更新（`v1 → v2`）

```bash
python3 skills/pm-change/scripts/spec_diff.py \
  examples/refund-quickstart/v1-confirmed.spec.yaml \
  examples/refund-quickstart/v2-change-request.spec.yaml \
  -o /tmp/pm-os-demo/delta.md
python3 skills/pm-prd/scripts/spec_to_prd.py examples/refund-quickstart/v2-change-request.spec.yaml \
  -o /tmp/pm-os-demo/prd-v2.md \
  --tests-out /tmp/pm-os-demo/tests-v2.json
```

实跑输出摘要：

```text
✅ 已生成 Delta 变更包: /tmp/pm-os-demo/delta.md（定级：HEAVY，共 5 项变更）
✅ 已编译 Markdown PRD: /tmp/pm-os-demo/prd-v2.md（源指纹: 5bca87bbacd1）
✅ 已生成 QA/红队测试用例集: /tmp/pm-os-demo/tests-v2.json
```

`delta.md` 会自动列出新增字段 `ENT_REFUND_ORDER.fast_track_flag`、新增规则 `BR-004`、新增配置 `refund.vip_fast_track_max_fen`、受影响页面（`order-detail`、`refund-reconcile`）和待回归测试编号（`TC-UC-001-*` / `TC-UC-002-*`），且 `source_spec_sha256` 从 `ee32f42ee433` 变为 `5bca87bbacd1`。

> [!NOTE]
> **关于“同源更新”的诚实边界**：PRD Markdown、交互式 HTML PRD、纯中文 SVG、OpenAPI 3.0.3、TS 状态机 Guard、测试清单均可由 `*.spec.yaml` 确定性重编。**但如果你手工改过独立的 HTML/React 原型文件**，原型不会自动反向合并，需走 `pm-change`（配合 `change_scope_guard.py` 白名单锁）增量同步。

### 4. 清理临时目录

```bash
rm -rf /tmp/pm-os-demo
```

---

## 实验 B：接入你的 AI IDE，跑一轮完整对话对比

1. 新建一个空白隔离目录（如 `/tmp/pm-os-ide-demo`），避免影响现有项目。
2. 装好 PM-OS（参见仓库根目录 [README.md](../../README.md#安装前提与国内网络排错)）。
3. 复制 [`prompt-input.md`](./prompt-input.md) 的需求原文，发给 AI：
   > “帮我用 PM-OS 给这段电商退款逆分账需求先挑出边界漏洞，列出问题和依据等我确认后再写入 `*.spec.yaml` 和 PRD。”
4. **参考耗时与 Token 区间**：本案例属于 Deep 档（资金+积分+分账），从访谈、建模、只读挑刺到编译 PRD 与测试初稿，通常需要 **10~20 分钟 / 3 次人工拍板**；实际耗时与 Token 消耗取决于你选用的模型与往返修改轮次。

---

## 对比记录：抓到了哪些真漏洞

| 规则码 | 级别 | `v0` 初稿里漏掉的典型问题 | 潜在业务后果 | `v1` 确认后的修复方式 |
| :--- | :---: | :--- | :--- | :--- |
| `DOM-PAY-01` | P0 | `pay_amount` / `refund_amount` 用了 `float` | 连续部分退款出现 0.01 元尾差与长短款 | 统一改为 `bigint`（`precision: fen`） |
| `DOM-PAY-02` | P0 | 订单、退款单、积分流水缺少 `idempotency_key` | 双击提交或支付回调重放导致重复退款/双倍发分 | 补齐 `out_trade_no` / `refund_req_no` / `biz_event_id` |
| `DOM-PAY-03` | P0 | 有分账与退款但无 `decision_matrices` | “已结算+部分退款”无明确动作，研发只能猜 | 补齐 `DM-001` 退款进度×分账状态 9 象限矩阵 |
| `DOM-MEM-01` | P0 | 只有积分发放事件，无成对逆向扣回与负分兜底 | 买家花光积分后退款“白嫖”，造成营销资损 | 配对 `EVT-002`，明确积分不足记负分并冻结兑换 |
| `DOM-OMS-01` / `SM-TIMEOUT-01` | P0 | `pending_pay` / `refunding` 无超时规则 | 库存永久锁死、渠道无回调时退款单长期挂起 | 补齐 15 分钟关单释放库存、30 分钟查单转人工 |
| `CLOSURE-01` | P0 | 定义了财务角色但无任何用例引用 | 无人承接异常对账与大额复核动作 | 补齐 `UC-002` 并绑定 `ROLE_FINANCE_OP` / `ROLE_FINANCE_AUDITOR` |

---

## 诚实披露：2 个常见误报 / 需要人工拍板的场景

PM-OS 的校验和只读评审**不是“零误报神谕”**，以下两类情况很常见，需要产品经理在拍板点人工判断：

1. **关键词触发的红线提醒（机械误伤）**：`spec_lint.py` 的部分行业红线靠关键词触发。例如，如果你做的是**纯虚拟商品**根本没有物理库存，但正文提到了“库存”或“待支付”，仍会被 `DOM-OMS-01` / `DOM-ECOM-01` 提醒。遇到这种情况，请在 `meta.out_of_scope` 或 `meta.waived_assertions` 中写清豁免理由，不要为了过检硬造假需求。
2. **只读挑刺角色的“过度防御”**：在评审低频内部管理后台（如只有 2 个财务人员使用的对账页）时，只读角色有时会提出高并发限流或复杂分布式补偿建议。PM 应在拍板点 ② 明确决定哪些采纳、哪些记入 `accepted_risks`（接受风险 / 本期不做），而不是照单全收。
