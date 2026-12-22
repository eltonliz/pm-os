---
description: 上线发布与运营复盘：生成产研/客服/运营/法务 GTM 发布协同清单、应用商店/小程序过审红线、灰度指标观察窗口、客服 SOP 与人工干预手册、上线 7/14/30 天复盘及功能下线迁移方案。
argument-hint: "<版本/功能名> [--date YYYY-MM-DD]"
---

请激活 `pm-launch` 技能（`<PM-OS插件根目录>/skills/pm-launch/SKILL.md`），读取 `docs/06-handoff/研发交接说明-*.md`、`docs/02-prd/*.spec.yaml` 与 `docs/05-demo/Demo验收报告-*.md`，生成 `docs/07-launch/上线发布与复盘-v1.0.md`：
1. 开工先运行 `python3 <PM-OS插件根目录>/scripts/pitfall_engine.py --project-root . --stage launch --brief` 并读 `docs/99-memory/MEMORY.md`；按 `<PM-OS插件根目录>/skills/pm-launch/assets/launch-review-template.md` 与 `<PM-OS插件根目录>/skills/pm-launch/references/launch-readiness-checklist.yml` 填写；
2. 完成 **GTM 发布协同清单**：产研（迁移/回滚/Flag/监控/值班/压测安全）、客服（SOP/FAQ/人工干预/升级 SLA/演练）、运营（公告/触达/活动口径/种子用户）、法务（隐私/商店材料/营销禁用词/合规签核）四类 Owner 的出入口与 Go/No-Go 签核；
3. 逐条核对 **应用商店/小程序过审红线**（隐私前置、账号注销、UGC 机审、IAP、订阅消息、素材一致）、设计 **灰度阶梯与观察窗口**（T+0/1h/24h/72h/7d、北极星与护栏阈值、回滚判据），并写清 **客服 SOP 与人工干预手册**（最小权限、双人复核、审计与撤回）；
4. 给出 **Day 7 / Day 14 / Day 30 复盘表**（北极星/护栏、LTV/CAC/毛利、实验 SRM/MDE、结论与 Owner）与 **功能下线迁移方案**（至少提前 30 天公告、替代路径/数据导出/退款/只读/删除审计/回退快照）；
5. 完成四类 Owner 签核与 P0 红线清零才可输出 GO；未通过必须列阻断项与责任人，出口前增量同步 `docs/99-memory/MEMORY.md`。

用户输入：$ARGUMENTS
