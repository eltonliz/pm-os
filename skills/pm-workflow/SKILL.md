---
name: pm-workflow
description: PM-OS 端到端全链路总控编排官：一句话想法自动按 Quick / Standard / Deep 三档串联「行业检索→探索规划→Spec-IR建模与确定性编译PRD→独立只读评审团（4常驻+2按需）+攻击测试生成→UX规范+双栈原型→浏览器实测验收→HTML PRD与研发交接包」，只在关键拍板点停下。当用户说“跑完整产品流程”“从0到1做个产品”“开始做个新需求”“帮我规划这个产品流程”“下一步干嘛”或触发 /pm-run 时使用。
---

# PM Workflow — Spec 驱动的端到端总控编排流水线

> 核心原则：**在用户当前任意工作目录开箱即用。用确定性脚本（`domain_match` → `spec_lint` → `spec_to_prd` → `gen_attack_tests` → `render_prd`）替代靠人工和提示词祈祷的质量控制，只在 3 个真正需要人拍板的决策点暂停。**

## 1. 启动自动定档、存量识别与行业检索

接到需求先判断两件事：**新项目（Greenfield）还是老系统改版（Brownfield）**、以及**需求档位**（用户可随时升降档或跳步）：

| 档位 | 适用场景 | 串联路径与强制产物 |
| :--- | :--- | :--- |
| **Quick（快闪档）** | ≤ 3 人日单点优化、小工具、急单 | `pm-prd`(Quick 一页纸) → 可选 `pm-prototype`（单文件 HTML）→ `pm-handoff` |
| **Standard（常规迭代，默认）** | 存量产品常规迭代与多角色需求 | `探索规划` → `轻量 Spec-IR + spec_lint + 精简 PRD` → `独立只读评审团` → `UX 施工蓝图 + 单文件可运行原型(分域增量)` → `真浏览器实测` → `编译 OpenAPI/HTML 交接包` |
| **Deep（复杂系统 0-1）** | 电商/支付清结算/ERP/OMS/会员/多租户 | Standard 全链路 + 生命周期 7 环 / 二维逆向决策矩阵 / 三数一致对账 / 分域增量企业级原型（默认单文件迷你内核；仅 `--with-backend` 时启用真实前后端联调） |

- **风险强制升档红线**：凡涉及**资金/分账/积分/库存/多租户权限/AI 高危工具写操作**的需求，无论预估人日多少，**严禁落入 Quick 档**，强制至少使用 `Standard` 档跑通 `Spec-IR + spec_lint.py` 与红队审查。
- **存量项目优先提基线**：若当前目录已有源码/SQL/OpenAPI，先跑 `../pm-change/scripts/baseline_extract.py . -o docs/00-discover/baseline.spec.yaml` 生成基线。
- **第一时间检索行业底座**：若存在 `../pm-prd/scripts/domain_match.py`，立即检索 27 份行业知识库（23 类活跃领域）作为全链路约束底座。

## 2. 六阶段流水线、硬过关门禁与 3 个拍板点

每进入一阶段先展示一行进度条（如 `[███░░░] Stage 3/6：独立红队并行评审`），前一阶段未满足过关门禁不得强行跳入下一阶段：

1. **Stage 1：行业对标探索与范围切片**（`pm-discover` + `pm-plan` → `docs/00-discover/`、`docs/01-plan/`）
   - *行业标杆检索*：联网搜索 2~3 个同赛道成熟产品（如聚水潭/旺店通/金蝶等）的功能结构与标准命名，叠加 `domain_match.py` 输出《行业对标功能地图与初步页面总账（L1/L2/L3）》。
   - *过关门禁*：已明确北极星 + 护栏指标、VCU 闭环含最小逆向兜底、`Out of Scope` 与外部阻塞项清晰。
   - **★ 拍板点 ①**：请 PM 确认 `P0` 范围、本期不做清单与核心方案分歧。
2. **Stage 2：冻结业务基线（完整 Spec-IR + 五类图）**（`pm-prd` → `docs/02-prd/`）
   - *黄金第一步（冻结业务基线）*：先写紧凑完整的 `*.spec.yaml`（**必须同步补齐主数据、单据主子表、算法公式、财务三单/分录口径、量化 SLA 与真回滚，承诺的能力必须落成实体/用例或写入 `out_of_scope`**）→ 跑 `spec_lint.py` 清零 P0 错误 → 编译含**全部 5 类图（业务功能树 / 跨角色泳道流程图 / 系统数据流架构图 / 主子表 ER 图 / 状态机图）**的完整 PRD，并**默认调用 `diagram-design` Skill** 生成高保真独立 HTML/SVG 图表至 `docs/02-prd/diagrams/`。
   - *过关门禁*：`spec_lint.py` 退出码 `0`（0 个 P0 错误），五类图齐全，标题承诺无缺口。
3. **Stage 3：独立只读评审团（4 常驻 + 2 按需）+ 攻击面收敛**（`pm-redteam` → `docs/03-redteam/`）
   - *执行*：并行拉起 4 个常驻只读 Subagent（`redteam-breaker` / `redteam-bypasser` / `arch-reviewer` / `ux-reviewer`），AI 需求追加 `ai-eval-reviewer`、强监管 B 端追加 `compliance-reviewer`。
   - **★ 拍板点 ②**：请 PM 对 `P0` 漏洞逐条拍板 → 回写 `*.spec.yaml` 并重跑 `spec_lint.py` 冻结最终业务基线。
4. **Stage 4：黄金 7 步工程化原型施工（`pm-ux` + `ui-ux-pro-max` + `pm-prototype` → `docs/04-ux/`、`prototype/`）**
   - **Step ② 冻结页面总账**：激活 `ui-ux-pro-max` Skill 选定行业配色/排版/无障碍规范，基于 Stage 1 标杆对标冻结《页面总账（L1/L2/L3）》及每页四维规格卡（页面规则 / 字段字典 / 业务与状态机 / 权限与验收）。
   - **Step ③ 搭建全局框架**：基于 `../pm-prototype/assets/html-starter/prototype-shell.html` 搭建 `prototype/index.html` 全局壳（Omnibox、多页签、RBAC 隔离锁定、4-Tab 内嵌 PRD 抽屉、动态对账/KPI 内核）。
   - **Step ④ 按业务闭环分批出原型**：按业务域分批补齐基础资料与每页完整 CRUD（增/删/改/查/主子表明细/真 `<input type="file">` 解析/批量联动/双向溯源），禁止一步糊完留空壳。
   - **Step ⑤ 自动补异常与四维权限**：补齐四维 RBAC（切角踢出无权 Tab、锁定 Scope、成本脱敏、制审拦截）与 4-Tab 内嵌 PRD 完整内容。
   - *过关门禁*：通过反假原型红线与 `spec_lint.py --prototype-dir prototype/` `P0` 覆盖率 `100%`。
5. **Stage 5：多角色真浏览器走查（Step ⑥）+ 高保真打磨（Step ⑦）**（`pm-demo-qa` → `docs/05-demo/`）
   - **Step ⑥ 多角色场景走查**：打开 `prototype/index.html` 逐角色真点击验证所有 `P0` 用例，断言零控制台报错、零红字账实差异、零越权残留与 `F5` 刷新持久化（严禁填“已接入状态机”敷衍过关）。
   - **Step ⑦ `ui-ux-pro-max` 高保真打磨**：核查窄屏防换行、图表整数刻度、对比度与截断对齐，截图留证无瑕后再进拍板点。
   - **★ 拍板点 ③**：按 `LIGHT / STANDARD / HEAVY` 批量收敛反馈（`STANDARD+` 走 `pm-change` 生成 Delta 三方同步）。
6. **Stage 6：全量确定性编译 + HTML PRD 与研发交接包**（`pm-handoff` → `docs/06-handoff/`）
   - *过关门禁*：运行 `spec_to_prd.py` 与 `build_handoff.py` 编译完整 Markdown/HTML PRD、OpenAPI 3.0.3、状态机 Guard、适配单文件/工程栈的《研发交接说明》及防复发复盘规则。

## 3. 中途切入与跳步规则

若用户已有现成文档/原型，直接从对应阶段切入（例如“已有 PRD，直接跑红队和原型” → 从 Stage 3 启动），绝不机械要求从 Stage 1 重跑。

## 4. 项目长久记忆与跨会话衔接协议

- **开场恢复**：若当前目录存在 `docs/99-memory/MEMORY.md`，新会话开场必须优先读取它，3 秒恢复项目档位、已拍板决策与 `Next Action`；若无，可按 `assets/memory-template.md` 初始化。
- **阶段自动保存**：每通过一个 Stage 出口门禁、每完成一次拍板点确认或 `pm-change` 同步，自动静默更新 `docs/99-memory/MEMORY.md`（严控 ≤ 200 行，新决策覆写旧决策）并向 `docs/99-memory/daily/<YYYY-MM-DD>.md` 追加当日增量摘要（同日追加、跨日新建）。
- **退出兜底与显式收尾**：Claude Code / Antigravity 原生通过 `hooks/memory_sync.py` 在退出/暂停时自动记录变动产物快照；用户说“今天先到这/保存记忆”或运行 `/pm-save` 时，执行结构化去重提炼并写清下次开干第一步。严禁将 API Key、密码、Token 等敏感凭据写入记忆文件。
