---
description: Stage 3 拉起 Spec & 契约红队（Breaker / Bypasser / Arch + 按需 AI/合规）实审 Spec/PRD/轻量 openapi.yaml 草案并生成 Pytest；Stage 4.5 再由 UX 评审官对真实 UX 与原型做体验评审，原型落地后生成 Playwright 并在 Stage 5 实跑。
argument-hint: <Spec或PRD文件路径（留空则自动查找 docs/02-prd/ 下最新文件）>
---

请激活 `pm-redteam` 技能：
1. 开工先运行 `<PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --brief`；若存在 `*.spec.yaml`，运行 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_lint.py` 输出图论与行业红线预检结果；
2. **Stage 3 · Spec & 契约红队**：并行调用 `redteam-breaker` / `redteam-bypasser` / `arch-reviewer`，并强制读取 Stage 2 已产出的轻量 `docs/06-handoff/openapi.yaml` 草案与 `docs/02-prd/PRD*.md`；若为 AI 产品按需追加 `ai-eval-reviewer`，强监管领域按需追加 `compliance-reviewer`，汇总分级报告输出至 `docs/03-redteam/`；
3. 运行 `<PM-OS插件根目录>/skills/pm-redteam/scripts/gen_attack_tests.py ... --pytest-out docs/03-redteam/test_spec_attacks.py` 在 Stage 3 先生成 Pytest 攻击套件；Playwright E2E 等 Stage 4 原型落地后生成，并在 Stage 5 统一实跑；
4. **Stage 4.5 · UX 与原型独立体验评审**：待 `docs/04-ux/` 与 `prototype/index.html` 或 `prototype/src/` 真实落盘后，再独立拉起 `ux-reviewer` 实审（不得在 Stage 3 对未落地页面空评）；将所有 `P0` 阻塞项交由 PM 拍板，出口门禁增量同步 `docs/99-memory/MEMORY.md`。

目标范围：$ARGUMENTS
