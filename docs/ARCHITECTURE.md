# PM-OS 3.8.0 体系架构与团队扩展指南

> 本文档面向技术型产品经理、研发负责人与效能工程师，说明 PM-OS 3.8 的 **Spec-IR 确定性编译引擎**、**五层业务闭环与四级上下文需求注释**、**双端壳内外隔离原型底座**、**五层插件架构**以及**二次定制扩展规范**。

---

## 一、架构演进：从“提示词文档流”到“Spec-IR 确定性工程引擎”

纯靠大模型自由发挥写 PRD 存在 4 个顽疾：水词泛滥、状态机死锁/孤岛与上下游闭环断裂肉眼难查、文档与原型/接口契约脱节、存量改版靠猜影响面。PM-OS 3.8 通过 7 项核心架构升级解决这些问题：

1. **单一事实源（Spec-IR `*.spec.yaml`）+ 五层闭环校验 + 源指纹同源**：`spec_to_prd.py` 编译前自动调用 `spec_lint.py` 拦截 P0 错误（含 `FLOW-CLOSURE-01/02` 业务流程断链、孤岛页与主数据归档/删除下游承接检查），并为 Markdown PRD、OpenAPI、TS（含 `GENERATED_FUNCTION_TREE`、`GENERATED_BUSINESS_FLOWS`）与 QA 用例注入源 Spec SHA256 指纹。
2. **先访谈、后定制（P0 个性化 > P1 行业护栏 > P2 标杆参考）+ 7 类矢量图**：Stage 0 先以选择题（自动附带「其他」自由输入）确认场景痛点与定制模式，`diagram_svg.py` 确定性输出 **7 类纯中文 SVG 矢量图**（`DIAG-00` 核心业务闭环流程图排第一，带判断菱形与异常分支；修复泳道图糖葫芦与时序图列错位 Bug）。
3. **双端壳内外隔离原型底座 + 白底四级上下文「需求注释」**：B 端复用 `prototype-shell.html`（顶栏洁净无全局搜索、居中 Modal 与右侧注释并排不遮挡），C 端复用 `mobile-shell.html`（手机壳内 100% 纯净业务界面，严禁混入蓝图/重置数据/拍板风险；壳外顶栏平铺「功能树 / 流程图 / 需求注释 / 更多」，壳外左侧默认提供可折叠「功能树 / 页面地图」，点击「流程图」在壳外全宽缩放画布查看）；「需求注释」抽屉采用白底平铺纵滑 ①~⑥ 四级上下文排版（取消深黑顶栏与横向 Tab），空项自动隐藏不写 `—`，配合 Pass 1 闭环施工 + Pass 2 独立 `ui-ux-pro-max` 视觉精修。
4. **Brownfield 存量逆向与结构化 Diff**：`baseline_extract.py` 自动扫描 OpenAPI/SQL/Prisma/TS/路由/`data-uc` 生成 `baseline.spec.yaml`，`spec_diff.py` 精确输出影响半径与 `LIGHT/STANDARD/HEAVY` 定级。
5. **Stage 3 Spec/契约红队 + Stage 4.5 UX 体验评审（4 常驻 + 2 按需）+ 路由级攻击测试**：Stage 3 以 `*.spec.yaml`、PRD 与 Stage 2 轻量 `openapi.yaml` 草案做红队并先生成 Pytest 至 `docs/03-redteam/`；Stage 4 原型和 UX 蓝图落盘后，Stage 4.5 再拉起 `ux-reviewer` 实审真实页面。`gen_attack_tests.py` 自动先跳转 `[data-nav-id]` 目标页再执行 Playwright 连击/幂等攻击（Stage 4 原型后生成、Stage 5 统一实跑）。
6. **三 Hooks 质量护栏 + 长久记忆 + 安全避坑 + 安全自升级**：`hooks/prd_guard.py` 写入自动校验并加载 `scripts/pitfall_engine.py`（默认项目级 `PITFALLS.yml` P1，写全局/P0 须用户显式确认）；`scripts/pm_os_update.py` 采用 `_safe_extract_tar`（防路径穿越/链接攻击）、支持 `--tag`/`--sha256` 校验、覆盖前自动备份与 `--rollback` 回滚；`hooks/memory_sync.py` 与 `hooks/update_check.py` 维持 24h 非阻塞同步。
7. **需求体检留痕 + 范围锁加固 + Quick 出口 + 多格式学习诊断**：`meta.accepted_risks` 双端标注风险；`change_scope_guard.py` 过滤 `.env`/密钥文件、对丢失 `data-uc` 与越界改动只读报告并返回非零、提供 `rollback --dry-run` 与 `prune` 清理；`build_handoff.py` 支持 `--strict` 非零阻断与 `--quick-prd` 无 Spec Quick 档出口；`doc_ingest.py` 零依赖解析多格式旧资料并产出 5 板块诊断报告。

---

## 二、五层架构全景图

```mermaid
flowchart TD
    User["产品经理自然语言 / 斜杠命令"] --> L1["Layer 1: Commands (13个快捷入口)<br/>/pm-run 总控 · /pm-learn 学习诊断 · /pm-launch 发布复盘 · /pm-pitfalls 避坑 · /pm-upgrade"]
    L1 --> L3["Layer 3: Skills (15个工程级技能)<br/>Spec-IR 同源引擎 / 变更范围锁 / 多格式学习 / 发布与复盘 / 28行业库 / 单文件双栈原型套件"]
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
| **Google Antigravity**（插件安装） | ✅ 通过 `pm-run` / `pm-workflow` | ✅ 原生 `agents/` | ✅ 原生 `skills/` + `rules/` | ✅ 根级 `hooks.json` | ✅ `mcp_config.json` | `install.sh --auto-update` 或 `/pm-upgrade --enable-auto` |
| **OpenAI Codex** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步或子代理 | ✅ 原生 `.agents/skills` | ⚡ 手动 `/pm-upgrade` | ⚡ 按需配置 | `pm_os_update.py --apply` / `install.sh` |
| **Cursor / Windsurf** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ 原生 Skills | ⚡ 手动 `/pm-upgrade` | ⚡ `ecosystem/mcp.example.json` | `pm_os_update.py --apply` / `install.sh` |
| **Trae / CodeBuddy / WorkBuddy / Qoder** | ⚡ `pm-workflow` 串联 | ⚡ 隔离分步 | ✅ `install.sh` 一键同步 | ⚡ 手动 `/pm-upgrade` | ⚡ `ecosystem/mcp.example.json` | `pm_os_update.py --apply` / `install.sh` |

---

## 四、核心引擎与自动化回归（`.github/workflows/validate.yml`）

### 11 大零依赖 Python 引擎清单
1. `skills/pm-prd/scripts/domain_match.py`：28 份行业知识库（24 类活跃领域）关键词检索（支持 JSON 输出）。
2. `skills/pm-prd/scripts/spec_lint.py`：图论死锁/孤岛、正逆事件对称、二维矩阵、45 条行业/AI/强监管红线断言（完整覆盖 24 类活跃领域），以及 `--prototype-dir` 下的 `data-uc` 覆盖率、`PROTO-PRD-01`、`PROTO-FILE-01`、`PROTO-SYS-01`、`PROTO-LANG-01`（纯中文无技术黑话）、`PROTO-FILTER-01`（查询/重置/分页）与 `PROTO-DIAGRAM-01`（纯 SVG 直显）门禁检查。
3. `skills/pm-prd/scripts/spec_to_prd.py` & `diagram_svg.py`：一键编译纯中文业务化 Markdown PRD（含 7 类独立 `.svg` 直显与折叠 Mermaid 源码）、离线内联 HTML PRD、OpenAPI 3.0.3、TypeScript Guard 与 QA 测试集 JSON。
4. `skills/pm-change/scripts/baseline_extract.py`：存量代码/OpenAPI/SQL/Prisma/TS/`data-uc` 自动提取为 `baseline.spec.yaml`。
5. `skills/pm-change/scripts/spec_diff.py`：结构化 Spec Diff、自动定级与 OpenSpec Delta 生成。
6. `skills/pm-redteam/scripts/gen_attack_tests.py`：基于 Spec 自动推导非法状态跳转对、幂等键与越权契约，先切换 `[data-nav-id]` 目标页再编译 Playwright 与 Pytest 攻击套件。
7. `skills/pm-handoff/scripts/render_prd.py`：零依赖单文件交互式 HTML PRD 渲染器（目录/全文检索/Mermaid 深浅色渲染/打印 PDF）。
8. `skills/pm-handoff/scripts/build_handoff.py`：从 Spec-IR 自动核查交付物齐套性、`目录洁净`（拦截临时脚本与空 `backend/` 目录）并编译《研发与测试交接说明》。
9. `scripts/pm_os_update.py`：零依赖 GitHub 版本比对与跨端自升级引擎（同步更新 Antigravity 插件、Claude Code Marketplace/Cache、`installed_plugins.json` 与 8 类 IDE Skills 目录）。
10. `scripts/pitfall_engine.py`：自动避坑指南引擎，管理全局 `~/.pm-os/pitfalls.yml` 与项目 `PITFALLS.yml`，支持去重强化、阶段摘要注入与动态正则/文本门禁扫描。
11. `skills/pm-change/scripts/change_scope_guard.py` & `skills/pm-domain-learn/scripts/doc_ingest.py`：改前快照与白名单防误伤校验（含指定文件恢复与 Spec/PRD/TS 同源校验）；零依赖解析 Word/Excel/PPT/XMind/PDF 并生成 5 板块《资料学习与缺陷诊断报告》。

### CI 质量防线与发版同步铁律
- 每次提交自动执行：`bash -n install.sh`、真实临时目录安装卸载验证、PowerShell AST 语法校验、全仓 YAML 严格解析（含无 PyYAML 零依赖测试）、JSON 清单与共享文件（含 `react-kit/` 全组件）SHA256 一致性校验、13 Commands + 6 只读 Agent + 15 Skills 引用完整性校验、文档版本/计数一致性校验（`VERSION`、`README.md`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`），以及全部核心引擎与 3 个 Hooks 回归测试。
- **每次发版升级同步清单**：改动功能或升级版本时，必须同步更新 `VERSION`、`plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`、`docs/ARCHITECTURE.md`、`docs/USER-GUIDE.md`、`README.md` 与 `.github/workflows/validate.yml`，推送后再同步更新本机插件与 IDE 目录。
- 轻量宿主分级交付：Cursor / Windsurf / Codex / Trae / CodeBuddy / WorkBuddy / Qoder 等无 Subagent 隔离环境可使用 `build_handoff.py --strict --mode single-agent`，保留全部确定性门禁并在文档顶部显式标注单代理自检模式。详见 [`COMMON-PROTOCOLS.md`](./COMMON-PROTOCOLS.md)。

---

## 五、团队二次定制与扩展指南

1. **新增行业知识库**：参照 `skills/pm-prd/references/domains/_TEMPLATE.yml` 新增 `.yml`，在 `DOMAIN-REGISTRY.yml` 注册，并运行 `domain_match.py` 验证命中。
2. **新增可执行行业红线**：在 `skills/pm-prd/references/domain-assertions.yml` 追加规则，立即被 `spec_lint.py` 与 `hooks/prd_guard.py` 自动执行。
3. **修改后同步本机环境**：运行 `python3 scripts/sync_shared.py` 同步 14 组跨技能共享文件，再用 `python3 scripts/pm_os_update.py --from-local`（或 `bash install.sh --all`，可选加 `--auto-update`）一键同步更新本机 Antigravity 插件、Claude Code 与各 IDE 技能目录。

## 3.7.1 验收证据与分流

任务入口、Quick 卡和 Quick 规格共用 quick_risk。仅评审已有材料时不自动启动实施。低风险卡须明确列出实际改动，否定词只作用于紧邻风险项。

新 Demo 模板带有 evidence_policy。严格交接通过各项检查后，在 docs/05-demo/evidence.lock.json 独占创建当期验收记录与每条实测证据的 SHA-256 清单。后续交接与历史复用均比对内容，读取历史时不补写指纹。旧版、清单缺失或不匹配时停止复用。归档原记录、清单和证据，在新版本重新全测。指纹用于发现文件漂移，不能证明截图真实性或抵御对记录和清单的同时篡改。

## 3.7 工作流裁剪边界

route_task.py 给出入口建议，分档仍由 Quick 风险校验与规格检查约束。spec_diff.py 的 pm_review 汇总可沿用与待确认的需求，关联用例变化使原确认失效。spec_lint.py 检查判断节点缺项、条件重复、无条件旁路及同状态同触发同条件的目标冲突。自然语言是否穷尽或逻辑等价仍由评审人判断。

增量验收由 build_handoff.py 生成并在严格交接时重算。仅比较同一需求下显式指定的全量基线，重新核对两阶段报告与原始证据。忽略版本号和异常提示后规格必须相同，原型只剔除可逐字重建的编译载荷，按 case_id 比对完整测试定义。复用行保存来源版本、实际结果、证据相对路径和内容摘要。历史版本必须保留。测试、依赖与构建目录不参与源码差异判断。

## 3.7 多需求工作目录

编译与交接共用 `feature_root`，以 `pm-os-features/<meta.id>/<meta.version>/` 作为单需求根目录。编译完成后保存源规格副本，交接时按字节核对原始规格。提取存量基线时指定版本目录，多份候选规格不再按修改时间猜测。旧路径保留给单需求。

## 3.5 需求追溯和流程校验

`meta.requirements[].uc_refs` 关联用例，页面从 `ui_target` 推导。PRD 展示来源和确认人，测试 JSON 通过 `requirement_ids` 反查需求。交接按 case_id 合并本轮测试编号、浏览器验收结论和证据路径。关联变更取两版引用的并集。

流程校验沿 next 与 branches.to 正向检查可达性，反向检查是否存在出口。它不推断条件是否互斥或真实可满足。排除项按页面 ID 匹配，未结构化的业务语义由 PM 确认。

## 3.4.3 交接结果的判定

`build_handoff.py --strict` 使用相邻技能 pm-prd 的校验器和测试集编译器。缺少该技能时停止。规格指纹取文件 SHA256 的前 12 位。红队记录绑定规格与报告，验收记录另绑定原型前端源码。修改任一输入后应复查对应阶段。报告和验收记录各保留一个当期版本，历史版本按需求归档。

1. `--template redteam` 和 `--template demo` 仅向标准输出写待填 JSON。交接工具不代替人作通过决定。
2. 报告的独立结论行、JSON 状态、未关闭 P0 数必须一致。验收清单覆盖所有 P0 和必做需求关联用例的正常及异常分支，每个 case_id 绑定独立证据路径，拒绝重复、缺项、跳过和证据路径越界。核对测试集时重新编译预期 JSON。
3. JS、TS、HTML、Vue 和样式等源文件参与原型指纹，测试目录和构建缓存除外。工具检查证据路径与非空文件，不判断截图内容或外部审批真伪。后端、模型评测及发布签核仍需独立验证。
4. `verify` 没有写操作，旧参数 `--auto-restore-stray` 仅提示已停用。越界返回 1。恢复按明确快照 ID 和相对路径执行，先创建恢复前快照，保留新增文件。

本地测试包括 `python3 tests/run_regression.py` 及 `python3 -m unittest discover -s tests -p "test_release_*.py"`。

## 3.7.1 工作流校验

`route_task.py --known` 读取已确认的访谈字段，`spec_diff.py` 对新旧两侧计算影响清单。`build_handoff.py --resume` 从当期工作区只读推导状态。`review_records.py` 检查分角色回传与问题复评。严格验收与草稿共用证据核对逻辑。正式件只在严格通过时写入，复验失败归档工具标记的正式件。接口契约按同版本编译器完整比对，独立回传依赖宿主对真实来源的核实。
