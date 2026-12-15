---
description: 拉起独立只读评审团 Subagent（4 常驻 + 2 按需：AI 评测官 / 行业合规官）并行红队挑刺，并基于 Spec IR 自动生成可执行的 Playwright E2E 与 Pytest 攻击测试。
argument-hint: <Spec或PRD文件路径（留空则自动查找 docs/02-prd/ 下最新文件）>
---

请激活 `pm-redteam` 技能：
1. 若存在 `*.spec.yaml`，先运行 `pm-prd/scripts/spec_lint.py` 输出图论与行业红线预检结果；
2. 并行调用 4 个常驻只读子代理（`redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer`），若为 AI 产品再按需追加 `ai-eval-reviewer`，若命中金融/医疗/政务/跨境/业财税票/教培预收款/隐私数据等强监管领域再按需追加 `compliance-reviewer`，汇总分级报告输出至 `docs/03-redteam/`；
3. 运行 `pm-redteam/scripts/gen_attack_tests.py` 自动生成 Playwright 与 Pytest 攻击测试套件，将所有 `P0` 阻塞项交由 PM 拍板。

目标范围：$ARGUMENTS
