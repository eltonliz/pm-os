---
name: pm-pitfalls
description: PM-OS 自动避坑指南引擎：把用户纠偏、红队漏网问题与复盘经验沉淀为全局与项目级结构化避坑规则，在后续需求、PRD、UX、原型与改版阶段事前自动注入并动态扫描拦截，确保同一错误不再重犯。当用户说“避坑指南”“记住这个坑”“下次别再犯”“/pm-pitfalls”时使用。
---

# PM Pitfalls — 错一次就永远自动避坑的硬闭环

> 核心铁律：**禁止只把复盘写在无人阅读的文本末尾。默认将踩坑记录沉淀到当前项目库 `docs/99-memory/PITFALLS.yml`（P1 级）；仅当用户明确确认后，才加 `--scope global --confirm-global` 写入全局库 `~/.pm-os/pitfalls.yml` 或加 `--severity P0 --confirm-p0` 升级为阻断级红线，避免单项目规则误伤其他项目。**

## 1. 什么时候触发记录？

1. **用户在对话中纠偏或指出问题**：例如“怎么又出现英文错误码”“筛选区缺重置”“改了 A 页把 B 页改丢了”——修复后**默认先记入项目避坑库（P1）**；如属通用性规范需要跨项目生效或升为 `P0` 阻断，**必须先询问用户确认后**再附加 `--scope global --confirm-global` / `--confirm-p0`。
2. **红队/QA 验收暴露出通用性高危错误**：经用户确认后写入全局避坑库；仅属当前业务的特殊规则写入项目避坑库（`--scope project`）。
3. **每次启动新需求或改版阶段（`discover` / `plan` / `prd` / `redteam` / `ux` / `prototype` / `qa` / `handoff` / `launch` / `change`）前**：先运行 `--brief` 读取全部生效中的避坑红线作为前置约束。

## 2. 常用命令（源码/完整插件：`<插件根目录>/scripts/pitfall_engine.py`；跨端安装：`<pm-pitfalls 技能目录>/scripts/pitfall_engine.py`）

- **查看生效中的避坑指南**：
  ```bash
  python3 <插件根目录>/scripts/pitfall_engine.py --project-root . --list
  ```
- **导出当前阶段前置避坑红线（事前注入）**：
  ```bash
  python3 <插件根目录>/scripts/pitfall_engine.py --project-root . --stage prototype --brief
  ```
- **新增一条避坑规则（默认写入当前项目 `P1`，跨项目/P0 须经用户确认）**：
  ```bash
  # 默认：当前项目 P1（安全不污染全局）
  python3 <插件根目录>/scripts/pitfall_engine.py --project-root . --add \
    --stage prototype --severity P1 --scope project \
    --mistake "列表页筛选条件区缺少重置按钮" \
    --root-cause "未复用 FilterBar 标准组件" \
    --rule "所有数据表格列表页必须同时提供显式「查询」与「重置」按钮并接入分页"
  ```
- **写入全局或带 P0 自动拦截（仅经用户明确确认后使用）**：
  ```bash
  python3 <插件根目录>/scripts/pitfall_engine.py --add \
    --stage prototype --severity P0 --confirm-p0 --scope global --confirm-global \
    --mistake "前端业务代码泄露内部测试字段" \
    --rule "业务原型中严禁出现 DEBUG_BAR" \
    --pattern-type forbidden_regex --target prototype_jsx --pattern "DEBUG_BAR"
  ```
- **停用 / 重新启用**：`--disable PPIT-001` / `--enable PPIT-001`（项目级 ID 为 `PPIT-*`，全局级为 `GPIT-*`）。停用内置 `PIT-BASE-*` 默认只写当前项目 `disabled_builtins`；若写全局必须显式加 `--confirm-global`。
