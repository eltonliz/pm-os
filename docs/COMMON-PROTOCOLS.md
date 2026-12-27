# PM-OS 公共协议（单一事实源）

> 适用版本：**PM-OS 3.8.0**（收口跨多个 Skill 复用的高频协作协议，避免同一段规则反复复制导致版本漂移。）

标准和深度档在 meta.value_review 写明问题 problem、已有方案及复用成本 reuse、最小闭环 minimum、明确不做 excluded、成功条件 success 和决策 decision。选择 proceed 或 reuse 再推进，defer 暂缓交接。已有信息直接复用，缺关键取舍再集中提问。

范围决策、风险、量化样例、异常预期、并发策略或浏览器断言变动按 HEAVY 复评，重编清单，重测受影响分支。

**交接底线**　两种评审模式都要核验红队报告、体验复评、验收报告与逐项证据。多代理在 `review.json` / `acceptance.json` 的 `members` 中单点记录各独立评审员结论（无需双写 `receipts/*.json` 镜像）；单代理豁免 `members`。有 `outcome_rule` 的非浏览器分支须提供同版本结构化实测日志。其余非自动化分支支持统一 QA 汇总日志（按 `case_id` 留痕）或同 UC 共享截图。入口冒烟与跳过均不计入业务通过数。

## 1. 四档自适应分流（Quick / Lite / Standard / Deep）

| 档位 | 适用场景 | 校验与交付路径 |
| :--- | :--- | :--- |
| **Quick（快闪档）** | ≤ 3 人日、纯单点文案/样式展示调整（零风险） | 一页纸 Quick 卡 + `--quick-prd` |
| **Lite（轻敏捷档）** | ≤ 3 人日、无资金/权限/库存/多租户/审批/AI 写风险的中小迭代 | 轻量 Spec（`tier: lite`，P0 用例至少 1 类异常即可，仅拦截真实高风险词）+ 单 Pass 原型 + 轻量自检 |
| **Standard（标准档）** | 常规多角色迭代、涉及规则/接口/权限/跨页联动 | 完整 Spec-IR + 场景泳道图 + OpenAPI + 评审 + 双 Pass 原型 + 真浏览器 QA + 严格交接 |
| **Deep（深度档）** | 复杂交易/清结算/ERP/OMS/多租户系统 | Standard 全链路 + 二维逆向决策矩阵 + `business_flows` 强 P0 闭环 + 对账规则 |

## 2. 多需求工作区约定 & Spec-IR 最小核心

- **Standard / Deep / Lite** 多需求项目：从项目根目录执行 `--workspace .`，产物隔离在 `pm-os-features/<meta.id>/<meta.version>/`。
- **Quick** 单点任务：在独立目录用显式路径，不使用 `--workspace`。
- **Spec-IR 最小核心 6 块**：`meta` / `roles` / `entities` / `state_machines` / `business_rules` / `use_cases`；其余 15+ 扩展块（`configs` / `accounting_rules` / `nfr_sla` / `tracking_events` 等）全部按需填写，勿为轻量需求强填大而全样板。

## 3. 跨平台分级交付模式（`--mode`）与原选型分水岭

- **`--mode multi-agent`（默认，Claude Code / Antigravity 原生支持）**：在 `review.json` / `acceptance.json` 中汇总 4 常驻 + 2 按需独立只读评审员结论与问题复审状态，以及真实浏览器证据。
- **`--mode single-agent`（Cursor / Windsurf / Codex / Trae / CodeBuddy / WorkBuddy / Qoder）**：仍强验全部确定性工程门禁（Spec Lint 0 P0、PRD/HTML、OpenAPI、TS Guard、目录洁净、同源指纹、两份报告与逐项证据），不再因无 Subagent 隔离死锁，并在交接文档顶部显式标注 `single-agent` 自检模式。
- **原型技术栈分水岭**：≤ 5 页轻量原型默认零构建单文件 HTML（`prototype-shell.html` / `mobile-shell.html`，均已开启 `// PM_OS_INLINE_DIAGRAMS` 自动内联 7+ 张 SVG）；**> 5 页中大型 B 端原型优先选用 React 工程栈（按页面拆文件 + `inline-dist.mjs` 打包离线单文件）**，避免单文件膨胀至 200KB+ 导致编辑困难且使 `change_scope_guard.py` 文件级范围锁真正生效；**> 15 页 B 端硬塞单文件 HTML 将触发 `PROTO-STACK-01` P0 拦截**（可通过 `route_task.py --pages N` 提前分流）。

## 4. 可选外部视觉增强解耦

- `ui-ux-pro-max` 与 `diagram-design` 属于**可选增强技能**：宿主已安装时优先调用；未安装时无缝回退内置 `ux-standards.yml` Design Token 与 `diagram_svg.py` 确定性纯中文 SVG 引擎，严禁因缺失外部插件阻断流程。

## 5. Stage 0 个性化访谈原则

- 始终遵守 `P0 用户个性化定制 > P1 行业知识库防呆红线 > P2 竞品标杆参考`。
- 宽泛需求仅针对缺失项发起 1 轮最多 4 道选择题（优先使用宿主原生 `ask_question` / `AskUserQuestion`，自动带「其他」自由输入，勿在选项中重复手写“其他”）。

## 6. 场景化 SVG 流程图与四级上下文白底需求注释规范

- **动态分组流程图**：`business_flows` 非空时，HTML PRD 与原型蓝图页按**「业务场景流程（`FLOW-*` + `DIAG-00`）+ 结构与数据图（`DIAG-01..06`）」**动态分组展示，离线直显且经过 SVG XSS 安全净化。
- **清爽白底四级上下文需求注释**：B 端（`prototype-shell.html`）、C 端（`mobile-shell.html`）与 React（`PrdDrawer.tsx`）统一采用白底文档头与平铺纵滑 `①~⑥` 排版，支持 `一级页 › 详情 › 子页签 › 弹窗` 面包屑上下文回跳；弹窗居中显示，与右侧注释并排不遮挡；业务界面与注释中严禁泄露英文技术 ID、变量名或字段键名（`queryRules` 映射为纯中文标签）。

## 7. 双轨入口规范（15 个 Skills ↔ 13 个 Commands）

- **Skills 为全平台主入口（15 个）**：原冗余 `skills/pm-run/` 已于 v3.8.0 合并至 `pm-workflow`；Antigravity / Cursor / Codex / Trae / CodeBuddy / WorkBuddy / Qoder 均统一通过自然语言或 15 个 Skill 名触发（含 `pm-workflow`、`pm-plan`、`pm-ux`）。
- **Commands 为 Claude Code 原生快捷入口（13 个）**：`commands/pm-run.md` 保留作为 `/pm-run` 斜杠别名并直达 `pm-workflow`，其余 12 个 `/pm-*` 命令对应高频单点场景；`pm-plan` 与 `pm-ux` 暂无独立斜杠命令，通过自然语言或 Skill 名直接激活。
