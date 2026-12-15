---
description: 核验交付物完整性，一键将 Markdown PRD 渲染为交互式单文件 HTML PRD，整理技术评审级研发/测试交接说明包并沉淀防复发复盘规则。
argument-hint: <PRD文件路径（留空则自动查找 docs/02-prd/ 下最新 PRD）>
---

请激活并遵循 `pm-handoff` 技能：
1. 清点交付包完整性并调用 `pm-handoff/scripts/build_handoff.py <spec> -o docs/06-handoff/研发交接说明-v1.0.md` 自动编译齐套性核验与研发/测试硬清单（非项目根目录执行时传入 `--project-root <项目目录>`）；
2. 调用 `pm-handoff/scripts/render_prd.py` 将目标 Markdown PRD 渲染为交互式单文件 HTML PRD，输出至 `docs/06-handoff/`；
3. 结合 `assets/handoff-template.md` 补全技术评审级《研发与测试交接说明》（含后端唯一键/事务/精度/越权清单、前端四态与错误码清单、QA 回归重点、存量兼容与 1 分钟回滚及 Out of Scope）及防复发《项目复盘经验》。

目标文件：$ARGUMENTS
