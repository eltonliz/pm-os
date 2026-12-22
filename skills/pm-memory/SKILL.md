---
name: pm-memory
description: 项目长久记忆管理与跨会话衔接引擎：更新常青主记忆 docs/99-memory/MEMORY.md（严控 ≤200 行去重覆写）并按日期追加至 docs/99-memory/daily/YYYY-MM-DD.md，写清下次继续的 Next Action。当用户说“保存记忆”“今天先到这”“同步项目进度”“记录当前决策”或触发 /pm-save 时使用。
---

# PM Memory — 项目长久记忆与跨会话衔接

> 核心铁律：**主记忆只存“当前最新真相”（≤ 200 行去重覆写），当日日志按时间戳追加（绝不覆盖历史），严禁将 API Key/密码/Token/真实敏感数据写入记忆文件。**

## 1. 读取与初始化

1. 检查当前工作目录是否存在 `docs/99-memory/MEMORY.md` 与当日 `docs/99-memory/daily/<YYYY-MM-DD>.md`。
2. 若不存在，参照本 Skill 的 `assets/memory-template.md` 初始化。

## 2. 结构化更新常青主记忆（`docs/99-memory/MEMORY.md`）

1. **项目画像与当前进度**：更新所处 Stage 1~6（含 Stage 4.5 与上线延展 `pm-launch` / `docs/07-launch/`）、档位（Quick/Standard/Deep）、普通/AI 类型、最新版本号与日期。
2. **已拍板的核心决策**：新决策推翻旧方案时直接覆写并标注 `[已替代]`，绝不保留相互冲突的条目。
3. **业务术语与硬约束红线**：沉淀拍板的口径与行业红线。
4. **未决事项与下次开干（Next Action）**：明确下次新开会话的第一步可执行动作。
5. **关键产物索引**：指向最新 `*.spec.yaml`、`docs/02-prd/PRD-<需求名>-v1.0.md`、`prototype/`、`docs/07-launch/上线发布与复盘-v1.0.md`、`CHG-*.md` 路径。
6. **防膨胀铁律**：主记忆严格控制在 **200 行以内**；若超出，将已冻结的旧阶段历史下沉归档至当日 `daily/` 文件。

## 3. 按日期追加当日日志（`docs/99-memory/daily/<YYYY-MM-DD>.md`）

- 同一天多次保存**仅追加新时间戳小节**（`## HH:MM:SS`），绝不覆盖当天早些时候的记录。
- 精炼记录本轮讨论要点、拍板结论、修改的产物路径与遗留问题（绝不粘贴整篇 PRD 或大段源码）。

## 4. 安全脱敏与交接确认

- 严禁写入 API Key、密码、Token、客户真实身份证号/手机号/银行卡号。
- 完成后输出简短确认：已更新的记忆文件路径、本轮沉淀决策数与下次 `Next Action`。
