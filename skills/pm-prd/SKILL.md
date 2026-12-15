---
name: pm-prd
description: 专业 PRD 撰写与 Spec-IR 确定性业务建模引擎，自带 27 份实战行业知识库（覆盖 23 类活跃领域：B端金融信贷/跨境电商/供应链/B2B分销/业财税票/OA人事/数据BI/医疗/工业MES/教育/政务/AI大模型应用，以及电商/支付清结算/ERP/OMS/会员/直播/SCRM/SaaS/营销/第三方集成）与可执行行业红线断言库，支持区分普通软件 PRD 与 AI 产品 PRD（prd-ai-template.md / ai_spec），通过 spec_lint.py 与 spec_to_prd.py 确定性编译为 PRD、HTML、OpenAPI、TypeScript 状态机 Guard 与测试用例。当用户说“写 PRD”“需求文档”“做业务建模”“写 AI 产品 PRD”“画状态机和流程图”“梳理用例和规则”时使用。
---

# PM PRD — Spec-IR 确定性建模与可编码级 PRD 引擎

> 铁律：**PRD 的读者不是写作文的评委，而是要直接建表、写状态机、写接口、写单测的研发与测试。Standard / Deep 档必须先产出单一事实源 `*.spec.yaml` → 跑通 `spec_lint.py`（0 个 P0 阻断项）→ 由 `spec_to_prd.py` 确定性编译 PRD、OpenAPI、TS Guard 与测试用例；严禁出现水词和未完成占位符。**

## 1. 动笔前双门禁（先查行业底座，再锁工程边界）

### 门禁 A：命中行业领域知识库
运行检索脚本（`<本Skill目录>` 即本 `SKILL.md` 所在的父目录）：
```bash
python3 <本Skill目录>/scripts/domain_match.py "<需求核心关键词>"
```
若命中 `references/domains/`（索引见 `references/domains/DOMAIN-REGISTRY.yml`）中的行业知识文件，读取对应 `.yml`，直接复用其标准状态机、行业公式与资损避坑规则。

### 门禁 B：5 项工程边界澄清（若上下文未明确，先向 PM 确认或显式标注默认方案并请拍板）
1. **数值与资金精度**：金额是否统一用 `bigint`（分）？除法分摊（如满减拆单、部分退款）采用哪种取整规则，**0.01 元尾差归属最后一件/平台还是用户**？
2. **同步事务 vs 异步补偿**：哪些动作必须在主事务内强一致落库，哪些走异步 MQ？异步失败后的**幂等键、最大重试次数、死信人工兜底**是什么？
3. **权责与越权校验**：关键接口的数据归属校验表达式是什么（如 `order.user_id == ctx.user_id && order.tenant_id == ctx.tenant_id`）？是否需要操作/审核分离？
4. **逆向与极值兜底**：退款/取消/降级时，关联的积分、优惠券、库存、分账如何逆向回滚？若积分已花光、余额不足或原路退回失败，具体怎么兜底？
5. **存量兼容与灰度回滚**：上线时在途老订单/历史数据怎么处理（双轨兼容还是批量迁移）？灰度开关（Feature Flag）与异常一键回滚方案是什么？

## 2. Spec-IR 编译流水线（Standard / Deep 档强制）

1. **编写结构化 Spec IR**：严格参考 `assets/spec-schema.yaml`（通用交易 Deep 档样例见 `assets/example-order-refund-points.spec.yaml`；AI 产品 RAG/Agent 样例见 `assets/example-ai-enterprise-rag-agent.spec.yaml`），写入 `docs/02-prd/<需求名>.spec.yaml`。
   - 若为 AI/大模型/RAG/Agent 需求，必须设置 `meta.product_type: "ai"` 并补齐 `ai_spec`（模型路由/RAG Pre-filtering ACL/Agent Human-in-the-loop/Eval 门禁/Token 预算熔断）。
   - 依赖纯标准库解析器 `scripts/yaml_lite.py`，在无 PyYAML 环境下同样可运行。
2. **确定性静态校验（图论 + 引用完整性 + 行业红线断言）**：
   ```bash
   python3 <本Skill目录>/scripts/spec_lint.py docs/02-prd/<需求名>.spec.yaml
   ```
   自动校验状态机孤岛/死锁/中间态超时兜底、正逆事件配对、二维决策矩阵完整性，以及 `references/domain-assertions.yml` 中的行业红线（资金禁浮点、必含幂等键、退款积分负分兜底等），直至 **0 P0 阻断错误**。
   > 原型开发完成后，追加 `--prototype-dir prototype/` 自动校验 `P0` 用例 `data-uc` 覆盖率。
3. **一键确定性编译（PRD + HTML + OpenAPI + TS Guard + 测试集）**：
   ```bash
   python3 <本Skill目录>/scripts/spec_to_prd.py docs/02-prd/<需求名>.spec.yaml \
     -o docs/02-prd/PRD-<需求名>-v1.0.md \
     --html docs/06-handoff/PRD-<需求名>-v1.0.html \
     --openapi-out docs/06-handoff/openapi.yaml \
     --ts-out prototype/src/spec-generated.ts \
     --tests-out docs/03-redteam/test-cases.json
   ```

## 3. 反水词黑名单（严禁以下写法进入 Spec 或 PRD）

| 场景 | ❌ AI 水词（研发无法编码，直接打回） | ✅ 可编码级写法（直接对应代码与单测） |
| :--- | :--- | :--- |
| **金额分摊** | “按比例分摊优惠并退款” | “`item_refund = floor(order_refund × item_pay / total_pay)`，最后一件 SKU 吸收剩余尾差（`tail = order_refund - sum(prev)`），确保累计可退 ≤ 实付金额（分）” |
| **并发防重** | “做好并发控制，防止重复提交” | “写接口强制校验 `Idempotency-Key`（TTL 24h）+ DB 唯一索引 `(order_id, refund_req_no)` + 状态机乐观锁 `WHERE status='paid' AND version=?`” |
| **权限越权** | “校验用户权限，防止越权操作” | “服务端强校验 `order.user_id == ctx.user_id && order.tenant_id == ctx.tenant_id`，不匹配返回 `HTTP 403` 与错误码 `ERR_ORDER_FORBIDDEN`” |
| **异常兜底** | “异常时给出友好提示并回滚” | “`ERR_REFUND_EXCEED`｜提示‘可退金额不足，当前最多可退 ¥XX.XX’（保留表单不清空）｜主单与流水不落库，无需补偿” |
| **异步补偿** | “异步通知下游处理，失败重试” | “主事务写本地消息表，MQ 异步消费，按 `out_trade_no` 幂等；失败按 `1m/5m/15m/1h` 指数退避重试 4 次，仍失败进死信表并触发 P1 钉钉/飞书告警” |
| **存量兼容** | “注意兼容老数据，平滑上线” | “旧版 `v1` 在途订单沿用原结算链路，新单通过 `feature_flag: refund_v2_enabled` 按 10%→50%→100% 灰度放量；关停开关 1 分钟内切回旧链路” |

## 4. 四类模板路由与通用规范（普通软件 vs AI 产品）

- **Quick 档（一页纸快闪，≤ 3 人日小需求）**：直接套用 `assets/prd-quick-template.md`。
- **普通软件 Standard / Deep 档**：优先走 Spec-IR 编译；手工补充或查阅章节结构时参考 `assets/prd-standard-template.md`、`assets/prd-deep-template.md`。
- **AI 产品专版（LLM / RAG / Agent / Copilot）**：套用 `assets/prd-ai-template.md`（并配合 `meta.product_type: "ai"` + `ai_spec` 走 Spec-IR 编译，自动触发 `DOM-AI-01~05` 评测门禁与安全护栏校验）。
- **通用规范库**：`references/doc-standards.yml`、`references/metrics-standards.yml`、`references/uml-standards.yml`、`references/domain-assertions.yml`。
