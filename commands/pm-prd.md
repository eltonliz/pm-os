---
description: 检索 28 份行业知识库（24 类活跃领域，含 B 端全行业与 AI 大模型应用），区分普通软件 PRD 与 AI 产品 PRD，通过 Spec-IR（spec.yaml）+ spec_lint 图论/红线校验 + spec_to_prd 确定性编译生成 Markdown/HTML PRD、OpenAPI 契约、TS 状态机 Guard 与测试用例。
argument-hint: <需求名称与核心描述> [--tier quick|lite|standard|deep]
---

请激活并遵循 `pm-prd` 技能：
0. **Stage 0 定制优先铁律**：严格执行 `P0 用户个性化定制 > P1 行业知识库防呆护栏 > P2 竞品参考`；读取 Stage 0/1 已确认的 `custom_mode`、`user_custom_features` 与 `excluded_standard_modules`，**被用户明确裁掉的标准模块不得擅自加回**；开工先运行 `<PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage prd --brief`；
1. 先运行 `<PM-OS插件根目录>/skills/pm-prd/scripts/domain_match.py` 检索内置 28 份实战行业知识库（覆盖 24 类活跃领域），只作为个性定制之外的防呆红线与可选积木；
2. 若为 `Standard` 或 `Deep` 档（或 `Lite` 轻敏捷档——≤3 人日无高风险中小迭代，允许省略复杂 `business_flows`），先按 `<PM-OS插件根目录>/skills/pm-prd/assets/spec-schema.yaml` 生成结构化 `docs/02-prd/<需求名>.spec.yaml`（`Standard`/`Deep` 必须补齐 `business_flows` 五层业务闭环、`page_ledger`、`configs`、主子表实体、算法与财务口径；若是 AI/大模型/RAG/Agent 产品，必须设置 `meta.product_type: "ai"` 并补全 `ai_spec` 或套用 `<PM-OS插件根目录>/skills/pm-prd/assets/prd-ai-template.md`），运行 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_lint.py` 清零所有 `P0` 阻断错误（状态机死锁/孤岛、正逆缺配对、行业/AI 红线、闭环门禁），再用 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_to_prd.py` 确定性编译 Markdown PRD、**7 类基础图 + 独立场景泳道纯中文 SVG 图（`DIAG-00` 核心业务闭环流程图排第一 + `DIAG-01`~`DIAG-06` + `FLOW-*`）**；单需求 Stage 2 必须同步生成轻量 `--openapi-out docs/06-handoff/openapi.yaml` 草案供 Stage 3 `arch-reviewer` / `redteam-bypasser` 实审，HTML PRD（`--html`）、TS 类型 Guard（`--ts-out`）与测试用例骨架（`--tests-out`）可在 Stage 6 全量重编；
3. 仅确认低风险后可用 `Quick` 档。资金、分账、积分、库存、多租户权限、AI 高危写入至少走 Standard。低风险卡单独写「风险范围：低风险」，使用 `<PM-OS插件根目录>/skills/pm-prd/assets/prd-quick-template.md` 输出一页纸需求卡至 `docs/02-prd/`；出口门禁须增量同步 `docs/99-memory/MEMORY.md`。

需求输入：$ARGUMENTS

多需求项目按规格 ID 与版本隔离。Quick 在独立目录用显式路径，不使用工作区参数。Standard / Deep 的编译、评审模板和交接使用 `--workspace .` 代替显式输出路径，其他步骤在本轮需求版本目录内执行。逐 case_id 核对正常与异常分支验收结果。
