# Contributing

欢迎补充行业领域知识、修复跨平台兼容问题、改进模板与评测用例。

## 提交前

1. 运行本地校验：`python3 scripts/validate.py`
2. 新增 Skill 时保持自包含：`skills/pm-<name>/SKILL.md` + 自己的 `references/`、`assets/`、`scripts/`。
3. 新增领域知识时，同步注册到 `skills/pm-prd/references/domains/DOMAIN-REGISTRY.yml`，并在 `scripts/validate.py` 或 `evals/cases.yml` 增加一条匹配用例。
4. 不要提交公司内部文档、客户数据、账号密钥或未脱敏的真实业务数据。
5. 修改安装脚本或 MCP 配置时，说明影响的平台与回滚方式；MCP 包版本必须锁定，禁止 `@latest`。

## 领域知识质量要求

- 写通用业务建模抽象，不复制厂商官方文档，不编造法规或平台规则。
- 每条规则尽量给出触发条件、状态变化、逆向处理与常见踩坑。
- 涉及支付、清结算、权限、资金的内容，标注“需按所在地区与机构要求复核”。
