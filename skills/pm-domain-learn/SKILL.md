---
name: pm-domain-learn
description: 从外部行业文章、API 文档、竞品资料、PDF/Word 规格书或现有项目代码中提炼结构化领域知识，沉淀为可复用的行业知识 YAML，让 AI 越用越懂你的业务。当用户说“学习这份行业文档”“把现有系统沉淀成知识库”“新增领域知识”“拆解第三方 API 文档”时使用。
---

# PM Domain Learn — 行业知识与存量系统沉淀引擎

> 目标：把一次性读过的行业文章、竞品资料、第三方 API 文档和老系统代码，提炼成结构化领域知识，供后续写 PRD 和脑暴随时复用。

## 1. 两种学习模式

### 模式 A：沉淀新行业 / 第三方 API 知识
1. 读取用户提供的素材（URL、Markdown/PDF、接口文档、竞品拆解或截图文字）。
2. 参考本 Skill 的 `references/domain-template.yml` 与 `references/api-learner.yml`，提炼为高密度结构化 YAML（拒绝流水账摘抄）：
   - 核心概念与术语表
   - 标准业务流程与泳道
   - 核心实体与状态机（含时间驱动态与逆向态）
   - 业务公式与硬规则（库存/账务/分账/风控红线）
   - 常见踩坑与反模式清单
   - 标准外部 API 参数契约摘要（如有）
3. 默认保存到当前工作区的 `docs/domain-knowledge/<domain>-knowledge.yml`；若用户明确希望沉淀进全局知识库且兄弟目录 `../pm-prd/references/domains/` 可写，再同步写入并更新其 `DOMAIN-REGISTRY.yml`。

### 模式 B：逆向梳理存量老项目
1. 扫描现有项目文档或源码，梳理出：系统边界与终端清单、核心实体与状态机、已有模块与关键接口。
2. 输出到当前项目的 `docs/00-discover/存量系统基线.md`，供后续 `pm-prd`（增量 Delta 模式）与 `pm-change` 直接引用。
