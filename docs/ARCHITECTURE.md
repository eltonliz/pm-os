# PM-OS 3.0 体系架构与团队扩展指南

> 本文档面向技术型产品经理、研发负责人与效能工程师，说明 PM-OS 3.0 的 **Spec-IR 确定性编译引擎**、**五层插件架构**、**跨 AI IDE 适配机制**以及**二次定制扩展规范**。

---

## 一、架构演进：从“提示词文档流”到“Spec-IR 确定性工程引擎”

纯靠大模型自由发挥写 PRD 存在 4 个顽疾：水词泛滥、状态机死锁/孤岛肉眼难查、文档与原型/接口契约脱节、存量改版靠猜影响面。PM-OS 3.0 通过 5 项架构升级解决这些问题：

1. **单一事实源（Spec-IR `*.spec.yaml`）+ 确定性编译**：先建结构化规格，再通过 `spec_lint.py` 做图论 BFS 孤岛/死锁校验、中间态超时校验、二维决策矩阵完整性校验与 19 条行业/AI/强监管红线断言，通过后由 `spec_to_prd.py` 一次性编译 Markdown PRD、HTML PRD、OpenAPI 3.0.3、TypeScript 状态机 Guard 与测试用例 JSON。
2. **零第三方依赖（`yaml_lite.py`）**：全仓所有 Python 引擎内置纯标准库 YAML 解析/序列化器 `skills/pm-prd/scripts/yaml_lite.py`，在无 PyYAML 的 macOS/Linux/Windows 默认 Python 3 环境下开箱即跑。
3. **Brownfield 存量逆向与结构化 Diff**：`baseline_extract.py` 自动扫描 OpenAPI/SQL/Prisma/TS/路由/`data-uc` 生成 `baseline.spec.yaml`，`spec_diff.py` 精确输出影响半径与 `LIGHT/STANDARD/HEAVY` 定级。
4. **6 角色只读隔离评审（4 常驻 + 2 按需）+ 可执行攻击测试**：6 个严格只读 Subagent（`tools: Read, Grep, Glob`）按攻防与合规剧本输出 5 要素漏洞，并由 `gen_attack_tests.py` 编译 Playwright E2E 与 Pytest 攻防测试去真打原型。
5. **双端质量护栏 + 长久记忆自动快照 Hook**：`hooks/prd_guard.py` 在写入 PRD/`*.spec.yaml` 时自动检查占位符、Mermaid 围栏并调用 `spec_lint.py`；`hooks/memory_sync.py` 在会话暂停/退出时自动将变更产物按日期追加写入 `docs/99-memory/daily/YYYY-MM-DD.md`。

---

## 二、五层架构全景图

```mermaid
flowchart TD
    User["产品经理自然语言 / 斜杠命令"] --> L1["Layer 1: Commands (9个快捷入口)<br/>/pm-run 总控 + 8个单点命令"]
    L1 --> L3["Layer 3: Skills (12个工程级技能)<br/>Spec-IR 引擎 / Brownfield Diff / 27份行业库 / React+Vue 套件"]
    L1 --> L2["Layer 2: Subagents (6个只读专家评审官: 4常驻+2按需)<br/>Breaker / Bypasser / Arch / UX + AI Eval / Compliance 隔离审查"]
    L3 --> L4["Layer 4: Hooks (双端自动护栏与记忆同步)<br/>prd_guard.py 质量校验 + memory_sync.py 退出/按日自动快照"]
    L3 --> L5["Layer 5: MCP (浏览器与文档外挂)<br/>Playwright MCP 真点击测原型 + Context7 MCP 查框架文档"]
```

---

## 三、全平台能力兼容矩阵

同一份仓库无需分支或魔改，不同 AI IDE 按原生协议自动消费对应层级：

| 平台 | Layer 1 Commands | Layer 2 Subagents | Layer 3 Skills + 8 大引擎 | Layer 4 Hooks | Layer 5 MCP |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Claude Code**（插件安装） | ✅ 原生 `.claude-plugin` | ✅ 原生 6 只读代理 | ✅ 原生 | ✅ `hooks/hooks.json` | ✅ `.mcp.json` |
| **Google Antigravity**（插件安装） | ✅ 通过 `pm-workflow` | ✅ 原生 `agents/` | ✅ 原生 `skills/` + `rules/` | ✅ 根级 `hooks.json` | ✅ `mcp_config.json` |
| **OpenAI Codex** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步或子代理 | ✅ 原生 `.agents/skills` | — | ⚡ 按需配置 |
| **Cursor / Windsurf** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ 原生 Skills | — | ⚡ 参考 `ecosystem/mcp.example.json` |
| **Trae / CodeBuddy / Qoder** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ `install.sh` 一键同步 | — | ⚡ 参考 `ecosystem/mcp.example.json` |

---

## 四、核心引擎与自动化回归（`.github/workflows/validate.yml`）

### 8 大零依赖 Python 引擎清单
1. `skills/pm-prd/scripts/domain_match.py`：27 份行业知识库（23 类活跃领域）关键词检索（支持 JSON 输出）。
2. `skills/pm-prd/scripts/spec_lint.py`：图论死锁/孤岛、正逆事件对称、二维矩阵、19 条行业/AI/强监管红线断言及 `--prototype-dir` `data-uc` 覆盖率检查。
3. `skills/pm-prd/scripts/spec_to_prd.py`：一键编译 Markdown PRD、HTML PRD、OpenAPI 3.0.3、TypeScript Guard 与 QA 测试集 JSON。
4. `skills/pm-change/scripts/baseline_extract.py`：存量代码/OpenAPI/SQL/Prisma/TS/`data-uc` 自动提取为 `baseline.spec.yaml`。
5. `skills/pm-change/scripts/spec_diff.py`：结构化 Spec Diff、自动定级与 OpenSpec Delta 生成。
6. `skills/pm-redteam/scripts/gen_attack_tests.py`：基于 Spec 自动推导非法状态跳转对、幂等键与越权契约，编译 Playwright 与 Pytest 攻击套件。
7. `skills/pm-handoff/scripts/render_prd.py`：零依赖单文件交互式 HTML PRD 渲染器（目录/全文检索/Mermaid 深浅色渲染/打印 PDF）。
8. `skills/pm-handoff/scripts/build_handoff.py`：从 Spec-IR 自动核查交付物齐套性并编译《研发与测试交接说明》。

### CI 质量防线
每次提交自动执行：`bash -n install.sh`、真实临时目录安装卸载验证、PowerShell AST 语法校验、全仓 YAML 严格解析（含无 PyYAML 零依赖测试）、JSON 清单与共享文件 SHA256 一致性校验、6 只读 Agent（4 常驻 + 2 按需）与 12 Skill 引用完整性校验，以及全部 8 大引擎 + `hooks/prd_guard.py` + `hooks/memory_sync.py` 回归测试。

---

## 五、团队二次定制与扩展指南

1. **新增行业知识库**：参照 `skills/pm-prd/references/domains/_TEMPLATE.yml` 新增 `.yml`，在 `DOMAIN-REGISTRY.yml` 注册，并运行 `domain_match.py` 验证命中。
2. **新增可执行行业红线**：在 `skills/pm-prd/references/domain-assertions.yml` 追加规则，立即被 `spec_lint.py` 与 `hooks/prd_guard.py` 自动执行。
3. **修改后同步本机环境**：在仓库根目录执行 `bash install.sh`。
