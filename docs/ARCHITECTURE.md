# PM-OS 3.8.0 体系架构与团队扩展指南

## 业务结果校验

由 pm-prd/scripts/outcome_checks.py 定义业务结果规则。spec_to_prd 编译到测试清单，build_handoff 从 Spec 独立重建必测项。验收记录绑定原型与报告指纹，结构化执行日志另由证据锁保护。复用基线要通过当前规则。页面选择器由各项目提供，核心校验器只消费声明式数据。按实际步骤声明 operation（read、write、quantity、approval、config 或 agent）、high_risk 和 cross_object。量化写入须给 effect_sample 和整数 effect_deltas，审批和代理执行须给 expected_state。

HTML 和 React 载入编译产物后，操作成功并读回数据时调用 `window.dispatchEvent(new CustomEvent("pm-os:impact", {detail: {uc, before, after}}))`。uc 为用例 ID，快照只传当前角色可见的整数，用 impact_labels 注明名称和单位。缺数据不填样例。切换用户、对象或授权范围时调用 `window.dispatchEvent(new Event("pm-os:scope-change"))` 清除旧值。


> 本文档面向技术型产品经理、研发负责人与效能工程师，说明 PM-OS 3.8 的 **Spec-IR 确定性编译引擎**、**五层业务闭环与四级上下文需求注释**、**双端壳内外隔离原型底座**、**五层插件架构**以及**二次定制扩展规范**。

---

## 一、架构演进：从“提示词文档流”到“Spec-IR 确定性工程引擎”

纯靠大模型自由发挥写 PRD 存在 4 个顽疾：水词泛滥、状态机死锁/孤岛与上下游闭环断裂肉眼难查、文档与原型/接口契约脱节、存量改版靠猜影响面。PM-OS 3.8 通过 7 项核心架构升级解决这些问题：

1. **单一事实源（Spec-IR `*.spec.yaml`）+ 五层闭环校验 + 源指纹同源**：`spec_to_prd.py` 编译前自动调用 `spec_lint.py` 拦截 P0 错误（含 `FLOW-CLOSURE-01/02` 业务流程断链、孤岛页与主数据归档/删除下游承接检查），并为 Markdown PRD、OpenAPI、TS（含 `GENERATED_FUNCTION_TREE`、`GENERATED_BUSINESS_FLOWS`）与 QA 用例注入源 Spec SHA256 指纹。
2. **先访谈、后定制（P0 个性化 > P1 行业护栏 > P2 标杆参考）+ 场景化纯中文 SVG 视图**：Stage 0 先以选择题（自动附带「其他」自由输入）确认场景痛点与定制模式，`diagram_svg.py` 确定性输出 **7 类基础视图（`DIAG-00..06`）+ 按 `business_flows` 动态拆分的独立场景泳道图（`FLOW-*`）**，`DIAG-00` 核心业务闭环流程图排第一，带判断菱形与异常分支；HTML PRD 按「业务场景流程 + 结构与数据图」分组离线直显。
3. **双端壳内外隔离原型底座 + 白底四级上下文「需求注释」**：B 端复用 `prototype-shell.html`（顶栏洁净无全局搜索、居中 Modal 与右侧注释并排不遮挡），C 端复用 `mobile-shell.html`（手机壳内 100% 纯净业务界面，严禁混入蓝图/重置数据/拍板风险；壳外顶栏平铺「功能树 / 流程图 / 需求注释 / 更多」，壳外左侧默认提供可折叠「功能树 / 页面地图」，点击「流程图」在壳外全宽缩放画布查看）；「需求注释」抽屉（B 端 / C 端 / React `PrdDrawer.tsx`）统一采用白底文档头与平铺纵滑 ①~⑥ 四级上下文排版（`queryRules` 映射为纯中文标签，零英文键泄露），空项自动隐藏不写 `—`；视觉精修优先调用可选增强 `ui-ux-pro-max`，未安装时自动回退内置 `ux-standards.yml` Design Token。
4. **Brownfield 存量逆向与结构化 Diff**：`baseline_extract.py` 自动扫描 OpenAPI/SQL/Prisma/TS/路由/`data-uc` 生成 `baseline.spec.yaml`，`spec_diff.py` 精确输出影响半径与 `LIGHT/STANDARD/HEAVY` 定级。
5. **Stage 3 Spec/契约红队 + Stage 4.5 UX 体验评审（4 常驻 + 2 按需）+ 路由级攻击测试**：Stage 3 以 `*.spec.yaml`、PRD 与 Stage 2 轻量 `openapi.yaml` 草案做红队并先生成 Pytest 至 `docs/03-redteam/`；Stage 4 原型和 UX 蓝图落盘后，Stage 4.5 再拉起 `ux-reviewer` 实审真实页面。`gen_attack_tests.py` 自动先跳转 `[data-nav-id]` 目标页再执行 Playwright 连击/幂等攻击（Stage 4 原型后生成、Stage 5 统一实跑）。
6. **三 Hooks 质量护栏 + 长久记忆 + 安全避坑 + 安全自升级**：`hooks/prd_guard.py` 写入自动校验并加载 `scripts/pitfall_engine.py`（默认项目级 `PITFALLS.yml` P1，写全局/P0 须用户显式确认）；`scripts/pm_os_update.py` 采用 `_safe_extract_tar`（防路径穿越/链接攻击）、支持 `--tag`/`--sha256` 校验、覆盖前自动备份与 `--rollback` 回滚；`hooks/memory_sync.py` 与 `hooks/update_check.py` 维持 24h 非阻塞同步。
7. **需求体检留痕 + 范围锁加固 + Quick 出口 + 多格式学习诊断**：`meta.accepted_risks` 双端标注风险；`change_scope_guard.py` 过滤 `.env`/密钥文件、对丢失 `data-uc` 与越界改动只读报告并返回非零、提供 `rollback --dry-run` 与 `prune` 清理；`build_handoff.py` 支持 `--strict` 非零阻断与 `--quick-prd` 无 Spec Quick 档出口；`doc_ingest.py` 零依赖解析多格式旧资料并产出 5 板块诊断报告。

---

## 二、五层架构全景图

```mermaid
flowchart TD
    User["产品经理自然语言 / 斜杠命令"] --> L1["Layer 1: Commands (Claude Code 原生 13 命令)<br/>/pm-run (指向 pm-workflow) + 12 个单点快捷入口 (/pm-launch 等)"]
    User --> L3["Layer 3: Skills (全平台 15 个工程级技能 · pm-workflow 领衔)<br/>Spec-IR 同源引擎 / 变更范围锁 / 多格式学习 / 发布复盘 (pm-launch) / 28行业库 / 双端原型底座"]
    L1 --> L3
    L1 --> L2["Layer 2: Subagents (6个只读专家评审官: 4常驻+2按需)<br/>Breaker / Bypasser / Arch / UX + AI Eval / Compliance 隔离审查"]
    L3 --> L4["Layer 4: Hooks (三护栏与自动避坑同步)<br/>prd_guard.py (动态加载全局避坑) + memory_sync.py + update_check.py"]
    L3 --> L5["Layer 5: MCP (浏览器与文档外挂)<br/>Playwright MCP 真点击测原型 + Context7 MCP 查框架文档"]
```

---

## 三、全平台能力兼容与自动升级矩阵

同一份仓库无需分支或魔改，不同 AI IDE 按原生协议自动消费对应层级，并支持跟随作者发布自动同步：

| 平台 | Layer 1 Commands | Layer 2 Subagents | Layer 3 Skills + 11 大引擎 | Layer 4 Hooks | Layer 5 MCP | 自动升级方式 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Claude Code**（插件安装） | ✅ 原生 `.claude-plugin` | ✅ 原生 6 只读代理 | ✅ 原生 | ✅ `hooks/hooks.json` | ✅ `.mcp.json` | `/plugin` Marketplace **Auto-update** + `update_check.py` |
| **Google Antigravity**（插件安装） | ⚡ 中文对话直达 `pm-workflow` | ✅ 原生 `agents/` | ✅ 原生 `skills/` + `rules/` | ✅ 根级 `hooks.json` | ✅ `mcp_config.json` | `install.sh --auto-update` 或中文说“开启 pm-os 自动升级” |
| **OpenAI Codex** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步或子代理 | ✅ 原生 `.agents/skills` | ⚡ 手动 `/pm-upgrade` | ⚡ 按需配置 | `pm_os_update.py --apply` / `install.sh` |
| **Cursor / Windsurf** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ 原生 Skills | ⚡ 手动 `/pm-upgrade` | ⚡ `ecosystem/mcp.example.json` | `pm_os_update.py --apply` / `install.sh` |
| **Trae / CodeBuddy / WorkBuddy / Qoder** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ `install.sh` 一键同步 | ⚡ 手动 `/pm-upgrade` | ⚡ `ecosystem/mcp.example.json` | `pm_os_update.py --apply` / `install.sh` |

---

## 四、核心引擎与自动化回归（`.github/workflows/validate.yml`）

### 11 大零依赖 Python 引擎清单
1. `skills/pm-prd/scripts/domain_match.py`：28 份行业知识库（24 类活跃领域）关键词检索（支持 JSON 输出）。
2. `skills/pm-prd/scripts/spec_lint.py`：图论死锁/孤岛、正逆事件对称、二维矩阵、45 条行业/AI/强监管红线断言（完整覆盖 24 类活跃领域），以及 `--prototype-dir` 下的 `data-uc` 覆盖率、`PROTO-PRD-01`、`PROTO-FILE-01`、`PROTO-SYS-01`、`PROTO-LANG-01`（纯中文无技术黑话）、`PROTO-FILTER-01`（查询/重置/分页）与 `PROTO-DIAGRAM-01`（纯 SVG 直显）门禁检查。
3. `skills/pm-prd/scripts/spec_to_prd.py` & `diagram_svg.py`：一键编译纯中文业务化 Markdown PRD（含 7 类基础图与独立场景泳道 `.svg` 直显、折叠 Mermaid 源码）、离线内联 HTML PRD、OpenAPI 3.0.3、TypeScript Guard 与 QA 测试集 JSON。
4. `skills/pm-change/scripts/baseline_extract.py`：存量代码/OpenAPI/SQL/Prisma/TS/`data-uc` 自动提取为 `baseline.spec.yaml`。
5. `skills/pm-change/scripts/spec_diff.py`：结构化 Spec Diff、自动定级与 OpenSpec Delta 生成。
6. `skills/pm-redteam/scripts/gen_attack_tests.py`：基于 Spec 自动推导非法状态跳转对、幂等键与越权契约，先切换 `[data-nav-id]` 目标页再编译 Playwright 与 Pytest 攻击套件。
7. `skills/pm-handoff/scripts/render_prd.py`：零依赖单文件交互式 HTML PRD 渲染器（目录/全文检索/纯中文 SVG 图库离线直显/SVG XSS 安全净化/深浅色与打印 PDF）。
8. `skills/pm-handoff/scripts/build_handoff.py`：从 Spec-IR 自动核查交付物齐套性、`目录洁净`（拦截临时脚本与空 `backend/` 目录）并编译《研发与测试交接说明》。
9. `scripts/pm_os_update.py`：零依赖 GitHub 版本比对与跨端自升级引擎（同步更新 Antigravity 插件、Claude Code Marketplace/Cache、`installed_plugins.json` 与 8 类 IDE Skills 目录；自动清理旧 `pm-run`，且检测到 Antigravity 原生插件时默认跳过 `~/.agents/skills/` 双写去重，支持 `--force-agents`）。
10. `scripts/pitfall_engine.py`：自动避坑指南引擎，管理全局 `~/.pm-os/pitfalls.yml` 与项目 `PITFALLS.yml`，支持去重强化、阶段摘要注入与动态正则/文本门禁扫描。
11. `skills/pm-change/scripts/change_scope_guard.py` & `skills/pm-domain-learn/scripts/doc_ingest.py`：改前快照与白名单防误伤校验（含指定文件恢复与 Spec/PRD/TS 同源校验）；零依赖解析 Word/Excel/PPT/XMind/PDF 并生成 5 板块《资料学习与缺陷诊断报告》。

### CI 质量防线与发版同步铁律
- 每次提交自动执行：`bash -n install.sh`、真实临时目录安装卸载验证、PowerShell AST 语法校验、全仓 YAML 严格解析（含无 PyYAML 零依赖测试）、JSON 清单与共享文件（含 `react-kit/` 全组件）SHA256 一致性校验、13 Commands + 6 只读 Agent + 15 Skills 引用完整性校验、文档版本/计数一致性校验（`VERSION`、`README.md`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`），以及全部核心引擎与 3 个 Hooks 回归测试。
- **每次发版升级同步清单**：改动功能或升级版本时，必须同步更新 `VERSION`、`plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`、`README.md` 与 `.github/workflows/validate.yml`，推送后再同步更新本机插件与 IDE 目录。
- 轻量宿主分级交付：Cursor / Windsurf / Codex / Trae / CodeBuddy / WorkBuddy / Qoder 等无 Subagent 隔离环境可使用 `build_handoff.py --strict --mode single-agent`，保留全部确定性门禁并在文档顶部显式标注单代理自检模式。详见 [`COMMON-PROTOCOLS.md`](./COMMON-PROTOCOLS.md)。
- 跨平台辅助与展厅流水线：`hooks/run_hook.mjs` 提供跨平台 Node Python 启动器（防止 WindowsApps 空壳解释器与 TTY 阻塞）；`scripts/build_showcase.py` 同源编译 B2B SCRM 在线成品展厅，由 `.github/workflows/pages.yml` 自动部署至 GitHub Pages。

---

## 五、团队二次定制与扩展指南

1. **新增行业知识库**：参照 `skills/pm-prd/references/domains/_TEMPLATE.yml` 新增 `.yml`，在 `DOMAIN-REGISTRY.yml` 注册，并运行 `domain_match.py` 验证命中。
2. **新增可执行行业红线**：在 `skills/pm-prd/references/domain-assertions.yml` 追加规则，立即被 `spec_lint.py` 与 `hooks/prd_guard.py` 自动执行。
3. **修改后同步本机环境**：运行 `python3 scripts/sync_shared.py` 同步 **16 组**跨技能共享文件，再用 `python3 scripts/pm_os_update.py --from-local`（或 `bash install.sh --all`，可选加 `--auto-update`）一键同步更新本机 Antigravity 插件、Claude Code 与各 IDE 技能目录。

---

## 3.8.0 验收与变更追踪

`business_checks.py` 从用例、页面、权限、联动和计算规则建立关联。`spec_lint.py` 负责结构、冲突与数值样例校验。`spec_diff.py` 同时查新旧引用，未能定位的高风险变更保留人工复核。`spec_to_prd.py` 向测试清单写入关联约束，显式配置的浏览器场景逐条编译为独立必测项。

`gen_attack_tests.py` 用 Playwright 运行声明式步骤，记录场景编号、规格指纹、页面入口指纹和实际断言结果。`build_handoff.py` 检查本轮报告、原型、用例、证据和复用来源。单文件原型还要匹配浏览器加载的 HTML 字节。证据定稿后由 `evidence.lock.json` 检测变更。文件核验无法认证人工记录的来源，也无法证明后端已实现相同约束。

## 六、v3.8.0 核心工程契约与确定性校验机制

### 1. 四档自适应、风险分流与分级交付
- **`route_task.py` 与 `quick_risk` 共享判定**：任务入口、Quick 卡与 Quick 规格共用 `quick_risk`；仅评审已有材料时不自动启动实施。`Quick` 仅限 ≤3 人日低风险单点展示改动（支持同一否定分句识别）；`Lite` 适用于 ≤3 人日无高风险中小迭代（允许省略复杂 `business_flows`，仍强查实体/用例/规则与状态机死锁）；`Standard` 与 `Deep` 强制完整 Spec-IR 与严格交接。
- **跨平台 `--mode` 分级交付**：默认 `multi-agent` 强验 4 常驻 + 2 按需独立只读评审回传（单点记于 `review.json/acceptance.json` 的 `members`）；Cursor / Windsurf / Codex / Trae / CodeBuddy / WorkBuddy / Qoder 等轻量宿主支持 `build_handoff.py --strict --mode single-agent`，保留全部确定性门禁并在文档顶部显式标注单代理自检模式。

### 2. 多需求工作区隔离与存量防误伤锁
- **多需求工作区 `feature_root`**：`spec_to_prd.py` 与 `build_handoff.py` 共用以 `pm-os-features/<meta.id>/<meta.version>/` 为单需求根目录，编译完成后保存源规格副本，交接时按字节核对原始规格；`build_handoff.py --resume` 从当期工作区只读推导进度。
- **范围锁与 `SYNC-DRIFT`**：`change_scope_guard.py verify` 为纯只读操作（旧参数 `--auto-restore-stray` 已停用），越界返回非零并支持检测 `pm-os-features/<id>/<ver>/` 内的 `SYNC-DRIFT`；恢复操作须显式指定快照 ID 与相对路径，先创建恢复前快照并保留新增文件。

### 3. 需求追溯、场景泳道与离线安全
- **需求追溯**：`meta.requirements[].uc_refs` 关联用例，页面从 `ui_target` 推导，测试 JSON 通过 `requirement_ids` 反查需求；交接按 `case_id` 合并本轮测试编号、浏览器验收结论与独立证据路径，排除项按页面 ID 匹配。
- **流程闭环与 SVG 安全净化**：`spec_lint.py` 正向检查可达性、反向检查出口，并阻断判断节点缺项、条件重复、无条件旁路及同状态同触发同条件目标冲突；`render_prd.py` 内置 `_sanitize_svg()` 拦截 `<animate>` / `<set>` / `javascript:` / `data:image/svg+xml` / `@import` 等 XSS 与外链向量；`prototype-shell.html` 内置完整离线 Tailwind 工具类，后端模板 `/api/reset` 默认关闭（403）并采用常量时间口令比较。

### 4. 严格交接与 `evidence.lock.json` 增量复用
- **严格交接判定（`build_handoff.py --strict`）**：规格指纹取文件 SHA256 前 12 位；红队记录绑定规格与报告，验收记录另绑定原型前端源码；`--template redteam` / `--template demo` 仅向标准输出写待填 JSON，报告独立结论行、JSON 状态与未关闭 P0 数必须一致，接口契约按同版本编译器完整比对。正式件仅在严格通过时写入，复验失败则归档旧正式件至同级 `history/`。
- **证据锁定与增量验收**：首次严格交接在 `docs/05-demo/evidence.lock.json` 独占创建当期验收记录与每条实测证据的 SHA-256 清单；后续交接与历史复用均比对内容，不给历史记录补填指纹。仅比较同一需求下显式指定的全量基线——忽略版本号与异常提示后规格一致、原型仅剔除可逐字重建的编译载荷且 `case_id` 测试定义完全相同时，才允许复用未变分支。

本地完整回归入口：

```bash
python3 scripts/sync_shared.py --check
python3 tests/run_regression.py
python3 -m unittest discover -s tests -p "test_release_*.py"
```
