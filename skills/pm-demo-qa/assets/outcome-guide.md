# 业务结果实测

从当前 Spec 重新编译测试清单，生成 demo 模板。按模板的 outcome_rule 采集。真实浏览器先记录观测日志，再从日志映射入验收表。不得用预期值、解决方案或流水号占位。记录只含脱敏标识和必要值。

## 测试顺序

1. 加载初始数据，逐条核对跨表引用与状态先后。顶层 references 每条填 source_id、target_id、source、target。后两者分别从两侧读取同一组关联键，如租户和业务编号。需要前置状态时加 requires、actual。合法跨账户转移按授权的目标账户比对，不能强行要求付款人与收款人相同。
2. 有 layout 时，在 1280、1440 宽度下调用 Playwright 的 locator.evaluate，传入同目录 measure-action.js 的函数文本。垂直定位到操作行，不要先水平滚动或点击。每个关键按钮均测两档，追加注释展开和弹窗状态。把返回值组成数组，附页面和按钮名。
3. 同一份数据从创建、执行到查询和撤销连续操作，按职责切角色。记录 source_id、target_id 和独立读取的 source_scope、target_scope，后两者表示本次操作应一致的授权边界。pages 至少包含两个不同视图，可为详情和历史。control_id 指同类无关对象，记录 control_before、control_after。
4. before、after、refresh 为目标操作前、后和刷新后的同字段字典，control 字典同理。字段值限非空文本或整数，金额用分。拒绝操作也要读回。按以下分支补充字段。

| 模式 | 补充观测 |
| --- | --- |
| write | 按同一业务键重复发起后读 replay。trace_source、trace_scope 来自关联流水或审计记录，trace_count、replay_count 为本次业务键首次和重复提交后的关联记录总数。核对 effect_deltas 各字段，零值也要观察。 |
| branch | 记录 response 和 effect。blocked 要求目标不变。compensated 需另填补偿记录的 trace_source、trace_scope。 |
| race | 两个页签先读相同版本，交错提交并刷新。actors 按实际生效方、冲突方排列，results 对应 applied 和 conflict 或 deduplicated，conflict_message 记录真实提示。after 取首次成功后的数据，refresh 取第二次提交后重新读取的同一对象。反向顺序、断网重试按场景另测。 |

## 记录和交接

只读复核已有验收记录可运行 `python3 <pm-handoff>/scripts/build_handoff.py "$SPEC" --project-root "$FEATURE" --audit-demo`。FEATURE 指包含 docs 和 prototype 的需求目录。单代理自检加 `--mode single-agent`。输出 JSON，失败返回 1。此命令只检查 Demo，不签发正式件，不修改历史记录，正式交接仍需 `--strict`。

非 browser 且有 outcome_rule 时，可共用 qa-run.log。每行一个 JSON 对象，键为 case_id、source_spec_sha256、prototype_sha256、actual、outcome。指纹须与本次运行的测试模板一致。每条只出现一次。把同一行的 actual 和 outcome 映射回对应 cases 项，evidence 填日志相对路径。browser 场景保留独立 browser.log，带 race 时还要填 outcome。截图供复核。

outcome.level 取 prototype、simulated、integration_pending、failed。仅原型实测且断言全部通过可记 passed。模拟、待联调和失败分列报告。对服务端锁、事务、幂等、外部回调另列联调用例及负责人。旧版证据缺项要重测，保留原记录。工具能校验记录一致性，不能证明人工填报的来源真实。
