---
description: 处理存量需求变更与 Bug 回流：自动提取代码基线（baseline_extract.py）、运行结构化 Spec Diff 定级与影响面分析，生成 Delta 变更包并三方同步。
argument-hint: <变更内容或 Bug 现象描述>
---

请激活并遵循 `pm-change` 技能：
0. **Step 0 修改意图裁判官**：先做 `安全微调 / 结构同步 / 破坏闭环高危` 三级裁决，说明受影响页面、状态机与数据闭环并给替代方案，PM 确认前禁止直接改文件；
1. **改前快照**：运行 `<PM-OS插件根目录>/skills/pm-change/scripts/change_scope_guard.py snapshot --project-root . --label "<本次修改简述>"` 锁定后悔药快照，并先运行 `<PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --brief` 约束范围；
2. 若为存量代码库且尚无基线，先运行 `<PM-OS插件根目录>/skills/pm-change/scripts/baseline_extract.py` 提取 `baseline.spec.yaml`；
3. 运行 `<PM-OS插件根目录>/skills/pm-change/scripts/spec_diff.py` 精确计算变更定级（`LIGHT / STANDARD / HEAVY`）与受影响用例/页面锚点，生成结构化 Delta 变更包至 `docs/99-changes/`；
4. 经 PM 确认后更新目标 `*.spec.yaml`，重新运行 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_lint.py` 与 `<PM-OS插件根目录>/skills/pm-prd/scripts/spec_to_prd.py` 三方同步更新 PRD、TS Guard 与原型；最后运行 `<PM-OS插件根目录>/skills/pm-change/scripts/change_scope_guard.py verify --project-root . --snapshot <本次快照ID> --allow "<变更白名单>"` 校验无越界误伤与锚点丢失（有差异时先核实归属，严禁覆盖或删除并行工作），并通过出口门禁增量同步 `docs/99-memory/MEMORY.md`。

变更/Bug 描述：$ARGUMENTS

多需求项目按规格 ID 与版本隔离。Quick 在独立目录用显式路径，不使用工作区参数。Standard / Deep 的编译、评审模板和交接使用 `--workspace .` 代替显式输出路径，其他步骤在本轮需求版本目录内执行。逐 case_id 核对正常与异常分支验收结果。

对照差异报告的 `impact`，逐项核对新旧页面、变更字段、关联接口、角色和测试编号。接口来自编译契约，删除项需单独验证旧入口。`verify` 未清空时补问无法定位的实际影响，禁止据此缩减回归范围。
