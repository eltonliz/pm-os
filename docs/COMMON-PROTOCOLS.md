# PM-OS 公共协议（单一事实源）

> 收口跨多个 Skill 复用的高频协作协议，避免同一段规则在 3~11 个文件间反复复制导致版本漂移。

## 1. 四档自适应分流（Quick / Lite / Standard / Deep）

| 档位 | 适用场景 | 校验与交付路径 |
| :--- | :--- | :--- |
| **Quick（快闪档）** | ≤ 3 人日、纯单点文案/样式展示调整（零风险） | 一页纸 Quick 卡 + `--quick-prd` |
| **Lite（轻敏捷档）** | ≤ 3 人日、无资金/权限/多租户/AI 写风险的中小需求 | 轻量 Spec（`tier: lite`）+ 必查实体/用例/规则与状态机死锁 + 单 Pass 原型 + 轻量自检 |
| **Standard（标准档）** | 常规多角色迭代、涉及规则/接口/权限/跨页联动 | 完整 Spec-IR + 场景泳道图 + OpenAPI + 评审 + 双 Pass 原型 + 真浏览器 QA + 严格交接 |
| **Deep（深度档）** | 复杂交易/清结算/ERP/OMS/多租户系统 | Standard 全链路 + 二维逆向决策矩阵 + `business_flows` 强 P0 闭环 + 对账规则 |

## 2. 多需求工作区约定

- **Standard / Deep / Lite** 多需求项目：从项目根目录执行 `--workspace .`，产物隔离在 `pm-os-features/<meta.id>/<meta.version>/`。
- **Quick** 单点任务：在独立目录用显式路径，不使用 `--workspace`。

## 3. 跨平台分级交付模式（`--mode`）

- **`--mode multi-agent`（默认，Claude Code / Antigravity 原生支持）**：强验 4 常驻 + 2 按需独立只读评审回传（`receipts/<成员ID>.json`）与真实浏览器证据。
- **`--mode single-agent`（Cursor / Windsurf / Codex / Trae / CodeBuddy / WorkBuddy / Qoder）**：仍强验全部确定性工程门禁（Spec Lint 0 P0、PRD/HTML、OpenAPI、TS Guard、目录洁净、同源指纹），不再因无 Subagent 隔离死锁，并在交接文档顶部显式标注 `single-agent` 自检模式。

## 4. 可选外部视觉增强解耦

- `ui-ux-pro-max` 与 `diagram-design` 属于**可选增强技能**：宿主已安装时优先调用；未安装时无缝回退内置 `ux-standards.yml` Design Token 与 `diagram_svg.py` 确定性纯中文 SVG 引擎，严禁因缺失外部插件阻断流程。

## 5. Stage 0 个性化访谈原则

- 始终遵守 `P0 用户个性化定制 > P1 行业知识库防呆红线 > P2 竞品标杆参考`。
- 宽泛需求仅针对缺失项发起 1 轮最多 4 道选择题（优先使用宿主原生 `ask_question` / `AskUserQuestion`，自动带「其他」自由输入，勿在选项中重复手写“其他”）。
