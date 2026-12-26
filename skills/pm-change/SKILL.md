---
name: pm-change
description: 存量需求变更管理（Brownfield 基线提取 + 结构化 Spec Diff + OpenSpec 风格 Delta 变更包）、影响面扫描、Bug 定位回流修复以及上线后的小微调。当用户说“需求改了”“临时加个功能”“这里有个 Bug”“上线后发现个小问题”“做变更影响分析”时使用。
---

# PM Change — Brownfield 基线提取、结构化 Diff 与变更影响控盘

变更先读 spec_diff.py 的 PM 评审摘要，已确认且未受影响的需求保留来源和确认人。使用工作区时，可在 build_handoff.py 的 `--template demo --workspace .` 后加 `--reuse-from v1.0`（替换为指定的全量实测版本）。逐条执行 pending，保留工具生成的 reused 与原证据，分列本轮实测、复用和未通过数量。复用失败时去掉参数全测，不得人工改成通过。当前版本仍需红队与 UX 复评。

**多需求项目**　Standard / Deep 从项目根目录用 `--workspace .` 编译、生成评审模板与交接，不加 `-o`、`--project-root` 或其他输出参数。Quick 在独立需求目录用显式路径，禁止传 `--workspace`。多需求规格的文档、原型、报告、证据与基线均使用本轮 `pm-os-features/<meta.id>/<meta.version>/` 作为根目录。

**3.5 范围与验收**　变更需求关联或算法公式时，核对两版 uc_refs 对应的页面和用例。算法影响未确定时先核实范围，不能按无影响处理。

> 核心铁律：**拒绝“用户说什么就盲目改什么，更严禁改 A 时误删改 B/C”。任何修改必须先经过意图与闭环裁决，改前锁定快照与白名单，改后 Spec → PRD → 原型 `PrdDrawer` 三端同源同步并通过 `change_scope_guard.py` 范围锁。**

## 启动检查与出口门禁

- **启动检查**：进入 Step 0 前先运行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage change --brief`，并读取 `docs/99-memory/MEMORY.md` 恢复既有决策。
- **出口门禁**：范围锁验证通过后，增量同步 `docs/99-memory/MEMORY.md`（≤200 行，新决策覆写旧决策）与 `docs/99-memory/daily/<YYYY-MM-DD>.md`，并在下一步总控中说明受影响文件。

## 0. Step 0：修改意图表决裁判官（防越改越乱、先纠偏再动手）

收到原型或文档修改意见时，**严禁直接动手改代码**，先做深度理解与三级裁决：
- **🟢 安全微调**（改中文文案、调列顺序、加筛选条件/提示）：直接锁范围修改。
- **🟡 结构同步**（增删字段、改校验/展示规则、调整页面流转）：明确受影响的 PRD 章节与 `PrdDrawer` 模块，确认后通过 Spec-IR 三端同源重编。
- **🔴 破坏闭环/矛盾高危（必须先拦住）**：若用户指令会导致**状态机死胡同（如跳过审核直接发放）、删掉下游页面依赖字段、破坏制审分离或账务不守恒**：
  1. **暂停执行**：先用大白话指出「如果直接这样改，具体哪个页面/流程会断链或对账不平」；
  2. **给出 2 个双赢替代方案**（既满足用户真实意图，又保住业务闭环），由用户拍板；
  3. **坚持保留风险口径时**：写入 `meta.accepted_risks`，并在修改后写入避坑指南。

## 1. Step 1：改前建快照 + 提取存量基线

运行本 Skill 自带的零依赖 Brownfield 基线提取器，自动扫描 OpenAPI 3.x / Swagger 2.0、SQL DDL、Prisma Schema、TS Interface、FastAPI/Express 路由与前端 `data-uc` 锚点：
```bash
python3 <本Skill目录>/scripts/baseline_extract.py <现有项目目录> -o docs/00-discover/baseline.spec.yaml
```
若项目已有上期 `*.spec.yaml`，直接以该文件作为 `baseline`。

**修改原型或需求前必须先打快照，锁定允许改动范围（支持一键后悔药）：**
```bash
python3 <本Skill目录>/scripts/change_scope_guard.py snapshot --project-root . --label "<本次修改简述>"
```

## 2. Step 2：结构化 Spec Diff 与硬性变更定级

将变更合入目标 `target.spec.yaml` 草案后，运行确定性差异分析器生成 OpenSpec 风格 Delta 变更包：
```bash
python3 <本Skill目录>/scripts/spec_diff.py <baseline.spec.yaml> <target.spec.yaml> -o docs/99-changes/CHG-<YYYYMMDD>-<标题>.md
```

### 变更定级红线（命中任一高档条件即自动升级，禁止降级糊弄）
| 级别 | 触发条件 | 强制动作 |
| :--- | :--- | :--- |
| **`LIGHT`** | 仅改文案、提示语、样式、非关键展示字段，不触碰状态机/公式/接口契约 | 确认后直接改 Spec + 编译 PRD + 改原型 |
| **`STANDARD`** | 新增可选字段、新增单条校验/异常分支、新增非核心查询接口或独立 UI 区块 | 输出 Delta 影响面清单 → PM 拍板 → 三方同步 + 回归受影响 `UC` |
| **`HEAVY`** | 触碰以下任一项：**状态机状态/Guard/终态变化、金额/积分/库存计算公式变更、DB 主键/唯一键/存量字段类型变更、多租户或权限边界变更、用例操作角色或授权角色变化、档位或豁免调整** | 强制输出**历史在途数据兼容方案 + 灰度回滚方案** → PM 拍板 → **必须重跑 `pm-redteam`** 后再改原型 |

## 3. Step 3：存量兼容性 4 项硬核查（防上线炸现网）

凡 `STANDARD` / `HEAVY` 变更，Delta 变更包中必须明确回答：
1. **在途旧单处理**：发布瞬间正处于中间态（如待审核/待支付/退款中）的存量记录，是按旧规则走完还是跑脚本迁移？
2. **接口向后兼容**：老版本 App/小程序在未强更前，调用接口是否会因新增必填字段或枚举值而崩溃？
3. **DB 变更安全性**：加字段是否带默认值、大表加索引是否会锁表、是否支持先双写再切读？
4. **回滚可行性**：上线后若发现资损或 5xx 飙升，能否 1 分钟内通过 Feature Flag 切回，且已写入的新数据不会破坏旧逻辑？

## 4. Step 4：三方同步与回归出口门禁

PM 确认 Delta 变更包后一次性闭环执行：
1. 运行 `python3 ../pm-prd/scripts/spec_lint.py <target.spec.yaml>` 确认 **0 P0 阻断项**；
2. 运行 `python3 ../pm-prd/scripts/spec_to_prd.py` **同源重编** Markdown/HTML PRD、OpenAPI 契约、`spec-generated.ts`（含 `GENERATED_PAGE_SPECS` 与 `ACCEPTED_RISKS`，确保删减字段/改规则时主 PRD 与原型抽屉 100% 同步）；
3. 仅在本次允许改动的文件白名单内更新原型页面，并运行**外科手术范围锁**校验（防改 A 误伤/误删无关页面 B/C）：
```bash
python3 <本Skill目录>/scripts/change_scope_guard.py verify \
  --project-root . --snapshot <本次快照ID> \
  --allow "docs/02-prd/*,docs/06-handoff/*,prototype/src/spec-generated.ts,<本次目标页面文件>"
```
记录本轮 snapshot 输出的 ID。verify 只读，发现越界先核对归属，不得自动撤销并行编辑。需要恢复时先运行 `change_scope_guard.py rollback --snapshot <id> --dry-run`，确认文件后使用 `rollback --snapshot <id> --restore <相对路径>`。每个文件单独指定，系统先备份现状并保留新增文件。

通用型返工默认以 **项目级 `--scope project --severity P1`** 调用 `pitfall_engine.py --add` 写入本项目 `docs/99-memory/PITFALLS.yml`；**只有经用户明确确认后**才可加 `--scope global --confirm-global` 写入全局避坑库，严禁擅自写入全局。

对照差异报告的 `impact`，逐项核对新旧页面、变更字段、关联接口、角色和测试编号。接口来自编译契约，删除项需单独验证旧入口。`verify` 未清空时补问无法定位的实际影响，禁止据此缩减回归范围。
