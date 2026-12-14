---
name: pm-change
description: 存量需求变更管理（Brownfield 基线提取 + 结构化 Spec Diff + OpenSpec 风格 Delta 变更包）、影响面扫描、Bug 定位回流修复以及上线后的小微调。当用户说“需求改了”“临时加个功能”“这里有个 Bug”“上线后发现个小问题”“做变更影响分析”时使用。
---

# PM Change — Brownfield 基线提取、结构化 Diff 与变更影响控盘

> 核心铁律：**存量改需求严禁靠“拍脑袋扫文档”猜影响面。必须先提取代码/Spec 真实基线 → 跑确定性 `spec_diff.py` 算出影响半径与自动定级 → 经 PM 确认后再三方同步（Spec → PRD/OpenAPI/TS → 原型/测试）。**

## 1. Step 1：存量项目先提取基线（无 `baseline.spec.yaml` 时必做）

运行本 Skill 自带的零依赖 Brownfield 基线提取器，自动扫描 OpenAPI 3.x / Swagger 2.0、SQL DDL、Prisma Schema、TS Interface、FastAPI/Express 路由与前端 `data-uc` 锚点：
```bash
python3 <本Skill目录>/scripts/baseline_extract.py <现有项目目录> -o docs/00-discover/baseline.spec.yaml
```
若项目已有上期 `*.spec.yaml`，直接以该文件作为 `baseline`。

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
| **`HEAVY`** | 触碰以下任一项：**状态机状态/Guard/终态变化、金额/积分/库存计算公式变更、DB 主键/唯一键/存量字段类型变更、多租户或权限边界变更** | 强制输出**历史在途数据兼容方案 + 灰度回滚方案** → PM 拍板 → **必须重跑 `pm-redteam`** 后再改原型 |

## 3. Step 3：存量兼容性 4 项硬核查（防上线炸现网）

凡 `STANDARD` / `HEAVY` 变更，Delta 变更包中必须明确回答：
1. **在途旧单处理**：发布瞬间正处于中间态（如待审核/待支付/退款中）的存量记录，是按旧规则走完还是跑脚本迁移？
2. **接口向后兼容**：老版本 App/小程序在未强更前，调用接口是否会因新增必填字段或枚举值而崩溃？
3. **DB 变更安全性**：加字段是否带默认值、大表加索引是否会锁表、是否支持先双写再切读？
4. **回滚可行性**：上线后若发现资损或 5xx 飙升，能否 1 分钟内通过 Feature Flag 切回，且已写入的新数据不会破坏旧逻辑？

## 4. Step 4：三方同步与回归出口门禁

PM 确认 Delta 变更包后一次性闭环执行：
1. 运行 `python3 ../pm-prd/scripts/spec_lint.py <target.spec.yaml>` 确认 **0 P0 阻断项**；
2. 运行 `python3 ../pm-prd/scripts/spec_to_prd.py` 同步重编 Markdown/HTML PRD、OpenAPI 契约、TS Guard 与测试用例；
3. 按 `spec_diff.py` 标出的 `affected_ui_targets` 精准更新原型页面并执行回归测试（`HEAVY` 变更同步重跑 `gen_attack_tests.py`）。
