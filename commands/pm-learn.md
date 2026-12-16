---
description: 学习用户上传的多格式旧文档/原型/代码（Word/Excel/PPT/XMind/MD/PDF/截图等），输出详尽《资料学习与缺陷诊断报告》（哪些学了、哪些没学成、流程不闭环诊断与补充资料建议），并沉淀为结构化领域知识或改版基线。
argument-hint: "<旧文档或资料目录路径>"
---

请调用 `pm-domain-learn` 技能（`skills/pm-domain-learn/SKILL.md`）：
1. 先运行零依赖多格式解析引擎 `skills/pm-domain-learn/scripts/doc_ingest.py <资料路径> -o docs/00-discover/资料学习与缺陷诊断报告.md --out-knowledge docs/domain-knowledge/learned-knowledge.yml`；
2. 对报告中标出「需要视觉读取」的纯图片/截图/扫描件 PDF，主动调用文件读取工具逐张看图补齐遗漏信息；
3. 若输入含前端/后端代码目录，同步运行 `skills/pm-change/scripts/baseline_extract.py` 提取代码基线；
4. 向用户呈送完整的 5 段式学习报告（学到了什么 / 哪些没学成 / 旧文档闭环缺陷诊断与改进建议 / 推荐补充的资料），确认后再启动后续 `/pm-change` 或 `/pm-run` 改版。

用户输入：$ARGUMENTS
