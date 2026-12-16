# PM-OS 3.3 体系架构与团队扩展指南

> 本文档面向技术型产品经理、研发负责人与效能工程师，说明 PM-OS 3.3 的 **Spec-IR 确定性编译引擎**、**自动避坑与变更控盘锁**、**五层插件架构**以及**二次定制扩展规范**。

---

## 一、架构演进：从“提示词文档流”到“Spec-IR 确定性工程引擎”

纯靠大模型自由发挥写 PRD 存在 4 个顽疾：水词泛滥、状态机死锁/孤岛肉眼难查、文档与原型/接口契约脱节、存量改版靠猜影响面。PM-OS 3.3 通过 7 项核心架构升级解决这些问题：

1. **单一事实源（Spec-IR `*.spec.yaml`）+ 纯中文业务化编译 + 6 类矢量 SVG 直显**：先建结构化规格，再通过 `spec_lint.py` 做图论 BFS 孤岛/死锁校验、中间态超时校验、二维决策矩阵完整性校验、`PROTO-FILE-01`/`PROTO-SYS-01`/`PROTO-PRD-01`/`PROTO-LANG-01`/`PROTO-FILTER-01`/`PROTO-DIAGRAM-01` 原型工程门禁与 19 条行业/AI/强监管红线断言；通过后由 `spec_to_prd.py` + `diagram_svg.py` 确定性生成 **6 类独立纯中文 `.svg` 矢量图**（功能树、跨角色泳道流程图、核心业务交互时序图、系统数据流架构图、核心实体 ER 图、状态机流转图），以 `![图名](./diagrams/*.svg)` 直接内嵌进 Markdown PRD（折叠 Mermaid 源码，在所有 AI 工具中秒开不乱码），并将技术错误码与配置键分离至底部研发附录。
2. **先访谈、后定制（P0 个性化 > P1 行业护栏 > P2 标杆参考）**：Stage 0 先以选择题（自动附带「其他」自由输入）确认场景痛点、核心玩法与定制模式，默认联动 `diagram-design` / `diagram_svg.py` 输出 6 类矢量图并用 `ui-ux-pro-max` 冻结页面总账。
3. **离线可点单文件双栈原型 + 企业级复用套件**：`html-starter` 单文件 HTML 与 `react-starter`（`tsc + vite + inline-dist.mjs` 自动内联 JS/CSS 资源，双击 `dist/index.html` `file://` 零 CORS 报错打开）统一内置纯中文 **`PrdDrawer`**（前置条件 / 后置结果 / 下一步去哪 / 异常与解决方案 / 导出文档）、**`BlueprintGalleryPage`**（6 类矢量图可视化切换与缩放）、**`FilterBar`**（关键词+多维筛选+查询+重置）、**`PaginationBar`**（标准分页）与 **`MobilePhoneFrame`**（H5/小程序 390px 真机壳+底部导航），禁用顶栏常驻调试下拉窗与界面英文技术黑话泄露。
4. **Brownfield 存量逆向与结构化 Diff**：`baseline_extract.py` 自动扫描 OpenAPI/SQL/Prisma/TS/路由/`data-uc` 生成 `baseline.spec.yaml`，`spec_diff.py` 精确输出影响半径与 `LIGHT/STANDARD/HEAVY` 定级。
5. **6 角色只读隔离评审（4 常驻 + 2 按需）+ 路由级攻击测试**：6 个严格只读 Subagent（`tools: Read, Grep, Glob`）输出 5 要素漏洞，`gen_attack_tests.py` 自动先跳转 `[data-nav-id]` 目标页再执行 Playwright 连击/幂等攻击与 Pytest 越权契约测试（默认输出至 `docs/03-redteam/`，避免污染原型目录）。
6. **三 Hooks 质量护栏 + 长久记忆 + 自动避坑 + 跨端 24h 自动升级**：`hooks/prd_guard.py` 写入自动校验并动态加载 `scripts/pitfall_engine.py`（全局 `~/.pm-os/pitfalls.yml` + 项目 `PITFALLS.yml`）执行事前注入与事后正则拦截；`hooks/memory_sync.py` 会话退出按日快照；`hooks/update_check.py` 24h 静默检测 GitHub `VERSION`。
7. **需求体检留痕 + 外科手术范围锁 + 多格式旧资料诊断**：`meta.accepted_risks` 在 PRD 与原型 `PrdDrawer` 双端标注已知风险与建议；`change_scope_guard.py` 在改版前保存快照并在改后锁死白名单防误伤无关页面（支持一键回退）；`doc_ingest.py` 零依赖解析 Word/Excel/PPT/XMind/HTML/代码并输出 5 板块《资料学习与缺陷诊断报告》。

---

## 二、五层架构全景图

```mermaid
flowchart TD
    User["产品经理自然语言 / 斜杠命令"] --> L1["Layer 1: Commands (12个快捷入口)<br/>/pm-run 总控 · /pm-learn 学习诊断 · /pm-pitfalls 避坑 · /pm-upgrade + 8命令"]
    L1 --> L3["Layer 3: Skills (15个工程级技能)<br/>Spec-IR 同源引擎 / 变更范围锁 / 多格式学习 / 27行业库 / 离线单文件原型套件"]
    L1 --> L2["Layer 2: Subagents (6个只读专家评审官: 4常驻+2按需)<br/>Breaker / Bypasser / Arch / UX + AI Eval / Compliance 隔离审查"]
    L3 --> L4["Layer 4: Hooks (三护栏与自动避坑同步)<br/>prd_guard.py (动态加载全局避坑) + memory_sync.py + update_check.py"]
    L3 --> L5["Layer 5: MCP (浏览器与文档外挂)<br/>Playwright MCP 真点击测原型 + Context7 MCP 查框架文档"]
```

---

## 三、全平台能力兼容与自动升级矩阵

同一份仓库无需分支或魔改，不同 AI IDE 按原生协议自动消费对应层级，并支持跟随作者发布自动同步：

| 平台 | Layer 1 Commands | Layer 2 Subagents | Layer 3 Skills + 9 大引擎 | Layer 4 Hooks | Layer 5 MCP | 自动升级方式 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Claude Code**（插件安装） | ✅ 原生 `.claude-plugin` | ✅ 原生 6 只读代理 | ✅ 原生 | ✅ `hooks/hooks.json` | ✅ `.mcp.json` | `/plugin` Marketplace **Auto-update** + `update_check.py` |
| **Google Antigravity**（插件安装） | ✅ 通过 `pm-run` / `pm-workflow` | ✅ 原生 `agents/` | ✅ 原生 `skills/` + `rules/` | ✅ 根级 `hooks.json` | ✅ `mcp_config.json` | `install.sh --auto-update` 或 `/pm-upgrade --enable-auto` |
| **OpenAI Codex** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步或子代理 | ✅ 原生 `.agents/skills` | ⚡ 手动 `/pm-upgrade` | ⚡ 按需配置 | `pm_os_update.py --apply` / `install.sh` |
| **Cursor / Windsurf** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ 原生 Skills | ⚡ 手动 `/pm-upgrade` | ⚡ `ecosystem/mcp.example.json` | `pm_os_update.py --apply` / `install.sh` |
| **Trae / CodeBuddy / Qoder** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ `install.sh` 一键同步 | ⚡ 手动 `/pm-upgrade` | ⚡ `ecosystem/mcp.example.json` | `pm_os_update.py --apply` / `install.sh` |

---

## 四、核心引擎与自动化回归（`.github/workflows/validate.yml`）

### 11 大零依赖 Python 引擎清单
1. `skills/pm-prd/scripts/domain_match.py`：27 份行业知识库（23 类活跃领域）关键词检索（支持 JSON 输出）。
2. `skills/pm-prd/scripts/spec_lint.py`：图论死锁/孤岛、正逆事件对称、二维矩阵、19 条行业/AI/强监管红线断言，以及 `--prototype-dir` 下的 `data-uc` 覆盖率、`PROTO-PRD-01`、`PROTO-FILE-01`、`PROTO-SYS-01`、`PROTO-LANG-01`（纯中文无技术黑话）、`PROTO-FILTER-01`（查询/重置/分页）与 `PROTO-DIAGRAM-01`（纯 SVG 直显）门禁检查。
3. `skills/pm-prd/scripts/spec_to_prd.py` & `diagram_svg.py`：一键编译纯中文业务化 Markdown PRD（含 6 类独立 `.svg` 直显与折叠 Mermaid 源码）、离线内联 HTML PRD、OpenAPI 3.0.3、TypeScript Guard 与 QA 测试集 JSON。
4. `skills/pm-change/scripts/baseline_extract.py`：存量代码/OpenAPI/SQL/Prisma/TS/`data-uc` 自动提取为 `baseline.spec.yaml`。
5. `skills/pm-change/scripts/spec_diff.py`：结构化 Spec Diff、自动定级与 OpenSpec Delta 生成。
6. `skills/pm-redteam/scripts/gen_attack_tests.py`：基于 Spec 自动推导非法状态跳转对、幂等键与越权契约，先切换 `[data-nav-id]` 目标页再编译 Playwright 与 Pytest 攻击套件。
7. `skills/pm-handoff/scripts/render_prd.py`：零依赖单文件交互式 HTML PRD 渲染器（目录/全文检索/Mermaid 深浅色渲染/打印 PDF）。
8. `skills/pm-handoff/scripts/build_handoff.py`：从 Spec-IR 自动核查交付物齐套性、`目录洁净`（拦截临时脚本与空 `backend/` 目录）并编译《研发与测试交接说明》。
9. `scripts/pm_os_update.py`：零依赖 GitHub 版本比对与跨端自升级引擎（同步更新 Antigravity 插件、Claude Code Marketplace/Cache、`installed_plugins.json` 与 8 类 IDE Skills 目录）。
10. `scripts/pitfall_engine.py`：自动避坑指南引擎，管理全局 `~/.pm-os/pitfalls.yml` 与项目 `PITFALLS.yml`，支持去重强化、阶段摘要注入与动态正则/文本门禁扫描。
11. `skills/pm-change/scripts/change_scope_guard.py` & `skills/pm-domain-learn/scripts/doc_ingest.py`：改前快照与白名单防误伤校验（含一键回滚与 Spec/PRD/TS 同源校验）；零依赖解析 Word/Excel/PPT/XMind/PDF 并生成 5 板块《资料学习与缺陷诊断报告》。

### CI 质量防线与发版同步铁律
- 每次提交自动执行：`bash -n install.sh`、真实临时目录安装卸载验证、PowerShell AST 语法校验、全仓 YAML 严格解析（含无 PyYAML 零依赖测试）、JSON 清单与共享文件（含 `react-kit/` 全组件）SHA256 一致性校验、12 Commands + 6 只读 Agent + 15 Skills 引用完整性校验、文档版本/计数一致性校验（`VERSION`、`README.md`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`），以及全部核心引擎与 3 个 Hooks 回归测试。
- **每次发版升级同步清单**：改动功能或升级版本时，必须同步更新 `VERSION`、`plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`、`README.md` 与 `.github/workflows/validate.yml`，推送后再同步更新本机插件与 IDE 目录。

---

## 五、团队二次定制与扩展指南

1. **新增行业知识库**：参照 `skills/pm-prd/references/domains/_TEMPLATE.yml` 新增 `.yml`，在 `DOMAIN-REGISTRY.yml` 注册，并运行 `domain_match.py` 验证命中。
2. **新增可执行行业红线**：在 `skills/pm-prd/references/domain-assertions.yml` 追加规则，立即被 `spec_lint.py` 与 `hooks/prd_guard.py` 自动执行。
3. **修改后同步本机环境**：运行 `bash install.sh --all`（可选加 `--auto-update`），或执行 `python3 scripts/pm_os_update.py --enable-auto` 开启 24h 自动跟版。
