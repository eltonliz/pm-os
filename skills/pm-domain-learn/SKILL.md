---
name: pm-domain-learn
description: 从外部行业文章、API 文档、竞品资料、PDF/Word 规格书或现有项目代码中提炼结构化领域知识，沉淀为可复用的行业知识 YAML 与存量基线，让 AI 越用越懂你的业务。当用户说“学习这份行业文档”“把现有系统沉淀成知识库”“新增领域知识”“拆解第三方 API 文档”时使用。
---

# PM Domain Learn — 高密度行业知识与存量系统沉淀引擎

> 核心铁律：**拒绝“把文章缩写成散文笔记”。沉淀出的每一份领域知识 YAML，必须能直接被 `pm-prd` 拿去写状态机、公式和避坑红线，能被 `pm-redteam` 拿去挑资损漏洞。**

## 1. 模式 A：沉淀新行业 / 第三方 API 知识 YAML

1. **读取原始素材**：URL、Markdown/PDF、第三方 API 规格书、竞品拆解或现网事故复盘。
2. **严格按模板结构化提炼**：参考本 Skill 的 `references/domain-template.yml` 与 `references/api-learner.yml`，**强制包含以下 5 项硬核密度要素**（缺失则主动追问或标明待补）：
   - **标准状态机**：完整状态集合、合法迁移边、中间态超时兜底与逆向态。
   - **精确公式与口径**：计费/分摊/库存扣减/账期公式，明确单位（如分）与尾差归属。
   - **风控与资损避坑清单**：至少提炼 `3~5` 条真实踩坑反模式（触发条件 + 破坏后果 + 防御措施）。
   - **第三方 API 契约摘要（若为接口文档）**：鉴权方式、幂等键字段、异步回调验签与重试策略、核心错误码映射。
   - **核心实体与对账关系**：关键主键、外键及“三数一致”核对口径。
3. **落盘与校验门禁**：
   - 默认保存至当前项目 `docs/domain-knowledge/<domain>-knowledge.yml`。
   - 若用户要求沉淀进全局知识库且兄弟目录 `../pm-prd/references/domains/` 可写：写入对应子目录 → 在 `DOMAIN-REGISTRY.yml` 注册关键词与路径 → 运行以下两条校验确认无误：
     - 严格 YAML 语法解析通过（无缩进/转义错误）；
     - 运行 `python3 ../pm-prd/scripts/domain_match.py "<该领域核心词>"` 确认能精准命中新文件。

## 2. 模式 B：逆向梳理存量老项目（Brownfield 基线）

1. **优先跑代码自动提取**：若存在可访问的源码/OpenAPI/SQL/Prisma 目录，先调用 `../pm-change/scripts/baseline_extract.py <项目目录> -o docs/00-discover/baseline.spec.yaml`，自动拿到实体、接口与 `data-uc` 骨架。
2. **人工语义补全**：基于代码逻辑与文档，补齐自动扫描拿不到的**业务状态机、隐含计算公式、外部依赖与已知历史技术债**。
3. **输出存量基线文档**：保存至 `docs/00-discover/存量系统基线.md`（与 `baseline.spec.yaml` 配套），供后续 `pm-prd` 增量模式与 `pm-change` 直接做 Diff。
