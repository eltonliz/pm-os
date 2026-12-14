# PM-OS 示例

示例的作用是让新用户在 1 分钟内判断“这套工作流产出的东西长什么样”，而不是只看功能清单。

## 在线原型示例（作者自有 Demo）

- AI 客服系统高保真原型：https://eltonliz.github.io/saas-ai-customer-service-prototype/
- 云链 ERP 原型：https://eltonliz.github.io/yunlian-erp-prototype/

> 说明：以上为产品原型演示，页面数据为演示数据，不代表真实客户或真实运营指标。

## 端到端示例（已补齐）

`examples/member-points/` 已包含一套 Deep 档完整产物（探索→规划→PRD→红队→UX→原型→验收→HTML 交付→复盘计划），入口见 `examples/member-points/README.md`：

```text
examples/member-points/
├── 00-discover/探索确认稿.md
├── 01-plan/版本规划.md
├── 02-prd/PRD-会员积分-v1.0.md
├── 03-redteam/红队评审报告.md
├── 04-ux/UX交互设计规范.md
├── 06-handoff/PRD-会员积分.html
└── README.md        # 每一步用了什么命令、耗时、人工拍板了什么
```

发布前仍需在目标 IDE 中逐条实测 `evals/cases.yml` 并记录结果，示例产物不替代真机兼容性验证。
