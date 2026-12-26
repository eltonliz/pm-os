---
description: 启动独立模拟人工 QA 测试官：通过 Playwright 真浏览器执行「6 项硬冒烟 + 探索性真人乱点剧本 + 攻防测试套件」，自主修复低级 Bug 并输出带截图证据的《Demo 验收与 QA 缺陷报告》。
argument-hint: "[可选：指定要重点测的 URL / 端口 / UC-xxx 编号]"
---

请激活并遵循 `pm-demo-qa` 技能（并参考其 `<PM-OS插件根目录>/skills/pm-demo-qa/references/exploratory-qa-playbook.yml` 与 `<PM-OS插件根目录>/skills/pm-demo-qa/assets/demo-report-template.md`），作为独立 QA 测试工程师执行三层实测、自修复（最多 3 轮）并引导 PM 逐条 `UC-xxx` 验收拍板。

用户输入：$ARGUMENTS

多需求项目按规格 ID 与版本隔离。Quick 在独立目录用显式路径，不使用工作区参数。Standard / Deep 的编译、评审模板和交接使用 `--workspace .` 代替显式输出路径，其他步骤在本轮需求版本目录内执行。逐 case_id 核对正常与异常分支验收结果。
