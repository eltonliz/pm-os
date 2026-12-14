---
description: 处理存量需求变更与 Bug 回流：自动提取代码基线（baseline_extract.py）、运行结构化 Spec Diff 定级与影响面分析，生成 Delta 变更包并三方同步。
argument-hint: <变更内容或 Bug 现象描述>
---

请激活并遵循 `pm-change` 技能：
1. 若为存量代码库且尚无基线，先运行 `pm-change/scripts/baseline_extract.py` 提取 `baseline.spec.yaml`；
2. 运行 `pm-change/scripts/spec_diff.py` 精确计算变更定级（`LIGHT / STANDARD / HEAVY`）与受影响用例/页面锚点，生成结构化 Delta 变更包至 `docs/99-changes/`；
3. 经 PM 确认后更新目标 `*.spec.yaml`，重新运行 `spec_lint.py` 与 `spec_to_prd.py` 三方同步更新 PRD、TS Guard 与原型。

变更/Bug 描述：$ARGUMENTS
