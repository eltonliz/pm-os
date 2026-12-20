# PM-OS 3.4 产品经理保姆级使用手册

> 面向技术型产品经理、AI 辅助产品团队与业务负责人：用自然语言驱动 AI 完成交互式定制访谈、VCU 切片、Spec-IR 确定性建模与可编码 PRD、独立只读评审团（4 常驻 + 2 按需）与攻击测试、UX 规范、离线可双击打开的高保真原型与研发交接包（运行 Playwright 实测或 Deep 档全栈后端需本机具备 Node.js 与 Python 环境）。

---

## 一、全平台安装与自动升级（按你常用的 AI 工具对号入座）

安装一次即可在电脑上的**任意空白文件夹或存量项目目录**直接调用，不需要配置复杂工程。

| 你使用的 AI 工具 | 推荐安装方式 | 安装后怎么唤醒 |
| :--- | :--- | :--- |
| **Claude Code** | `/plugin marketplace add eltonliz/pm-os` 后运行 `/plugin install pm-os` | 直接输入 `/pm-run`、`/pm-prd` 或说中文人话 |
| **Google Antigravity** | `agy plugin install https://github.com/eltonliz/pm-os` | 直接输入 `/pm-run`、说中文需求或点插件卡片提示词 |
| **OpenAI Codex** | `npx skills add eltonliz/pm-os` | 输入 `$pm-prd` / `$pm-run` 或直接说人话 |
| **Cursor / Windsurf** | `npx skills add eltonliz/pm-os` 或运行下方一键脚本 | 在聊天框直接说中文需求自动触发 |
| **字节 Trae / 腾讯 CodeBuddy · WorkBuddy / 阿里 Qoder** | macOS/Linux 运行：<br>`curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh \| bash`<br>Windows PowerShell 运行：<br>`irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 \| iex` | 打开任意文件夹直接说“帮我写份 PRD / 跑完整产品流程” |

### 🔄 团队成员 / 外部用户如何随作者自动升级？
- **Claude Code 用户（官方支持）**：安装后进入 `/plugin` → **Marketplaces** → `pm-os-marketplace`，开启 **Auto-update**，之后每次启动会自动拉取最新版本。
- **Antigravity / Cursor / Codex / Trae 等全端用户**：
  - 安装时加 `--auto-update` 参数：`curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash -s -- --auto-update`（Windows 加 `-AutoUpdate`）。
  - 或在任意对话输入 **`/pm-upgrade --enable-auto`**（随用随升；不开启则仅在有新版时提醒一行，绝不擅自改写配置）。
  - 想立刻手动升级时，直接输入 **`/pm-upgrade`** 即可一键更新本机全部插件与 16 个 Skills。

> **零依赖提示**：全仓 11 大核心 Python 引擎（领域检索、Spec 图论/五层闭环/红线/双端原型门禁、纯中文 PRD 与 7 类 `.svg` 含核心业务闭环流程图编译、Brownfield 基线与范围锁/快照回滚、多格式文档学习、自动避坑、攻击测试、离线 HTML PRD 渲染、研发交接编译、跨端自升级）均内置纯标准库 `yaml_lite.py`，仅需系统 Python 3；双端单文件原型（B 端 `prototype-shell.html` / C 端 `mobile-shell.html`）与 React 栈构建后均可双击 `file://` 直接打开。

---

## 二、30 秒选对工作流档位（不用杀鸡用牛刀）

PM-OS 3.4 共提供 **13 个快捷指令** 与 **16 个工程级 Skills**，根据需求复杂度自动匹配三种深度，也可随时手动指定：

| 档位 | 什么时候用 | AI 会为你做什么 | 拍板次数 |
| :--- | :--- | :--- | :---: |
| **Quick（快闪档）** | ≤ 3 人日单点优化、小工具、急单方案 | 交互式访谈锁定核心诉求 → 输出工程级《一页纸需求卡》（含灰度/精度/异常四元组/AC）+ 可选快速原型 + HTML PRD | 1 次 |
| **Standard（常规迭代，默认）** | 老产品新功能、页面改版、多角色常规迭代 | Stage 0 选择题定制访谈 → VCU 切片 → **Spec-IR (`*.spec.yaml`) + 五层闭环 `spec_lint` 0 P0 校验 + 7 类矢量图（含核心业务闭环流程图）+ 一键编译 PRD 与轻量 OpenAPI 草案** → Stage 3 红队 + Pytest → `ui-ux-pro-max` UX 规范 & 双端壳内外隔离原型（C 端自带壳外功能树、顶栏流程图大画布与产品人话版「需求注释」抽屉）→ Stage 4.5 `ux-reviewer` 体验评审 → 研发交接包 | 2~3 次 |
| **Deep（复杂系统 0-1）** | 电商交易、支付清结算、ERP/OMS、会员权益、多租户 SaaS | Standard 全链路 + **生命周期 7 环 / 二维逆向决策矩阵 / 三数一致日终对账 / 多业务系统顶栏切换 / 可选 FastAPI+SQLite 全栈仿真** | 3 次 |

---

## 三、拿来就能复制的实战对话模板

### 场景 1：从 0 到 1 跑完整流程（推荐 `/pm-run`）
> **你可以这样说：**  
> “`/pm-run` 我想做一套电商会员等级与积分退款扣回体系（Deep 档）” 或直接输入模糊想法 “`/pm-run` 我想做一套企业级 SCRM”。

AI 会按 **Stage 0 → Stage 1~6（含 Stage 4.5）** 推进并实时展示进度：
1. **Stage 0（先访谈 + 智能纠偏留痕）**：用 3~4 道单选/多选题（均自带「其他」自由输入）问清具体痛点与定制模式后，AI 主动体检逻辑矛盾、风控合规与正逆闭环漏洞并引导修正；若你拍板保留存在风险的口径，系统自动写入 `accepted_risks`，主 PRD 与 B 端原型 `PrdDrawer` 展示提示，C 端只在壳外顶栏「更多 → 范围与边界」弹窗展示。
2. **Stage 1（探索与切片）**：输出证据分级 OST 与含最小逆向兜底的 VCU 切片 → **拍板点 ①**。
3. **Stage 2（Spec-IR 建模与纯中文 PRD + 7 类 SVG 矢量图编译）**：锁定 5 项工程边界 → 编写含 `business_flows` / `page_ledger` / `configs` 的 `*.spec.yaml` 并自动生成 7 类纯中文 `.svg` 矢量图（核心业务闭环流程图 `DIAG-00` 排第一 + 功能树、跨角色泳道、核心业务交互时序、系统架构、核心实体 ER、状态机图）直嵌 Markdown PRD → 跑通 `spec_lint.py` 0 P0 报错 → 一键编译纯中文业务 PRD，并同步产出轻量 `openapi.yaml` 草案供 Stage 3 红队实审。
4. **Stage 3（Spec & 契约红队 + 攻击面收敛）**：并行拉起 `redteam-breaker`、`redteam-bypasser`、`arch-reviewer`，按需追加 `ai-eval-reviewer` / `compliance-reviewer`，实审 `*.spec.yaml`、PRD 与轻量 `openapi.yaml` 草案；`gen_attack_tests.py` 在 Stage 3 先生成 Pytest 至 `docs/03-redteam/` → **拍板点 ②**，确认后回写 `*.spec.yaml` 重编。
5. **Stage 4（双端 UX + Pass 1→Pass 2 离线单文件仿真原型）**：用 `ui-ux-pro-max` 冻结页面总账与多系统顶栏切换，按业务闭环搭建 React/Vue 或单文件 HTML 原型（B 端 `prototype-shell.html` / C 端 `mobile-shell.html`）：内置 7 类图可视化切换的 `BlueprintGalleryPage`、标配「查询/重置/分页」的 `FilterBar` + `PaginationBar`、392px 手机真机壳 `MobilePhoneFrame` 以及纯中文 5+1「需求注释」`PrdDrawer`，跑通全量 `PROTO-*` 门禁校验。
6. **Stage 4.5（UX 与原型独立体验评审）**：`docs/04-ux/` 与 `prototype/index.html` 或 `prototype/src/` 落盘后，独立拉起 `ux-reviewer` 按状态机映射、四态、权限防呆、壳内外隔离、需求注释纯净度逐条评审并修复 P0。
7. **Stage 5（自动冒烟 + 逐 UC 验收）**：原型落地后生成 Playwright 攻击测试；AI 用真浏览器跑完 6 项冒烟与攻击测试（支持 URL 加 `?pm_qa=1`），再逐条核对 `UC-xxx` → **拍板点 ③** 批量回流修复。
8. **Stage 6（净空检核 + 研发开干交接包）**：自动拦截临时补丁脚本或空 `backend/` 占位目录，输出单文件交互式 HTML PRD、技术评审级《研发与测试交接说明》与防复发规则。

上线后如需 GTM 发布协同、应用商店/小程序过审、灰度观察窗口、客服 SOP、7/14/30 天复盘或功能下线迁移，继续执行 `/pm-launch`（详见 `docs/07-launch/`）；它与研发交接衔接，不重新做需求设计。

### 场景 2：原型微调 / 存量改需求（变更裁判 + 范围锁不误伤 + 快照后悔药）
> **你可以这样说：**  
> “用 `/pm-change` 在客户档案增加微信号字段并同步 PRD 与原型抽屉。改前先打快照，限制只改客户档案相关文件，不要动订单和结算页。”

### 场景 3：上传旧文档让 AI 学习、诊断不闭环再改版（推荐 `/pm-learn`）
> **你可以这样说：**  
> “用 `/pm-learn` 学习这个文件夹里的 Word/Excel/PPT/XMind/截图，给我一份详细学习报告，说明哪些读完了、哪些没读全、原流程有什么不闭环的地方，还差什么资料。”

### 场景 4：查看 / 沉淀自动避坑指南（`/pm-pitfalls`）
> **你可以这样说：**  
> “`/pm-pitfalls` 查看当前生效的全部避坑规则” 或 “记住这个坑：以后导出按钮必须写明脱敏范围（先记入本项目；如需跨项目推广请先问我确认）”。

### 场景 5：已有 PRD，只想让独立只读评审团找漏洞并生成测试
> **你可以这样说：**  
> “用 `/pm-redteam` 审查当前目录里的 `*.spec.yaml` 和 PRD，重点查并发超退、IDOR 越权、0.01 尾差套利和长事务风险，并生成 Playwright/Pytest 攻击测试。”

### 场景 6：一键把 Markdown PRD 转成可分享网页 / 升级插件
> **你可以这样说：**  
> “用 `/pm-handoff` 把这份 `PRD.md` 渲染成单文件交互式 HTML PRD，并整理研发交接说明。”  
> “用 `/pm-upgrade` 检查并升级本机 PM-OS 到最新版本。”

### 场景 7：准备上线、灰度观察与 7/14/30 天复盘（`/pm-launch`）
> **你可以这样说：**
> “用 `/pm-launch` 为这版会员积分功能做上线前 GTM 检查、应用商店过审清单和灰度观察窗口，并生成客服 SOP、7/14/30 天复盘表与下线迁移方案。”

---

## 四、内置 28 份实战行业领域知识库（24 类活跃领域）速查

触发 `pm-prd` 或 `/pm-run` 时，AI 会在完成 Stage 0 个性化访谈后，通过 `domain_match.py` 命中对应行业护栏，并用 `domain-assertions.yml` 中的 45 条可执行红线（覆盖全部 24 类活跃领域，含 `DOM-AI-01~05` 及金融/财税/医疗/政务/教培/C端隐私合规断言）做自动防呆校验：

| 行业领域 | 内置核心能力与典型红线 |
| :--- | :--- |
| **AI 产品（LLM/RAG/Agent）** | Copilot/RAG/Agent 范式选型、Pre-filtering ACL、引用溯源与拒答、Human-in-the-loop、Eval 上线门禁与 Token 熔断 |
| **金融科技与信贷风控** | 授信/用信/放款幂等、还款冲账顺序（罚息→违约金→利息→本金）、实时风控与 AML/KYC 合规 |
| **跨境电商与外贸** | ISO 4217 最小货币单位、锁汇快照与汇兑尾差、三单对碰清关、海外仓头程调拨与 VAT/IOSS 计税 |
| **供应链（SRM/WMS/TMS）** | 封闭招标开标隔离、FEFO/FIFO 批次效期锁库、TMS 电子回单 POD 与货损理赔、PO-收货-发票三单匹配 |
| **B2B 分销与订货渠道** | 一客一价/阶梯价优先级、经销商信用额度预占与超期锁单、阶梯返利退货冲回、业务员代客下单审计 |
| **业财税票一体化（财务）** | 数电票开票与红冲、会计期间关账锁定、Append-Only 凭证账本、三员分离资金付款 |
| **OA 审批与 HRM 人事** | 流程版本快照隔离、离职空审批人兜底转发、假期额度锁扣释放、算薪封账与加密工资条 |
| **数据平台与商业智能（BI）** | 指标口径与血缘治理、DQC 异常阻断看板刷新、行列级权限 SQL 重写、大数据异步脱敏水印导出 |
| **医疗健康（HIS/EMR）** | 医生开方+药师审方双 CA 签章、医保四项拆账与冲正退费、病历归档锁定与 PHI 最小权限审计 |
| **工业制造与 MES** | 工单锁定 BOM 版本、工序防跳站与 SN/批次全链追溯、MRB 评审让步/返工/报废数量守恒 |
| **教育培训与教务** | 教师-教室-学员三方排课判重、上课点名消课与递延收入确认、退费冻结排课与赠课剔除 |
| **政务服务与信创** | 工作日 SLA 计时暂停（补正/特别程序）、国密 SM2/3/4 加密、OFD 电子签章归档与等保三员分立 |
| **电商零售 / 会员 / 营销** | SKU/订单状态机、会员生命周期六环、降级预警挽留、退款积分负分兜底、优惠券与秒杀限购 |
| **支付与清结算** | 资金分精度（禁浮点）、幂等键、资金三权分离、对账三数一致、9 象限逆分账决策 |
| **ERP 进销存 / OMS** | 以销定采/智能采购建议、可用库存公式、跨仓调拨与红冲、拆单合单路由、超时释放库存 |
| **直播电商 / 泛娱乐 / SCRM / SaaS / C端通用合规（consumer）** | 直播推流与极速秒杀、企微私域触达、多租户 `tenant_id` 隔离、订阅升降级与 C 端隐私/注销/UGC/提审合规护栏 |

---

## 五、常见问题 FAQ

**Q1：只写需求文档、不做原型代码，能用吗？**  
完全可以。直接走 `pm-discover → pm-prd → pm-redteam → pm-handoff`，同样享受 Spec-IR 校验、OpenAPI 契约、独立只读评审团（4 常驻 + 2 按需）和单文件 HTML PRD。

**Q2：生成的 React 原型直接双击 `prototype/dist/index.html` 能打开吗？会不会报 CORS？**  
可以离线双击打开。`PM-OS 3.4` 在 `npm run build` 最后自动执行 `inline-dist.mjs` 将全部 JS/CSS 内联为单文件，且 `spec_lint.py` 的 `PROTO-FILE-01` 会强校验禁止残留外链 `./assets/`。

**Q3：前端团队用 Vue 3 怎么办？或者只做 Quick 档一页纸 PRD 怎么导出交接说明？**  
- **Vue 3**：已有 Vue 3 工程可复用 `skills/pm-prototype/assets/vue-resilience/` 异常兜底与用例锚点基础组件（`ErrorBoundary.vue`、`UseCaseBadge.vue` 等）；若需开箱即用带完整 5+1「需求注释」`PrdDrawer` 与筛选分页套件的原型，请选用默认单文件 HTML 或 React 栈。
- **Quick 档交接**：直接使用 `build_handoff.py --quick-prd <一页纸PRD.md> -o docs/06-handoff/研发交接说明.md`，无需 `*.spec.yaml` 即可输出交接包。

**Q4：写完 `*.spec.yaml` 或 PRD 后出现 `[PM-OS 质量护栏]` 提醒是怎么回事？**  
这是内置 `hooks/prd_guard.py` 自动触发了占位符检查或 `spec_lint.py` 图论/红线/原型门禁静态校验，第一时间帮你拦截死锁、漏幂等键、浮点金额或原型页面缺口。
