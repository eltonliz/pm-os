---
description: 检索 27 份行业知识库（23 类活跃领域，含 B 端全行业与 AI 大模型应用），区分普通软件 PRD 与 AI 产品 PRD，通过 Spec-IR（spec.yaml）+ spec_lint 图论/红线校验 + spec_to_prd 确定性编译生成 Markdown/HTML PRD、OpenAPI 契约、TS 状态机 Guard 与测试用例。
argument-hint: <需求名称与核心描述> [--tier quick|standard|deep]
---

请激活并遵循 `pm-prd` 技能：
1. 先运行 `pm-prd` 技能下的 `scripts/domain_match.py` 检索内置 27 份实战行业知识库（覆盖 23 类活跃领域）；
2. 若为 `Standard` 或 `Deep` 档，先按 `pm-prd` 的 `assets/spec-schema.yaml` 生成结构化 `docs/02-prd/<需求名>.spec.yaml`（若是 AI/大模型/RAG/Agent 产品，必须设置 `meta.product_type: "ai"` 并补全 `ai_spec` 或套用 `assets/prd-ai-template.md`），运行 `scripts/spec_lint.py` 清零所有 `P0` 阻断错误（状态机死锁/孤岛、正逆缺配对、行业/AI 红线断言），再用 `scripts/spec_to_prd.py` 确定性编译输出 Markdown PRD、HTML PRD（`--html`）、OpenAPI 3.0.3 契约（`--openapi-out docs/06-handoff/openapi.yaml`）、TS 类型 Guard（`--ts-out`）与测试用例骨架（`--tests-out`）；
3. 若为 `Quick` 档，直接使用 `pm-prd` 的 `assets/prd-quick-template.md` 输出一页纸需求卡至 `docs/02-prd/`。

需求输入：$ARGUMENTS
