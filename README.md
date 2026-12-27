# <img src="./assets/logo.svg" width="32" align="absmiddle" alt="PM-OS" /> PM-OS 3.8.0 — 评审会之前，先让 AI 当一次“恶人”挑出边界漏洞

**3.8.0 业务结果验收**　高风险写操作核对数据归属、变动、关联记录和重试结果。量化操作按样例验算，并发按策略刷新读回，界面按页面和操作验收。旧项目升级请先看[迁移与验收说明](docs/USER-GUIDE.md#业务结果验收)。


![Version](https://img.shields.io/badge/version-v3.8.0-2563EB)
![Python Deps](https://img.shields.io/badge/python%20deps-Zero%20Deps-10B981)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code%20%C2%B7%20Antigravity%20%C2%B7%20Cursor%20%C2%B7%20Codex%20%2B5-0F172A)
![License](https://img.shields.io/badge/license-MIT-64748B)

装进你已在用的 AI IDE 的开源 MIT 产品工作流插件。通过 **6 组独立只读角色规则（隔离上下文）+ 28 份行业知识库 + 45 条可机检红线断言**，专挑越权、并发重复、退款/积分逆向、超时死锁这类评审高频遗漏；列出问题和依据，**经产品与研发确认后再写入 `*.spec.yaml`**，并同源编译可编辑的 **交互式 HTML PRD、纯中文 SVG 流程图、单文件可点原型、OpenAPI 3.0.3 与攻击测试初稿**。

**它是初稿与评审助手，不是业务签字人；业务结论与线上风险仍由团队共同确认。**

支持 **Claude Code · Google Antigravity · Cursor · Windsurf · Trae · Codex · CodeBuddy · WorkBuddy · Qoder**（核心引擎零第三方 Python 依赖）。

[先看成品](#-先看成品) · [10 分钟最小复现](#-10-分钟可复现最小案例电商退款逆分账) · [为什么不只靠裸问 AI](#-为什么不只靠直接问通用-ai-写-prd) · [权限与数据流](#-权限数据流与可卸载说明) · [安装与国内排错](#-安装前提与国内网络排错) · [快速上手](#-快速上手) · [完整文档](#-完整文档)

> [!IMPORTANT]
> **官方免费开源声明（防同名混淆）**：本项目唯一官方仓库为 **[github.com/eltonliz/pm-os](https://github.com/eltonliz/pm-os)**。GitHub 上存在其他同名 `pm-os` 仓库，安装、升级与提 Issue 请认准 `eltonliz/pm-os`。基础核心版永久免费开源，谨防第三方打包倒卖旧版。

---

## 👀 先看成品

不用先装环境，直接点开 **[在线成品展厅（GitHub Pages）](https://eltonliz.github.io/pm-os/)** 就能看产物形态（克隆仓库后双击 `showcase/index.html` 同样离线打开）：

| 标杆示例（纯净 B2B 销售转化型 SCRM · Deep 档） | 交互原型初稿 | 交互式 HTML PRD（含 10 图） | 接口契约与测试初稿 |
| :--- | :--- | :--- | :--- |
| **云效 SCRM — B2B 客户与销售管理平台**（深藏青侧栏 + 靛蓝主色 + 冰灰画布） | [试玩原型](https://eltonliz.github.io/pm-os/b2b-scrm/prototype.html) | [在线看 PRD](https://eltonliz.github.io/pm-os/b2b-scrm/prd.html) | [OpenAPI + 攻击测试](https://eltonliz.github.io/pm-os/b2b-scrm/artifacts.html) |

<table>
  <tr>
    <th width="50%">经营驾驶舱（6 KPI + Donut / 细柱 / 趋势面积图）</th>
    <th width="50%">客户 360° 详情 + 居中跟进弹窗 + 白底需求注释</th>
  </tr>
  <tr>
    <td><img src="./assets/showcase/v380-dashboard.png" width="100%" alt="云效 SCRM 经营驾驶舱" /></td>
    <td><img src="./assets/showcase/v380-customer-360.png" width="100%" alt="云效 SCRM 客户 360 详情、居中跟进弹窗与白底需求注释" /></td>
  </tr>
  <tr>
    <th>商机横向 Chevron 6 阶段 + 报价清单 + 白底需求注释</th>
    <th>同源编译交互式 HTML PRD + 10 张分组纯中文 SVG</th>
  </tr>
  <tr>
    <td><img src="./assets/showcase/v380-opportunity.png" width="100%" alt="云效 SCRM 商机阶段推进与白底需求注释抽屉" /></td>
    <td><img src="./assets/showcase/v380-prd.png" width="100%" alt="云效 SCRM 交互式 HTML PRD 与 10 张纯中文 SVG 流程图" /></td>
  </tr>
</table>

> 展厅用来快速看产物形态；想在 10 分钟内验证它**是否真能抓业务漏洞与改需求联动**，请直接跑下方最小复现案例。

---

## 🧪 10 分钟可复现最小案例（电商退款逆分账）

不用配 AI、零 Token 消耗，克隆仓库后用系统自带 Python 3 即可在 `/tmp/pm-os-demo` 隔离目录里跑通“**查出草稿漏洞 → 确认修复并编译 → 改 1 条需求看联动 diff**”全流程：

```bash
rm -rf /tmp/pm-os-demo && mkdir -p /tmp/pm-os-demo

# 1. 检出模拟草稿 v0 的 26 个 P0 / 13 个 P1（金额浮点、缺幂等键、缺 9 象限逆分账矩阵、缺积分逆扣、缺超时规则等）
python3 skills/pm-prd/scripts/spec_lint.py examples/refund-quickstart/v0-naive-draft.spec.yaml

# 2. 校验确认后的 v1（0 P0 / 0 P1），同源编译 PRD、8 张纯中文 SVG、OpenAPI 3.0.3、TS Guard 与测试初稿
python3 skills/pm-prd/scripts/spec_to_prd.py examples/refund-quickstart/v1-confirmed.spec.yaml \
  -o /tmp/pm-os-demo/prd-v1.md \
  --html /tmp/pm-os-demo/prd-v1.html \
  --openapi-out /tmp/pm-os-demo/openapi-v1.yaml \
  --ts-out /tmp/pm-os-demo/spec-v1.ts \
  --tests-out /tmp/pm-os-demo/tests-v1.json

# 3. 模拟需求新增“VIP 极速退款先退后审”，自动输出影响面 Delta 与新源指纹
python3 skills/pm-change/scripts/spec_diff.py \
  examples/refund-quickstart/v1-confirmed.spec.yaml \
  examples/refund-quickstart/v2-change-request.spec.yaml \
  -o /tmp/pm-os-demo/delta.md
```

完整说明（含 **实跑输出摘要、抓到的漏洞对照表、2 个常见误报/人工拍板场景、AI IDE 对比对话原文**）请见 👉 **[`examples/refund-quickstart/README.md`](./examples/refund-quickstart/README.md)**。

---

## ⚖️ 为什么不只靠直接问通用 AI 写 PRD？

| 评审高频痛点 | 直接问通用 AI | 用 PM-OS（人工确认 + 确定性引擎） |
| :--- | :--- | :--- |
| **漏异常 / 漏资损边界** | 容易输出通顺但遗漏超时、并发、越权与逆向回滚的初稿 | `spec_lint.py` 机检红线 + **6 组只读角色规则** 先列出问题与依据，经你确认后再写入规格 |
| **改需求后多产物对不上** | 手改 PRD 段落后，流程图、接口与测试各自过期 | 基于 `*.spec.yaml` 单一事实源 + SHA256 源指纹同源重编，`spec_diff.py` 算出影响面（*手工改过的独立原型需走 `pm-change` 同步*） |
| **业务图与原型难评审** | 文字描述多或 Mermaid 乱码，业务方很难快速看懂 | 同源编译纯中文 SVG 流程图 + 可点击单文件 HTML 原型与四级上下文「需求注释」抽屉 |
| **研发和测试接手成本高** | 研发要重新翻译字段和接口，测试自己补边界用例 | 同步输出 **OpenAPI 3.0.3、TS 状态机 Guard 与 Pytest/Playwright 攻击测试初稿**，供研发/测试复核调整（非免审直上） |

---

## 🔒 权限、数据流与可卸载说明

| 维度 | 实际情况（源码可审计） |
| :--- | :--- |
| **文件读写边界** | 安装仅写入对应 AI IDE 全局技能目录与 `~/.pm-os-updater/`（Claude Code 同步写入 `~/.claude/commands` 与 `~/.claude/agents`）；运行仅在当前项目目录读写 `docs/`、`prototype/`、`*.spec.yaml`。`hooks/memory_sync.py` 自动跳过 `.env` / `secret` / `credential` / `password` / `id_rsa` / `.pem` / `.key` 等敏感文件，且非 PM-OS 工作区零写入 |
| **网络请求清单** | 核心校验与编译脚本（`spec_lint.py` / `spec_to_prd.py` / `spec_diff.py` / `render_prd.py` / `gen_attack_tests.py`）纯本地 Python 3 运行、**不联网**；仅在①安装/升级与可选 `hooks/update_check.py`（每 24h 最多查一次 GitHub `VERSION`，2 秒超时，离线静默跳过；默认只提醒不自动覆写）及②原生插件可选 `context7` MCP 查询文档时发起网络请求 |
| **模型 API 与密钥** | 完全复用你已在用的 AI IDE 自身账号与模型通道；**PM-OS 不索取、不保存、不中转任何 API Key** |
| **遥测与开源审计** | **零遥测、零埋点**；MIT 协议，全仓脚本与规则文件均明文可查 |
| **卸载与回滚** | macOS/Linux：`bash install.sh --uninstall`（可先 `--dry-run` 预览）；Windows：`.\install.ps1 -Uninstall`；Claude Code：`/plugin uninstall pm-os`；Antigravity：`agy plugin uninstall pm-os`；存量项目改动自带 `change_scope_guard.py` 快照与白名单锁 |

---

## 🛠️ 安装前提与国内网络排错

**先说清前提**：PM-OS **不是独立软件**，你需要已经装好以下任一 AI IDE，且本机具备 **Python 3.8+**（零第三方依赖即可运行全部核心脚本；仅 Playwright 真浏览器自动验收时才需要 Node.js + Chromium）：

- **国内网络友好 / 低门槛路径**：字节 Trae、腾讯 CodeBuddy / WorkBuddy、阿里 Qoder
- **完整原生插件 / 海外主流路径**：Claude Code（完整 5 层原生）、Google Antigravity（4 层原生）、Cursor / Windsurf / OpenAI Codex

### 路径 1：国内 AI IDE 与免 Node 一键脚本（自动检测本机已装 IDE）

- **macOS / Linux**：
  ```bash
  curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
  # 预览将改动哪些目录：bash install.sh --dry-run
  # 强制写入全部支持目录：bash install.sh --all
  # 卸载：bash install.sh --uninstall
  ```
- **Windows PowerShell**：
  ```powershell
  irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex
  ```

### 路径 2：Claude Code / Google Antigravity 原生插件

```bash
# Claude Code（完整 5 层原生：13 个快捷命令 + 6 个只读 Subagent + Hooks + MCP）
/plugin marketplace add eltonliz/pm-os
/plugin install pm-os

# Google Antigravity（4 层原生插件：Agents / Skills+Rules / Hooks / MCP）
agy plugin install https://github.com/eltonliz/pm-os
```

### 路径 3：Cursor / Windsurf / OpenAI Codex（需 Node.js）

```bash
npx skills add eltonliz/pm-os
```

### 路径 4：国内网络受限 / 一键脚本超时时的手动离线安装

如果 `raw.githubusercontent.com` 或 `npx` 连接超时，直接把仓库 clone 或在 GitHub 页面下载 ZIP 解压到本地，然后在仓库根目录运行脚本——脚本会**自动识别本地源码，不再访问 GitHub**：

```bash
git clone https://github.com/eltonliz/pm-os.git
cd pm-os
bash install.sh            # Windows 请运行：.\install.ps1
```

### 常见报错对照表

| 现象 | 原因 | 处理方式 |
| :--- | :--- | :--- |
| `curl: Failed to connect to raw.githubusercontent.com` / 超时 | 国内直连 GitHub 原始文件受限 | 改用上方**路径 4**（`git clone` 或下载 ZIP 解压后本地运行 `install.sh` / `install.ps1`） |
| `npx skills add` 卡住或拉包失败 | npm 源访问慢或本机无 Node.js | 改用**路径 1**或**路径 4**（免 Node） |
| Windows 提示“无法加载文件，因为在此系统上禁止运行脚本” | PowerShell 执行策略限制 | 改用 `powershell -ExecutionPolicy Bypass -File .\install.ps1` |
| 提示找不到 `python3`（Windows 常见为 `python`） | 系统未安装 Python 3 或未加入 PATH | 安装 Python 3.8+ 并勾选 `Add to PATH`；核心脚本零第三方依赖，无需 `pip install` |
| 当前 IDE 不支持隔离 Subagent（单代理模式） | 宿主能力差异 | 自动按 `--mode single-agent` 分级交付，按同一份必测清单留证，缺测仍阻断正式交接 |

<details>
<summary>🔄 团队成员如何按需开启自动升级（点击展开）</summary>

1. **Claude Code Marketplace 原生自动更新**：通过 `/plugin marketplace add eltonliz/pm-os` + `/plugin install pm-os` 安装后，可在 `/plugin` → **Marketplaces** → `pm-os-marketplace` 中打开 **Auto-update** 开关。
2. **Antigravity / Cursor / Codex / Trae 一键与 24h 自动升级**：
   - 安装时加 `--auto-update` 参数：`curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash -s -- --auto-update`
   - 或安装后在 Claude Code 输入 `/pm-upgrade --enable-auto`（其他工具直接说“开启 pm-os 自动升级”即可触发 `pm-upgrade` Skill）。
   - 开启后内置的 `hooks/update_check.py` 每隔 **24 小时** 静默对比一次 GitHub `VERSION`（2 秒超时，离线零卡顿）；未开启时仅提醒一行，绝不擅自覆写用户文件。

</details>

---

## 🏗️ 五层一体架构

内置 **13 个 Commands** + **6 个独立只读评审 Subagent（4 常驻 + 2 按需）** + **15 个工程级 Skills** + **28 份行业知识库（24 类活跃领域）** + **3 个自动化 Hooks** + **Playwright / Context7 MCP**，核心引擎自带 `yaml_lite.py`，零第三方 Python 依赖。

| 层级 | 组件 | 核心职责 |
| :--- | :--- | :--- |
| **Layer 1 · Commands** | **Claude Code 原生 13 个快捷命令** | `/pm-run`（指向 `pm-workflow` 全链路总控）+ 12 个单点斜杠命令；Antigravity / Codex / Cursor 等工具通过 15 个 Skills 与自然语言直接触发 |
| **Layer 2 · Subagents** | **6 个独立只读评审官** | 4 常驻（`redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer`）+ 2 按需（`ai-eval-reviewer` / `compliance-reviewer`），隔离上下文基于角色规则与知识库挑刺，拒绝自写自审 |
| **Layer 3 · Skills** | **15 个工程级 Skills** | 以 `pm-workflow` 为全链路总控（原冗余 `skills/pm-run/` 已于 v3.8.0 合并收敛），内置 Spec-IR 确定性编译、28 份行业库、45 条红线、变更范围锁与双端壳内外隔离原型底座 |
| **Layer 4 · Hooks** | **3 个自动化护栏** | `prd_guard.py` 写作质量拦截、`memory_sync.py` 跨会话自动记忆（跳过敏感文件）、`update_check.py` 24h 可选版本检查 |
| **Layer 5 · MCP** | **Playwright + Context7** | 真浏览器自动化点击验收原型 + 按需检索最新技术文档 |

---

## 🚀 快速上手

### 方式 A：在空白隔离目录跑一轮需求（推荐）
打开任意空白文件夹（初次试用建议先建一个独立目录），输入：

> **Claude Code**：`/pm-run 帮我做一套电商会员积分与退款逆分账体系，走 Deep 档`  
> **OpenAI Codex**：`$pm-workflow 帮我做一套电商会员积分与退款逆分账体系，走 Deep 档`  
> **Antigravity / Cursor / Trae / WorkBuddy 等**：直接用中文说需求即可自动激活 `pm-workflow`（无需记命令）

AI 会先问清缺口、检索行业防呆红线、建模与挑刺，并只在 **3 个核心拍板点** 停下来等你确认后再写入后续产物：
1. **拍板点 ①**：确认 `P0` 范围（VCU 最小闭环）、本期不做清单与核心方案分歧。
2. **拍板点 ②**：查看 Stage 3 挑刺问题与依据，决定哪些修复、哪些写入 `accepted_risks`，确认后再回写 `*.spec.yaml` 重编产物（并同步看 Stage 4.5 UX 评审）。
3. **拍板点 ③**：原型跑通冒烟与攻击测试后，逐条 `UC-xxx` 体验验收并导出交付包。

#### 典型需求耗时与 Token 消耗参考

| 档位 | 适用规模 | 典型耗时（含人工拍板） | 备注 |
| :--- | :--- | :--- | :--- |
| **Quick** | ≤3 人日单点展示微调 | 2~5 分钟 | 无需建模与红队全流程，低 Token 消耗 |
| **Lite** | ≤3 人日低风险轻迭代 | 5~10 分钟 | 轻量 Spec + 单轮原型 + 至少 1 类异常 |
| **Standard** | 常规多角色功能 / 改版 | 10~20 分钟 | 完整 Spec-IR + 红队挑刺 + 双轮原型 |
| **Deep** | 交易 / 清结算 / 积分 / 多租户 | 15~30 分钟 | 含二维逆向矩阵、对账口径与强闭环校验 |

*以上仅为参考区间，实际耗时与 Token 消耗因所选模型、需求复杂度及往返修改轮次而异。*

### 方式 B：15 个核心 Skills 与命令全量速查

| Skill（全平台） | Claude Code 命令 | 自然语言触发示例 | 核心能力 | 核心产物 |
| :--- | :--- | :--- | :--- | :--- |
| **`pm-workflow`** | `/pm-run` | “跑完整产品流程 / 从 0 到 1 做个产品” | 端到端全链路总控编排（Stage 0 访谈 + 6 阶段门禁） | 全套项目产物 |
| `pm-discover` | `/pm-brainstorm` | “帮我脑暴 / 梳理想法” | 按缺口提问选择题澄清 + 证据分级 OST + 4 视角对抗脑暴 | `docs/00-discover/` |
| `pm-plan` | — | “切个 MVP / 排优先级” | VCU 价值闭环切片 + RICE/MoSCoW 排序 + 迭代路线图 | `docs/01-plan/` |
| `pm-prd` | `/pm-prd` | “写份 PRD / 做业务建模” | 检索 28 份行业库 + 普通/AI PRD + 编译 PRD/SVG/OpenAPI/TS | `docs/02-prd/` |
| `pm-redteam` | `/pm-redteam` | “拉红队挑刺 / 审一下 PRD” | Stage 3 Spec & 契约红队 + Stage 4.5 UX 评审 + 攻击测试生成 | `docs/03-redteam/` |
| `pm-ux` | — | “出交互方案 / 做 UX 规范” | C/B 端设计语言、信息架构、四态兜底与 UC-页面锚点映射 | `docs/04-ux/` |
| `pm-prototype` | `/pm-prototype` | “做成能点的原型” | 默认单文件 HTML / React+Tailwind，直连白底四级上下文注释 | `prototype/` |
| `pm-demo-qa` | `/pm-qa` | “模拟人工测试 / 验收原型” | Playwright 真浏览器 6 项冒烟 + 探索性乱点剧本与截图留证 | `docs/05-demo/` |
| `pm-change` | `/pm-change` | “需求改了 / 报 Bug” | 变更裁判 + `change_scope_guard.py` 范围锁防误伤 + 同源重编 | `docs/99-changes/` |
| `pm-domain-learn` | `/pm-learn` | “学习这份文档 / 沉淀知识库” | 多格式（Word/Excel/PPT/XMind/MD/代码）解析与闭环诊断报告 | `docs/00-discover/` |
| `pm-pitfalls` | `/pm-pitfalls` | “避坑指南 / 记住这个坑” | 查看/沉淀避坑红线（默认项目级 P1；确认后可升全局拦截） | `PITFALLS.yml` |
| `pm-handoff` | `/pm-handoff` | “导出 HTML PRD / 研发交接” | 交付完整性核验 + 单文件交互式 HTML PRD + 研发交接包 | `docs/06-handoff/` |
| `pm-launch` | `/pm-launch` | “准备上线 / 上线复盘” | GTM 发布协同、过审红线、灰度观察、客服 SOP 与 7/14/30 天复盘 | `docs/07-launch/` |
| `pm-memory` | `/pm-save` | “保存记忆 / 今天先到这” | 去重提炼常青主记忆 `MEMORY.md`（≤200 行）+ 当日工作日志 | `docs/99-memory/` |
| `pm-upgrade` | `/pm-upgrade` | “升级 pm-os / 开启自动升级” | 检查远端新版、一键更新本机插件/Skills，或开启 24h 自动更新 | 本机插件目录 |

---

## 💎 PM-OS 3.8 核心能力

**3.8.0 验收与边界说明**　单代理和多代理按同一份必测清单检查证据。缺测、失败、证据过期或存在未关闭 P0 时停止正式交接。按 [验收说明](docs/USER-GUIDE.md#继续工作与交接) 区分入口冒烟、业务断言和人工验收。仓库内可用装有 Playwright 和 Chromium 的 Node 环境运行 `python3 tests/run_browser_checks.py`，覆盖 SCRM、仓库出库和备注保存。

> [!TIP]
> **v3.8.0 更新亮点：工程级同源编译、场景泳道图与四级上下文原型**
> - **白底平铺纵滑 ①~⑥ 四级上下文「需求注释」**：自动追踪 `一级页 › 详情 › Tab › 弹窗` 并支持面包屑回跳，弹窗采用居中 Modal 与右侧注释并排不遮挡。
> - **场景化跨角色泳道流程图**：动态分组展示「业务场景流程 + 结构与数据图」，`DIAG-00 ~ DIAG-06` 全链路纯中文 SVG 同源输出。
> - **工程级收敛与真校验**：合并冗余技能（`16 → 15`，保留 `/pm-run` 命令直达 `pm-workflow`），新增 **`Lite` 轻敏捷迭代档** 与无 Subagent 宿主 **`--mode single-agent` 分级交付**，统一顶栏无全局搜索、台账筛选分页与反假原型闭环规范；公共协议收口于 [`docs/COMMON-PROTOCOLS.md`](docs/COMMON-PROTOCOLS.md)。
> - 延续按需访谈、增量验收（`evidence.lock.json`）、`spec_diff` 变更追踪与严格交接，详见[继续工作与交接](docs/USER-GUIDE.md#继续工作与交接)。

1. **Spec-IR 同源编译与严格门禁**：`spec_to_prd.py` 编译前自动跑通 `spec_lint.py` 并写入源 Spec SHA256 指纹，同源生成 PRD / 7 类基础图 + 独立场景泳道纯中文 SVG / OpenAPI / TS / 测试；单文件 HTML 同步执行 `PROTO-DOM-01` 与 `PROTO-COV-01` 门禁，支持 `--strict` 阻断缺项与 Quick 档 `--quick-prd` 出口。
2. **普通软件 & AI 产品双轨 PRD**：除 Quick / Lite / Standard / Deep 四档外，内置 AI 产品专版 `prd-ai-template.md` 与 `ai_spec` 区块（模型路由降级、RAG 检索权限、Agent 工具确认、Token SLA 与数据飞轮），兼顾治理与研发可编码细节。
3. **Brownfield 存量基线与影响面分析**：`baseline_extract.py` 自动扫描 OpenAPI / SQL DDL / Prisma / TS Interface / 路由与 `data-uc` 生成存量基线，`spec_diff.py` 精确算出影响半径与 `LIGHT / STANDARD / HEAVY` 变更定级。
4. **独立 6 角色评审团 + 可执行攻击测试**：Stage 3 先由 Breaker / Bypasser / Arch 与按需的 `ai-eval-reviewer`、`compliance-reviewer` 实审规格与契约并生成 Pytest；Stage 4.5 再由 `ux-reviewer` 实审原型并生成 Playwright 攻击测试（Stage 5 统一实跑）。
5. **28 份行业知识库 + 零 Python 依赖核心引擎**：覆盖 24 类活跃领域（15 份深度建模库 + 13 份行业避坑与 C 端护栏卡）及 45 条红线断言；内置 `yaml_lite.py`，核心校验与编译脚本仅需系统 Python 3 即可运行。

---

## 📚 完整文档

- **[10 分钟最小可复现案例（`examples/refund-quickstart/`）](./examples/refund-quickstart/README.md)**：电商退款逆分账脱敏输入、草稿漏洞检出、编译与改需求联动示例。
- **[产品经理使用手册 (`docs/USER-GUIDE.md`)](./docs/USER-GUIDE.md)**：全平台安装、15 个核心能力对照、Quick/Lite/Standard/Deep/AI 实战对话模板、增量验收与 28 份行业库速查。
- **[五层架构与团队扩展指南 (`docs/ARCHITECTURE.md`)](./docs/ARCHITECTURE.md)**：Spec-IR 编译器、15 Skills / 13 Commands 双轨架构、三 Hooks 与跨平台 Node 启动器、16 组共享镜像与二次扩展指南。
- **[PM-OS 公共协议 (`docs/COMMON-PROTOCOLS.md`)](./docs/COMMON-PROTOCOLS.md)**：四档自适应分流、多需求工作区、单代理分级交付与白底四级上下文注释统一协议。
- **[GitHub 互补开源插件与 MCP 清单 (`ecosystem/github-plugins.md`)](./ecosystem/github-plugins.md)**：如何叠加社区工具与 MCP。

<details>
<summary>📁 查看仓库目录结构</summary>

```text
pm-os/
├── plugin.json / hooks.json / mcp_config.json   # Antigravity 原生插件配置（4 层原生）
├── .claude-plugin/ + .mcp.json + hooks/         # Claude Code 原生五层插件配置
├── commands/                                    # Layer 1: 13 个快捷命令（含 /pm-learn、/pm-launch 等）
├── agents/                                      # Layer 2: 6 个独立只读专业评审 Subagent（4 常驻 + 2 按需）
├── skills/                                      # Layer 3: 15 个工程级 Skill + 零依赖核心引擎脚本
├── examples/refund-quickstart/                  # 10 分钟可复现最小脱敏案例（v0 漏洞 / v1 修复 / v2 变更）
├── showcase/                                    # GitHub Pages 在线成品展厅（B2B SCRM 完整案例 PRD / 原型 / 契约）
├── assets/showcase/                             # README 展示用高清成品截图
├── scripts/                                     # build_showcase.py / pm_os_update.py / pitfall_engine.py
├── docs/                                        # 产品经理使用手册与五层架构指南
├── rules/AGENTS.md                              # 跨平台核心协作规则
├── install.sh / install.ps1                     # macOS/Linux/Windows 零依赖一键安装脚本
└── ecosystem/                                   # GitHub 互补开源插件清单与 MCP 示例
```

</details>

## License & 说明

- 本项目内置的行业领域知识均为**通用业务建模抽象与实践总结**，不代表任何特定厂商或平台的官方文档。
- 开源协议：[MIT](./LICENSE)
