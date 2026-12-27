---
name: pm-prd
description: 专业 PRD 撰写与 Spec-IR 确定性业务建模引擎，自带 28 份实战行业知识库（覆盖 24 类活跃领域：B端金融信贷/跨境电商/供应链/B2B分销/业财税票/OA人事/数据BI/医疗/工业MES/教育/政务/AI大模型应用，以及电商/支付清结算/ERP/OMS/会员/直播/SCRM/SaaS/营销/第三方集成/C端通用合规）与可执行行业红线断言库，支持区分普通软件 PRD 与 AI 产品 PRD（prd-ai-template.md / ai_spec），通过 spec_lint.py 与 spec_to_prd.py 确定性编译为 PRD、HTML、OpenAPI、TypeScript 状态机 Guard 与测试用例。当用户说“写 PRD”“需求文档”“做业务建模”“写 AI 产品 PRD”“画状态机和流程图”“梳理用例和规则”时使用。
---

# PM PRD — Spec-IR 确定性建模与可编码级 PRD 引擎

> 多需求 `--workspace .`、四档边界与 Spec-IR 最小核心 6 块约定统一参见 `docs/COMMON-PROTOCOLS.md`。Standard/Deep 须在 `meta.requirements` 登记需求来源/确认人/关联用例；用例可用 `entity_refs` 显式关联核心实体，避免往业务正文硬塞 `ENT_*`。

> 铁律：**PRD 的读者不是写作文的评委，而是要直接建表、写状态机、写接口、写单测的研发与测试。必须覆盖业务闭环、主数据、主子表模型、算法公式、财务分录、NFR 与完整 7 类视图——禁止产出“只写了技术锁和状态机、业务缺东少西”的技术草案！**


## 3.8.0 业务结果校验

按实际步骤声明 operation（read、write、quantity、approval、config 或 agent）、high_risk 和 cross_object。量化写入须给 effect_sample 和整数 effect_deltas，审批和代理执行须给 expected_state。异常预先声明 expected_effect，默认 blocked。rollback 要恢复原值，compensated、retry、manual 单列最终变化或状态。response 对照 user_message。

涉及资金、库存、权益、审批、跨租户写入等风险时，在 UC 中声明 high_risk 为 true。可量化主路径把一组已确认输入写入前置条件，附 effect_deltas 字段映射，例如退款样例 refunded_fen 增加 300、points 减少 30、held 不变，对应整数 300、-30、0。说明范围归属、对照对象、流水、撤销与补偿。未明确数量时标待确认，禁止猜测变化量。

## 0. 启动检查与出口门禁

- **启动检查**：动笔前运行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage prd --brief`，把全局与项目级避坑红线作为 Spec/PRD 的前置约束（不得静默跳过）。
- **出口门禁**：`spec_lint.py` 0 P0 且编译完成后，增量更新 `docs/99-memory/MEMORY.md`（≤200 行，新决策覆写旧决策）并把本轮关键决策追加到 `docs/99-memory/daily/<YYYY-MM-DD>.md`，写清下一步动作。

## 业务检查与实测分支

涉及资金、库存、权限等操作时按用例提供正向步骤、可观察结果和有处理方式的拒绝分支。对未被关键词识别的业务显式设置 \`high_risk: true\`。动作权限矩阵用 \`allowed_roles\` 与 \`denied_roles\` 明确互斥角色，需要保留矩阵的项目设置 \`meta.require_permission_matrix: true\`。联动和算法用 \`uc_refs\` 标明受影响用例。计算口径用 \`algorithm_ref\` 指向唯一公式，累计分摊用 \`allocation.examples\` 固定整数输入和逐次期望。

为能在原型执行的用例补充 `browser_checks`，见 `assets/spec-schema.yaml`。每条给出唯一 id、名称 name、执行角色 role 和 steps。可用 click、fill、select、press、csv、reload，结尾用 exact 核对完整文本、count 核对数量或 expect 核对片段。金额和数量优先核对独立字段的完整值。

## 1. 动笔前双门禁（先查行业底座，再锁工程边界）

### 门禁 A：尊重个性化定制，行业知识库仅作防呆护栏与积木
运行检索脚本（`<本Skill目录>` 即本 `SKILL.md` 所在的父目录）：
```bash
python3 <本Skill目录>/scripts/domain_match.py "<需求核心关键词>"
```
若命中 `references/domains/`（索引见 `references/domains/DOMAIN-REGISTRY.yml`）中的行业知识文件，读取对应 `.yml` 提取**防资损/并发/越权红线与可复用积木**；**严禁反客为主覆盖用户在 Stage 0/1 确认的 `user_custom_features`，更严禁把 `excluded_standard_modules` 中用户明确裁掉的模块强行写回 Spec 或页面总账**。

### 门禁 B：工程边界默认方案汇总（汇入拍板点，减少零散打断）
若上下文尚未明确关键工程边界，由 AI 结合行业护栏直接给出明确默认建议，并汇总进 Stage 1 拍板点或 Stage 2 评审中一次确认，无需反复打断 PM：
1. **数值与资金精度**：金额是否统一用 `bigint`（分）？除法分摊（如满减拆单、部分退款）采用哪种取整规则，**0.01 元尾差归属最后一件/平台还是用户**？
2. **同步事务 vs 异步补偿**：哪些动作必须在主事务内强一致落库，哪些走异步 MQ？异步失败后的**幂等键、最大重试次数、死信人工兜底**是什么？
3. **权责与越权校验**：关键接口的数据归属校验表达式是什么（如 `order.user_id == ctx.user_id && order.tenant_id == ctx.tenant_id`）？是否需要操作/审核分离？
4. **逆向与极值兜底**：退款/取消/降级时，关联的积分、优惠券、库存、分账如何逆向回滚？若积分已花光、余额不足或原路退回失败，具体怎么兜底？
5. **存量兼容与灰度回滚**：上线时在途老订单/历史数据怎么处理（双轨兼容还是批量迁移）？灰度开关（Feature Flag）与异常一键回滚方案是什么？

## 2. Spec-IR 完整业务建模 + 七类矢量图（含核心业务闭环流程图）

1. **严禁“标题承诺、正文落空”与“业务闭环断链”检查**：
   - 凡在背景/目标或模块标题中承诺的核心能力（如拆合单、库位 WMS、盘点、智能采购、三单匹配、平台对账），**必须**在 Spec-IR 中落实对应的 `entities`（含主表+明细子表 `line_items`）、`master_data`、`state_machines`、`algorithms` / `accounting_rules` 与 `use_cases`，否则必须显式移入 `meta.out_of_scope`。
   - **五层业务闭环建模（`business_flows`）**：Standard/Deep 档必须在 Spec-IR 中补齐 `business_flows`（含 `start / action / decision / handoff / exception / end` 节点与 `downstream_closure`），显式闭环：**L1 入口与页面承接（`entry_from` 防孤岛页）→ L2 跨角色待办与驳回回流 → L3 逆向与部分履约（单据/实物/资金三流合一）→ L4 上游主数据归档/停用对下游在途与引用的承接策略 → L5 外部回调超时与人工补单兜底**。
   - 每个核心单据的 `idempotency_key` 与唯一约束字段必须真实存在于该实体的 `fields` 定义中。
   - **完整生产级结构**：严格参考 `assets/spec-schema.yaml`（推荐补齐 `meta.systems` 多端声明、`business_flows`、`page_ledger`、`master_data`、`configs` 集中业务配置表、`metrics_catalog` 全站统计指标口径表、`algorithms`、`accounting_rules`、`nfr_sla`、`rollout` 及 8 维验收 AC）。写入 `docs/02-prd/<需求名>.spec.yaml`。
   - 若为 AI/大模型/RAG/Agent 需求，必须设置 `meta.product_type: "ai"` 并补齐 `ai_spec`。
2. **默认生成 7 类中文纯矢量图（核心业务流程图排第一，AI 工具原生直显）**（参见 `references/uml-standards.yml`）：
   - 编译 PRD 时，默认调用本机 `diagram-design` Skill 或由 `spec_to_prd.py` 内置 `diagram_svg.py` 确定性生成以下 **7 类独立 `.svg` 纯矢量图**至 `docs/02-prd/diagrams/`，并在 Markdown PRD 中以标准图片语法 `![图名](./diagrams/xxx.svg)` 直接内嵌（同时折叠 Mermaid 源码），**严禁再生成指向 `.html` 的死链**：
     0. **核心业务闭环流程图**（`DIAG-00`：头号主图，呈现核心主链路、菱形判断分支、异常回退与下游承接闭环）
     1. **业务功能树与页面总账视图**（`DIAG-01`）
     2. **跨角色职责与业务泳道图**（`DIAG-02`：自动折行防长条糖葫芦 + 逆向兜底闭环）
     3. **核心业务交互时序图**（`DIAG-03`：发起人→前端→核心服务→数据账本→外部协同与异常补偿）
     4. **系统边界与数据流架构图**（`DIAG-04`）
     5. **核心实体 ER 与主子表关系图**（`DIAG-05`）
     6. **核心实体状态机与正逆流转图**（`DIAG-06`）
   - **纯中文业务化人机分离红线**：PRD 正文的背景、规则、用例（`前置条件 → 操作步骤 → 后置结果 → 联动影响 → 下一步去哪 → 异常提示与解决方案`）与图表文案必须使用**清晰无歧义的中文业务语言**，严禁把 `review_status=approved`、`reviewed_by != created_by`、`ERR_*`、`ENT_*`、`config.xx.yy`、`external_userid`、`拍板点 ①` 等开发或过程黑话直接堆进业务规则与页面注释；研发所需错误码与配置键统一沉淀至底部「附录：研发技术映射与错误码对照表」与 `openapi.yaml`。
3. **确定性静态校验（图论 + 五层闭环 + 引用完整性 + 行业红线断言）**：
   ```bash
   python3 <本Skill目录>/scripts/spec_lint.py docs/02-prd/<需求名>.spec.yaml
   ```
   自动校验状态机孤岛/死锁/中间态超时兜底、`FLOW-CLOSURE-01/02` 上下游流程闭环与主数据归档承接、正逆事件配对、二维决策矩阵完整性、实体主键/幂等键字段真实存在性，以及 `references/domain-assertions.yml` 45 条行业红线（覆盖 24 类活跃领域），直至 **0 P0 阻断错误**。
   行业 P0 断言不可豁免。其他可豁免项应在 `meta.waived_assertions` 填写编号、原因、范围、责任人、补偿措施、批准记录和有效期，字段见 `assets/spec-schema.yaml`。未批准或已过期时不得跳过检查。
4. **编译模式二选一**。多需求运行 `python3 "<本Skill目录>/scripts/spec_to_prd.py" "$SPEC" --workspace .`，原型落地后用相同命令重编。仅单需求采用下面的显式路径和分阶段参数。
   ```bash
   python3 <本Skill目录>/scripts/spec_to_prd.py docs/02-prd/<需求名>.spec.yaml \
     -o docs/02-prd/PRD-<需求名>-v1.0.md \
     --html docs/06-handoff/PRD-<需求名>-v1.0.html \
     --openapi-out docs/06-handoff/openapi.yaml \
     --ts-out prototype/src/spec-generated.ts \
     --tests-out docs/03-redteam/test-cases.json
   ```
   > 算力保护原则：在 `pm-workflow` 流水线中，Stage 2 先执行 `-o docs/02-prd/PRD-<需求名>-v1.0.md --openapi-out docs/06-handoff/openapi.yaml`，**同步产出轻量 OpenAPI 3.0.3 契约草案供 Stage 3 的 `arch-reviewer` / `redteam-bypasser` 实审**；原型使用的 TS Guard 或 HTML 注入须在 Stage 5 之前完成。Stage 6 补齐文档和测试集，若原型内容变化须重新验收。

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

- **Quick 档（一页纸快闪，≤ 3 人日小需求）**：仅在确认低风险后使用 `assets/prd-quick-template.md`，单独写「风险范围：低风险」。资金、分账、积分、库存、多租户权限、AI 高危写入至少走 Standard。
- **普通软件 Standard / Deep 档**：优先走 Spec-IR 编译；手工补充或查阅章节结构时参考 `assets/prd-standard-template.md`、`assets/prd-deep-template.md`。
- **AI 产品专版（LLM / RAG / Agent / Copilot）**：套用 `assets/prd-ai-template.md`（并配合 `meta.product_type: "ai"` + `ai_spec` 走 Spec-IR 编译，自动触发 `DOM-AI-01~05` 评测门禁与安全护栏校验）。
- **通用规范库**：`references/doc-standards.yml`、`references/metrics-standards.yml`、`references/uml-standards.yml`、`references/domain-assertions.yml`。

Quick 仅限单点展示。标题按“订单页 · 改按钮文案”填写，单列“风险范围：低风险”和“预计人日：1”（按实际填写，大于 0 且不超过 3），明确修改前后和可验证的检查项，清除全部占位符。转账、权限、核销等业务变化走 Standard。

## v3.8.0 增量 Spec-IR 字段：研发与测试可直接施工

- **实体字段数据库约束**（可选扩展，供研发直接建表）：`max_len`、`enum_values`、`default`、`foreign_key`、`delete_policy`。
- **页面下挂子页签与弹窗规格**：`page_ledger[].pages[].tabs[]` 与 `page_ledger[].pages[].modals[]`（包含 `id`、`name`、`summary`、`trigger`、`fields[]`、`submit_linkage`、`reverse_block`、`close_guard`），由 `spec_to_prd.py` 自动编译进 PRD 章节及 `window.__PM_OS_SPEC__.pageSpecs`。
- **跨模块流程联动与反向阻断矩阵**（`cross_module_linkages[]`）：每条写明 `trigger`、`state_change`、`page_reactions[]`、`downstream_unlock`、`reverse_block`、`boundary_note`。
- **角色 × 状态 × 按钮操作权限矩阵**（`action_permission_matrix[]`）：每条写明 `page`、`state`、`action`、`allowed_roles[]`、`deny_behavior`。
- **新增 Lint 门禁**：`SPEC-LINKAGE-01`、`SPEC-MODAL-01`、`SPEC-TERMINAL-01`（防驳回即死锁）、`SPEC-RULE-DEAD-01`（校验引用与孤儿规则）。
