# <需求名称> 研发与测试交接说明 v1.0

> 生成日期：`<YYYY-MM-DD>` ｜ 关联 Spec：`docs/02-prd/<需求名>.spec.yaml` ｜ HTML PRD：`docs/06-handoff/PRD-<需求名>-v1.0.html`

## 1. 交付产物齐套清单与一键启动
- [ ] `*.spec.yaml`（`spec_lint.py` 0 P0） ｜ [ ] `PRD.html` ｜ [ ] `openapi.yaml` ｜ [ ] `spec-generated.ts` ｜ [ ] `prototype/`
- **本地原型启动**：`cd prototype && npm install && npm run dev`（后端：`cd prototype/backend && python3 main.py`）

## 2. 后端架构与数据库硬清单
| 检查维度 | 具体约束与实现锚点 |
| :--- | :--- |
| 核心实体与唯一索引 | |
| 幂等键与防重策略 | |
| 异步事件与补偿队列 | |
| 越权表达式（IDOR/多租户） | |

## 3. 前端体验与异常四元组清单
- 状态机驱动组件与禁用/隐藏边界：`<见 spec-generated.ts & UX 规范>`
- 错误码 → 业务人话提示映射：`<汇总自 Spec exceptions>`

## 4. QA 测试重点回归清单
- **必跑回归**：`cd prototype && npx playwright test` + `pytest prototype/backend/test_spec_attacks.py`
- **高风险攻击面**：`<并发重复提交 / 回调乱序 / 越权 IDOR / 负分与尾差>`

## 5. 发布、灰度、存量兼容与明确不做（Out of Scope）
- **灰度开关（Feature Flag）**：`<开关名>` 与放量节奏
- **存量在途老单兼容**：`<老单如何平滑过渡或隔离处理>`
- **1 分钟一键回滚预案**：`<关闭开关/回退脚本步骤>`
- **本期明确不做（Out of Scope）**：`<列出至少 2 条防研发扩 scope 边界>`
