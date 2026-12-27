---
name: pm-workflow
description: PM-OS 3.8 端到端全链路总控编排官：一句话想法自动按 Quick / Lite / Standard / Deep 四档串联「行业检索→探索规划→Spec-IR建模与确定性编译PRD→独立只读评审团（4常驻+2按需）+攻击测试生成→UX规范+双栈原型→浏览器实测验收→HTML PRD与研发交接包」，只在关键拍板点停下。当用户说“跑完整产品流程”“从0到1做个产品”“开始做个新需求”“帮我规划这个产品流程”“下一步干嘛”或触发 /pm-run 时使用。
---

# PM Workflow — Spec 驱动的端到端总控编排流水线

**多需求项目**　Lite / Standard / Deep 从项目根目录用 `--workspace .` 编译、生成评审模板与交接，不加 `-o`、`--project-root` 或其他输出参数。Quick 在独立需求目录用显式路径，禁止传 `--workspace`。多需求规格的文档、原型、报告、证据与基线均使用本轮 `pm-os-features/<meta.id>/<meta.version>/` 作为根目录。

**3.5 范围与验收**　Standard / Deep 在范围确认后维护 meta.requirements。依次核对需求、用例、页面、测试清单和验收证据。范围变更回写规格并重编，复核新旧关联用例。

> 核心原则：**在用户当前任意工作目录开箱即用。用确定性脚本（`domain_match` → `spec_lint` → `spec_to_prd` → `gen_attack_tests` → `render_prd`）替代靠人工和提示词祈祷的质量控制，仅在「Stage 0 访谈建档 + 3 个核心阶段拍板点」暂停请 PM 决策。**


## 3.8.0 业务结果校验

标准和深度档在 meta.value_review 写明问题 problem、已有方案及复用成本 reuse、最小闭环 minimum、明确不做 excluded、成功条件 success 和决策 decision。选择 proceed 或 reuse 再推进，defer 暂缓交接。已有信息直接复用，缺关键取舍再集中提问。按实际步骤声明 operation（read、write、quantity、approval、config 或 agent）、high_risk 和 cross_object。量化写入须给 effect_sample 和整数 effect_deltas，审批和代理执行须给 expected_state。

阶段推进时检查 test-cases.json 的 outcome_rule。高风险主流程、异常与并发须在同一业务对象上核对前后结果。按 pm-demo-qa/assets/outcome-guide.md 留证。模拟、待联调、失败分列，严格交接失败则回到对应环节。

## 0. 启动检查与出口门禁（所有 Stage 强制挂载）

- **启动检查**：每进入一个 Stage，先执行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage <当前阶段> --brief`，把项目级 `P0/P1` 避坑红线作为本轮前置约束；若读不到也不得静默跳过，需说明原因。
- **出口门禁**：每个 Stage 通过后，除交付物门禁外还必须把本轮新增决策与关键变更增量同步到 `docs/99-memory/MEMORY.md`（≤200 行，新决策覆写旧决策）与 `docs/99-memory/daily/<YYYY-MM-DD>.md`，写清下一步动作后再进入下一 Stage。

### 任务分流

恢复记忆后先运行 `python3 "<PM-OS插件根目录>/skills/pm-prd/scripts/route_task.py" "$TASK"`。任务描述按单个参数传递。仅已知工期时追加 `--days` 和实际人日。结合实际改动和风险红线决定入口。

- Discover 或宽泛需求先访谈。Review 仅交付指定评审与风险，不生成交接包。
- Quick 直接记录页面、前后文案或样式、风险边界和验收结果。需要正式交接时沿用 Quick 卡校验。涉及规则、接口、权限或跨页面联动时升档。
- Standard / Deep 存量改版先跑 spec_diff.py。先展示 PM 评审摘要，只对变化、冲突、缺失和未决项提问。沿用项保留来源和确认人，当前明确指令优先。不得据此替代红队或体验复评。
- Stage 5 已有明确全量基线版本时按 pm-demo-qa 的增量规则生成模板。没有基线时全量验收。

## 1. Stage 0：个性化需求访谈门禁（选择题优先 + 「其他」自由输入）

> 铁律：**知识库是防呆护栏和积木库，不是死模板！** 始终遵守 **`P0 用户个性化定制` > `P1 行业知识库防呆红线` > `P2 竞品菜单参考`**。

接到新需求时，**先判断是否需要 Stage 0 需求访谈**：
- 若用户只给了宽泛想法（例如“我想做个 SCRM”、“做一个预约系统”），**严禁直接套知识库模板出长方案，也严禁开场直接问“北极星指标 / 30 天止损线 / 研发人力”**。
- 仅在上述宽泛需求场景，**必须调用原生选择题工具**（Antigravity 用 `ask_question`、Claude Code 用 `AskUserQuestion`——UI 会自动为每题附带编号与「其他」自由输入框，**不要在 `options` 中重复手写“其他”**；若宿主无原生提问工具，则用编号列表 + 末项 `其他（请直接输入你的想法）`）发起 **1 轮 最多 4 道单选/多选题（仅问缺失项，已确认则跳过）**：
  1. **【单选】定制模式**：
     - `行业底座 + 局部定制（推荐）`：复用成熟行业闭环骨架，按你的规则魔改/叠加特色模块
     - `垂直极简定制`：不要大而全的行业菜单，只围绕你说的核心场景做深做闭环
     - `先看行业标杆再勾选`：先拉 2~3 个头部产品功能地图，由你勾选保留 / 删除 / 魔改 / 新增
  2. **【多选】你最想解决的具体业务痛点**（根据用户提到的赛道动态生成 4~5 个真实一线痛点选项，用户可多选或点「其他」自行填写独有痛点）。
  3. **【多选】本期最想做的核心功能 / 个性化玩法**（动态生成 4~6 个该赛道高频模块 + 特色玩法选项，用户可自由组合或点「其他」写自己独创的流程与功能）。
  4. **【多选】硬边界与外部对接**（如：资金交易/分佣结算、企微/微信/小程序对接、AI 话术/大模型能力、对接存量 ERP/CRM、纯内部工具无外部对接等）。
- 若用户已提供详尽需求文档，则自动抽取上述 4 项，仅对缺失的关键个性化项发 1~2 道选择题补问。
- **北极星指标、护栏指标与研发档位**：由 AI 根据用户选完的真实场景**自动反推建议值**，带入 Stage 1 拍板点 ① 供选择题确认，不再上来就拷问用户。

### 自动定档、存量识别与行业护栏检索

完成 Stage 0 后，自动判断 **新项目（Greenfield）vs 存量改版（Brownfield）** 与 **需求档位**（用户可随时升降档或跳步）：

| 档位 | 适用场景 | 串联路径与强制产物 |
| :--- | :--- | :--- |
| **Quick（快闪档）** | ≤ 3 人日、已明确范围的低风险展示调整 | `pm-prd`(Quick 一页纸) → 可选 `pm-prototype`（单文件 HTML）→ `pm-handoff` |
| **Lite（轻敏捷档）** | ≤ 3 人日、无高风险操作的小迭代 | 轻量规格校验 → 单轮原型与验证 → 按需严格交接 |
| **Standard（常规迭代，默认）** | 存量产品常规迭代与多角色需求 | `探索规划` → `Spec-IR + spec_lint + PRD + 轻量 OpenAPI 草案` → `Stage 3 Spec & 契约红队 + Pytest` → `Stage 4 UX 蓝图 + 双端单文件原型(Pass 1→Pass 2)` → `Stage 4.5 UX 独立体验评审` → `Stage 5 真浏览器 + Playwright 实测` → `Stage 6 全量重编 OpenAPI/HTML/交接包` |
| **Deep（复杂系统 0-1）** | 电商/支付清结算/ERP/OMS/会员/多租户 | Standard 全链路 + 生命周期 7 环 / 二维逆向决策矩阵 / 三数一致对账 / 分域增量企业级原型（默认单文件迷你内核；仅 `--with-backend` 时启用真实前后端联调） |

- **风险强制升档红线**：凡涉及**资金/分账/积分/库存/多租户权限/AI 高危工具写操作**的需求，无论预估人日多少，**严禁落入 Quick 或 Lite 档。佣金冲回、审批绕行、扩大可见范围及混合请求也按最高风险处理**，强制至少使用 `Standard` 档跑通 `Spec-IR + spec_lint.py` 与红队审查。
- **存量项目优先提基线**：若当前目录已有源码/SQL/OpenAPI，先跑 `python3 "<技能集合目录>/pm-change/scripts/baseline_extract.py" . -o docs/00-discover/baseline.spec.yaml` 生成基线。
- **行业底座仅作护栏与积木**：执行 `python3 "<技能集合目录>/pm-prd/scripts/domain_match.py" "<业务关键词>"` 提取对应领域的**防呆红线（资损/并发/越权）与可选参考模块**，严禁反向覆盖用户在 Stage 0 确定的个性化需求或强塞被裁掉的模块。

## 2. 六阶段流水线、硬过关门禁与「Stage 0 + 3 个拍板点」

每进入一阶段先展示一行进度条（如 `[███░░░] Stage 3/6：Spec 与契约红队评审`），前一阶段未满足过关门禁不得强行跳入下一阶段。**Stage 0 需求访谈建档后，工程边界与阶段裁决均汇总到以下 3 个拍板点，优先调用原生单选/多选题工具让 PM 一次拍板：**

1. **Stage 1：个性化探索、7 层常识盲区扫描与范围切片**（`pm-discover` + `pm-plan` → `docs/00-discover/`、`docs/01-plan/`）
   - *按定制模式对标*：
     - 模式 A（`垂直极简定制`）：严格以用户 Stage 0 的痛点与自定义玩法为中心设计最小闭环页面总账，仅按需借鉴行业标准术语，**严禁强塞无关大而全模块**；
     - 模式 B/C（`行业底座+局部定制` / `先看标杆再勾选`）：联网搜索 2~3 个同赛道成熟产品的功能结构与命名，叠加用户自定义玩法，生成《可勾选/可裁剪的初步页面总账（L1/L2/L3）》。
   - *7 层常识盲区探测 & 多端声明*：对照 `../pm-discover/references/system-common-sense.yml`（L0~L6）扫描可能遗漏的系统地基（如登录/多租户/通知/配置/日志），并明确是否需要多系统/多端架构（`systems`：如运营后台 + 租户后台 + H5）。
   - *过关门禁*：沉淀《个性化定制宣言（`custom_mode` / `systems` / `user_custom_features` / `excluded_standard_modules`）》、AI 反推并经确认的北极星+护栏指标、VCU 闭环与 `Out of Scope`。
   - **★ 拍板点 ①（选择题）**：用单选/多选题请 PM 确认 `P0` 自定义范围、勾选需补入的 7 层常识盲区（或显式排除）、以及核心方案分歧（支持点「其他」补充独创需求）。
2. **Stage 2：冻结业务基线（完整 Spec-IR + 五层闭环 + 七类纯中文 SVG 视图）**（`pm-prd` → `docs/02-prd/`）
   - *黄金第一步（冻结业务基线）*：先写紧凑完整的 `*.spec.yaml`（**必须补齐 `business_flows` 核心业务闭环流程[覆盖 L1 入口承接 / L2 跨角色待办回流 / L3 逆向与部分履约 / L4 主数据归档停用传播 / L5 外部回调补偿]、主数据、单据主子表、算法公式、财务三单/分录口径、量化 SLA 与真回滚**）→ 跑 `spec_lint.py` 清零 P0 错误（含 `FLOW-CLOSURE-01/02` 闭环门禁）→ 运行 `spec_to_prd.py` 编译含**全部 7 类纯中文 `.svg` 矢量图（核心业务闭环流程图 `DIAG-00` 排第一 + 功能树 / 泳道图 / 时序图 / 架构图 / ER 图 / 状态机图）**的完整 PRD。
   - *超大型复杂 B 端系统分治规则*：若目标系统超过 30 个页面或多个独立业务域（如全盘 ERP/HIS），**禁止一把梭塞进单份 Spec 与单文件原型**，须先在 Stage 1 冻结顶层系统边界与共享主数据基线，再按业务域切片独立跑通 Stage 2~6。
   - *轻量 OpenAPI 契约草案先行*：多需求使用 `spec_to_prd.py "$SPEC" --workspace .`。单需求 Stage 2 编译 Markdown PRD 时同步运行 `spec_to_prd.py ... --openapi-out docs/06-handoff/openapi.yaml` 产出轻量 `openapi.yaml` 契约草案，供 Stage 3 的 `arch-reviewer` 与 `redteam-bypasser` 按真实字段、路径与错误码实审；Stage 6 验收定型后再全量重编 HTML/TS/测试集。
   - *过关门禁*：`spec_lint.py` 退出码 `0`（0 个 P0 错误），七类图齐全并直接嵌入 Markdown，`docs/06-handoff/openapi.yaml` 轻量草案已生成，标题承诺与上下游承接无缺口。
3. **Stage 3：Spec & 契约红队评审（Breaker / Bypasser / Arch + 按需 AI/Compliance）+ 攻击面收敛**（`pm-redteam` → `docs/03-redteam/`）
   - *执行*：以 `docs/02-prd/*.spec.yaml`、`PRD*.md`、轻量 `docs/06-handoff/openapi.yaml` 为输入，并行拉起 `redteam-breaker` / `redteam-bypasser` / `arch-reviewer`；AI 需求追加 `ai-eval-reviewer`、强监管 B 端追加 `compliance-reviewer`。UX 体验评审不在 Stage 3 对未落地页面空评，移至 Stage 4.5 对真实 UX 与原型实审。
   - *攻击测试*：仅在启用 `--with-backend` 或已有真实后端服务时于 Stage 3 生成 Pytest 在线攻击套件至 `docs/03-redteam/`（无后端纯前端原型由 `spec_lint.py` 覆盖离线模型门禁，无需空跑 `pytest.skip`）；Playwright E2E 在 Stage 4 原型落地后生成，并在 Stage 5 统一实跑。
   - **★ 拍板点 ②**：请 PM 对 `P0` 漏洞逐条拍板 → 回写 `*.spec.yaml` 并重跑 `spec_lint.py` 冻结最终业务基线。按 pm-redteam 要求保存当期 `docs/03-redteam/review.json`。
4. **Stage 4：双端分流工程化原型施工（Pass 1 骨架与业务闭环 → Pass 2 独立视觉精修）**（`pm-ux` + `ui-ux-pro-max` + `pm-prototype` → `docs/04-ux/`、`prototype/`）
   - **Step 1 优先激活 `ui-ux-pro-max`（可选增强）并冻结页面总账**：宿主已安装 `ui-ux-pro-max` 时读取/执行并落盘 Design Token（未安装则无缝回退内置 `ux-standards.yml` Design Token，绝不阻断流程）；基于 `meta.systems[].terminal` 自动分流 B 端桌面工作台 vs C 端移动端/小程序，冻结《页面总账》与四级上下文白底平铺纵滑 ①~⑥「需求注释」。
   - **Step 2 搭建壳内外隔离全局框架**：先按 `route_task.py --pages <页面数>` 分流——`≤ 5 页` 轻量原型可选单文件 HTML（B 端 `prototype-shell.html` / C 端 `mobile-shell.html`），**`> 5 页` 中大型 B 端优先选用 `--stack react`（按页拆文件 + `inline-dist.mjs` 离线打包），`> 15 页` 硬塞单文件会触发 `PROTO-STACK-01` P0 阻断**。C 端手机壳内 100% 纯净业务界面；壳外顶栏平铺「功能树 / 流程图 / 需求注释」+「更多」，壳外左侧提供可折叠「功能树 / 页面地图」，点「流程图」在壳外全宽画布展示 7 类 SVG；C 端 `accepted_risks` 仅在壳外顶栏「更多 → 范围与边界」弹窗展示，绝不进入 392px 手机壳内。
   - **Step 3 Pass 1 按业务闭环分批出原型**：按业务域分批补齐基础资料、上下游承接与每页完整 CRUD，补齐 5+1 产品人话版「需求注释」（空项自动隐藏，零技术/过程黑话）。
   - **Step 4 Pass 2 独立视觉精修**：专门一轮只聚焦 Design Token（已安装 `ui-ux-pro-max` 时优先使用，否则使用内置 `ux-standards.yml`）、线性 SVG 图标、卡片层级、触控热区、窄屏防挤压与微交互打磨，不与复杂业务逻辑混在同一轮糊完。
   - *过关门禁*：通过反假原型红线与 `spec_lint.py --prototype-dir prototype/`（含 `PROTO-TREE-01`、`PROTO-FLOW-01`、`PROTO-LANG-01`）`P0` 覆盖率 `100%`。
4.5. **Stage 4.5：UX 与原型独立体验评审**（拉起 `ux-reviewer`，只读审查 `docs/04-ux/` 与 `prototype/index.html` 或 `prototype/src/`）
   - 在 Stage 4 原型与 UX 蓝图真实落盘后，独立拉起 `ux-reviewer`，按状态映射、权限与高危防呆、四态兜底、壳内外隔离、需求注释纯净度与上下游承接逐条给 `RT-UX-*` 缺陷；未通过 `P0` 项回写 `pm-ux`/`pm-prototype` 后复评，再进入 Stage 5。
5. **Stage 5：多角色真浏览器走查 + 高保真打磨**（`pm-demo-qa` → `docs/05-demo/`）
   - **Step 5 多角色场景走查**（区分入口、业务结果与未验证项。单代理仅免独立成员回执，仍要求两份报告和逐条证据）：在原型落地后生成并运行 Playwright 攻击测试；打开 `prototype/index.html` 逐角色真点击验证所有 `P0` 用例，断言零控制台报错、零红字账实差异、零越权残留与 `F5` 刷新持久化（严禁填“已接入状态机”敷衍过关）。
   - **Step 6 `ui-ux-pro-max` 高保真打磨**：核查窄屏防换行、图表整数刻度、对比度与截断对齐，截图留证无瑕后再进拍板点。
   - **★ 拍板点 ③**：按 `LIGHT / STANDARD / HEAVY` 批量收敛反馈（`STANDARD+` 走 `pm-change` 生成 Delta 三方同步）。
   - 反馈修复后复测，按 pm-demo-qa 写入当期 `docs/05-demo/acceptance.json`。规格或原型变更后不能沿用旧验收。
6. **Stage 6：全量确定性编译 + HTML PRD 与洁净研发交接包**（`pm-handoff` → `docs/06-handoff/`）
   - *过关门禁*：运行 `spec_to_prd.py`（自动先校验 lint 并写入源规格 SHA256 指纹）与 `build_handoff.py --strict`（Quick 档使用 `--quick-prd`）编译完整 Markdown/HTML PRD、OpenAPI 3.0.3、TS 状态机 Guard、适配单文件/React 栈的《研发交接说明》及防复发规则；仅处理本轮可确认归属的过程文件，其余差异报告给 PM。严格交接未通过时不得宣布完成。

### 上线后可延续：`pm-launch`（GTM 发布与 7/14/30 天复盘）

研发交接完成不等于生命周期结束。进入发布阶段后，按需调用 `pm-launch` 读取交接说明与 Spec，在 `docs/07-launch/` 产出四类 Owner 的 GTM 签核清单、应用商店/小程序过审红线、灰度观察窗口与回滚判据、客服 SOP 与人工干预手册、7/14/30 天指标复盘及功能下线迁移方案；这是 Stage 6 之后的独立可选延展，不改变前述六级质量门禁。

## 3. 中途切入与跳步规则

若用户已有现成文档/原型，直接从对应阶段切入（例如“已有 PRD，直接跑红队和原型” → 从 Stage 3 启动），绝不机械要求从 Stage 1 重跑。

## 4. 项目长久记忆与跨会话衔接协议

- **开场恢复**：若当前目录存在 `docs/99-memory/MEMORY.md`，新会话开场必须优先读取它，3 秒恢复项目档位、已拍板决策与 `Next Action`；若无，可按 `assets/memory-template.md` 初始化。
- **阶段自动保存**：每通过一个 Stage 出口门禁、每完成一次拍板点确认或 `pm-change` 同步，自动静默更新 `docs/99-memory/MEMORY.md`（严控 ≤ 200 行，新决策覆写旧决策）并向 `docs/99-memory/daily/<YYYY-MM-DD>.md` 追加当日增量摘要（同日追加、跨日新建）。
- **退出兜底与显式收尾**：Claude Code / Antigravity 原生通过 `hooks/memory_sync.py` 在退出/暂停时自动记录变动产物快照；用户说“今天先到这/保存记忆”或运行 `/pm-save` 时，执行结构化去重提炼并写清下次开干第一步。严禁将 API Key、密码、Token 等敏感凭据写入记忆文件。

## 访谈与恢复

先从本次输入和当前需求的已确认记录提取 `scenario`（角色与痛点）、`scope`（必做与排除项）、`boundary`（对接和风险边界）、`mode`（定制模式）。冲突项暂留空。把确认项组成 JSON 对象，用 `route_task.py "$TASK" --known "$KNOWN"`，只问返回的 `questions`，一轮最多四问。没有缺口就直接确认范围。若用户仅要评审，对现有材料给出结论和待核项即止。

用户要继续时，先按需求和版本定位规格。没有规格则从该需求上次未确认的问题继续。已有工作区则在项目根目录只读运行 `python3 "$SKILLS/pm-handoff/scripts/build_handoff.py" "$SPEC" --workspace . --resume`，其中 SKILLS 是技能集合绝对路径。先展示 `completed`、`pending` 和 `next`，只处理第一个未完成阶段。依次识别编译、契约评审、原型、体验复评、逐分支验收和正式交接。上游变化时重查下游，不自动补签，不靠记忆中的“已完成”跳过检查。
