---
description: 核验交付物完整性，一键将 Markdown PRD 渲染为交互式单文件 HTML PRD，整理技术评审级研发/测试交接说明包并沉淀防复发复盘规则。
argument-hint: <PRD文件路径（留空则自动查找 docs/02-prd/ 下最新 PRD）>
---

请激活并遵循 `pm-handoff` 技能：
1. 清点交付包完整性（`*.spec.yaml`、`PRD.md/html`、`openapi.yaml`、`spec-generated.ts`、红队报告与攻击测试套件、可运行 `prototype/`）；
2. 调用 `pm-handoff/scripts/render_prd.py` 将目标 Markdown PRD 渲染为交互式单文件 HTML PRD，输出至 `docs/06-handoff/`；
3. 输出技术评审级《研发与测试交接说明》（含后端唯一键/事务/精度/越权清单、前端四态与错误码清单、QA 回归重点与灰度回滚预案）及防复发《项目复盘经验》。

目标文件：$ARGUMENTS
