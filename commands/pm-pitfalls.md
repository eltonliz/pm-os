---
description: 查看、新增或管理 PM-OS 自动避坑指南（全局跨项目 + 当前项目），把每次踩坑与用户纠偏固化成下次自动避开的硬规则与自动拦截门禁。
argument-hint: "[查看 | 新增 <问题描述> | 停用 PIT-xxx]"
---

请调用 `pm-pitfalls` 技能（`skills/pm-pitfalls/SKILL.md`）并运行 `scripts/pitfall_engine.py` 处理用户请求（默认写入项目级 `P1`，写入全局或设为 `P0` 前需先请用户确认）。

用户输入：$ARGUMENTS
