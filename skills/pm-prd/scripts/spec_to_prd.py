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
  python3 scripts/spec_to_prd.py <feature.spec.yaml> -o docs/02-prd/PRD.md \
      [--html docs/06-handoff/PRD.html] \
      [--openapi-out docs/06-handoff/openapi.yaml] \
      [--ts-out prototype/src/spec-generated.ts] \
      [--tests-out docs/03-redteam/test-cases.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from yaml_lite import dumps_yaml, loads_yaml

SKILL_DIR = Path(__file__).resolve().parent.parent
RENDER_PRD_SCRIPT = SKILL_DIR.parent / "pm-handoff" / "scripts" / "render_prd.py"


def _ts_type(raw: str) -> str:
    low = raw.lower()
    if low in ("int", "bigint", "number", "decimal", "float"):
        return "number"
    if low in ("bool", "boolean"):
        return "boolean"
    return "string"


def _oa_type(raw: str) -> Dict[str, str]:
    low = raw.lower()
    if low == "bigint":
        return {"type": "integer", "format": "int64"}
    if low in ("int", "integer"):
        return {"type": "integer", "format": "int32"}
    if low in ("decimal", "number", "float", "double"):
        return {"type": "number"}
    if low in ("bool", "boolean"):
        return {"type": "boolean"}
    return {"type": "string"}


def compile_markdown(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") or {}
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

    out: List[str] = [
        f"# {title} 产品需求文档（{tier} PRD）",
        "",
        f"> Spec ID：`{meta.get('id', '-')}` ｜ 版本：`{version}` ｜ 档位：`{tier}` ｜ 生成日期：`{today}`{meta_extra}  ",
        f"> **命中领域底座**：`{domains}`（由 `spec_to_prd.py` 从单一事实源确定性编译）",
        "",
        "## 1. 背景、方案选型与核心指标",
        f"- **业务背景**：{meta.get('background', '-')}",
        f"- **核心目标**：{meta.get('objective', '-')}",
        "",
    ]

    glossary = meta.get("glossary") or []
    if glossary:
        out.append("### 名词解释（Glossary）")
        out.append("| 术语 | 定义与口径 |")
        out.append("| :--- | :--- |")
        for g in glossary:
            out.append(f"| `{g.get('term', '')}` | {g.get('definition', '')} |")
        out.append("")

    decisions = meta.get("decision_options") or []
    if decisions:
        out.append("### 方案选型摘要")
        out.append("| 候选方案 | 核心优点 | 成本 / 风险 | 结论 |")
        out.append("| :--- | :--- | :--- | :---: |")
        for d in decisions:
            out.append(f"| {d.get('option', '')} | {d.get('pros', '')} | {d.get('cons', '')} | **{d.get('decision', '')}** |")
        out.append("")

    metrics = meta.get("metrics") or []
    if metrics:
        has_window = any(m.get("window") for m in metrics)
        if has_window:
            out.append("| 指标类型 | 指标名称 | 计算口径 | 目标值 | 观察周期 |")
            out.append("| :--- | :--- | :--- | :--- | :--- |")
            for m in metrics:
                out.append(f"| {m.get('type', '')} | {m.get('name', '')} | {m.get('formula', '')} | {m.get('target', '')} | {m.get('window') or '-'} |")
        else:
            out.append("| 指标类型 | 指标名称 | 计算口径 | 目标值 |")
            out.append("| :--- | :--- | :--- | :--- |")
            for m in metrics:
                out.append(f"| {m.get('type', '')} | {m.get('name', '')} | {m.get('formula', '')} | {m.get('target', '')} |")
        out.append("")

    oos = meta.get("out_of_scope") or []
    if oos:
        out.append("### 本期明确不做（Out of Scope）")
        for item in oos:
            out.append(f"- {item}")
        out.append("")

    rollout = meta.get("rollout") or {}
    if isinstance(rollout, dict) and rollout:
        out.append("### 存量兼容、灰度开关与回滚方案")
        if rollout.get("feature_flag"):
            out.append(f"- **灰度开关（Feature Flag）**：`{rollout['feature_flag']}`")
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
            out.append(f"| {dep.get('item', '')} | {dep.get('owner_team', '-')} | {dep.get('due_date', '-')} | {dep.get('fallback', '-')} |")
        out.append("")

    ai_spec = spec.get("ai_spec") or {}
    if isinstance(ai_spec, dict) and ai_spec:
        out.append("## AI 工程规格：模型路由、RAG 权限、Agent 工具与评测门禁")
        out.append(f"- **交互范式**：`{ai_spec.get('interaction_paradigm', '-')}`")
        if ai_spec.get("ai_necessity"):
            out.append(f"- **AI 必要性与确定性边界**：{ai_spec['ai_necessity']}")

        mr = ai_spec.get("model_routing") or {}
        if isinstance(mr, dict) and mr:
            out.append("### 模型路由与流式降级")
            out.append("| 主模型 | 备选降级模型 | 单次超时 | 温度/采样 | 流式策略 |")
            out.append("| :--- | :--- | :--- | :---: | :--- |")
            out.append(
                f"| `{mr.get('primary_model', '-')}` | `{mr.get('fallback_model', '-')}` | "
                f"`{mr.get('timeout_ms', '-')}` ms | `{mr.get('temperature', '-')}` | {mr.get('streaming', '-')} |"
            )
            out.append("")

        rc = ai_spec.get("rag_config") or {}
        if isinstance(rc, dict) and rc:
            out.append("### RAG 检索与权限隔离（Pre-filtering ACL）")
            out.append(f"- **检索前权限过滤（ACL）**：{rc.get('acl_filter', '-')}")
            out.append(f"- **切片与检索策略**：{rc.get('chunk_strategy', '-')} ｜ 混合检索：{rc.get('hybrid_search', '-')}")
            out.append(f"- **低分拒答阈值与溯源**：最低分 `{rc.get('min_score_threshold', '-')}` ｜ 强制引用：`{rc.get('citation_required', False)}` ｜ 拒答兜底：{rc.get('no_answer_fallback', '-')}")
            out.append("")

        tools = ai_spec.get("agent_tools") or []
        if tools:
            out.append("### Agent 工具注册与 Human-in-the-loop 门禁")
            out.append("| 工具名 | 读写属性 | 二次确认 | 最大步数 | 幂等键 / 回滚策略 |")
            out.append("| :--- | :---: | :---: | :---: | :--- |")
            for t in tools:
                if not isinstance(t, dict):
                    continue
                confirm = "是" if t.get("require_human_confirm") else "否"
                idem_rb = f"`{t.get('idempotency_key', '-')}` / {t.get('rollback_policy', '-')}"
                out.append(
                    f"| `{t.get('name', '-')}` | `{t.get('access', '-')}` | {confirm} | "
                    f"`{t.get('max_steps', '-')}` | {idem_rb} |"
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

    roles = spec.get("roles") or []
    if roles:
        out.append("## 2. 角色权限矩阵（RBAC 四维）")
        out.append("| 角色 ID | 角色名称 | 功能权限 | 数据隔离范围 | 敏感字段脱敏 | 审批分离要求 |")
        out.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for r in roles:
            perms = "、".join(r.get("permissions") or [])
            out.append(
                f"| `{r.get('id')}` | {r.get('name')} | {perms} | {r.get('data_scope', '-')} | "
                f"{r.get('sensitive_masking', '-')} | {r.get('approval_separation', '-')} |"
            )
        out.append("")

    entities = spec.get("entities") or []
    if entities:
        out.append("## 3. 核心数据实体与约束（ENT）")
        out.append("```mermaid")
        out.append("erDiagram")
        for ent in entities:
            eid = str(ent.get("id", "ENTITY"))
            out.append(f"  {eid} {{")
            for f in ent.get("fields") or []:
                pk = " PK" if f.get("unique") else ""
                out.append(f"    {f.get('type', 'string')} {f.get('name')}{pk}")
            out.append("  }")
        out.append("```")
        out.append("")
        out.append("| 实体 | 幂等键 | 字段名 | 类型 / 精度 | 必填 | 说明 |")
        out.append("| :--- | :--- | :--- | :--- | :---: | :--- |")
        for ent in entities:
            eid = ent.get("id")
            idem = ent.get("idempotency_key") or "-"
            for f in ent.get("fields") or []:
                tp = f.get("type", "")
                if f.get("precision"):
                    tp = f"{tp} ({f['precision']})"
                req = "是" if f.get("required") else "否"
                out.append(f"| `{eid}` | `{idem}` | `{f.get('name')}` | `{tp}` | {req} | {f.get('description', '')} |")
        out.append("")

    sms = spec.get("state_machines") or []
    if sms:
        out.append("## 4. 状态机与时间驱动规则")
        for sm in sms:
            out.append(f"### `{sm.get('id')}` {sm.get('name')}（关联实体：`{sm.get('entity')}`）")
            out.append("```mermaid")
            out.append("stateDiagram-v2")
            out.append(f"  [*] --> {sm.get('initial')}")
            for tr in sm.get("transitions") or []:
                out.append(f"  {tr.get('from')} --> {tr.get('to')} : {tr.get('trigger')}")
            for term in sm.get("terminals") or []:
                out.append(f"  {term} --> [*]")
            out.append("```")
            out.append("")

            timed = [st for st in (sm.get("states") or []) if st.get("timeout_rule")]
            if timed:
                out.append("| 状态 | 类型 | 超时 / 转换前预警规则 |")
                out.append("| :--- | :---: | :--- |")
                for st in timed:
                    out.append(f"| `{st.get('id')}`（{st.get('label', '')}） | `{st.get('type')}` | {st.get('timeout_rule')} |")
                out.append("")

            out.append("| 源状态 | 目标状态 | 触发事件 | 前置 Guard | 后置动作与回滚 |")
            out.append("| :--- | :--- | :--- | :--- | :--- |")
            for tr in sm.get("transitions") or []:
                effects = "；".join(tr.get("side_effects") or [])
                rb = tr.get("rollback") or "-"
                out.append(f"| `{tr.get('from')}` | `{tr.get('to')}` | {tr.get('trigger')} | {tr.get('guard', '-')} | {effects}；回滚：{rb} |")
            out.append("")

    events = spec.get("events") or []
    if events:
        out.append("## 5. 生命周期事件目录与正逆联动")
        has_delivery = any(ev.get("delivery_mode") or ev.get("idempotency_key") or ev.get("retry_policy") for ev in events)
        if has_delivery:
            out.append("| 事件 ID | 方向 | 配对事件 | 投递模式 / 幂等键 | 事件名称与触发时机 | 重试与补偿兜底 | 通知策略 |")
            out.append("| :--- | :---: | :--- | :--- | :--- | :--- | :--- |")
            for ev in events:
                mode = ev.get("delivery_mode") or "-"
                ikey = ev.get("idempotency_key") or "-"
                retry = ev.get("retry_policy")
                comp = ev.get("compensation", "-")
                comp_full = f"{retry}；{comp}" if retry else comp
                out.append(
                    f"| `{ev.get('id')}` | `{ev.get('direction')}` | `{ev.get('paired_event') or '-'}` | "
                    f"`{mode}` / `{ikey}` | {ev.get('name')}（{ev.get('trigger')}） | {comp_full} | {ev.get('notification', '-')} |"
                )
        else:
            out.append("| 事件 ID | 方向 | 配对事件 | 事件名称 | 触发时机 | 补偿与兜底 | 通知策略 |")
            out.append("| :--- | :---: | :--- | :--- | :--- | :--- | :--- |")
            for ev in events:
                out.append(
                    f"| `{ev.get('id')}` | `{ev.get('direction')}` | `{ev.get('paired_event') or '-'}` | "
                    f"{ev.get('name')} | {ev.get('trigger')} | {ev.get('compensation', '-')} | {ev.get('notification', '-')} |"
                )
        out.append("")

    dms = spec.get("decision_matrices") or []
    if dms:
        out.append("## 6. 二维交叉决策矩阵")
        for dm in dms:
            out.append(f"### `{dm.get('id')}` {dm.get('name')}")
            xs = [str(x) for x in (dm.get("x_values") or [])]
            ys = [str(y) for y in (dm.get("y_values") or [])]
            cells = dm.get("cells") or {}
            header = f"| {dm.get('y_axis', 'Y')} \\\\ {dm.get('x_axis', 'X')} | " + " | ".join(xs) + " |"
            sep = "| :--- | " + " | ".join([":---"] * len(xs)) + " |"
            out.extend([header, sep])
            for y in ys:
                vals = [str(cells.get(f"{y}|{x}", "-")) for x in xs]
                out.append(f"| **{y}** | " + " | ".join(vals) + " |")
            out.append("")

    brs = spec.get("business_rules") or []
    if brs:
        out.append("## 7. 核心业务规则与精度口径（BR）")
        has_rounding = any(b.get("rounding_policy") for b in brs)
        if has_rounding:
            out.append("| 规则 ID | 级别 | 规则名称 | 公式 / 约束口径 | 舍入与尾差策略 |")
            out.append("| :--- | :---: | :--- | :--- | :--- |")
            for b in brs:
                out.append(
                    f"| `{b.get('id')}` | {b.get('severity', 'P0')} | {b.get('title')} | "
                    f"{b.get('formula_or_constraint')} | {b.get('rounding_policy') or '-'} |"
                )
        else:
            out.append("| 规则 ID | 级别 | 规则名称 | 公式 / 约束口径 |")
            out.append("| :--- | :---: | :--- | :--- |")
            for b in brs:
                out.append(f"| `{b.get('id')}` | {b.get('severity', 'P0')} | {b.get('title')} | {b.get('formula_or_constraint')} |")
        out.append("")

    ucs = spec.get("use_cases") or []
    if ucs:
        out.append("## 8. 结构化用例详细说明（UC）")
        for uc in ucs:
            out.append(f"### `{uc.get('id')}` {uc.get('title')}（{uc.get('priority', 'P1')}）")
            out.append(f"- **角色与终端**：`{uc.get('role')}` / {uc.get('terminal', '-')} ｜ **页面锚点**：`{uc.get('ui_target', '-')}`")
            out.append(f"- **前置条件**：{'；'.join(uc.get('preconditions') or [])}")
            out.append("- **基本流程**：")
            for idx, step in enumerate(uc.get("steps") or [], 1):
                out.append(f"  {idx}. {step}")
            in_fields = uc.get("input_fields") or []
            if in_fields:
                out.append("- **入参字段与表单校验**：")
                out.append("")
                out.append("  | 字段名 | 类型 | 必填 | 默认值 | 校验规则 | 异常提示 |")
                out.append("  | :--- | :--- | :---: | :--- | :--- | :--- |")
                for fld in in_fields:
                    req = "是" if fld.get("required") else "否"
                    out.append(
                        f"  | `{fld.get('name', '')}` | `{fld.get('type', '')}` | {req} | "
                        f"{fld.get('default', '-')} | {fld.get('rule', '-')} | {fld.get('error_tip', '-')} |"
                    )
                out.append("")
            if uc.get("interaction_notes"):
                out.append(f"- **关键交互边界**：{uc['interaction_notes']}")
            excs = uc.get("exceptions") or []
            has_code = any(ex.get("error_code") or ex.get("user_message") for ex in excs)
            if has_code:
                out.append("- **异常兜底四元组**：")
                out.append("")
                out.append("  | 类别 | 异常场景 | 错误码 | 前端人话提示 | 后端处理与回滚 |")
                out.append("  | :--- | :--- | :--- | :--- | :--- |")
                for ex in excs:
                    out.append(
                        f"  | `{ex.get('category')}` | {ex.get('scenario', '-')} | "
                        f"`{ex.get('error_code') or '-'}` | {ex.get('user_message') or '-'} | {ex.get('handling', '-')} |"
                    )
                out.append("")
            else:
                out.append("- **备选与异常分支**：")
                for ex in excs:
                    out.append(f"  - **`{ex.get('category')}`**（{ex.get('scenario')}）：{ex.get('handling')}")
            out.append(f"- **后置状态**：{'；'.join(uc.get('postconditions') or [])}")
            acs = uc.get("acceptance_criteria") or []
            if acs:
                out.append("- **验收标准（AC）**：")
                for idx, ac in enumerate(acs, 1):
                    out.append(f"  - [ ] `{uc.get('id')}-AC-{idx}`：{ac}")
            out.append(
                f"- **关联规则与事件**：规则 {', '.join(f'`{r}`' for r in (uc.get('rules') or [])) or '-'} ｜ "
                f"事件 {', '.join(f'`{e}`' for e in (uc.get('events') or [])) or '-'}"
            )
            out.append("")

    return "\n".join(out)


def compile_openapi(spec: Dict[str, Any]) -> Dict[str, Any]:
    """编译 OpenAPI 3.0.3 接口契约草案，直接供后端研发、Swagger 与前端 Mock 共享。"""
    meta = spec.get("meta") or {}
    schemas: Dict[str, Any] = {
        "ErrorResponse": {
            "type": "object",
            "required": ["code", "message"],
            "properties": {
                "code": {"type": "string", "description": "业务错误码"},
                "message": {"type": "string", "description": "面向用户的业务人话错误提示"},
            },
        }
    }
    paths: Dict[str, Any] = {}

    for ent in spec.get("entities") or []:
        eid = str(ent.get("id", "ENT_ITEM"))
        slug = eid.removeprefix("ENT_").lower().replace("_", "-")
        props: Dict[str, Any] = {}
        req: List[str] = []
        for f in ent.get("fields") or []:
            fname = str(f.get("name"))
            fobj: Dict[str, Any] = _oa_type(str(f.get("type", "string")))
            if f.get("description"):
                fobj["description"] = str(f["description"])
            if f.get("precision"):
                fobj["x-precision"] = str(f["precision"])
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
        schemas[eid] = schema_obj

        paths[f"/api/v1/{slug}"] = {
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
            "post": {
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
            },
        }

    for sm in spec.get("state_machines") or []:
        ent_id = str(sm.get("entity", "ENT_ITEM"))
        slug = ent_id.removeprefix("ENT_").lower().replace("_", "-")
        targets = sorted({str(tr["to"]) for tr in (sm.get("transitions") or []) if tr.get("to")})
        for dst in targets:
            paths[f"/api/v1/{slug}/{{id}}/transitions/{dst}"] = {
                "post": {
                    "summary": f"状态机 {sm.get('id')} 推进至 {dst}",
                    "operationId": f"transition_{slug.replace('-', '_')}_to_{dst}",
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

    return {
        "openapi": "3.0.3",
        "info": {
            "title": f"{meta.get('title', 'PM-OS')} API Contract",
            "version": str(meta.get("version", "1.0.0")),
            "description": f"由 PM-OS spec_to_prd.py 从 {meta.get('id', 'SPEC')} 确定性编译生成。",
        },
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


def compile_typescript(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") or {}
    lines: List[str] = [
        f"// Auto-generated by PM-OS spec_to_prd.py from {meta.get('id', 'SPEC')} ({meta.get('version', 'v1.0')})",
        "// Do not edit manually; update *.spec.yaml and re-compile.",
        "",
    ]
    for ent in spec.get("entities") or []:
        name = "".join(p.capitalize() for p in str(ent.get("id", "Entity")).split("_"))
        lines.append(f"export interface {name} {{")
        for f in ent.get("fields") or []:
            opt = "" if f.get("required") else "?"
            lines.append(f"  {f.get('name')}{opt}: {_ts_type(str(f.get('type', 'string')))};")
        lines.append("}")
        lines.append("")

    for sm in spec.get("state_machines") or []:
        sm_name = "".join(p.capitalize() for p in str(sm.get("id", "Sm")).split("_"))
        states = [str(st.get("id")) for st in (sm.get("states") or [])]
        union = " | ".join(f"'{s}'" for s in states)
        lines.append(f"export type {sm_name}State = {union};")
        trans_map: Dict[str, List[str]] = {s: [] for s in states}
        for tr in sm.get("transitions") or []:
            src, dst = str(tr.get("from")), str(tr.get("to"))
            if src in trans_map and dst not in trans_map[src]:
                trans_map[src].append(dst)
        lines.append(f"export const {sm_name}Transitions: Record<{sm_name}State, {sm_name}State[]> = {{")
        for s, dsts in trans_map.items():
            arr = ", ".join(f"'{d}'" for d in dsts)
            lines.append(f"  '{s}': [{arr}],")
        lines.append("};")
        lines.append(
            f"export function canTransition{sm_name}(from: {sm_name}State, to: {sm_name}State): boolean {{"
        )
        lines.append(f"  return ({sm_name}Transitions[from] || []).includes(to);")
        lines.append("}")
        lines.append("")

    return "\n".join(lines)


def compile_test_cases(spec: Dict[str, Any]) -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []
    for uc in spec.get("use_cases") or []:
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
                "steps": uc.get("steps") or [],
                "expected": uc.get("postconditions") or [],
            }
        )
        for idx, ex in enumerate(uc.get("exceptions") or [], 1):
            cases.append(
                {
                    "case_id": f"TC-{uc_id}-EXC-{idx:02d}",
                    "uc_id": uc_id,
                    "priority": uc.get("priority", "P1"),
                    "type": f"exception:{ex.get('category', 'unknown')}",
                    "role": uc.get("role"),
                    "ui_target": uc.get("ui_target", ""),
                    "scenario": ex.get("scenario", ""),
                    "expected": ex.get("handling", ""),
                }
            )
    return {
        "spec_id": (spec.get("meta") or {}).get("id", ""),
        "total_cases": len(cases),
        "cases": cases,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="将 Spec IR (*.spec.yaml) 确定性编译为 PRD / HTML / OpenAPI / TS Guard / 测试用例")
    ap.add_argument("spec", help="输入 *.spec.yaml 路径")
    ap.add_argument("-o", "--output", required=True, help="输出 Markdown PRD 路径")
    ap.add_argument("--html", default="", help="可选：同步渲染交互式单文件 HTML PRD 路径")
    ap.add_argument("--openapi-out", default="", help="可选：同步编译 OpenAPI 3.0.3 契约 YAML 路径")
    ap.add_argument("--ts-out", default="", help="可选：同步生成 TypeScript 类型与状态机 Guard 文件路径")
    ap.add_argument("--tests-out", default="", help="可选：同步生成可执行 QA/红队测试用例 JSON 路径")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    if not spec_path.exists():
        print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
        return 1

    spec = loads_yaml(spec_path.read_text(encoding="utf-8"))
    md_out = Path(args.output).resolve()
    md_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.write_text(compile_markdown(spec), encoding="utf-8")
    print(f"✅ 已编译 Markdown PRD: {md_out}")

    if args.html:
        html_out = Path(args.html).resolve()
        if RENDER_PRD_SCRIPT.exists():
            subprocess.run(["python3", str(RENDER_PRD_SCRIPT), str(md_out), "-o", str(html_out)], check=True)
        else:
            print(f"⚠️ 未找到渲染器 {RENDER_PRD_SCRIPT}，跳过 HTML 编译", file=sys.stderr)

    if args.openapi_out:
        oa_path = Path(args.openapi_out).resolve()
        oa_path.parent.mkdir(parents=True, exist_ok=True)
        oa_doc = compile_openapi(spec)
        oa_path.write_text(dumps_yaml(oa_doc), encoding="utf-8")
        print(f"✅ 已编译 OpenAPI 3.0.3 契约: {oa_path}（{len(oa_doc['paths'])} 接口 / {len(oa_doc['components']['schemas'])} Schema）")

    if args.ts_out:
        ts_path = Path(args.ts_out).resolve()
        ts_path.parent.mkdir(parents=True, exist_ok=True)
        ts_path.write_text(compile_typescript(spec), encoding="utf-8")
        print(f"✅ 已生成 TypeScript 类型与状态机 Guard: {ts_path}")

    if args.tests_out:
        test_path = Path(args.tests_out).resolve()
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(json.dumps(compile_test_cases(spec), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ 已生成 QA/红队测试用例集: {test_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
