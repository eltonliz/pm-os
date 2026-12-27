#!/usr/bin/env python3
"""
PM-OS Spec Engine — 确定性 Spec 编译器
从单一事实源 <feature>.spec.yaml 确定性编译生成：
  1. 完整内联 Markdown PRD（自动生成 Mermaid 状态机/ER 图、RBAC、事件正逆矩阵、二维决策表、结构化 UC）
  2. 可选交互式单文件 HTML PRD（--html，自动调用 pm-handoff/scripts/render_prd.py）
  3. 可选 OpenAPI 3.0.3 后端接口契约（--openapi-out，供后端研发、Swagger 与前端 Mock 共享）
  4. 可选前端 TypeScript 实体类型与状态机 Guard 模块（--ts-out，供 prototype/ 直接导入）
  5. 可选红队/QA 可执行测试用例骨架 JSON（--tests-out，供 Playwright/pytest 直接消费）

用法：
  python3 scripts/spec_to_prd.py <feature.spec.yaml> -o docs/02-prd/PRD-<需求名>-v1.0.md \
      [--html docs/06-handoff/PRD-<需求名>-v1.0.html] \
      [--openapi-out docs/06-handoff/openapi.yaml] \
      [--ts-out prototype/src/spec-generated.ts] \
      [--js-out prototype/spec-bundle.js] [--inject-html prototype/index.html] \
      [--tests-out docs/03-redteam/test-cases.json]
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from yaml_lite import dumps_yaml, loads_yaml
from diagram_svg import DIAGRAM_SPECS, build_diagram_catalog, ensure_all_diagrams, ensure_svg_diagrams
import spec_lint

SKILL_DIR = Path(__file__).resolve().parent.parent
RENDER_PRD_SCRIPT = SKILL_DIR.parent / "pm-handoff" / "scripts" / "render_prd.py"


def _pascal_ident(raw: str, default: str = "Item") -> str:
    s = str(raw or "")
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", s) if p]
    name = "".join(p[0].upper() + p[1:] if len(p) > 1 else p.upper() for p in parts) or default
    if any(ord(ch) > 127 for ch in s):
        short_h = hashlib.sha256(s.encode("utf-8")).hexdigest()[:4].upper()
        name = f"{name}_{short_h}"
    if name[0].isdigit():
        name = f"I{name}"
    return name


def _entity_slug(raw: str, seen_slugs: Dict[str, str] | None = None) -> str:
    s = str(raw or "ENT_ITEM")
    base = s.removeprefix("ENT_").lower().replace("_", "-")
    ascii_part = re.sub(r"[^a-z0-9-]+", "-", base).strip("-")
    if any(ord(ch) > 127 for ch in s) or not ascii_part:
        short_h = hashlib.sha256(s.encode("utf-8")).hexdigest()[:6]
        slug = f"{ascii_part}-{short_h}" if ascii_part else f"entity-{short_h}"
    else:
        slug = ascii_part
    if seen_slugs is not None:
        if slug in seen_slugs and seen_slugs[slug] != s:
            slug = f"{slug}-{hashlib.sha256(s.encode('utf-8')).hexdigest()[:4]}"
        seen_slugs[slug] = s
    return slug


def _md_cell(val: Any) -> str:
    s = str(val if val is not None else "")
    return s.replace("|", "\\|").replace("\r\n", "<br/>").replace("\n", "<br/>")


def _er_type(raw: str) -> str:
    base = re.split(r"[\s(]+", str(raw or "string").strip())[0]
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "", base)
    return cleaned or "string"


def _ts_type(raw: str) -> str:
    low = re.split(r"[\s(]+", str(raw or "string").strip().lower())[0]
    # 金融/高精度金额与 64 位大整数在 JS/TS 中一律编译为 string，避免 IEEE-754 浮点精度丢失
    if low in ("decimal", "numeric", "bigint", "int64"):
        return "string"
    if low in ("int", "integer", "int32", "smallint", "tinyint", "number", "float", "double", "float32", "float64"):
        return "number"
    if low in ("bool", "boolean"):
        return "boolean"
    if low in ("array", "list"):
        return "unknown[]"
    if low in ("object", "json", "jsonb", "map"):
        return "Record<string, unknown>"
    return "string"


def _oa_type(raw: str) -> Dict[str, Any]:
    low = re.split(r"[\s(]+", str(raw or "string").strip().lower())[0]
    if low in ("bigint", "int64"):
        return {"type": "integer", "format": "int64"}
    if low in ("int", "integer", "int32", "smallint", "tinyint"):
        return {"type": "integer", "format": "int32"}
    if low in ("decimal", "numeric"):
        return {"type": "string", "format": "decimal"}
    if low in ("number", "float", "double", "float32", "float64"):
        return {"type": "number"}
    if low in ("bool", "boolean"):
        return {"type": "boolean"}
    if low in ("array", "list"):
        return {"type": "array", "items": {}}
    if low in ("object", "json", "jsonb", "map"):
        return {"type": "object"}
    return {"type": "string"}


def _short_lbl(raw: Any, limit: int = 52) -> str:
    s = str(raw or "").replace('"', "'").strip()
    return (s[: limit - 1] + "…") if len(s) > limit else s


def compile_markdown(
    spec: Dict[str, Any],
    diagrams_dir: Path | None = None,
    source_sha256: str = "",
    preserve_custom_svg: bool = False,
) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    title = meta.get("title", "未命名需求")
    version = meta.get("version", "v1.0")
    tier = str(meta.get("tier", "standard")).capitalize()
    domains = ", ".join(meta.get("domains") or []) or "通用"
    today = dt.date.today().isoformat()

    owner = meta.get("owner")
    status = meta.get("status")
    meta_extra = ""
    if owner:
        meta_extra += f" ｜ Owner：{owner}"
    if status:
        meta_extra += f" ｜ 状态：`{status}`"

    sec_no = 0

    def next_h2(heading: str) -> str:
        nonlocal sec_no
        sec_no += 1
        return f"## {sec_no}. {heading}"

    sha_part = f" ｜ 源规格指纹：`{source_sha256}`" if source_sha256 else ""
    tier_cn = {"quick": "快闪版", "standard": "标准版", "deep": "深度版"}.get(str(meta.get("tier", "standard")).lower(), tier)
    out: List[str] = [
        f"# {title} 产品需求文档（{tier_cn}）",
        "",
        f"> 文档编号：`{meta.get('id', '-')}` ｜ 版本：`{version}` ｜ 档位：{tier_cn} ｜ 生成日期：`{today}`{meta_extra}{sha_part}  ",
        f"> **适用业务领域**：{domains}",
        "",
        next_h2("背景、方案选型与核心指标"),
        f"- **业务背景**：{meta.get('background', '-')}",
        f"- **核心目标**：{meta.get('objective', '-')}",
        "",
    ]

    if str(meta.get("tier","")).lower() in ("standard", "deep"):
        from outcome_checks import VALUE_FIELDS
        review = meta.get("value_review")
        review = review if isinstance(review, dict) else {}
        out.append("### 价值与范围审查")
        for key, label in zip(VALUE_FIELDS, ("用户问题与依据","已有能力与复用成本","最小交付","本期排除","成功指标与观察周期","决策")):
            out.append(f"- **{label}** {_md_cell(review.get(key) or '待确认')}")
        out.append("")

    glossary = meta.get("glossary") or []
    if glossary:
        out.append("### 名词解释")
        out.append("| 术语 | 定义与口径 |")
        out.append("| :--- | :--- |")
        for g in glossary:
            if not isinstance(g, dict):
                continue
            out.append(f"| `{_md_cell(g.get('term', ''))}` | {_md_cell(g.get('definition', ''))} |")
        out.append("")

    decisions = meta.get("decision_options") or []
    if decisions:
        out.append("### 方案选型摘要")
        out.append("| 候选方案 | 核心优点 | 成本 / 风险 | 结论 |")
        out.append("| :--- | :--- | :--- | :---: |")
        for d in decisions:
            if not isinstance(d, dict):
                continue
            out.append(
                f"| {_md_cell(d.get('option', ''))} | {_md_cell(d.get('pros', ''))} | "
                f"{_md_cell(d.get('cons', ''))} | **{_md_cell(d.get('decision', ''))}** |"
            )
        out.append("")

    metrics = meta.get("metrics") or []
    if metrics:
        has_window = any(isinstance(m, dict) and m.get("window") for m in metrics)
        if has_window:
            out.append("| 指标类型 | 指标名称 | 计算口径 | 目标值 | 观察周期 |")
            out.append("| :--- | :--- | :--- | :--- | :--- |")
            for m in metrics:
                if not isinstance(m, dict):
                    continue
                out.append(
                    f"| {_md_cell(m.get('type', ''))} | {_md_cell(m.get('name', ''))} | "
                    f"{_md_cell(m.get('formula', ''))} | {_md_cell(m.get('target', ''))} | {_md_cell(m.get('window') or '-')} |"
                )
        else:
            out.append("| 指标类型 | 指标名称 | 计算口径 | 目标值 |")
            out.append("| :--- | :--- | :--- | :--- |")
            for m in metrics:
                if not isinstance(m, dict):
                    continue
                out.append(
                    f"| {_md_cell(m.get('type', ''))} | {_md_cell(m.get('name', ''))} | "
                    f"{_md_cell(m.get('formula', ''))} | {_md_cell(m.get('target', ''))} |"
                )
        out.append("")

    systems = meta.get("systems") or []
    if systems:
        out.append("### 系统边界与多端架构")
        out.append("| 系统编号 | 系统名称 | 终端形态 | 路由前缀 | 目标岗位 | 职责边界说明 |")
        out.append("| :--- | :--- | :---: | :--- | :--- | :--- |")
        for sys_item in systems:
            if not isinstance(sys_item, dict):
                continue
            roles_str = "、".join(str(x) for x in (sys_item.get("target_roles") or [])) or "-"
            term_map = {"PC_WEB": "电脑端管理后台", "H5_MOBILE": "手机端网页", "MINI_PROGRAM": "小程序端", "PDA": "手持终端"}
            term_cn = term_map.get(str(sys_item.get("terminal", "PC_WEB")), str(sys_item.get("terminal", "电脑端")))
            out.append(
                f"| `{_md_cell(sys_item.get('id', '-'))}` | {_md_cell(sys_item.get('name', '-'))} | "
                f"{_md_cell(term_cn)} | `{_md_cell(sys_item.get('route_prefix', '/'))}` | "
                f"{_md_cell(roles_str)} | {_md_cell(sys_item.get('description', '-'))} |"
            )
        out.append("")

    oos = meta.get("out_of_scope") or []
    if oos:
        out.append("### 本期明确不做")
        for item in oos:
            out.append(f"- {item}")
        out.append("")

    if meta.get("requirements"):
        out.extend(["### 必做需求与验收范围", "| 编号 | 需求 | 来源 | 确认人 | 用例与页面 |", "|---|---|---|---|---|"])
        targets = {u["id"]: u.get("ui_target") or "-" for u in (spec.get("use_cases") or []) if isinstance(u, dict) and u.get("id")}
        for req in meta["requirements"]:
            if not isinstance(req, dict):
                continue
            links = "、".join(f"{uid} → {targets.get(uid, '-')}" for uid in (req.get("uc_refs") or []))
            values = [req.get(k, "-") for k in ("id", "title", "source", "confirmed_by")]
            out.append("| " + " | ".join(_md_cell(v) for v in values + [links]) + " |")
        out.append("")
    if meta.get("excluded_standard_modules"):
        out.append("本期排除模块　" + "、".join(map(str, meta["excluded_standard_modules"])))
        out.append("")

    if meta.get("waived_assertions"):
        out.append("### 已申请的规则豁免")
        for w in meta["waived_assertions"]:
            if isinstance(w, dict):
                out.append(f"- {_md_cell(w.get('id'))}（{_md_cell(w.get('scope'))}）"
                           f" {_md_cell(w.get('reason'))}。补偿措施为{_md_cell(w.get('compensation'))}，"
                           f"责任人 {_md_cell(w.get('owner'))}，批准记录 {_md_cell(w.get('approval'))}，"
                           f"有效期至 {_md_cell(w.get('expires_on'))}。")
        out.append("")

    accepted_risks = [r for r in (meta.get("accepted_risks") or []) if isinstance(r, dict)]
    if accepted_risks:
        out.append("### ⚠️ 业务风险提示与后续优化建议（已告知风险台账）")
        out.append("> 以下需求边界经评估存在一定业务或体验风险，因需求方确认本期按当前口径推进，特此在文档与原型抽屉同步标注建议，供评审与后续迭代参考。")
        out.append("")
        out.append("| 风险编号 | 需求场景与当前口径 | 潜在业务/合规风险 | 建议后续优化方案 | 关联页面 |")
        out.append("| :--- | :--- | :--- | :--- | :--- |")
        for idx, rk in enumerate(accepted_risks, 1):
            rid = rk.get("id") or f"RISK-{idx:03d}"
            out.append(
                f"| `{_md_cell(rid)}` | **{_md_cell(rk.get('scene', '-'))}**：{_md_cell(rk.get('user_decision', '-'))} | "
                f"{_md_cell(rk.get('risk', '-'))} | {_md_cell(rk.get('suggestion', '-'))} | `{_md_cell(rk.get('ui_target') or '全局')}` |"
            )
        out.append("")

    rollout = meta.get("rollout") or {}
    if isinstance(rollout, dict) and rollout:
        out.append("### 存量兼容、灰度开关与回滚方案")
        if rollout.get("feature_flag"):
            out.append(f"- **灰度开关**：`{rollout['feature_flag']}`")
        if rollout.get("legacy_migration"):
            out.append(f"- **存量兼容与迁移**：{rollout['legacy_migration']}")
        if rollout.get("rollback_plan"):
            out.append(f"- **一键回滚策略**：{rollout['rollback_plan']}")
        out.append("")

    deps = meta.get("dependencies") or []
    if deps:
        out.append("### 外部依赖与风险台账")
        out.append("| 依赖 / 风险项 | 关联团队 | 最晚需要时间 | 延期 / 降级预案 |")
        out.append("| :--- | :--- | :--- | :--- |")
        for dep in deps:
            if not isinstance(dep, dict):
                continue
            out.append(
                f"| {_md_cell(dep.get('item', ''))} | {_md_cell(dep.get('owner_team', '-'))} | "
                f"{_md_cell(dep.get('due_date', '-'))} | {_md_cell(dep.get('fallback', '-'))} |"
            )
        out.append("")

    ai_spec = spec.get("ai_spec") or {}
    if isinstance(ai_spec, dict) and ai_spec:
        out.append(next_h2("AI 工程规格：模型路由、RAG 权限、Agent 工具与评测门禁"))
        out.append(f"- **交互范式**：`{ai_spec.get('interaction_paradigm', '-')}`")
        if ai_spec.get("ai_necessity"):
            out.append(f"- **AI 必要性与确定性边界**：{ai_spec['ai_necessity']}")

        mr = ai_spec.get("model_routing") or {}
        if isinstance(mr, dict) and mr:
            out.append("### 模型路由与降级策略")
            cols = ["主模型", "备选降级模型", "单次超时"]
            vals = [
                f"`{_md_cell(mr.get('primary_model', '-'))}`",
                f"`{_md_cell(mr.get('fallback_model', '-'))}`",
                f"`{_md_cell(mr.get('timeout_ms', '-'))}` ms",
            ]
            if mr.get("temperature") is not None:
                cols.append("温度/采样")
                vals.append(f"`{_md_cell(mr.get('temperature'))}`")
            if mr.get("streaming") is not None:
                cols.append("流式策略")
                vals.append(_md_cell(mr.get("streaming")))
            out.append("| " + " | ".join(cols) + " |")
            out.append("| " + " | ".join([":---"] * len(cols)) + " |")
            out.append("| " + " | ".join(vals) + " |")
            out.append("")

        rc = ai_spec.get("rag_config") or {}
        if isinstance(rc, dict) and rc:
            out.append("### RAG 检索与权限隔离（Pre-filtering ACL）")
            out.append(f"- **检索前权限过滤（ACL）**：{rc.get('acl_filter', '-')}")
            chunk_line = f"- **切片与检索策略**：{rc.get('chunk_strategy', '-')}"
            if rc.get("hybrid_search") is not None:
                chunk_line += f" ｜ 混合检索：{rc.get('hybrid_search')}"
            out.append(chunk_line)
            score_line = f"- **低分拒答阈值与溯源**：最低分 `{rc.get('min_score_threshold', '-')}` ｜ 强制引用：`{rc.get('citation_required', False)}`"
            if rc.get("no_answer_fallback"):
                score_line += f" ｜ 拒答兜底：{rc.get('no_answer_fallback')}"
            out.append(score_line)
            out.append("")

        tools = ai_spec.get("agent_tools") or []
        if tools:
            out.append("### Agent 工具注册与 Human-in-the-loop 门禁")
            out.append("| 工具名 | 用途说明 | 读写属性 | 二次确认 | 最大步数 | 幂等键 / 回滚策略 |")
            out.append("| :--- | :--- | :---: | :---: | :---: | :--- |")
            for t in tools:
                if not isinstance(t, dict):
                    continue
                confirm = "是" if t.get("require_human_confirm") else "否"
                idem_rb = f"`{_md_cell(t.get('idempotency_key', '-'))}` / {_md_cell(t.get('rollback_policy', '-'))}"
                out.append(
                    f"| `{_md_cell(t.get('name', '-'))}` | {_md_cell(t.get('purpose', '-'))} | "
                    f"`{_md_cell(t.get('access', '-'))}` | {confirm} | "
                    f"`{_md_cell(t.get('max_steps', '-'))}` | {idem_rb} |"
                )
            out.append("")

        eg = ai_spec.get("eval_gates") or {}
        if isinstance(eg, dict) and eg:
            out.append("### 离线与在线评测门禁（Eval Gates）")
            out.append(f"- **黄金评测集规模**：`{eg.get('golden_dataset_size', '-')}` 条")
            pt = eg.get("pass_thresholds") or {}
            if isinstance(pt, dict) and pt:
                pt_str = "；".join(f"`{k}`: {v}" for k, v in pt.items())
                out.append(f"- **上线通过阈值**：{pt_str}")
            out.append(f"- **未达标阻断规则**：{eg.get('release_blocker', '-')}")
            if eg.get("redteam_cases"):
                out.append(f"- **对抗红队用例**：{eg['redteam_cases']}")
            out.append("")

        gr = ai_spec.get("guardrails") or {}
        if isinstance(gr, dict) and gr:
            out.append("### AI 安全护栏与输出契约")
            out.append(f"- **Prompt 注入防御**：{gr.get('prompt_injection_defense', '-')}")
            out.append(f"- **PII 脱敏策略**：{gr.get('pii_masking', '-')}")
            out.append(f"- **结构化输出契约**：{gr.get('output_schema', '-')}")
            if gr.get("compliance_filter"):
                out.append(f"- **内容合规过滤**：{gr['compliance_filter']}")
            out.append("")

        cs = ai_spec.get("cost_sla") or {}
        if isinstance(cs, dict) and cs:
            out.append("### 延迟 SLA 与 Token 成本熔断")
            out.append(
                f"- **首字延迟 TTFT P95**：`{cs.get('ttft_p95_ms', '-')}` ms ｜ **TPOT P95**：`{cs.get('tpot_p95_ms', '-')}` ms"
            )
            out.append(f"- **单次 / 租户日上限**：单次 `{cs.get('max_tokens_per_run', '-')}` tokens ｜ 日配额：{cs.get('tenant_daily_quota', '-')}")
            out.append(f"- **超限降级策略**：{cs.get('degradation_policy', '-')}")
            out.append("")

        df = ai_spec.get("data_flywheel") or {}
        if isinstance(df, dict) and df:
            out.append("### 数据飞轮与 Badcase 闭环")
            out.append(f"- **反馈埋点**：{df.get('feedback_signals', '-')}")
            out.append(f"- **Badcase 归因流**：{df.get('badcase_triage', '-')}")
            out.append(f"- **回归评测节奏**：{df.get('eval_regression_cadence', '-')}")
            out.append("")

    if diagrams_dir:
        svg_map, diagram_catalog = ensure_all_diagrams(spec, diagrams_dir, preserve_custom_svg=preserve_custom_svg)
    else:
        svg_map, diagram_catalog = {}, build_diagram_catalog(spec)
    diag_cfg = spec.get("diagrams_config") if isinstance(spec.get("diagrams_config"), dict) else {}
    hidden_diags = {str(x).upper() for x in (diag_cfg.get("hide") or []) if x}

    def _emit_diagram_block(diag_id: str, alt_title: str, mermaid_lines: List[str]) -> None:
        svg_name = svg_map.get(diag_id)
        if svg_name:
            out.append(f"![{alt_title}](./diagrams/{svg_name})")
            out.append("")
            out.append("<details>")
            out.append("<summary>展开查看图表定义源码（供二次编辑）</summary>")
            out.append("")
            out.append("```mermaid")
            out.extend(mermaid_lines)
            out.append("```")
            out.append("")
            out.append("</details>")
            out.append("")
        else:
            out.append("```mermaid")
            out.extend(mermaid_lines)
            out.append("```")
            out.append("")

    has_scenario_flows = bool([bf for bf in (spec.get("business_flows") or []) if isinstance(bf, dict)])
    visible_svg_count = sum(1 for k in svg_map if str(k).upper() not in hidden_diags)
    out.append(next_h2("系统全景与核心业务视图（基础图 + 场景泳道图）" if has_scenario_flows else "系统全景与七类核心业务视图"))
    if has_scenario_flows and svg_map:
        diag_note = (
            f"> **图表阅读说明**：以下业务视图已按「业务场景流程 + 结构与数据图」分组生成 {visible_svg_count} 张独立纯矢量 SVG 图片并直接内嵌展示，"
            "在任意 AI 工具与浏览器中均可直接清晰浏览。"
        )
    elif len(svg_map) >= 7:
        diag_note = (
            "> **图表阅读说明**：以下七类视图（核心业务闭环流程图、功能树与页面总账、跨角色职责与泳道图、核心交互时序图、系统边界与数据流架构图、核心实体关系图、状态机正逆流转图）"
            "已全部生成独立纯矢量 SVG 图片并直接内嵌展示，在任意 AI 工具与浏览器中均可直接清晰浏览。"
        )
    elif svg_map:
        diag_note = (
            f"> **图表阅读说明**：以下视图已生成 {len(svg_map)} 类独立纯矢量 SVG 图片（其余以 Mermaid 源码展示）。"
        )
    else:
        diag_note = (
            "> **图表阅读说明**：以下视图以 Mermaid 源码展示（指定 `--diagrams-dir` 可同步生成独立纯矢量 SVG 图片）。"
        )
    out.append(diag_note)
    out.append("")

    # DIAG-00: 核心业务闭环流程图
    out.append("### DIAG-00：核心业务闭环流程图（含判断分支与下游承接）")
    biz_flows = [f for f in (spec.get("business_flows") or []) if isinstance(f, dict) and (f.get("steps") or [])]
    m_d0: List[str] = ["flowchart LR"]
    if biz_flows:
        for f_idx, fl in enumerate(biz_flows[:2]):
            prefix = f"F{f_idx}_"
            for st in fl.get("steps") or []:
                if not isinstance(st, dict):
                    continue
                sid = re.sub(r"[^A-Za-z0-9_]", "_", str(st.get("id") or "S"))
                slbl = str(st.get("label") or sid).replace('"', "'")
                skind = str(st.get("kind") or "action")
                if skind == "decision":
                    m_d0.append(f'  {prefix}{sid}{{"{slbl}"}}')
                else:
                    m_d0.append(f'  {prefix}{sid}["{slbl}"]')
                for nxt in st.get("next") or []:
                    nid = re.sub(r"[^A-Za-z0-9_]", "_", str(nxt))
                    m_d0.append(f"  {prefix}{sid} --> {prefix}{nid}")
                for br in st.get("branches") or []:
                    if isinstance(br, dict) and br.get("to"):
                        tid = re.sub(r"[^A-Za-z0-9_]", "_", str(br["to"]))
                        clbl = str(br.get("condition") or "").replace('"', "'")
                        m_d0.append(f'  {prefix}{sid} -->|"{clbl}"| {prefix}{tid}')
    else:
        ucs_d0 = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
        u0_title = str(ucs_d0[0].get("title") or "发起核心操作").replace('"', "'") if ucs_d0 else "发起核心操作"
        m_d0.append(f'  S1(["{u0_title}"]) --> S2{{"规则与权限校验"}}')
        m_d0.append('  S2 -->|"通过"| S3["状态更新与数据落库"] --> S4(["下游联动承接与反馈"])')
        m_d0.append('  S2 -->|"不通过"| S_ERR["人话拦截提示与回流修正"]')
    _emit_diagram_block("DIAG-00", "DIAG-00 核心业务闭环全景流程图", m_d0)

    # 动态业务场景泳道图：有几个真实业务场景就输出几张独立跨角色流程图
    scenario_items = [it for it in diagram_catalog if it.get("group") == "scenario" and it.get("id") != "DIAG-00"]
    for s_it in scenario_items:
        sid = s_it["id"]
        sname = s_it["name"]
        sdesc = s_it.get("desc") or ""
        s_svg = svg_map.get(sid)
        out.append(f"### {sid}：{sname}")
        if sdesc:
            out.append(f"> {sdesc}")
            out.append("")
        if s_svg:
            out.append(f"![{sid} {sname}](./diagrams/{s_svg})")
            out.append("")

    # DIAG-01: 业务功能树与页面总账视图
    out.append("### DIAG-01：业务功能树与页面总账视图")
    page_ledger = spec.get("page_ledger") or []
    m_d1: List[str] = ["flowchart LR"]
    root_lbl = str(title).replace('"', "'")
    m_d1.append(f'  ROOT["{root_lbl}"]')
    if page_ledger:
        for l1_idx, grp in enumerate(page_ledger):
            if not isinstance(grp, dict):
                continue
            l1_id = f"L1_{l1_idx}"
            l1_lbl = str(grp.get("l1") or f"模块{l1_idx + 1}").replace('"', "'")
            l2_lbl = str(grp.get("l2") or "").replace('"', "'")
            grp_title = f"{l1_lbl} / {l2_lbl}" if l2_lbl else l1_lbl
            m_d1.append(f'  ROOT --> {l1_id}["{grp_title}"]')
            for p_idx, pg in enumerate(grp.get("pages") or []):
                if not isinstance(pg, dict):
                    continue
                pid = f"PG_{l1_idx}_{p_idx}"
                pname = str(pg.get("name") or pg.get("id") or "页面").replace('"', "'")
                m_d1.append(f'  {l1_id} --> {pid}["{pname}"]')
    else:
        terms_map: Dict[str, List[Dict[str, Any]]] = {}
        for uc in spec.get("use_cases") or []:
            if isinstance(uc, dict):
                term = str(uc.get("terminal") or uc.get("role") or "核心功能")
                terms_map.setdefault(term, []).append(uc)
        for t_idx, (term, ulist) in enumerate(terms_map.items()):
            tid = f"MOD_{t_idx}"
            m_d1.append(f'  ROOT --> {tid}["{term.replace(chr(34), chr(39))}"]')
            for u_idx, uc in enumerate(ulist[:12]):
                uid = re.sub(r"[^A-Za-z0-9_]", "_", str(uc.get("id", f"U{u_idx}")))
                ulbl = f"{uc.get('id')}: {str(uc.get('title', ''))[:24]}".replace('"', "'")
                m_d1.append(f'  {tid} --> {uid}["{ulbl}"]')
    _emit_diagram_block("DIAG-01", "DIAG-01 业务功能树与页面总账视图", m_d1)

    if page_ledger:
        has_sys = any(isinstance(g, dict) and g.get("system_id") for g in page_ledger)
        if has_sys:
            out.append("| 所属系统/端 | 一级域 (L1) | 二级模块 (L2) | 页面 ID | 页面名称 | 关联用例 |")
            out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        else:
            out.append("| 一级域 (L1) | 二级模块 (L2) | 页面 ID | 页面名称 | 关联用例 |")
            out.append("| :--- | :--- | :--- | :--- | :--- |")
        for grp in page_ledger:
            if not isinstance(grp, dict):
                continue
            sys_cell = f"`{_md_cell(grp.get('system_id') or '-')}`"
            for pg in grp.get("pages") or []:
                if not isinstance(pg, dict):
                    continue
                refs = ", ".join(f"`{r}`" for r in (pg.get("uc_refs") or [])) or "-"
                if has_sys:
                    out.append(
                        f"| {sys_cell} | {_md_cell(grp.get('l1', '-'))} | {_md_cell(grp.get('l2', '-'))} | "
                        f"`{_md_cell(pg.get('id', '-'))}` | {_md_cell(pg.get('name', '-'))} | {refs} |"
                    )
                else:
                    out.append(
                        f"| {_md_cell(grp.get('l1', '-'))} | {_md_cell(grp.get('l2', '-'))} | "
                        f"`{_md_cell(pg.get('id', '-'))}` | {_md_cell(pg.get('name', '-'))} | {refs} |"
                    )
        out.append("")

    # DIAG-02: 端到端跨角色业务泳道流程图（仅按职责分泳道，严禁按 UC 编号强串假顺序或乱连逆向补偿）
    ucs_all = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
    roles_all = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
    events_all = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    role_name_map = {str(r.get("id")): str(r.get("name") or r.get("id")) for r in roles_all if r.get("id")}
    rev_evts = [e for e in events_all if e.get("direction") == "reverse"]
    if "DIAG-02" not in hidden_diags:
        out.append("### DIAG-02：端到端跨角色业务泳道流程图")
        m_d2: List[str] = ["flowchart TD"]
        lane_ucs: Dict[str, List[Dict[str, Any]]] = {}
        for uc in ucs_all:
            rid = str(uc.get("role") or "SYSTEM")
            lane_ucs.setdefault(rid, []).append(uc)
        for rid, ulist in lane_ucs.items():
            safe_rid = re.sub(r"[^A-Za-z0-9_]", "_", rid)
            rname = role_name_map.get(rid, rid).replace('"', "'")
            m_d2.append(f'  subgraph LANE_{safe_rid}["{rname}"]')
            for uc in ulist:
                nid = re.sub(r"[^A-Za-z0-9_]", "_", str(uc.get("id", "UC")))
                lbl = _short_lbl(f"{uc.get('title', uc.get('id'))}", 44)
                m_d2.append(f'    {nid}["{lbl}"]')
            m_d2.append("  end")
        if rev_evts:
            rev_names = "、".join(str(e.get("name") or e.get("id")) for e in rev_evts[:6]).replace('"', "'")
            m_d2.append(f'  %% 逆向与异常兜底闭环：{rev_names}（跨角色先后流转详见 DIAG-00）')
        _emit_diagram_block("DIAG-02", "DIAG-02 端到端跨角色业务泳道流程图", m_d2)

    # DIAG-03: 核心业务交互时序图（优先与真实 sequence_flows 同源）
    if "DIAG-03" not in hidden_diags:
        out.append("### DIAG-03：核心业务交互时序图")
        seq_flows = [s for s in (spec.get("sequence_flows") or []) if isinstance(s, dict) and (s.get("messages") or [])]
        if seq_flows:
            sf0 = seq_flows[0]
            m_d3 = ["sequenceDiagram"]
            p_ids: Dict[str, str] = {}
            for idx_p, pname in enumerate(sf0.get("participants") or []):
                ps = str(pname).strip()
                if not ps:
                    continue
                pid_s = f"P{idx_p}"
                p_ids[ps] = pid_s
                m_d3.append(f"  participant {pid_s} as {ps}")
            for idx_m, msg in enumerate(sf0.get("messages") or [], 1):
                if not isinstance(msg, dict) or not msg.get("from") or not msg.get("to"):
                    continue
                s_id = p_ids.get(str(msg["from"]), str(msg["from"]))
                t_id = p_ids.get(str(msg["to"]), str(msg["to"]))
                arrow = "-->>" if str(msg.get("kind") or "") in ("return", "error") else "->>"
                lbl_m = _short_lbl(msg.get("label") or "处理", 44)
                m_d3.append(f"  {s_id}{arrow}{t_id}: {idx_m}. {lbl_m}")
        else:
            first_role = role_name_map.get(str(ucs_all[0].get("role")), "业务操作人") if ucs_all else "业务操作人"
            first_act = _short_lbl(ucs_all[0].get("title", "提交核心业务单据"), 28) if ucs_all else "提交核心业务单据"
            m_d3 = [
                "sequenceDiagram",
                f"  participant User as {first_role}",
                "  participant Web as 业务工作台前端",
                "  participant Svc as 核心业务服务",
                "  participant Store as 业务数据与审计账本",
                f"  User->>Web: 1. 发起「{first_act}」",
                "  Web->>Svc: 2. 提交请求并校验权限与必填项",
                "  Svc->>Store: 3. 校验业务状态流转并保存单据与日志",
                "  Store-->>Svc: 4. 返回保存成功与最新状态",
                "  Svc-->>Web: 5. 返回处理结果与下一步流转指引",
                "  Web-->>User: 6. 刷新页面状态并提示操作完成",
            ]
        _emit_diagram_block("DIAG-03", "DIAG-03 核心业务交互时序图", m_d3)

    # DIAG-04: 系统边界与同步/异步数据流架构图（严格依据 meta.systems，不虚构移动端）
    if "DIAG-04" not in hidden_diags:
        out.append("### DIAG-04：系统边界与数据流架构图")
        m_d4 = ["flowchart LR"]
        sys_items = [s for s in (meta.get("systems") or []) if isinstance(s, dict) and s.get("name")]
        ui_lbl = " / ".join(str(s["name"]) for s in sys_items[:4]) if sys_items else "Web 业务工作台（PC 端）"
        m_d4.append(f'  UI["{_short_lbl(ui_lbl, 48)}"] -->|"请求校验与防重提交"| SVC["核心业务服务（权限校验 + 状态控制）"]')
        ents_all = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
        if ents_all:
            ent_lbl = " / ".join(str(e.get("name") or e.get("id")) for e in ents_all[:4])
            extra = f" 等 {len(ents_all)} 个核心实体" if len(ents_all) > 4 else ""
            m_d4.append(f'  SVC -->|"事务持久化"| DB[("主业务库与审计账本\\n{ent_lbl}{extra}")]')
        else:
            m_d4.append('  SVC -->|"事务持久化"| DB[("主业务库与审计账本")]')
        if events_all:
            m_d4.append('  SVC -->|"可靠异步消息"| MQ["异步事件队列（失败重试与异常兜底）"]')
            fwd_cnt = sum(1 for e in events_all if e.get("direction") == "forward")
            rev_cnt = sum(1 for e in events_all if e.get("direction") == "reverse")
            m_d4.append(f'  MQ -->|"正向 {fwd_cnt} 类 / 逆向 {rev_cnt} 类"| COMP["下游履约、对账与逆向补偿"]')
        if isinstance(spec.get("ai_spec"), dict) and spec.get("ai_spec"):
            m_d4.append('  SVC -->|"权限过滤与额度管控"| LLM["智能推理与知识检索网关"]')
        deps_all = meta.get("dependencies") or []
        if deps_all:
            dep0 = _short_lbl(deps_all[0].get("item", "外部渠道与协同系统"), 40) if isinstance(deps_all[0], dict) else "外部依赖"
            m_d4.append(f'  SVC <-->|"幂等回调与同步"| EXT["{dep0}"]')
        _emit_diagram_block("DIAG-04", "DIAG-04 系统边界与数据流架构图", m_d4)

    roles = spec.get("roles") or []
    if roles:
        out.append(next_h2("角色与四维权限矩阵"))
        out.append("| 角色编号 | 角色名称 | 功能权限 | 数据隔离范围 | 敏感字段脱敏 | 审批分离要求 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for r in roles:
            if not isinstance(r, dict):
                continue
            perms = "、".join(str(x) for x in (r.get("permissions") or []))
            out.append(
                f"| `{_md_cell(r.get('id'))}` | {_md_cell(r.get('name'))} | {_md_cell(perms)} | "
                f"{_md_cell(r.get('data_scope', '-'))} | {_md_cell(r.get('sensitive_masking', '-'))} | "
                f"{_md_cell(r.get('approval_separation', '-'))} |"
            )
        out.append("")

    entities = spec.get("entities") or []
    if entities:
        out.append(next_h2("核心业务实体、主子表关系与约束（DIAG-05：实体关系图）"))
        m_d5: List[str] = ["erDiagram"]
        ent_id_set = {str(e.get("id")) for e in entities if isinstance(e, dict) and e.get("id")}
        er_relations: List[str] = []
        for ent in entities:
            if not isinstance(ent, dict):
                continue
            eid = str(ent.get("id", "ENTITY"))
            m_d5.append(f"  {eid} {{")
            fields_list = [f for f in (ent.get("fields") or []) if isinstance(f, dict) and f.get("name")]
            has_id_pk = any(
                f.get("unique") and (str(f.get("name")) == "id" or str(f.get("name")).endswith("_id"))
                for f in fields_list
            )
            pk_assigned = False
            for f in fields_list:
                fname = str(f.get("name"))
                key_tag = ""
                if f.get("unique"):
                    if not pk_assigned and (not has_id_pk or fname == "id" or fname.endswith("_id")):
                        key_tag = " PK"
                        pk_assigned = True
                    else:
                        key_tag = " UK"
                m_d5.append(f"    {_er_type(str(f.get('type', 'string')))} {fname}{key_tag}")
            m_d5.append("  }")
            parent_ref = str(ent.get("parent_entity") or "").strip()
            if parent_ref and parent_ref in ent_id_set and parent_ref != eid:
                er_relations.append(f"  {parent_ref} ||--o{{ {eid} : contains")
            else:
                for f in fields_list:
                    fn = str(f.get("name"))
                    if fn.endswith("_id") and not f.get("unique"):
                        cand_parent = "ENT_" + fn[:-3].upper()
                        if cand_parent in ent_id_set and cand_parent != eid:
                            rel_line = f"  {cand_parent} ||--o{{ {eid} : links"
                            if rel_line not in er_relations:
                                er_relations.append(rel_line)
        m_d5.extend(er_relations)
        _emit_diagram_block("DIAG-05", "DIAG-05 核心实体 ER 与主子表关系图", m_d5)
        out.append("| 实体 | 幂等键 | 字段名 | 类型 / 精度 | 必填 | 说明 |")
        out.append("| :--- | :--- | :--- | :--- | :---: | :--- |")
        for ent in entities:
            if not isinstance(ent, dict):
                continue
            eid = ent.get("id")
            idem = ent.get("idempotency_key") or "-"
            for f in ent.get("fields") or []:
                if not isinstance(f, dict):
                    continue
                tp = str(f.get("type", ""))
                if f.get("max_len"):
                    tp = f"{tp}({f['max_len']})"
                if f.get("precision"):
                    tp = f"{tp} ({f['precision']})"
                req = "是" if f.get("required") else "否"
                desc_parts = [str(f.get("description", "")).strip()]
                if f.get("enum_values"):
                    ev = " / ".join(str(x) for x in (f.get("enum_values") or []))
                    desc_parts.append(f"枚举：[{ev}]")
                if f.get("default") not in (None, ""):
                    desc_parts.append(f"默认：{f.get('default')}")
                if f.get("foreign_key"):
                    desc_parts.append(f"外键：{f.get('foreign_key')}")
                if f.get("delete_policy"):
                    desc_parts.append(f"删除策略：{f.get('delete_policy')}")
                if f.get("index"):
                    desc_parts.append(f"索引：{f.get('index')}")
                out.append(
                    f"| `{_md_cell(eid)}` | `{_md_cell(idem)}` | `{_md_cell(f.get('name'))}` | "
                    f"`{_md_cell(tp)}` | {req} | {_md_cell('；'.join(p for p in desc_parts if p))} |"
                )
        ent_meta_notes: List[str] = []
        for ent in entities:
            if not isinstance(ent, dict):
                continue
            parts_m: List[str] = []
            if ent.get("indexes"):
                parts_m.append("索引：" + "；".join(str(x) for x in ent["indexes"]))
            if ent.get("audit_fields"):
                parts_m.append("公共审计字段：" + "、".join(str(x) for x in ent["audit_fields"]))
            if parts_m:
                ent_meta_notes.append(f"- `{ent.get('id')}`（{ent.get('name', '')}）：{' ｜ '.join(parts_m)}")
        if ent_meta_notes:
            out.append("")
            out.append("### 实体索引与公共审计字段规范")
            out.extend(ent_meta_notes)
        out.append("")

    sms = spec.get("state_machines") or []
    if sms:
        out.append(next_h2("状态机与时间驱动规则（DIAG-06：正逆状态流转图）"))
        if svg_map.get("DIAG-06"):
            out.append(f"![DIAG-06 核心实体状态机与正逆流转图](./diagrams/{svg_map['DIAG-06']})")
            out.append("")
        for sm in sms:
            if not isinstance(sm, dict):
                continue
            out.append(f"### {sm.get('name')}（关联实体：`{sm.get('entity')}`）")
            terms_ordered: List[str] = []
            for term in sm.get("terminals") or []:
                if term and str(term) not in terms_ordered:
                    terms_ordered.append(str(term))
            for st in sm.get("states") or []:
                if isinstance(st, dict) and st.get("type") == "terminal" and st.get("id"):
                    sid = str(st["id"])
                    if sid not in terms_ordered:
                        terms_ordered.append(sid)

            m_sm: List[str] = ["stateDiagram-v2", f"  [*] --> {sm.get('initial')}"]
            for tr in sm.get("transitions") or []:
                if not isinstance(tr, dict):
                    continue
                trig = str(tr.get("trigger") or "").replace("\n", " ").replace(":", "：").strip() or "流转"
                m_sm.append(f"  {tr.get('from')} --> {tr.get('to')} : {trig}")
            for term in terms_ordered:
                m_sm.append(f"  {term} --> [*]")
            out.append("<details>")
            out.append("<summary>展开查看状态机 Mermaid 源码</summary>")
            out.append("")
            out.append("```mermaid")
            out.extend(m_sm)
            out.append("```")
            out.append("")
            out.append("</details>")
            out.append("")

            timed = [st for st in (sm.get("states") or []) if isinstance(st, dict) and st.get("timeout_rule")]
            if timed:
                out.append("| 状态 | 类型 | 超时 / 转换前预警规则 |")
                out.append("| :--- | :---: | :--- |")
                for st in timed:
                    out.append(
                        f"| `{_md_cell(st.get('id'))}`（{_md_cell(st.get('label', ''))}） | "
                        f"`{_md_cell(st.get('type'))}` | {_md_cell(st.get('timeout_rule'))} |"
                    )
                out.append("")

            out.append("| 源状态 | 目标状态 | 触发事件 | 前置 Guard | 后置动作与回滚 |")
            out.append("| :--- | :--- | :--- | :--- | :--- |")
            for tr in sm.get("transitions") or []:
                if not isinstance(tr, dict):
                    continue
                effects = "；".join(str(x) for x in (tr.get("side_effects") or []))
                rb = tr.get("rollback") or "-"
                out.append(
                    f"| `{_md_cell(tr.get('from'))}` | `{_md_cell(tr.get('to'))}` | "
                    f"{_md_cell(tr.get('trigger'))} | {_md_cell(tr.get('guard', '-'))} | "
                    f"{_md_cell(effects)}；回滚：{_md_cell(rb)} |"
                )
            out.append("")

    events = spec.get("events") or []
    if events:
        out.append(next_h2("生命周期事件目录与正逆联动"))
        has_delivery = any(isinstance(ev, dict) and (ev.get("delivery_mode") or ev.get("idempotency_key") or ev.get("retry_policy")) for ev in events)
        if has_delivery:
            out.append("| 事件 ID | 方向 | 配对事件 | 状态机 / 关联规则 | 投递模式 / 幂等键 | 事件名称与触发时机 | 重试与补偿兜底 | 通知与指标 |")
            out.append("| :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |")
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                mode = ev.get("delivery_mode") or "-"
                ikey = ev.get("idempotency_key") or "-"
                retry = ev.get("retry_policy")
                comp = ev.get("compensation", "-")
                comp_full = f"{retry}；{comp}" if retry else comp
                sm_rules = ", ".join([str(ev.get("state_machine") or "-")] + [str(r) for r in (ev.get("rules") or [])])
                metrics_txt = "；".join(str(m) for m in (ev.get("metrics") or []))
                notif = str(ev.get("notification", "-"))
                notif_full = f"{notif}（指标：{metrics_txt}）" if metrics_txt else notif
                out.append(
                    f"| `{_md_cell(ev.get('id'))}` | `{_md_cell(ev.get('direction'))}` | "
                    f"`{_md_cell(ev.get('paired_event') or '-')}` | `{_md_cell(sm_rules)}` | "
                    f"`{_md_cell(mode)}` / `{_md_cell(ikey)}` | "
                    f"{_md_cell(ev.get('name'))}（{_md_cell(ev.get('trigger'))}） | "
                    f"{_md_cell(comp_full)} | {_md_cell(notif_full)} |"
                )
        else:
            out.append("| 事件 ID | 方向 | 配对事件 | 关联状态机/规则 | 事件名称 | 触发时机 | 补偿与兜底 | 通知策略 |")
            out.append("| :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- |")
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                sm_rules = ", ".join([str(ev.get("state_machine") or "-")] + [str(r) for r in (ev.get("rules") or [])])
                out.append(
                    f"| `{_md_cell(ev.get('id'))}` | `{_md_cell(ev.get('direction'))}` | "
                    f"`{_md_cell(ev.get('paired_event') or '-')}` | `{_md_cell(sm_rules)}` | "
                    f"{_md_cell(ev.get('name'))} | {_md_cell(ev.get('trigger'))} | "
                    f"{_md_cell(ev.get('compensation', '-'))} | {_md_cell(ev.get('notification', '-'))} |"
                )
        out.append("")

    dms = spec.get("decision_matrices") or []
    if dms:
        out.append(next_h2("二维交叉决策矩阵"))
        for dm in dms:
            if not isinstance(dm, dict):
                continue
            out.append(f"### `{dm.get('id')}` {dm.get('name')}")
            xs = [str(x) for x in (dm.get("x_values") or [])]
            ys = [str(y) for y in (dm.get("y_values") or [])]
            cells = dm.get("cells") or {}
            header = f"| {_md_cell(dm.get('y_axis', 'Y'))} \\\\ {_md_cell(dm.get('x_axis', 'X'))} | " + " | ".join(_md_cell(x) for x in xs) + " |"
            sep = "| :--- | " + " | ".join([":---"] * len(xs)) + " |"
            out.extend([header, sep])
            for y in ys:
                vals = [_md_cell(cells.get(f"{y}|{x}", "-")) for x in xs]
                out.append(f"| **{_md_cell(y)}** | " + " | ".join(vals) + " |")
            out.append("")

    brs = spec.get("business_rules") or []
    if brs:
        out.append(next_h2("核心业务规则与精度口径（BR）"))
        has_rounding = any(isinstance(b, dict) and b.get("rounding_policy") for b in brs)
        if has_rounding:
            out.append("| 规则 ID | 级别 | 规则名称 | 公式 / 约束口径 | 舍入与尾差策略 |")
            out.append("| :--- | :---: | :--- | :--- | :--- |")
            for b in brs:
                if not isinstance(b, dict):
                    continue
                out.append(
                    f"| `{_md_cell(b.get('id'))}` | {_md_cell(b.get('severity', 'P0'))} | {_md_cell(b.get('title'))} | "
                    f"{_md_cell(b.get('formula_or_constraint'))} | {_md_cell(b.get('rounding_policy') or '-')} |"
                )
        else:
            out.append("| 规则 ID | 级别 | 规则名称 | 公式 / 约束口径 |")
            out.append("| :--- | :---: | :--- | :--- |")
            for b in brs:
                if not isinstance(b, dict):
                    continue
                out.append(
                    f"| `{_md_cell(b.get('id'))}` | {_md_cell(b.get('severity', 'P0'))} | "
                    f"{_md_cell(b.get('title'))} | {_md_cell(b.get('formula_or_constraint'))} |"
                )
        out.append("")

    ucs = spec.get("use_cases") or []
    tech_error_rows: List[Tuple[str, str, str, str]] = []
    if ucs:
        out.append(next_h2("功能用例与操作流转说明"))
        for uc in ucs:
            if not isinstance(uc, dict):
                continue
            rlabel = role_name_map.get(str(uc.get("role")), str(uc.get("role") or "-"))
            out.append(f"### `{uc.get('id')}` {uc.get('title')}（{uc.get('priority', 'P1')}）")
            out.append(f"- **使用角色与终端**：{rlabel} / {uc.get('terminal', '-')} ｜ **对应页面**：{uc.get('ui_target', '-')}")
            out.append(f"- **前置条件**：{'；'.join(str(x) for x in (uc.get('preconditions') or [])) or '满足角色权限与单据状态要求'}")
            out.append("- **操作步骤**：")
            for idx, step in enumerate(uc.get("steps") or [], 1):
                out.append(f"  {idx}. {step}")
            in_fields = uc.get("input_fields") or []
            if in_fields:
                out.append("- **表单输入与校验规则**：")
                out.append("")
                out.append("  | 字段 | 类型 | 必填 | 默认值 | 校验规则 | 异常提示 |")
                out.append("  | :--- | :--- | :---: | :--- | :--- | :--- |")
                for fld in in_fields:
                    if not isinstance(fld, dict):
                        continue
                    req = "是" if fld.get("required") else "否"
                    out.append(
                        f"  | {_md_cell(fld.get('label') or fld.get('name', ''))} | {_md_cell(fld.get('type', ''))} | {req} | "
                        f"{_md_cell(fld.get('default', '-'))} | {_md_cell(fld.get('rule', '-'))} | {_md_cell(fld.get('error_tip', '-'))} |"
                    )
                out.append("")
            if uc.get("interaction_notes"):
                out.append(f"- **关键交互边界**：{uc['interaction_notes']}")
            excs = uc.get("exceptions") or []
            if excs:
                out.append("- **异常场景、页面提示与解决方案**：")
                out.append("")
                out.append("  | 异常场景 | 页面提示文案 | 用户/系统解决方案 |")
                out.append("  | :--- | :--- | :--- |")
                for ex in excs:
                    if not isinstance(ex, dict):
                        continue
                    ec = str(ex.get("error_code") or "").strip()
                    umsg = str(ex.get("user_message") or ex.get("handling") or "-")
                    sol = str(ex.get("solution") or ex.get("handling") or "按提示修正后重试")
                    if ec:
                        tech_error_rows.append((str(uc.get("id", "-")), ec, str(ex.get("scenario", "-")), umsg))
                    out.append(
                        f"  | {_md_cell(ex.get('scenario', '-'))} | {_md_cell(umsg)} | {_md_cell(sol)} |"
                    )
                out.append("")
            post_txt = "；".join(str(x) for x in (uc.get("postconditions") or [])) or "按本页规则返回结果"
            next_step = str(uc.get("next_step") or "").strip()
            out.append(f"- **后置条件（完成后结果）**：{post_txt}")
            if uc.get("operation"):
                label = {"read":"查询", "write":"写入", "config":"配置", "agent":"智能体执行",
                         "approval":"审批", "quantity":"数量或金额变动"}.get(uc["operation"], "待确认")
                out.append(f"- **操作类型** {label}")
            if uc.get("effect_deltas"):
                if uc.get("effect_sample"):
                    out.append(f"- **样例输入** {_md_cell(uc['effect_sample'])}")
                values = "、".join(f"{_md_cell(k)} {v:+d}" for k, v in uc["effect_deltas"].items())
                out.append(f"- **验收样例变化量** {values}。核对归属、对照对象、关联记录，刷新及重试后再次核对。")
            if next_step:
                out.append(f"- **下一步流转去向**：{next_step}")
            acs = uc.get("acceptance_criteria") or []
            if acs:
                out.append("- **验收标准**：")
                for idx, ac in enumerate(acs, 1):
                    out.append(f"  - [ ] `{uc.get('id')}-AC-{idx}`：{ac}")
            out.append(
                f"- **关联业务规则**：{', '.join(f'`{r}`' for r in (uc.get('rules') or [])) or '-'}"
            )
            out.append("")

    # 补充生产级交付章节（主数据、核心算法、业财分录与量化 SLA）
    mdata = spec.get("master_data") or []
    if mdata:
        out.append(next_h2("基础资料维护范围"))
        out.append("| 关联实体 | 数据域说明 | 允许操作 |")
        out.append("| :--- | :--- | :--- |")
        for md_item in mdata:
            if not isinstance(md_item, dict):
                continue
            ops = "、".join(str(x) for x in (md_item.get("crud_ops") or []))
            out.append(f"| `{_md_cell(md_item.get('entity_ref', '-'))}` | {_md_cell(md_item.get('scope', '-'))} | {_md_cell(ops)} |")
        out.append("")

    algs = spec.get("algorithms") or []
    if algs:
        out.append(next_h2("核心业务算法与计算公式"))
        out.append("| 算法编号 | 算法名称 | 输入参数 | 精确公式 | 极值与边界处理 |")
        out.append("| :--- | :--- | :--- | :--- | :--- |")
        for alg in algs:
            if not isinstance(alg, dict):
                continue
            ins = "、".join(str(x) for x in (alg.get("inputs") or []))
            out.append(
                f"| `{_md_cell(alg.get('id', '-'))}` | {_md_cell(alg.get('name', '-'))} | "
                f"{_md_cell(ins)} | {_md_cell(alg.get('formula', '-'))} | {_md_cell(alg.get('edge_cases', '-'))} |"
            )
        out.append("")

    acc = spec.get("accounting_rules") or []
    if acc:
        out.append(next_h2("业财一体化凭证规则与三单匹配容差"))
        out.append("| 业务场景 | 借方科目 | 贷方科目 | 容差与尾差规则 |")
        out.append("| :--- | :--- | :--- | :--- |")
        for ar in acc:
            if not isinstance(ar, dict):
                continue
            out.append(
                f"| {_md_cell(ar.get('scene', '-'))} | {_md_cell(ar.get('debit', '-'))} | "
                f"{_md_cell(ar.get('credit', '-'))} | {_md_cell(ar.get('tolerance_rule', '-'))} |"
            )
        out.append("")

    cfgs = spec.get("configs") or []
    if cfgs:
        out.append(next_h2("集中业务配置清单"))
        out.append("| 配置项名称 | 分类 | 默认值 | 取值范围与限制 | 生效范围 | 业务影响说明 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for c in cfgs:
            if not isinstance(c, dict):
                continue
            out.append(
                f"| {_md_cell(c.get('name', '-'))} | {_md_cell(c.get('category', '-'))} | "
                f"{_md_cell(c.get('default_value', '-'))} | {_md_cell(c.get('range_or_enum', '-'))} | "
                f"{_md_cell(c.get('scope', '-'))} | {_md_cell(c.get('effect', '-'))} |"
            )
        out.append("")

    # v3.8: 跨模块流程联动与反向阻断矩阵（供研发建联与测试写闭环用例）
    linkages = [lk for lk in (spec.get("cross_module_linkages") or []) if isinstance(lk, dict)]
    if linkages:
        out.append(next_h2("跨模块流程联动与反向阻断矩阵"))
        out.append("| 编号 | 触发动作（源模块） | 主状态变化 | 本页与跨页联动反应 | 下游解锁 / 反向阻断 | 归属与对账边界 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for idx, lk in enumerate(linkages):
            lid = lk.get("id") or f"LNK-{idx + 1:03d}"
            page_react = "；".join(str(x) for x in (lk.get("page_reactions") or [])) if isinstance(lk.get("page_reactions"), list) else str(lk.get("page_reactions") or "-")
            guard_parts = []
            if lk.get("downstream_unlock"):
                guard_parts.append(f"解锁：{lk.get('downstream_unlock')}")
            if lk.get("reverse_block"):
                guard_parts.append(f"阻断：{lk.get('reverse_block')}")
            out.append(
                f"| `{_md_cell(lid)}` | {_md_cell(lk.get('trigger', '-'))} | "
                f"{_md_cell(lk.get('state_change', '-'))} | {_md_cell(page_react)} | "
                f"{_md_cell('；'.join(guard_parts) or '-')} | {_md_cell(lk.get('boundary_note', '-'))} |"
            )
        out.append("")

    # v3.8: 角色 × 状态 × 按钮操作权限矩阵
    apm = [row for row in (spec.get("action_permission_matrix") or []) if isinstance(row, dict)]
    if apm:
        out.append(next_h2("角色 × 状态 × 操作权限矩阵"))
        out.append("| 模块/页面 | 单据状态 | 操作按钮 | 允许角色 | 禁用/隐藏说明与拦截提示 |")
        out.append("| :--- | :--- | :--- | :--- | :--- |")
        for row in apm:
            roles_txt = "、".join(str(x) for x in (row.get("allowed_roles") or [])) if isinstance(row.get("allowed_roles"), list) else str(row.get("allowed_roles") or "-")
            out.append(
                f"| {_md_cell(row.get('page', '-'))} | {_md_cell(row.get('state', '-'))} | "
                f"{_md_cell(row.get('action', '-'))} | {_md_cell(roles_txt)} | {_md_cell(row.get('deny_behavior', '-'))} |"
            )
        out.append("")

    # v3.8.0: 按模块逐页展开工程级详细设计（页面 › 子页签 › 弹窗四级上下文，单一事实源）
    nested_specs: List[str] = []
    for grp in (spec.get("page_ledger") or []):
        if not isinstance(grp, dict):
            continue
        for pg in (grp.get("pages") or []):
            if not isinstance(pg, dict):
                continue
            pname = str(pg.get("name") or pg.get("id") or "页面")
            has_pg_detail = any(pg.get(k) for k in ("query_rules", "fields", "button_matrix", "io_spec", "biz_rules", "exceptions", "test_cases", "tabs", "modals"))
            if has_pg_detail:
                nested_specs.append(f"### {pname}（`{pg.get('id', '-')}`）")
                if pg.get("summary"):
                    nested_specs.append(f"- **页面定位**：{pg.get('summary')}")
                if pg.get("default_state"):
                    nested_specs.append(f"- **默认状态**：{pg.get('default_state')}")
                qr = pg.get("query_rules")
                if isinstance(qr, dict) and qr:
                    qr_parts = []
                    if qr.get("filters"):
                        qr_parts.append("筛选条件：" + "；".join(str(x) for x in qr["filters"]))
                    if qr.get("keyword_fields"):
                        qr_parts.append("关键词匹配：" + "、".join(str(x) for x in qr["keyword_fields"]))
                    if qr.get("default_sort"):
                        qr_parts.append(f"默认排序：{qr['default_sort']}")
                    if qr.get("pagination"):
                        qr_parts.append(f"分页：{qr['pagination']}")
                    if qr_parts:
                        nested_specs.append(f"- **查询与分页规则**：{' ｜ '.join(qr_parts)}")
                p_fields = [f for f in (pg.get("fields") or []) if isinstance(f, dict)]
                if p_fields:
                    nested_specs.append("| 字段/列名 | 控件 / 类型 | 必填 | 来源 / 默认值 | 校验、脱敏与空值兜底规则 |")
                    nested_specs.append("| :--- | :--- | :---: | :--- | :--- |")
                    for f in p_fields:
                        req = "是" if f.get("required") is True else (str(f.get("required")) if f.get("required") else "否")
                        nested_specs.append(f"| {_md_cell(f.get('label') or f.get('name'))} | {_md_cell(f.get('type', '文本'))} | {_md_cell(req)} | {_md_cell(f.get('source', '-'))} | {_md_cell(f.get('rule', '-'))} |")
                bmat = [b for b in (pg.get("button_matrix") or []) if isinstance(b, dict)]
                if bmat:
                    nested_specs.append("")
                    nested_specs.append("| 操作按钮 | 允许角色 | 生效状态 / 显隐 | 前置校验 | 跨表写入与联动 | 失败回滚 |")
                    nested_specs.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
                    for b in bmat:
                        nested_specs.append(
                            f"| {_md_cell(b.get('btn', '-'))} | {_md_cell(b.get('roles', '-'))} | {_md_cell(b.get('state', '-'))} | "
                            f"{_md_cell(b.get('guard', '-'))} | {_md_cell(b.get('tx_effect', '-'))} | {_md_cell(b.get('rollback', '-'))} |"
                        )
                ios = pg.get("io_spec")
                if isinstance(ios, dict) and ios:
                    nested_specs.append("")
                    if ios.get("import"):
                        nested_specs.append(f"- **导入规格**：{ios['import']}")
                    if ios.get("export"):
                        nested_specs.append(f"- **导出规格**：{ios['export']}")
                if pg.get("test_cases"):
                    nested_specs.append("")
                    nested_specs.append("**关键测试与边界用例**：")
                    for tc in pg["test_cases"]:
                        nested_specs.append(f"- {tc}")
                nested_specs.append("")
            for tb in (pg.get("tabs") or []):
                if not isinstance(tb, dict):
                    continue
                tname = str(tb.get("name") or tb.get("id") or "子页签")
                nested_specs.append(f"#### {pname} › {tname}（页签 `{tb.get('id', '-')}`）")
                if tb.get("summary"):
                    nested_specs.append(f"- **定位与默认态**：{tb.get('summary')}")
                if tb.get("linkage"):
                    nested_specs.append(f"- **联动影响**：{tb.get('linkage')}")
                t_fields = [f for f in (tb.get("fields") or []) if isinstance(f, dict)]
                if t_fields:
                    nested_specs.append("| 字段名 | 类型 / 必填 | 来源 / 口径 | 校验与展示规则 |")
                    nested_specs.append("| :--- | :--- | :--- | :--- |")
                    for f in t_fields:
                        req = "必填" if f.get("required") is True else (str(f.get("required")) if f.get("required") else "选填")
                        nested_specs.append(f"| {_md_cell(f.get('label') or f.get('name'))} | {_md_cell(f.get('type', '文本'))} / {_md_cell(req)} | {_md_cell(f.get('source', '-'))} | {_md_cell(f.get('rule', '-'))} |")
                if tb.get("test_cases"):
                    for tc in tb["test_cases"]:
                        nested_specs.append(f"- 边界用例：{tc}")
                nested_specs.append("")
            for md in (pg.get("modals") or []):
                if not isinstance(md, dict):
                    continue
                mname = str(md.get("name") or md.get("id") or "弹窗")
                nested_specs.append(f"#### {pname} › [弹窗] {mname}（`{md.get('id', '-')}`）")
                if md.get("trigger"):
                    nested_specs.append(f"- **触发入口**：{md.get('trigger')}")
                if md.get("submit_linkage"):
                    nested_specs.append(f"- **提交事务与联动**：{md.get('submit_linkage')}")
                if md.get("reverse_block"):
                    nested_specs.append(f"- **反向阻断与回滚**：{md.get('reverse_block')}")
                if md.get("close_guard"):
                    nested_specs.append(f"- **关闭与防连点**：{md.get('close_guard')}")
                m_fields = [f for f in (md.get("fields") or []) if isinstance(f, dict)]
                if m_fields:
                    nested_specs.append("| 字段名 | 控件 / 类型 | 必填 | 默认值 / 联动来源 | 校验规则 |")
                    nested_specs.append("| :--- | :--- | :---: | :--- | :--- |")
                    for f in m_fields:
                        req = "是" if f.get("required") is True else (str(f.get("required")) if f.get("required") else "否")
                        nested_specs.append(f"| {_md_cell(f.get('label') or f.get('name'))} | {_md_cell(f.get('type', '文本'))} | {_md_cell(req)} | {_md_cell(f.get('source', '-'))} | {_md_cell(f.get('rule', '-'))} |")
                if md.get("test_cases"):
                    for tc in md["test_cases"]:
                        nested_specs.append(f"- 边界用例：{tc}")
                nested_specs.append("")
    if nested_specs:
        out.append(next_h2("页面、子页签与弹窗详细交互规格（四级上下文）"))
        out.extend(nested_specs)

    mcats = spec.get("metrics_catalog") or []
    if mcats:
        out.append(next_h2("全站统计指标口径表"))
        out.append("| 指标编号 | 指标名称 | 所在页面 | 精确计算公式（分子/分母） | 统计粒度 | 刷新频率 | 归属域 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for mc in mcats:
            if not isinstance(mc, dict):
                continue
            out.append(
                f"| `{_md_cell(mc.get('id', '-'))}` | {_md_cell(mc.get('name', '-'))} | "
                f"{_md_cell(mc.get('page_ref', '-'))} | {_md_cell(mc.get('formula', '-'))} | "
                f"{_md_cell(mc.get('granularity', '-'))} | {_md_cell(mc.get('refresh_freq', '-'))} | "
                f"{_md_cell(mc.get('owner', '-'))} |"
            )
        out.append("")

    nfr = spec.get("nfr_sla") or {}
    if isinstance(nfr, dict) and nfr:
        out.append(next_h2("非功能与服务保障指标"))
        for k, v in nfr.items():
            out.append(f"- **{k}**：{v}")
        out.append("")

    notifs = spec.get("notifications") or []
    if notifs:
        out.append(next_h2("跨角色触达与通知降级契约"))
        out.append("| 通知编号 | 触发状态 / 事件 | 目标角色 | 通知渠道 | 文案要点 | 跳转深链 | 频控 | 失败降级 / 兜底 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for idx, notif in enumerate(notifs):
            if not isinstance(notif, dict):
                continue
            out.append(
                f"| `{_md_cell(notif.get('id') or f'NOTIF-{idx + 1:03d}')}` | "
                f"{_md_cell(notif.get('event_or_state') or notif.get('event') or notif.get('state') or '-')} | "
                f"{_md_cell(notif.get('target_role') or notif.get('role') or '-')} | "
                f"{_md_cell(notif.get('channel') or notif.get('channels') or '-')} | "
                f"{_md_cell(notif.get('template') or notif.get('message') or '-')} | "
                f"{_md_cell(notif.get('deep_link') or notif.get('link') or '-')} | "
                f"{_md_cell(notif.get('throttle') or notif.get('frequency_control') or '-')} | "
                f"{_md_cell(notif.get('fallback') or notif.get('failure_fallback') or notif.get('failure_handling') or '-')} |"
            )
        out.append("")

    tracking_events = spec.get("tracking_events") or []
    if tracking_events:
        out.append(next_h2("行为指标埋点事件字典"))
        out.append("| 事件名 | 触发时机 | 上报端 | 事件属性 | 关联指标 | 责任人 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for ev in tracking_events:
            if not isinstance(ev, dict):
                continue
            props = ev.get("properties") or ev.get("props") or []
            if isinstance(props, list):
                props_text = "、".join(str(x) for x in props)
            else:
                props_text = str(props)
            refs = ev.get("metric_refs") or ev.get("metrics") or []
            refs_text = "、".join(str(x) for x in refs) if isinstance(refs, list) else str(refs)
            out.append(
                f"| `{_md_cell(ev.get('name') or ev.get('event') or '-')}` | "
                f"{_md_cell(ev.get('trigger') or ev.get('when') or '-')} | "
                f"{_md_cell(ev.get('report_source') or ev.get('report_from') or ev.get('source') or '-')} | "
                f"{_md_cell(props_text or '-')} | {_md_cell(refs_text or '-')} | {_md_cell(ev.get('owner') or '-')} |"
            )
        out.append("")

    if notifs or tracking_events:
        out.append("### 研发交接待办清单（跨角色通知与行为埋点）")
        if notifs:
            out.append("- [ ] 前端/服务端按 notifications 逐条接入渠道、目标角色、频控与失败降级；渠道失败必须进入人工兜底队列。")
        if tracking_events:
            out.append("- [ ] 数据端/客户端按 tracking_events 的事件名、触发时机与属性上报，并关联 metrics_catalog 指标口径。")
        out.append("")

    if tech_error_rows or cfgs:
        out.append(next_h2("附录：研发技术映射与错误码对照表"))
        out.append("> 本附录仅供前后端研发与测试联调对照，前端界面提示与业务配置页严禁直接向终端用户暴露以下英文错误码或配置键。")
        out.append("")
        if tech_error_rows:
            out.append("### 接口错误码对照")
            out.append("| 关联用例 | 后端错误码 | 异常场景 | 前端标准中文提示 |")
            out.append("| :--- | :--- | :--- | :--- |")
            for ucid, ec, scen, msg in tech_error_rows:
                out.append(f"| `{_md_cell(ucid)}` | `{_md_cell(ec)}` | {_md_cell(scen)} | {_md_cell(msg)} |")
            out.append("")
        if cfgs:
            out.append("### 后端配置键对照")
            out.append("| 配置项名称 | 后端配置键 | 数据类型 |")
            out.append("| :--- | :--- | :--- |")
            for c in cfgs:
                if isinstance(c, dict):
                    out.append(f"| {_md_cell(c.get('name', '-'))} | `{_md_cell(c.get('key', '-'))}` | `{_md_cell(c.get('value_type', '-'))}` |")
            out.append("")

    return re.sub(r"拍板点\s*[①②③]", "需求评审确认", "\n".join(out))


def compile_openapi(spec: Dict[str, Any], source_sha256: str = "") -> Dict[str, Any]:
    """编译 OpenAPI 3.0.3 接口契约草案，直接供后端研发、Swagger 与前端 Mock 共享。"""
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    error_codes = sorted({
        str(ex.get("error_code")).strip()
        for uc in (spec.get("use_cases") or [])
        if isinstance(uc, dict)
        for ex in (uc.get("exceptions") or [])
        if isinstance(ex, dict) and str(ex.get("error_code") or "").strip()
    })
    code_prop: Dict[str, Any] = {"type": "string", "description": "业务错误码"}
    if error_codes:
        code_prop["enum"] = error_codes
    schemas: Dict[str, Any] = {
        "ErrorResponse": {
            "type": "object",
            "required": ["code", "message"],
            "properties": {
                "code": code_prop,
                "message": {"type": "string", "description": "面向用户的业务人话错误提示"},
            },
        }
    }
    paths: Dict[str, Any] = {}

    seen_slugs: Dict[str, str] = {}
    seen_op_ids: set[str] = set()

    def _uniq_op_id(raw_op: str) -> str:
        clean = re.sub(r"[^A-Za-z0-9_]+", "_", raw_op).strip("_") or "op"
        if clean not in seen_op_ids:
            seen_op_ids.add(clean)
            return clean
        n = 2
        while f"{clean}_{n}" in seen_op_ids:
            n += 1
        cand = f"{clean}_{n}"
        seen_op_ids.add(cand)
        return cand

    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id", "ENT_ITEM"))
        slug = _entity_slug(eid, seen_slugs)
        props: Dict[str, Any] = {}
        req: List[str] = []
        for f in ent.get("fields") or []:
            if not isinstance(f, dict) or not f.get("name"):
                continue
            fname = str(f.get("name"))
            fobj: Dict[str, Any] = _oa_type(str(f.get("type", "string")))
            if f.get("description"):
                fobj["description"] = str(f["description"])
            if f.get("precision"):
                fobj["x-precision"] = str(f["precision"])
            if isinstance(f.get("enum_values"), list) and f["enum_values"]:
                fobj["enum"] = f["enum_values"]
            if type(f.get("max_len")) is int and f["max_len"] > 0:
                fobj["maxLength"] = f["max_len"]
            if f.get("default") is not None:
                fobj["default"] = f["default"]
            props[fname] = fobj
            if f.get("required"):
                req.append(fname)
        schema_obj: Dict[str, Any] = {
            "type": "object",
            "title": str(ent.get("name", eid)),
            "properties": props,
        }
        if req:
            schema_obj["required"] = req
        if ent.get("idempotency_key"):
            schema_obj["x-idempotency-key"] = str(ent["idempotency_key"])
        is_append_only = (
            ent.get("read_only") is True
            or ent.get("append_only") is True
            or (
                bool(re.search(r"(?:AUDIT_LOG|STOCK_LEDGER|LEDGER|EVENT_LOG)$", eid, re.I))
                and ent.get("writable") is not True
            )
        )
        if is_append_only:
            schema_obj["x-append-only"] = True
        schemas[eid] = schema_obj

        ent_ops: Dict[str, Any] = {
            "get": {
                "summary": f"查询{ent.get('name', eid)}列表",
                "operationId": f"list_{slug.replace('-', '_')}",
                "responses": {
                    "200": {
                        "description": "成功",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "items": {"type": "array", "items": {"$ref": f"#/components/schemas/{eid}"}}
                                    },
                                }
                            }
                        },
                    }
                },
            },
        }
        if not is_append_only:
            ent_ops["post"] = {
                "summary": f"创建{ent.get('name', eid)}",
                "operationId": f"create_{slug.replace('-', '_')}",
                "parameters": [{"$ref": "#/components/parameters/IdempotencyKey"}],
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{eid}"}}},
                },
                "responses": {
                    "201": {"description": "创建成功", "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{eid}"}}}},
                    "400": {"description": "参数校验失败", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                    "409": {"description": "幂等冲突或并发状态冲突", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                },
            }
        paths[f"/api/v1/{slug}"] = ent_ops

    sms = [s for s in (spec.get("state_machines") or []) if isinstance(s, dict)]
    ent_sm_counts: Dict[str, int] = {}
    for sm in sms:
        ent_id = str(sm.get("entity", "ENT_ITEM"))
        ent_sm_counts[ent_id] = ent_sm_counts.get(ent_id, 0) + 1

    from urllib.parse import quote as _url_quote
    for sm in sms:
        ent_id = str(sm.get("entity", "ENT_ITEM"))
        slug = _entity_slug(ent_id, seen_slugs)
        sm_slug = _entity_slug(str(sm.get("id", "sm")))
        multi_sm = ent_sm_counts.get(ent_id, 1) > 1
        targets = sorted({str(tr["to"]) for tr in (sm.get("transitions") or []) if isinstance(tr, dict) and tr.get("to")})
        for dst in targets:
            dst_enc = _url_quote(dst, safe="")
            dst_op = re.sub(r"[^A-Za-z0-9_]+", "_", dst).strip("_") or hashlib.sha256(dst.encode("utf-8")).hexdigest()[:6]
            path_key = (
                f"/api/v1/{slug}/{{id}}/{sm_slug}/transitions/{dst_enc}"
                if multi_sm
                else f"/api/v1/{slug}/{{id}}/transitions/{dst_enc}"
            )
            op_id = _uniq_op_id(
                f"transition_{slug.replace('-', '_')}_{sm_slug.replace('-', '_')}_to_{dst_op}"
                if multi_sm
                else f"transition_{slug.replace('-', '_')}_to_{dst_op}"
            )
            paths[path_key] = {
                "post": {
                    "summary": f"状态机 {sm.get('id')} 推进至 {dst}",
                    "operationId": op_id,
                    "parameters": [
                        {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
                        {"$ref": "#/components/parameters/IdempotencyKey"},
                    ],
                    "responses": {
                        "200": {"description": f"已成功推进至 {dst}"},
                        "403": {"description": "无权限操作（防 IDOR）", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                        "409": {"description": "前置 Guard 不满足或并发冲突", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                    },
                }
            }

    for act in spec.get("api_actions") or []:
        if not isinstance(act, dict) or not act.get("action"):
            continue
        ent_id = str(act.get("entity") or "ENT_ITEM")
        slug = _entity_slug(ent_id, seen_slugs)
        action_name = re.sub(r"[^A-Za-z0-9_-]+", "-", str(act["action"])).strip("-").lower() or "action"
        method = str(act.get("method") or "post").lower()
        if method not in {"get", "post", "put", "patch", "delete"}:
            method = "post"
        path_key = str(act.get("path") or f"/api/v1/{slug}/{{id}}/{action_name}")
        if not all(ord(c) < 128 for c in path_key):
            path_key = f"/api/v1/{slug}/{{id}}/{hashlib.sha256(action_name.encode('utf-8')).hexdigest()[:8]}"
        op_id = _uniq_op_id(f"action_{slug.replace('-', '_')}_{action_name.replace('-', '_')}")
        op_obj: Dict[str, Any] = {
            "summary": str(act.get("summary") or f"执行 {act.get('action')}"),
            "operationId": op_id,
            "parameters": [
                {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
                {"$ref": "#/components/parameters/IdempotencyKey"},
            ] if "{id}" in path_key else [{"$ref": "#/components/parameters/IdempotencyKey"}],
            "responses": {
                "200": {"description": "操作成功"},
                "400": {"description": "参数校验失败", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                "403": {"description": "无权限操作（防 IDOR）", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                "409": {"description": "前置条件不满足或并发冲突", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
            },
        }
        paths.setdefault(path_key, {})[method] = op_obj

    info_obj: Dict[str, Any] = {
        "title": f"{meta.get('title', 'PM-OS')} API Contract",
        "version": str(meta.get("version", "1.0.0")),
        "description": f"由 PM-OS spec_to_prd.py 从 {meta.get('id', 'SPEC')} 确定性编译生成。",
    }
    if source_sha256:
        info_obj["x-source-spec-sha256"] = source_sha256

    return {
        "openapi": "3.0.3",
        "info": info_obj,
        "paths": paths,
        "components": {
            "parameters": {
                "IdempotencyKey": {
                    "name": "Idempotency-Key",
                    "in": "header",
                    "required": True,
                    "description": "写操作与状态迁移幂等键，防止重复提交导致资损",
                    "schema": {"type": "string"},
                }
            },
            "schemas": schemas,
        },
    }


def _uc_page_id(uc: Dict[str, Any]) -> str:
    """统一从 page_id 或 ui_target 的 <page_id>#<element_id> 约定中解析页面主键。"""
    explicit = str(uc.get("page_id") or "").strip()
    if explicit:
        return explicit
    return str(uc.get("ui_target") or "").strip().split("#", 1)[0].strip()


def _build_drawer_replacements(spec: Dict[str, Any]) -> List[Tuple[re.Pattern[str], str]]:
    """从当前 Spec 构造面向业务抽屉的纯中文替换表（仅用于 pageSpecs 展示文案）。"""
    mapping: Dict[str, str] = {
        "Append-Only": "仅追加不可篡改",
        "localStorage": "本地缓存",
        "req_qty": "需求数量",
        "tenant_id": "租户",
        "warehouse_id": "仓库",
        "owner_id": "货主",
        "in_transit_qty": "在途数量",
        "shipped_qty": "已调出数量",
        "received_qty": "已调入数量",
        "qty_on_hand": "现有量",
        "qty_allocated": "预占量",
        "qty_frozen": "冻结量",
        "qty_damaged": "不良品量",
        "source_no": "来源单号",
        "dim_key": "库存维度",
        "received_by": "收货人",
        "picked_by": "拣货人",
        "counted_by": "盘点录入人",
        "approved_by": "审批人",
        "created_by": "创建人",
    }
    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id") or "").strip()
        ename = str(ent.get("name") or "").strip()
        if eid and ename and re.fullmatch(r"ENT_[A-Z0-9_]+", eid):
            mapping[eid] = ename
        for fld in ent.get("fields") or []:
            if not isinstance(fld, dict):
                continue
            fname = str(fld.get("name") or "").strip()
            flabel = str(fld.get("label") or "").strip()
            if fname and flabel and len(fname) >= 4 and "_" in fname:
                mapping.setdefault(fname, flabel)
    for role in spec.get("roles") or []:
        if not isinstance(role, dict):
            continue
        rid = str(role.get("id") or "").strip()
        rname = str(role.get("name") or "").strip()
        if rid and rname and re.fullmatch(r"ROLE_[A-Z0-9_]+", rid):
            mapping[rid] = rname
    for sm in spec.get("state_machines") or []:
        if not isinstance(sm, dict):
            continue
        sid = str(sm.get("id") or "").strip()
        sname = str(sm.get("name") or "").strip()
        if sid and sname and re.fullmatch(r"SM_[A-Z0-9_]+", sid):
            mapping[sid] = sname

    pairs: List[Tuple[re.Pattern[str], str]] = [
        (re.compile(r"\s*==\s*ctx\.[a-z_]+"), ""),
        (re.compile(r"\bctx\.[a-z_]+\b"), "当前登录范围"),
        (re.compile(r"\bWHERE\s+"), "满足条件："),
        (re.compile(r"\bWHERE\b"), "满足条件"),
        (re.compile(r"拍板点\s*[①②③]"), "需求范围确认"),
    ]
    for token, zh in sorted(mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
        pairs.append((re.compile(rf"(?<![A-Za-z0-9_]){re.escape(token)}(?![A-Za-z0-9_])"), zh))
    return pairs


def _humanize_drawer_text(text: Any, replace_pairs: List[Tuple[re.Pattern[str], str]]) -> str:
    s = str(text if text is not None else "")
    if not s:
        return s
    for pat, repl in replace_pairs:
        s = pat.sub(repl, s)
    return s


def _sanitize_page_spec_for_drawer(
    page_spec: Dict[str, Any], replace_pairs: List[Tuple[re.Pattern[str], str]]
) -> Dict[str, Any]:
    """仅清洗抽屉展示文案字段，保留主键/ucId/parentPage/entryFrom 等结构键原样。"""
    hz = lambda v: _humanize_drawer_text(v, replace_pairs)
    out = dict(page_spec)
    for k in ("summary", "defaultState"):
        if k in out and out[k]:
            out[k] = hz(out[k])
    for k in ("bizRules", "rbac", "acList", "testCases"):
        if isinstance(out.get(k), list):
            out[k] = [hz(x) for x in out[k]]
    if isinstance(out.get("fields"), list):
        out["fields"] = [
            {
                **f,
                **{fk: hz(f[fk]) for fk in ("label", "source", "rule") if fk in f and f[fk] is not None},
            }
            if isinstance(f, dict) else f
            for f in out["fields"]
        ]
    if isinstance(out.get("actions"), list):
        act_keys = ("btn", "trigger", "precondition", "result", "postcondition", "nextStep", "downstreamEffect", "interactionNotes", "errorDisplay", "solution")
        out["actions"] = [
            {
                **a,
                **{ak: hz(a[ak]) for ak in act_keys if ak in a and a[ak] is not None},
            }
            if isinstance(a, dict) else a
            for a in out["actions"]
        ]
    if isinstance(out.get("exceptions"), list):
        out["exceptions"] = [
            {
                **e,
                **{ek: hz(e[ek]) for ek in ("scene", "display", "solution") if ek in e and e[ek] is not None},
            }
            if isinstance(e, dict) else e
            for e in out["exceptions"]
        ]
    if isinstance(out.get("buttonMatrix"), list):
        bm_keys = ("btn", "roles", "state", "tx_effect", "guard", "rollback")
        out["buttonMatrix"] = [
            {
                **b,
                **{bk: hz(b[bk]) for bk in bm_keys if bk in b and b[bk] is not None},
            }
            if isinstance(b, dict) else b
            for b in out["buttonMatrix"]
        ]
    return out


def build_generated_spec_payload(spec: Dict[str, Any], source_sha256: str = "") -> Dict[str, Any]:
    """构造 React TS 与单文件 HTML 共用的 Spec-IR 同源编译载荷。"""
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    drawer_repls = _build_drawer_replacements(spec)
    accepted_risks = [
        {
            "id": str(r.get("id") or f"RISK-{idx:03d}"),
            "scene": str(r.get("scene") or ""),
            "userDecision": str(r.get("user_decision") or ""),
            "risk": str(r.get("risk") or ""),
            "suggestion": str(r.get("suggestion") or ""),
            "uiTarget": str(r.get("ui_target") or ""),
        }
        for idx, r in enumerate(meta.get("accepted_risks") or [], 1)
        if isinstance(r, dict)
    ]

    page_specs_map: Dict[str, Dict[str, Any]] = {}
    rule_text_by_id: Dict[str, str] = {}
    for br in spec.get("business_rules") or []:
        if not isinstance(br, dict) or not br.get("id"):
            continue
        text = str(
            br.get("business_summary")
            or br.get("drawer_text")
            or br.get("formula_or_constraint")
            or br.get("rule")
            or br.get("description")
            or br.get("summary")
            or br.get("title")
            or ""
        ).strip()
        if text:
            rule_text_by_id[str(br["id"])] = _humanize_drawer_text(text, drawer_repls)
    for grp in spec.get("page_ledger") or []:
        if not isinstance(grp, dict):
            continue
        for pg in grp.get("pages") or []:
            if isinstance(pg, dict) and pg.get("id"):
                pid = str(pg["id"])
                def _norm_fld(f: Dict[str, Any]) -> Dict[str, Any]:
                    req_v = f.get("required")
                    req_s = "必填" if req_v is True else (str(req_v) if req_v else "选填")
                    return {
                        "label": str(f.get("label") or f.get("name") or "-"),
                        "type": str(f.get("type") or "文本"),
                        "required": req_s,
                        "source": str(f.get("source") or "-"),
                        "rule": str(f.get("rule") or "-"),
                    }
                page_specs_map[pid] = {
                    "title": str(pg.get("name") or pid),
                    "contextType": "page",
                    "summary": str(pg.get("summary") or pg.get("description") or f"{pg.get('name', pid)}业务页面"),
                    "defaultState": str(pg.get("default_state") or ""),
                    "entryFrom": list(pg.get("entry_from") or []),
                    "queryRules": pg.get("query_rules") if isinstance(pg.get("query_rules"), dict) else None,
                    "ioSpec": pg.get("io_spec") if isinstance(pg.get("io_spec"), dict) else None,
                    "buttonMatrix": [b for b in (pg.get("button_matrix") or []) if isinstance(b, dict)],
                    "actions": [
                        {
                            "btn": str(b.get("btn") or "操作"),
                            "postcondition": str(b.get("tx_effect") or ""),
                            "downstreamEffect": str(b.get("guard") or ""),
                            "errorDisplay": str(b.get("rollback") or ""),
                        }
                        for b in (pg.get("button_matrix") or [])
                        if isinstance(b, dict)
                    ],
                    "exceptions": [e for e in (pg.get("exceptions") or []) if isinstance(e, dict)],
                    "fields": [_norm_fld(f) for f in (pg.get("fields") or []) if isinstance(f, dict)],
                    "bizRules": [str(x) for x in (pg.get("biz_rules") or [])],
                    "rbac": [str(x) for x in (pg.get("rbac") or [])],
                    "acList": [str(x) for x in (pg.get("ac_list") or [])],
                    "testCases": [str(x) for x in (pg.get("test_cases") or [])],
                }
                for tb in pg.get("tabs") or []:
                    if isinstance(tb, dict) and tb.get("id"):
                        tid = f"{pid}:{tb['id']}"
                        page_specs_map[tid] = {
                            "title": f"{pg.get('name') or pid} › {tb.get('name') or tb['id']}",
                            "contextType": "tab",
                            "parentPage": pid,
                            "summary": str(tb.get("summary") or ""),
                            "defaultState": str(tb.get("default_state") or ""),
                            "entryFrom": [str(pg.get("name") or pid)],
                            "queryRules": tb.get("query_rules") if isinstance(tb.get("query_rules"), dict) else None,
                            "buttonMatrix": [b for b in (tb.get("button_matrix") or []) if isinstance(b, dict)],
                            "actions": [
                                {
                                    "btn": str(a.get("btn") or a.get("name") or "操作"),
                                    "postcondition": str(a.get("result") or a.get("postcondition") or ""),
                                    "downstreamEffect": str(a.get("linkage") or a.get("downstream_effect") or ""),
                                    "errorDisplay": str(a.get("error") or ""),
                                }
                                for a in (tb.get("actions") or [])
                                if isinstance(a, dict)
                            ],
                            "exceptions": [e for e in (tb.get("exceptions") or []) if isinstance(e, dict)],
                            "fields": [_norm_fld(f) for f in (tb.get("fields") or []) if isinstance(f, dict)],
                            "bizRules": [str(x) for x in ([tb.get("linkage")] if tb.get("linkage") else []) + list(tb.get("biz_rules") or [])],
                            "rbac": [str(x) for x in (tb.get("rbac") or [])],
                            "acList": [str(x) for x in (tb.get("ac_list") or [])],
                            "testCases": [str(x) for x in (tb.get("test_cases") or [])],
                        }
                for md in pg.get("modals") or []:
                    if isinstance(md, dict) and md.get("id"):
                        raw_mid = f"modal:{md['id']}"
                        mid = raw_mid if raw_mid not in page_specs_map else f"{pid}:modal:{md['id']}"
                        modal_actions: List[Dict[str, str]] = []
                        if md.get("submit_label") or md.get("submit_linkage") or md.get("reverse_block"):
                            modal_actions.append(
                                {
                                    "btn": str(md.get("submit_label") or "提交"),
                                    "postcondition": str(md.get("submit_linkage") or ""),
                                    "downstreamEffect": str(md.get("reverse_block") or ""),
                                    "interactionNotes": str(md.get("close_guard") or ""),
                                }
                            )
                        page_specs_map[mid] = {
                            "title": f"{pg.get('name') or pid} › [弹窗] {md.get('name') or md['id']}",
                            "contextType": "modal",
                            "parentPage": pid,
                            "summary": str(md.get("summary") or md.get("trigger") or ""),
                            "defaultState": str(md.get("close_guard") or ""),
                            "entryFrom": [str(pg.get("name") or pid)],
                            "actions": modal_actions,
                            "exceptions": [e for e in (md.get("exceptions") or []) if isinstance(e, dict)],
                            "fields": [_norm_fld(f) for f in (md.get("fields") or []) if isinstance(f, dict)],
                            "bizRules": [str(x) for x in (md.get("rules") or md.get("biz_rules") or [])],
                            "rbac": [str(x) for x in (md.get("rbac") or [])],
                            "acList": [str(x) for x in (md.get("ac_list") or [])],
                            "testCases": [str(x) for x in (md.get("test_cases") or [])],
                        }
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict):
            continue
        pid = _uc_page_id(uc)
        if not pid:
            continue
        bucket = page_specs_map.setdefault(
            pid,
            {"title": pid, "summary": "", "defaultState": "", "entryFrom": [], "actions": [], "exceptions": [], "fields": [], "bizRules": [], "acList": []},
        )
        ex_list = [ex for ex in (uc.get("exceptions") or []) if isinstance(ex, dict)]
        first_ex = ex_list[0] if ex_list else {}
        bucket["actions"].append(
            {
                "ucId": str(uc.get("id") or ""),
                "btn": str(uc.get("title") or uc.get("id")),
                "trigger": f"在「{bucket['title']}」触发",
                "precondition": "；".join(str(x) for x in (uc.get("preconditions") or [])) or "满足当前权限与业务前置条件",
                "result": "；".join(str(x) for x in (uc.get("postconditions") or [])) or "",
                "postcondition": "；".join(str(x) for x in (uc.get("postconditions") or [])) or "",
                "nextStep": str(uc.get("next_step") or ""),
                "downstreamEffect": str(uc.get("downstream_effect") or ""),
                "interactionNotes": str(uc.get("interaction_notes") or ""),
                "errorDisplay": str(first_ex.get("user_message") or "") if first_ex else "",
                "solution": str(first_ex.get("solution") or first_ex.get("handling") or "") if first_ex else "",
            }
        )
        for ex in ex_list:
            bucket["exceptions"].append(
                {
                    "scene": str(ex.get("scenario") or "业务异常"),
                    "display": str(ex.get("user_message") or ex.get("handling") or "操作失败，请核对后重试"),
                    "solution": str(ex.get("solution") or ex.get("handling") or "按提示修正后重新提交"),
                }
            )
        for fld in uc.get("input_fields") or []:
            if isinstance(fld, dict):
                bucket["fields"].append(
                    {
                        "label": str(fld.get("label") or fld.get("name") or "-"),
                        "type": str(fld.get("type") or "文本"),
                        "required": "必填" if fld.get("required") else "选填",
                        "source": str(fld.get("source") or "用户输入"),
                        "rule": str(fld.get("rule") or "-"),
                    }
                )
        for ac in uc.get("acceptance_criteria") or []:
            bucket["acList"].append(str(ac))
        for rid in uc.get("rules") or []:
            rule_text = rule_text_by_id.get(str(rid))
            if rule_text and rule_text not in bucket["bizRules"]:
                bucket["bizRules"].append(rule_text)

    fn_tree = [
        {
            "l1": str(grp.get("l1") or "核心模块"),
            "l2": str(grp.get("l2") or ""),
            "systemId": str(grp.get("system_id") or ""),
            "pages": [
                {
                    "id": str(pg.get("id") or ""),
                    "name": str(pg.get("name") or pg.get("id") or ""),
                    "pageType": str(pg.get("page_type") or "primary"),
                    "priority": str(pg.get("priority") or "P0"),
                    "entryFrom": list(pg.get("entry_from") or []),
                }
                for pg in (grp.get("pages") or [])
                if isinstance(pg, dict) and pg.get("id")
            ],
        }
        for grp in (spec.get("page_ledger") or [])
        if isinstance(grp, dict)
    ]
    page_specs_map = {
        pid: _sanitize_page_spec_for_drawer(ps, drawer_repls)
        for pid, ps in page_specs_map.items()
    }
    return {
        "sourceSha256": source_sha256,
        "stateMachines": spec.get("state_machines") or [],
        "pageSpecs": page_specs_map,
        "functionTree": fn_tree,
        "businessFlows": spec.get("business_flows") or [],
        "crossModuleLinkages": spec.get("cross_module_linkages") or [],
        "actionPermissionMatrix": spec.get("action_permission_matrix") or [],
        "acceptedRisks": accepted_risks,
    }


def impact_runtime(spec):
    # Do not include sample values in the event renderer. Show only authorized live observations.
    fields = {}
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict) or not uc.get("effect_deltas"):
            continue
        labels = uc.get("impact_labels") or {}
        fields[uc["id"]] = {k: labels.get(k,k) for k in uc["effect_deltas"]}
    if not fields:
        return ""
    js = Path(__file__).with_name("impact.js").read_text(encoding="utf-8")
    return js.replace("PM_OS_IMPACT_FIELDS", json.dumps(fields, ensure_ascii=False).replace("<", r"\u003c"))


def compile_js_bundle(spec: Dict[str, Any], source_sha256: str = "", *, inline_diagrams: bool = False) -> str:
    """编译单文件 HTML 可直接注入的 window.__PM_OS_SPEC__ 同源规格载荷。"""
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    payload = build_generated_spec_payload(spec, source_sha256)
    if inline_diagrams:
        # 基于动态业务场景目录内嵌全部可见图（DIAG-00 + 全部 FLOW-* + 按需结构图）
        catalog = build_diagram_catalog(spec)
        payload["diagramCatalog"] = [
            {
                "id": it["id"],
                "group": it["group"],
                "name": it["name"],
                "desc": it["desc"],
                "filename": it.get("filename", ""),
                "file": it.get("filename", ""),
            }
            for it in catalog
        ]
        payload["diagramImages"] = {
            it["id"]: "data:image/svg+xml;base64," + base64.b64encode(it["renderer"](spec).encode("utf-8")).decode("ascii")
            for it in catalog
        }
    body = json.dumps(payload, ensure_ascii=False, indent=2).replace("</", "<\\/").replace("<!--", "<\\!--")
    return (
        f"// Auto-generated by PM-OS spec_to_prd.py from {meta.get('id', 'SPEC')} "
        f"({meta.get('version', 'v1.0')}) — Source Spec SHA256: {source_sha256 or 'unknown'}\n"
        f"// Do not edit manually; update *.spec.yaml and re-compile.\n"
        f"window.__PM_OS_SPEC__ = {body};\n"
        + impact_runtime(spec)
    )


def inject_spec_bundle_into_html(html_path: Path, spec: Dict[str, Any], source_sha256: str = "") -> None:
    """将最新 Spec-IR 同源载荷替换进单文件原型的 PM_OS_SPEC_BUNDLE 标记块。"""
    text = html_path.read_text(encoding="utf-8")
    marker_re = re.compile(
        r"(?P<start>^[ \t]*//\s*PM_OS_SPEC_BUNDLE_START[^\n]*\n)"
        r"(?P<body>[\s\S]*?)"
        r"(?P<end>^[ \t]*//\s*PM_OS_SPEC_BUNDLE_END[^\n]*$)",
        re.MULTILINE,
    )
    if not marker_re.search(text):
        raise RuntimeError(
            f"目标 HTML 缺少 PM_OS_SPEC_BUNDLE_START / PM_OS_SPEC_BUNDLE_END 占位标记块：{html_path}"
        )
    bundle = compile_js_bundle(spec, source_sha256, inline_diagrams="// PM_OS_INLINE_DIAGRAMS" in text)
    new_text = marker_re.sub(
        lambda m: m.group("start") + bundle + m.group("end"),
        text,
        count=1,
    )
    html_path.write_text(new_text, encoding="utf-8")


def compile_typescript(spec: Dict[str, Any], source_sha256: str = "") -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    lines: List[str] = [
        f"// Auto-generated by PM-OS spec_to_prd.py from {meta.get('id', 'SPEC')} ({meta.get('version', 'v1.0')})",
        f"// Source Spec SHA256: {source_sha256 or 'unknown'}",
        "// Do not edit manually; update *.spec.yaml and re-compile.",
        "",
        f'export const SOURCE_SPEC_SHA256 = {json.dumps(source_sha256 or "")};',
        "",
    ]
    seen_ent_ts: set[str] = set()
    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        raw_eid = str(ent.get("id", "Entity"))
        name = _pascal_ident(raw_eid, "Entity")
        if name in seen_ent_ts:
            name = f"{name}_{hashlib.sha256(raw_eid.encode('utf-8')).hexdigest()[:4].upper()}"
        seen_ent_ts.add(name)
        lines.append(f"export interface {name} {{")
        seen_fnames: set[str] = set()
        for f in ent.get("fields") or []:
            if not isinstance(f, dict) or not f.get("name"):
                continue
            raw_fname = str(f.get("name"))
            if raw_fname in seen_fnames:
                continue
            seen_fnames.add(raw_fname)
            ts_fname = raw_fname if re.match(r"^[A-Za-z_$][A-Za-z0-9_$]*$", raw_fname) else json.dumps(raw_fname, ensure_ascii=False)
            opt = "" if f.get("required") else "?"
            lines.append(f"  {ts_fname}{opt}: {_ts_type(str(f.get('type', 'string')))};")
        lines.append("}")
        lines.append("")

    for sm in spec.get("state_machines") or []:
        if not isinstance(sm, dict):
            continue
        sm_name = _pascal_ident(str(sm.get("id", "Sm")), "Sm")
        states = [str(st.get("id")) for st in (sm.get("states") or []) if isinstance(st, dict) and st.get("id")]
        union = " | ".join(json.dumps(s, ensure_ascii=False) for s in states) if states else "never"
        lines.append(f"// PM-OS state-machine id: {sm.get('id', 'Sm')}")
        lines.append(f"export type {sm_name}State = {union};")
        trans_map: Dict[str, List[str]] = {s: [] for s in states}
        for tr in sm.get("transitions") or []:
            if not isinstance(tr, dict):
                continue
            src, dst = str(tr.get("from", "")), str(tr.get("to", ""))
            if src in trans_map and dst in trans_map and dst not in trans_map[src]:
                trans_map[src].append(dst)
        lines.append(f"export const {sm_name}Transitions: Record<{sm_name}State, {sm_name}State[]> = {{")
        for s, dsts in trans_map.items():
            arr = ", ".join(json.dumps(d, ensure_ascii=False) for d in dsts)
            lines.append(f"  {json.dumps(s, ensure_ascii=False)}: [{arr}],")
        lines.append("};")
        lines.append(
            f"export function canTransition{sm_name}(from: {sm_name}State, to: {sm_name}State): boolean {{"
        )
        lines.append(f"  return ({sm_name}Transitions[from] || []).includes(to);")
        lines.append("}")
        lines.append("")

    # 同源编译：导出 ACCEPTED_RISKS 与 GENERATED_PAGE_SPECS，确保修改 Spec-IR 后 PRD 与原型抽屉 100% 同步
    payload = build_generated_spec_payload(spec, source_sha256)
    accepted_risks_ts = payload["acceptedRisks"]
    lines.append("export interface SpecAcceptedRisk {")
    lines.append("  id: string; scene: string; userDecision: string; risk: string; suggestion: string; uiTarget?: string;")
    lines.append("}")
    lines.append(f"export const ACCEPTED_RISKS: SpecAcceptedRisk[] = {json.dumps(accepted_risks_ts, ensure_ascii=False, indent=2)};")
    lines.append("")

    page_specs_map = payload["pageSpecs"]
    lines.append(f"export const GENERATED_PAGE_SPECS: Record<string, any> = {json.dumps(page_specs_map, ensure_ascii=False, indent=2)};")
    lines.append("")
    fn_tree = payload["functionTree"]
    lines.append(f"export const GENERATED_FUNCTION_TREE = {json.dumps(fn_tree, ensure_ascii=False, indent=2)};")
    lines.append(f"export const GENERATED_BUSINESS_FLOWS = {json.dumps(payload['businessFlows'], ensure_ascii=False, indent=2)};")
    lines.append(f"export const GENERATED_CROSS_MODULE_LINKAGES = {json.dumps(payload.get('crossModuleLinkages', []), ensure_ascii=False, indent=2)};")
    lines.append(f"export const GENERATED_ACTION_PERMISSION_MATRIX = {json.dumps(payload.get('actionPermissionMatrix', []), ensure_ascii=False, indent=2)};")
    lines.append(f"export const GENERATED_DIAGRAM_CATALOG = {json.dumps([{'id': it['id'], 'file': it.get('filename') or it.get('file') or '', 'group': it.get('group', ''), 'name': it['name'], 'desc': it['desc']} for it in build_diagram_catalog(spec)], ensure_ascii=False, indent=2)};")
    lines.append("")

    lines.append(impact_runtime(spec))
    return "\n".join(lines)


def compile_test_cases(spec: Dict[str, Any], source_sha256: str = "") -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict):
            continue
        uc_id = uc.get("id")
        cases.append(
            {
                "case_id": f"TC-{uc_id}-HAPPY",
                "uc_id": uc_id,
                "priority": uc.get("priority", "P1"),
                "type": "happy_path",
                "role": uc.get("role"),
                "ui_target": uc.get("ui_target", ""),
                "preconditions": uc.get("preconditions") or [],
                "input_fields": uc.get("input_fields") or [],
                "steps": uc.get("steps") or [],
                "expected": uc.get("postconditions") or [],
                "acceptance_criteria": uc.get("acceptance_criteria") or [],
            }
        )
        for idx, ex in enumerate(uc.get("exceptions") or [], 1):
            if not isinstance(ex, dict):
                continue
            cases.append(
                {
                    "case_id": f"TC-{uc_id}-EXC-{idx:02d}",
                    "uc_id": uc_id,
                    "priority": uc.get("priority", "P1"),
                    "type": f"exception:{ex.get('category', 'unknown')}",
                    "role": uc.get("role"),
                    "ui_target": uc.get("ui_target", ""),
                    "error_code": ex.get("error_code", ""),
                    "user_message": ex.get("user_message", ""),
                    "scenario": ex.get("scenario", ""),
                    "expected": ex.get("handling", ""),
                }
            )
        for check in uc.get("browser_checks") or []:
            cases.append({"case_id": f"TC-{uc_id}-WEB-{check['id']}", "uc_id": uc_id,
                          "priority": "P0", "type": "browser", "role": check.get("role", uc.get("role")),
                          "ui_target": uc.get("ui_target"), "scenario": check["name"],
                          "steps": check["steps"], "race": check.get("race"),
                          "expected": [x for x in check["steps"] if x[0] in ("expect", "exact", "count")]})
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    by_uc: Dict[str, List[str]] = {}
    for req in meta.get("requirements", []):
        for uid in req["uc_refs"]:
            by_uc.setdefault(uid, []).append(req["id"])
    from outcome_checks import policy
    from business_checks import obligations, high_risk
    constraints = obligations(spec)
    ucs = {u["id"]: u for u in spec.get("use_cases", []) if isinstance(u, dict) and u.get("id")}
    for case in cases:
        uid = case["uc_id"]
        rules = constraints.get(uid, {})
        if rules:
            case["business_checks"] = rules
        if high_risk(ucs.get(uid, {}), rules):
            case["risk_required"] = True
        uc = ucs.get(uid, {})
        branch = None
        if case["type"].startswith("exception:"):
            branch = uc["exceptions"][int(case["case_id"].rsplit("-", 1)[1])-1]
        elif case.get("race"):
            branch = case["race"]
        rule = policy(uc, case, branch)
        if rule:
            case["risk_required"] = True
            case["outcome_rule"] = rule
        case["requirement_ids"] = by_uc.get(case["uc_id"], [])
    res: Dict[str, Any] = {
        "spec_id": meta.get("id", ""),
        "source_spec_sha256": source_sha256,
        "total_cases": len(cases),
        "cases": cases,
    }
    return res


def feature_root(workspace: str, spec: Dict[str, Any]) -> Path:
    """复用现有单项目目录约定，以规格 ID 和版本隔离同一项目内的交付。"""
    meta = spec["meta"]
    root = Path(workspace).resolve() / "pm-os-features"
    for key in ("id", "version"):
        value = str(meta.get(key) or "")
        if (not re.fullmatch(r"[\w-][\w.+-]{0,99}", value) or value.endswith(".")
                or re.fullmatch(r"CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9]", value.split(".")[0], re.I)):
            raise ValueError(f"meta.{key} 需要有效的目录名称，禁止空值、分隔符或相对路径")
        root /= value
    if root.resolve() != root:
        raise ValueError("需求工作目录不得经过符号链接")
    for rel in ("docs/02-prd/diagrams", "docs/03-redteam", "docs/05-demo", "docs/06-handoff/diagrams", "prototype/src"):
        path = root / rel
        if path.resolve() != path:
            raise ValueError(f"工作目录不得指向其他位置 {rel}")
    for folder in ("02-prd", "06-handoff"):
        if any(f.is_symlink() for f in (root / "docs" / folder / "diagrams").glob("*.svg")):
            raise ValueError("图表不得使用符号链接")
    snapshot = root / "docs/02-prd/source.spec.yaml"
    if snapshot.is_symlink():
        raise ValueError("规格副本不得是符号链接")
    if snapshot.exists():
        saved = loads_yaml(snapshot.read_text(encoding="utf-8"), strict=True)["meta"]
        if any(saved.get(k) != meta.get(k) for k in ("id", "version")):
            raise ValueError("目录所属需求或版本不一致，请检查大小写")
    return root


def _workspace_outputs(args: argparse.Namespace, spec: Dict[str, Any]) -> Path:
    root = feature_root(args.workspace, spec)
    docs, proto = root / "docs", root / "prototype"
    args.output = docs / "02-prd/PRD.md"
    args.tests_out = docs / "03-redteam/test-cases.json"
    args.html = docs / "06-handoff/PRD.html"
    args.openapi_out = docs / "06-handoff/openapi.yaml"
    if (proto / "package.json").is_file():
        args.ts_out = proto / "src/spec-generated.ts"
    elif (proto / "index.html").is_file():
        args.inject_html = proto / "index.html"
    for file in (args.output, args.tests_out, args.html, args.openapi_out, args.ts_out, args.inject_html):
        if file and file.is_symlink():
            raise ValueError(f"输出不能是符号链接 {file}")
    if not RENDER_PRD_SCRIPT.is_file():
        raise ValueError("工作区编译需要同时安装 pm-handoff")
    for folder in ("02-prd", "03-redteam", "05-demo", "06-handoff"):
        (docs / folder).mkdir(parents=True, exist_ok=True)
    proto.mkdir(exist_ok=True)
    snapshot = docs / "02-prd/source.spec.yaml"
    print(f"本次需求目录 {root}")
    return snapshot


def main() -> int:
    ap = argparse.ArgumentParser(description="将 Spec IR (*.spec.yaml) 确定性编译为 PRD / HTML / OpenAPI / TS Guard / 测试用例")
    ap.add_argument("spec", help="输入 *.spec.yaml 路径")
    ap.add_argument("--workspace", help="项目根目录，按规格 ID 和版本隔离编译")
    ap.add_argument("-o", "--output", help="输出 Markdown PRD 路径")
    ap.add_argument("--html", default="", help="可选：同步渲染交互式单文件 HTML PRD 路径")
    ap.add_argument("--openapi-out", default="", help="可选：同步编译 OpenAPI 3.0.3 契约 YAML 路径")
    ap.add_argument("--ts-out", default="", help="可选：同步生成 TypeScript 类型与状态机 Guard 文件路径")
    ap.add_argument("--js-out", default="", help="可选：同步生成 window.__PM_OS_SPEC__ 单文件 HTML 同源规格 JS 路径")
    ap.add_argument("--inject-html", default="", help="可选：将最新 Spec-IR 同源规格注入单文件原型的 PM_OS_SPEC_BUNDLE 标记块")
    ap.add_argument("--tests-out", default="", help="可选：同步生成可执行 QA/红队测试用例 JSON 路径")
    ap.add_argument("--diagrams-dir", default="", help="可选：diagram-design 生成的 SVG HTML 图表目录（默认自动探测同级 diagrams/）")
    ap.add_argument("--preserve-custom-svg", action="store_true", help="仅保留手工 diagram-design 产出的无内置指纹 SVG，内置 7 图仍按最新 Spec 刷新")
    ap.add_argument("--skip-lint", action="store_true", help="跳过编译前 spec_lint P0 门禁校验（仅调试用）")
    args = ap.parse_args()

    if args.workspace:
        if any((args.output, args.html, args.tests_out, args.openapi_out, args.ts_out, args.js_out,
                args.inject_html, args.diagrams_dir, args.skip_lint)):
            ap.error("--workspace 自动管理所有产物，不能指定其他输出路径或跳过检查")
    elif not args.output:
        ap.error("请指定 --workspace 或 -o")

    spec_path = Path(args.spec).resolve()
    if not spec_path.exists():
        print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
        return 1

    pre_parsed_spec = None
    if not args.skip_lint:
        lint_rep = spec_lint.lint_spec(spec_path)
        if lint_rep.p0_count > 0:
            print(f"❌ 编译前 Spec Lint 未通过（{lint_rep.p0_count} 个 P0 阻断项），已拒绝编译：", file=sys.stderr)
            for fd in [x for x in lint_rep.findings if x["severity"] == "P0"][:8]:
                print(f"   🛑 [{fd['code']}] {fd['location']} — {fd['message']}", file=sys.stderr)
            print("💡 请先修复上述 P0 阻断项（或仅调试时加 --skip-lint）。", file=sys.stderr)
            return 1
        pre_parsed_spec = getattr(lint_rep, "parsed_spec", None)

    raw_bytes = spec_path.read_bytes()
    source_sha256 = hashlib.sha256(raw_bytes).hexdigest()[:12]
    spec = pre_parsed_spec if isinstance(pre_parsed_spec, dict) else loads_yaml(raw_bytes.decode("utf-8"))
    if not isinstance(spec, dict):
        print(f"❌ Spec 根节点必须是映射对象 (dict): {spec_path}", file=sys.stderr)
        return 1

    if args.workspace:
        try:
            snapshot = _workspace_outputs(args, spec)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            ap.error(str(exc))
    md_out = Path(args.output).resolve()
    if not args.workspace and md_out.parent.name == "02-prd":
        for prior in md_out.parent.glob("*.md"):
            match = re.search(r"文档编号：`([^`]+)` ｜ 版本：`([^`]+)`", prior.read_text(encoding="utf-8"))
            if match and match.groups() != (spec["meta"]["id"], str(spec["meta"].get("version", "v1.0"))):
                print("当前目录已有其他需求或版本的 PRD，请使用 --workspace 隔离编译", file=sys.stderr)
                return 1
    md_out.parent.mkdir(parents=True, exist_ok=True)
    diag_dir = Path(args.diagrams_dir).resolve() if args.diagrams_dir else (md_out.parent / "diagrams")
    md_out.write_text(
        compile_markdown(
            spec,
            diagrams_dir=diag_dir,
            source_sha256=source_sha256,
            preserve_custom_svg=args.preserve_custom_svg,
        ),
        encoding="utf-8",
    )
    print(f"✅ 已编译 Markdown PRD: {md_out}（源指纹: {source_sha256}）")

    if args.html:
        html_out = Path(args.html).resolve()
        if RENDER_PRD_SCRIPT.exists():
            handoff_scripts = str(RENDER_PRD_SCRIPT.parent)
            try:
                if handoff_scripts not in sys.path:
                    sys.path.insert(0, handoff_scripts)
                import render_prd as _render_prd_mod
                _, toc_cnt = _render_prd_mod.render_prd_file(
                    md_out,
                    out_path=html_out,
                    diagrams_dir=diag_dir if diag_dir.is_dir() else None,
                )
                print(f"✅ 已生成交互式 HTML PRD: {html_out}（共 {toc_cnt} 个目录节点）")
            except Exception:
                cmd = [sys.executable, str(RENDER_PRD_SCRIPT), str(md_out), "-o", str(html_out)]
                if diag_dir.is_dir():
                    cmd.extend(["--diagrams-dir", str(diag_dir)])
                subprocess.run(cmd, check=True)
        else:
            print(f"⚠️ 未找到渲染器 {RENDER_PRD_SCRIPT}（需安装 pm-handoff 技能或完整插件），跳过 HTML 编译", file=sys.stderr)

    if args.openapi_out:
        oa_path = Path(args.openapi_out).resolve()
        oa_path.parent.mkdir(parents=True, exist_ok=True)
        oa_doc = compile_openapi(spec, source_sha256=source_sha256)
        oa_path.write_text(dumps_yaml(oa_doc), encoding="utf-8")
        print(f"✅ 已编译 OpenAPI 3.0.3 契约: {oa_path}（{len(oa_doc['paths'])} 接口 / {len(oa_doc['components']['schemas'])} Schema）")

    if args.ts_out:
        ts_path = Path(args.ts_out).resolve()
        ts_path.parent.mkdir(parents=True, exist_ok=True)
        ts_path.write_text(compile_typescript(spec, source_sha256=source_sha256), encoding="utf-8")
        print(f"✅ 已生成 TypeScript 类型与状态机 Guard: {ts_path}")

    if args.js_out:
        js_path = Path(args.js_out).resolve()
        js_path.parent.mkdir(parents=True, exist_ok=True)
        js_path.write_text(compile_js_bundle(spec, source_sha256=source_sha256), encoding="utf-8")
        print(f"✅ 已生成单文件 HTML 同源 Spec JS 载荷: {js_path}")

    if args.inject_html:
        inject_path = Path(args.inject_html).resolve()
        if not inject_path.is_file():
            print(f"❌ --inject-html 目标不存在: {inject_path}", file=sys.stderr)
            return 1
        try:
            inject_spec_bundle_into_html(inject_path, spec, source_sha256)
        except Exception as exc:
            print(f"❌ Spec 同源注入失败: {exc}", file=sys.stderr)
            return 1
        print(f"✅ 已将 Spec-IR 同源载荷注入单文件原型: {inject_path}")

    if args.tests_out:
        test_path = Path(args.tests_out).resolve()
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(json.dumps(compile_test_cases(spec, source_sha256=source_sha256), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ 已生成 QA/红队测试用例集: {test_path}")

    if args.workspace and spec_path != snapshot:
        snapshot.write_bytes(raw_bytes)
    biz_pages = [
        pg.get("id")
        for grp in (spec.get("page_ledger") or [])
        if isinstance(grp, dict)
        for pg in (grp.get("pages") or [])
        if isinstance(pg, dict) and pg.get("id") and str(pg.get("id")) != "blueprint"
    ]
    if len(biz_pages) > 5:
        print(
            f"💡 页面规模建议：当前 Spec 共 {len(biz_pages)} 个业务页面（> 5 页），"
            "Stage 4 原型请优先选用 --stack react（按页拆文件 + inline-dist.mjs 离线单文件打包），"
            "避免单文件 HTML 膨胀。"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
