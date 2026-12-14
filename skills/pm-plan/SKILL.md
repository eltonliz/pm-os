---
name: pm-plan
description: 产品版本规划、MVP 切片、VCU 价值闭环单元拆解、RICE/MoSCoW 优先级排序与迭代路线图。当用户说“切个 MVP”“排优先级”“规划版本节奏”“做 Backlog”“拆解迭代”时使用。
---

# PM Plan — 价值切片与迭代规划

> 目标：把宏大想法切成“每期都能独立跑通闭环、可验收、不超载”的清晰迭代计划。

## 1. 按需参考

- 本 Skill 自带参考：`references/sprint-planning-standards.yml`、`references/value-assessment-standards.yml`。

## 2. 四步切片规划

1. **按 VCU（价值闭环单元）切分，而非按模块切分**：每个切片必须能让用户走通一条完整业务闭环（例：“建券 → 领券 → 核销 → 退款退券”），圈定 **MVC（最小可行闭环）** 为 v1.0 核心。
2. **RICE + MoSCoW 分级**：明确标注 `P0（本期必做，缺它闭环断裂）` / `P1（重要可降级）` / `P2（下期规划）` / `Out of Scope（本期明确不做，防范围蔓延）`。
3. **版本容量护栏**：小修 ≤ 2 个 VCU、常规迭代 ≤ 4 个 VCU、大版本 ≤ 10 个 VCU；超载时主动给出 Phase 1 / Phase 2 拆分方案由 PM 决定。
4. **存量系统 Delta 标注**：老产品迭代标明 `🆕 新增 / ✏️ 修改 / 🗑️ 下线` 及关联存量模块。

## 3. 输出

- 输出到 `docs/01-plan/版本规划-v1.0.md`（含版本目标与指标、VCU 列表、P0/P1/P2 Backlog、MVP 路线图、本期不做清单、依赖风险），请 PM 确认 P0 范围后进入 `pm-prd`。
