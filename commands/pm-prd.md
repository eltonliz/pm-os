---
description: 自动检索 16+ 行业领域知识库并撰写 Quick / Standard / Deep 三档专业 PRD（含状态机、UC、Mermaid 图）。
argument-hint: <需求名称与核心描述> [--tier quick|standard|deep]
---

请激活并遵循 `pm-prd` 技能：
1. 先运行 `pm-prd/scripts/domain_match.py` 检索内置 16+ 行业领域知识库；
2. 根据需求复杂度或 `--tier` 参数选用对应实体模板（`assets/prd-{tier}-template.md`）；
3. 输出完整内联、零占位符的 PRD 至 `docs/02-prd/`。

需求输入：$ARGUMENTS
