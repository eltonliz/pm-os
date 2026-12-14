---
description: 拉起 4 个独立专业 Subagent（破坏者/绕过者/架构师/体验总监）对 PRD 进行隔离视角并行红队挑刺。
argument-hint: <PRD文件路径（留空则自动查找 docs/02-prd/ 下最新 PRD）>
---

请激活 `pm-redteam` 技能，并优先并行调用以下 4 个独立子代理（`agents/`）对目标 PRD 进行严格隔离审查（禁止客套、必须给出可复现漏洞与具体修复方案）：
1. `redteam-breaker`（状态机死锁 / 并发资损 / 外部回调异常）
2. `redteam-bypasser`（权限越权 / 规则跳过 / 逆向退款套利）
3. `arch-reviewer`（数据建模 / 幂等事务 / 扩展与集成风险）
4. `ux-reviewer`（信息架构 / 四态兜底 / 路径与跨端体验）

汇总分级报告输出至 `docs/03-redteam/`，列出所有 `P0` 项交由 PM 拍板。

目标范围：$ARGUMENTS
