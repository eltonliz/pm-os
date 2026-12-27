---
description: 核验交付物完整性，一键将 Markdown PRD 渲染为交互式单文件 HTML PRD，整理技术评审级研发/测试交接说明包并沉淀防复发复盘规则。
argument-hint: <PRD文件路径（留空则自动查找 docs/02-prd/ 下最新 PRD）>
---

请激活并遵循 `pm-handoff` 技能：
1. 确认目标需求和版本。仅导出 HTML 时，调用 `<PM-OS插件根目录>/skills/pm-handoff/scripts/render_prd.py` 渲染指定 PRD，不标记为已交接。
2. 正式交接前执行目录洁净检查。只报告无关改动，不自动删除已有文件。Standard / Deep 先同源编译 Markdown、HTML、OpenAPI、原型与测试集，核对红队和 Demo 验收证据。
3. 运行 `<PM-OS插件根目录>/skills/pm-handoff/scripts/build_handoff.py <spec> -o docs/06-handoff/研发交接说明-v1.0.md --strict`。无独立子代理的轻量宿主可追加 `--mode single-agent` 分级交付（保留全部确定性门禁并显式标注单代理自检模式）。Quick 改用 `--quick-prd <一页纸PRD.md>`，脚本先校验风险再渲染。非零退出时列明阻断项，不得使用上次交接结果。
4. 结合 `<PM-OS插件根目录>/skills/pm-handoff/assets/handoff-template.md` 补全技术评审级《研发与测试交接说明》（含后端唯一键/事务/精度/越权清单、前端四态与错误码清单、QA 回归重点、存量兼容与 1 分钟回滚及 Out of Scope）及防复发《项目复盘经验》；出口门禁前增量同步 `docs/99-memory/MEMORY.md`。

目标文件：$ARGUMENTS

多需求项目按规格 ID 与版本隔离。Quick 在独立目录用显式路径，不使用工作区参数。Standard / Deep 的编译、评审模板和交接使用 `--workspace .` 代替显式输出路径，其他步骤在本轮需求版本目录内执行。逐 case_id 核对正常与异常分支验收结果。

严格交接按 pm-handoff 核对各成员原始回传、复审结果和当期编译的 OpenAPI。旧版缺记录时重新实审，禁止补造。
