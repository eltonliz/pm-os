---
name: pm-workflow
description: PM-OS 端到端全链路总控编排官：一句话想法自动按 Quick / Standard / Deep 三档串联「行业检索→探索规划→三档PRD→独立4角色并行红队评审→UX规范→双栈高保真原型→浏览器验收→一键HTML PRD交付」，只在关键拍板点停下。当用户说“跑完整产品流程”“从0到1做个产品”“开始做个新需求”“帮我规划这个产品流程”“下一步干嘛”或触发 /pm-run 时使用。
---

# PM Workflow — 端到端总控编排流水线

> 无重型门禁卡死、不绑定特定工作区——在用户**当前任意工作目录**开箱即用，一条指令把产品想法串跑到可点原型与 HTML PRD。

## 1. 启动自动定档 + 行业知识检索

接到需求先判断复杂度并推荐档位（用户可随时升降档或跳步）：

| 档位 | 适用场景 | 自动串联路径 |
| :--- | :--- | :--- |
| **Quick（快闪档）** | 单点优化、小活动、急单 | `pm-prd`(一页纸) → 可选 `pm-prototype` → `pm-handoff` |
| **Standard（常规迭代，默认）** | 存量产品常规迭代与改版 | `探索规划` → `PRD` → `4角色独立红队` → `UX+高保真原型` → `验收` → `HTML PRD` |
| **Deep（复杂系统 0-1）** | 电商/支付清结算/ERP/OMS/会员 | 全链路 + 生命周期 7 环 / 时间驱动状态 / 事件正逆联动矩阵 / 全栈仿真 |

若同级存在 `../pm-prd/scripts/domain_match.py`，第一时间运行它检索 16 份行业知识库作为全链路底座。

## 2. 端到端串联与 3 个核心人工拍板点

每进入一阶段先展示一行进度条（如 `[███░░░] Stage 3/6：独立红队并行评审`），按需在当前目录生成对应文件夹：

1. **Stage 1 探索与范围规划**（`pm-discover` + `pm-plan` → `docs/00-discover/`、`docs/01-plan/`）
   - **★ 拍板点 ①**：请 PM 确认 `P0` 范围、本期不做清单与核心分歧。
2. **Stage 2 业务建模与 PRD**（`pm-prd` → `docs/02-prd/`）
   - 按档位套用实体模板，完整内联零占位符。
3. **Stage 3 独立多角色并行红队评审**（`pm-redteam` + 4 个独立子代理 `redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer` → `docs/03-redteam/`）
   - **★ 拍板点 ②**：请 PM 对 `P0` 漏洞拍板，AI 自动回写完善 PRD。
4. **Stage 4 交互规范与双栈高保真仿真原型**（`pm-ux` + `pm-prototype` → `docs/04-ux/`、`prototype/`）
   - 自动构建并确保零报错，内置角色切换器、`ErrorBoundary` 与 `[?]` 用例验收卡。
5. **Stage 5 浏览器自动预检 + Demo 验收**（`pm-demo-qa` → `docs/05-demo/`）
   - 有 Playwright MCP 或内置浏览器时先自动跑通主闭环、清零控制台错误；再引导 PM 逐 UC 验收。
   - **★ 拍板点 ③**：收集反馈按 `LIGHT / STANDARD / HEAVY` 批量收敛。
6. **Stage 6 一键导出 HTML PRD 与交接沉淀**（`pm-handoff` → `docs/06-handoff/`）
   - 生成交互式单文件 HTML PRD + 研发交接说明 + 项目复盘经验。
7. **Stage 7 上线后复盘（可选，`pm-measure` → `docs/07-measure/`）**
   - 按 PRD 预设口径验收北极星与护栏指标，给出放量 / 观察 / 回滚 / 下一迭代决策；AI 功能同步跑固定评测集。
