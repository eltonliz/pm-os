# Demo 验收与 QA 缺陷报告 v1.0

> 验收时间：`<YYYY-MM-DD HH:MM>` ｜ 前端地址：`http://localhost:5173` ｜ 后端地址：`http://localhost:3000`

交接结论：待确认

## 1. 三层自动化实测汇总
| 检查层 | 检查项 | 结果 | 证据/截图路径 |
| :--- | :--- | :---: | :--- |
| 6 项硬冒烟 | 零 `console.error` / 零 `pageerror` | PASS / FAIL | |
| 6 项硬冒烟 | P0 主闭环 + F5 刷新持久化 | PASS / FAIL | |
| 6 项硬冒烟 | 非法状态跳转拦截 + 角色越权拦截 | PASS / FAIL | |
| 6 项硬冒烟 | 四态演示核验（Skeleton Loading / 双空态 CTA / 业务错误恢复态） | PASS / FAIL | |
| 6 项硬冒烟 | `spec_lint.py --prototype-dir` `data-uc` 覆盖率 | 100% | |
| 探索性 QA | 连点/脏数据/刷新后退/弱网/AI 注入（见 `docs/05-demo/screenshots/`） | PASS / FAIL | |
| 攻防套件 | `redteam.spec.ts` & `test_spec_attacks.py` | X/Y 通过 | |

## 2. 缺陷台账（已自修复 & 遗留阻塞）
| 编号 | 级别 | 复现路径 | 实际 vs 预期 | 状态 | 截图路径 |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `QA-001` | P0 | | | 已自修复 / 待拍板 | |

## 3. 逐条 UC 人工验收确认表
| UC 编号 | 用例标题 | 验收状态 | PM 反馈与定级 (`LIGHT/STANDARD/HEAVY`) |
| :--- | :--- | :---: | :--- |
| `UC-001` | | 待确认 / 通过 / 有反馈 / 跳过 | |

## 4. 必测分支实测记录
| 测试编号 | 触发场景 | 预期 | 实际结果 | 结论 | 独立证据路径 |
| --- | --- | --- | --- | --- | --- |
| TC-UC-001-HAPPY | 正常路径 | | | 待测 | |
| TC-UC-001-EXC-01 | | | | 待测 | |
