#!/usr/bin/env python3
"""
PM-OS Spec Engine — 结构化 Spec Diff 与影响面自动定级器
精确比对 <baseline.spec.yaml> 与 <target.spec.yaml>，自动计算：
  - 变更分级：LIGHT（仅文案/元数据/非破坏性补充）/ STANDARD（新增非破坏字段/规则/用例）/
    HEAVY（状态机/终态/Guard 变更、计算公式变更、主键/唯一键/字段类型/必填收紧、权限/多租户/AI 安全边界变更）
  - 影响面清单（受影响实体、接口、角色、AI 安全配置、状态机、事件、二维决策格、UC、UI 锚点与回归测试范围）
  - 一键输出 OpenSpec 风格 Delta 变更包 Markdown（docs/99-changes/CHG-*.md）与 JSON

用法：
  python3 scripts/spec_diff.py <baseline.spec.yaml> <target.spec.yaml> [-o docs/99-changes/CHG-delta.md] [--json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

_SELF_DIR = Path(__file__).resolve().parent
if (_SELF_DIR / "yaml_lite.py").exists():
    sys.path.insert(0, str(_SELF_DIR))
else:
    sys.path.insert(0, str(_SELF_DIR.parent.parent / "pm-prd" / "scripts"))
from yaml_lite import loads_yaml


def _index_by_id(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {str(x["id"]): x for x in (items or []) if isinstance(x, dict) and x.get("id")}


def _transition_key(tr: Dict[str, Any]) -> str:
    trig = str(tr.get("trigger") or "").strip()
    base = f"{tr.get('from')}->{tr.get('to')}"
    return f"{base} [{trig}]" if trig else base


def diff_specs(base: Dict[str, Any], target: Dict[str, Any]) -> Dict[str, Any]:
    changes: List[Dict[str, Any]] = []
    severity_rank = {"LIGHT": 1, "STANDARD": 2, "HEAVY": 3}
    level = "LIGHT"

    def bump(new_lvl: str) -> None:
        nonlocal level
        if severity_rank[new_lvl] > severity_rank[level]:
            level = new_lvl

    def record(op: str, kind: str, item_id: str, detail: str, impact_lvl: str) -> None:
        bump(impact_lvl)
        changes.append({"op": op, "kind": kind, "id": item_id, "detail": detail, "impact": impact_lvl})

    # 1. Roles / RBAC / Multi-tenant scope (HEAVY on permission/scope boundary change)
    b_roles = _index_by_id(base.get("roles") or [])
    t_roles = _index_by_id(target.get("roles") or [])
    for rid in sorted(set(b_roles) | set(t_roles)):
        if rid not in b_roles:
            record("+", "role", rid, f"新增角色 {t_roles[rid].get('name', rid)}（需核查越权边界）", "HEAVY")
        elif rid not in t_roles:
            record("-", "role", rid, f"删除角色 {b_roles[rid].get('name', rid)}", "HEAVY")
        else:
            br, tr = b_roles[rid], t_roles[rid]
            if br.get("data_scope") != tr.get("data_scope"):
                record("~", "role_scope", rid, f"数据隔离范围变更：{br.get('data_scope')} → {tr.get('data_scope')}", "HEAVY")
            if set(br.get("permissions") or []) != set(tr.get("permissions") or []):
                record("~", "role_permission", rid, "角色功能权限清单变更", "HEAVY")
            if br.get("approval_separation") != tr.get("approval_separation") or br.get("sensitive_masking") != tr.get("sensitive_masking"):
                record("~", "role_compliance", rid, "审批分离或字段脱敏策略变更", "HEAVY")

    # 2. Entities & fields
    b_ents = _index_by_id(base.get("entities") or [])
    t_ents = _index_by_id(target.get("entities") or [])
    for eid in sorted(set(b_ents) | set(t_ents)):
        if eid not in b_ents:
            record("+", "entity", eid, f"新增实体 {t_ents[eid].get('name', eid)}", "STANDARD")
        elif eid not in t_ents:
            record("-", "entity", eid, f"删除实体 {b_ents[eid].get('name', eid)}（破坏性变更）", "HEAVY")
        else:
            if b_ents[eid].get("idempotency_key") != t_ents[eid].get("idempotency_key"):
                record(
                    "~",
                    "entity_idempotency",
                    eid,
                    f"幂等键变更：{b_ents[eid].get('idempotency_key')} → {t_ents[eid].get('idempotency_key')}",
                    "HEAVY",
                )
            bf = {f["name"]: f for f in (b_ents[eid].get("fields") or []) if isinstance(f, dict) and f.get("name")}
            tf = {f["name"]: f for f in (t_ents[eid].get("fields") or []) if isinstance(f, dict) and f.get("name")}
            for fn in sorted(set(bf) | set(tf)):
                if fn not in bf:
                    lvl = "HEAVY" if tf[fn].get("required") or tf[fn].get("unique") else "STANDARD"
                    record("+", "field", f"{eid}.{fn}", f"新增字段 ({tf[fn].get('type')}, required={tf[fn].get('required')})", lvl)
                elif fn not in tf:
                    record("-", "field", f"{eid}.{fn}", "删除存量字段（需评估老数据与兼容）", "HEAVY")
                else:
                    if bf[fn].get("type") != tf[fn].get("type") or bf[fn].get("precision") != tf[fn].get("precision"):
                        record(
                            "~",
                            "field",
                            f"{eid}.{fn}",
                            f"字段类型/精度变更: {bf[fn].get('type')}/{bf[fn].get('precision')} → {tf[fn].get('type')}/{tf[fn].get('precision')}",
                            "HEAVY",
                        )
                    if bool(bf[fn].get("unique")) != bool(tf[fn].get("unique")):
                        record(
                            "~",
                            "field_unique",
                            f"{eid}.{fn}",
                            f"唯一约束变更: {bool(bf[fn].get('unique'))} → {bool(tf[fn].get('unique'))}",
                            "HEAVY",
                        )
                    if bool(bf[fn].get("required")) != bool(tf[fn].get("required")):
                        lvl = "HEAVY" if bool(tf[fn].get("required")) else "STANDARD"
                        record("~", "field_required", f"{eid}.{fn}", f"必填约束变更: {bf[fn].get('required')} → {tf[fn].get('required')}", lvl)

    # 3. API Endpoints (if present in baseline/target)
    b_eps = {f"{e.get('method', '')} {e.get('path', '')}" for e in (base.get("api_endpoints") or []) if isinstance(e, dict)}
    t_eps = {f"{e.get('method', '')} {e.get('path', '')}" for e in (target.get("api_endpoints") or []) if isinstance(e, dict)}
    if b_eps or t_eps:
        for ep in sorted(t_eps - b_eps):
            record("+", "api_endpoint", ep, f"新增接口 {ep}", "STANDARD")
        for ep in sorted(b_eps - t_eps):
            record("-", "api_endpoint", ep, f"移除存量接口 {ep}", "HEAVY")

    # 4. State machines (any state/terminal/timeout/transition delta is HEAVY)
    b_sms = _index_by_id(base.get("state_machines") or [])
    t_sms = _index_by_id(target.get("state_machines") or [])
    for smid in sorted(set(b_sms) | set(t_sms)):
        if smid not in b_sms:
            record("+", "state_machine", smid, f"新增状态机 {t_sms[smid].get('name', smid)}", "HEAVY")
        elif smid not in t_sms:
            record("-", "state_machine", smid, f"删除状态机 {b_sms[smid].get('name', smid)}", "HEAVY")
        else:
            bs_map = {str(s["id"]): s for s in (b_sms[smid].get("states") or []) if isinstance(s, dict) and s.get("id")}
            ts_map = {str(s["id"]): s for s in (t_sms[smid].get("states") or []) if isinstance(s, dict) and s.get("id")}
            if b_sms[smid].get("initial") != t_sms[smid].get("initial"):
                record("~", "state_machine_initial", smid, f"初始态变更：{b_sms[smid].get('initial')} → {t_sms[smid].get('initial')}", "HEAVY")
            if set(b_sms[smid].get("terminals") or []) != set(t_sms[smid].get("terminals") or []):
                record("~", "state_machine_terminals", smid, f"终态集合变更：{b_sms[smid].get('terminals')} → {t_sms[smid].get('terminals')}", "HEAVY")

            for s in sorted(set(ts_map) - set(bs_map)):
                record("+", "state", f"{smid}.{s}", f"新增状态节点 '{s}'", "HEAVY")
            for s in sorted(set(bs_map) - set(ts_map)):
                record("-", "state", f"{smid}.{s}", f"移除状态节点 '{s}'（需迁移存量数据）", "HEAVY")
            for s in sorted(set(bs_map) & set(ts_map)):
                if bs_map[s].get("type") != ts_map[s].get("type") or bs_map[s].get("timeout_rule") != ts_map[s].get("timeout_rule"):
                    record("~", "state_rule", f"{smid}.{s}", "状态类型或超时兜底规则变更", "HEAVY")

            bt = {_transition_key(x): x for x in (b_sms[smid].get("transitions") or []) if isinstance(x, dict)}
            tt = {_transition_key(x): x for x in (t_sms[smid].get("transitions") or []) if isinstance(x, dict)}
            for edge in sorted(set(bt) | set(tt)):
                if edge not in bt:
                    record("+", "transition", f"{smid}:{edge}", f"新增状态转换（trigger: {tt[edge].get('trigger')}）", "HEAVY")
                elif edge not in tt:
                    record("-", "transition", f"{smid}:{edge}", "删除状态转换边", "HEAVY")
                else:
                    if bt[edge].get("guard") != tt[edge].get("guard"):
                        record("~", "transition", f"{smid}:{edge}", f"Guard 条件变更：{bt[edge].get('guard')} → {tt[edge].get('guard')}", "HEAVY")
                    if bt[edge].get("rollback") != tt[edge].get("rollback") or bt[edge].get("is_reverse") != tt[edge].get("is_reverse"):
                        record("~", "transition_rollback", f"{smid}:{edge}", "转换回滚或逆向标识变更", "HEAVY")

    # 5. Events
    b_evts = _index_by_id(base.get("events") or [])
    t_evts = _index_by_id(target.get("events") or [])
    for eid in sorted(set(b_evts) | set(t_evts)):
        if eid not in b_evts:
            record("+", "event", eid, f"新增事件 {t_evts[eid].get('name')} ({t_evts[eid].get('direction')})", "STANDARD")
        elif eid not in t_evts:
            record("-", "event", eid, f"删除事件 {b_evts[eid].get('name')}", "HEAVY")
        elif (
            b_evts[eid].get("compensation") != t_evts[eid].get("compensation")
            or b_evts[eid].get("paired_event") != t_evts[eid].get("paired_event")
            or b_evts[eid].get("direction") != t_evts[eid].get("direction")
            or b_evts[eid].get("idempotency_key") != t_evts[eid].get("idempotency_key")
        ):
            record("~", "event", eid, "事件配对、方向、幂等键或逆向补偿规则变更", "HEAVY")

    # 6. Decision matrices
    b_dms = _index_by_id(base.get("decision_matrices") or [])
    t_dms = _index_by_id(target.get("decision_matrices") or [])
    for dmid in sorted(set(b_dms) | set(t_dms)):
        if dmid not in b_dms:
            record("+", "decision_matrix", dmid, f"新增二维决策矩阵 {t_dms[dmid].get('name')}", "STANDARD")
        elif dmid not in t_dms:
            record("-", "decision_matrix", dmid, f"删除二维决策矩阵 {b_dms[dmid].get('name')}", "HEAVY")
        else:
            bc = b_dms[dmid].get("cells") or {}
            tc = t_dms[dmid].get("cells") or {}
            for k in sorted(set(bc) | set(tc)):
                if bc.get(k) != tc.get(k):
                    record("~", "decision_cell", f"{dmid}[{k}]", f"决策动作变更：{bc.get(k, '无')} → {tc.get(k, '无')}", "HEAVY")

    # 7. Business Rules (公式/精度变更必须 HEAVY)
    b_brs = _index_by_id(base.get("business_rules") or [])
    t_brs = _index_by_id(target.get("business_rules") or [])
    changed_brs: Set[str] = set()
    for brid in sorted(set(b_brs) | set(t_brs)):
        if brid not in b_brs:
            changed_brs.add(brid)
            record("+", "business_rule", brid, f"新增业务规则：{t_brs[brid].get('title')}", "STANDARD")
        elif brid not in t_brs:
            changed_brs.add(brid)
            record("-", "business_rule", brid, f"删除业务规则：{b_brs[brid].get('title')}", "HEAVY")
        elif (
            b_brs[brid].get("formula_or_constraint") != t_brs[brid].get("formula_or_constraint")
            or b_brs[brid].get("rounding_policy") != t_brs[brid].get("rounding_policy")
        ):
            changed_brs.add(brid)
            record("~", "business_rule", brid, f"核心公式或舍入口径变更：{t_brs[brid].get('title')}", "HEAVY")

    # 8. AI Spec (RAG ACL / Human-in-the-loop / Eval Gates / Guardrails)
    b_ai = base.get("ai_spec") if isinstance(base.get("ai_spec"), dict) else {}
    t_ai = target.get("ai_spec") if isinstance(target.get("ai_spec"), dict) else {}
    if bool(b_ai) != bool(t_ai):
        op = "+" if t_ai else "-"
        record(op, "ai_spec", "ai_spec", "AI 工程规格区块新增或移除", "HEAVY")
    elif b_ai and t_ai:
        for sec in ("rag_config", "agent_tools", "eval_gates", "guardrails"):
            if b_ai.get(sec) != t_ai.get(sec):
                record("~", f"ai_{sec}", f"ai_spec.{sec}", f"AI 安全/权限/工具/评测配置 {sec} 变更", "HEAVY")
        for sec in ("interaction_paradigm", "model_routing", "cost_sla", "data_flywheel"):
            if b_ai.get(sec) != t_ai.get(sec):
                record("~", f"ai_{sec}", f"ai_spec.{sec}", f"AI 路由/成本/飞轮配置 {sec} 变更", "STANDARD")

    # 9. Use Cases & Blast Radius
    b_ucs = _index_by_id(base.get("use_cases") or [])
    t_ucs = _index_by_id(target.get("use_cases") or [])
    affected_ucs: Set[str] = set()
    affected_ui_targets: Set[str] = set()

    for ucid in sorted(set(b_ucs) | set(t_ucs)):
        if ucid not in b_ucs:
            affected_ucs.add(ucid)
            if t_ucs[ucid].get("ui_target"):
                affected_ui_targets.add(str(t_ucs[ucid]["ui_target"]))
            record("+", "use_case", ucid, f"新增用例 {t_ucs[ucid].get('title')} ({t_ucs[ucid].get('priority')})", "STANDARD")
        elif ucid not in t_ucs:
            affected_ucs.add(ucid)
            if b_ucs[ucid].get("ui_target"):
                affected_ui_targets.add(str(b_ucs[ucid]["ui_target"]))
            record("-", "use_case", ucid, f"删除用例 {b_ucs[ucid].get('title')}", "STANDARD")
        else:
            if b_ucs[ucid] != t_ucs[ucid]:
                affected_ucs.add(ucid)
                if t_ucs[ucid].get("ui_target"):
                    affected_ui_targets.add(str(t_ucs[ucid]["ui_target"]))
                lvl = "LIGHT" if (
                    b_ucs[ucid].get("steps") == t_ucs[ucid].get("steps")
                    and b_ucs[ucid].get("exceptions") == t_ucs[ucid].get("exceptions")
                    and b_ucs[ucid].get("rules") == t_ucs[ucid].get("rules")
                    and b_ucs[ucid].get("role") == t_ucs[ucid].get("role")
                    and b_ucs[ucid].get("events") == t_ucs[ucid].get("events")
                    and b_ucs[ucid].get("input_fields") == t_ucs[ucid].get("input_fields")
                    and b_ucs[ucid].get("preconditions") == t_ucs[ucid].get("preconditions")
                    and b_ucs[ucid].get("postconditions") == t_ucs[ucid].get("postconditions")
                    and b_ucs[ucid].get("priority") == t_ucs[ucid].get("priority")
                ) else "STANDARD"
                record("~", "use_case", ucid, f"用例内容变更：{t_ucs[ucid].get('title')}", lvl)

    changed_evts = {c["id"] for c in changes if c["kind"] == "event"}
    changed_roles = {c["id"] for c in changes if c["kind"].startswith("role")}
    changed_sms = {c["id"].split(".")[0].split(":")[0] for c in changes if "state" in c["kind"] or c["kind"] in ("transition", "transition_rollback")}
    sm_entities = {}
    for src_doc in (base, target):
        for sm in (src_doc.get("state_machines") or []):
            if isinstance(sm, dict) and sm.get("id") and sm.get("entity"):
                sm_entities[str(sm.get("id"))] = str(sm.get("entity"))
    changed_ents = {c["id"].split(".")[0] for c in changes if c["kind"] in ("entity", "entity_idempotency", "field", "field_unique", "field_required")}
    for smid in changed_sms:
        if smid in sm_entities:
            changed_ents.add(sm_entities[smid])

    for ucid, uc in t_ucs.items():
        uc_text = json.dumps(uc, ensure_ascii=False)
        hit_ent = any(eid in uc_text for eid in changed_ents)
        if (
            (set(uc.get("rules") or []) & changed_brs)
            or (set(uc.get("events") or []) & changed_evts)
            or (uc.get("role") in changed_roles)
            or hit_ent
        ):
            affected_ucs.add(ucid)
            if uc.get("ui_target"):
                affected_ui_targets.add(str(uc["ui_target"]))

    return {
        "baseline_id": (base.get("meta") or {}).get("id", ""),
        "target_id": (target.get("meta") or {}).get("id", ""),
        "change_level": level,
        "total_changes": len(changes),
        "changes": changes,
        "blast_radius": {
            "affected_use_cases": sorted(affected_ucs),
            "affected_ui_targets": sorted(affected_ui_targets),
            "requires_redteam_rereview": level == "HEAVY",
            "requires_db_migration": any(
                c["kind"] in ("entity", "entity_idempotency", "field", "field_unique", "field_required") and c["impact"] == "HEAVY"
                for c in changes
            ),
        },
    }


def render_delta_markdown(diff: Dict[str, Any]) -> str:
    today = dt.date.today().isoformat()
    br = diff["blast_radius"]
    lines = [
        f"# 需求变更 Delta 包（{diff['change_level']}）",
        "",
        f"> 生成日期：`{today}` ｜ 基线：`{diff['baseline_id']}` → 目标：`{diff['target_id']}` ｜ 变更项：`{diff['total_changes']}`",
        "",
        "## 1. 变更定级与影响面评估",
        f"- **变更级别**：`{diff['change_level']}`",
        f"- **是否需触发红队重审**：{'是（涉及状态机/公式/权限/AI安全/核心逆向逻辑变更）' if br['requires_redteam_rereview'] else '否'}",
        f"- **是否涉及数据库迁移**：{'是（存在破坏性实体/字段/约束变更）' if br['requires_db_migration'] else '否'}",
        f"- **受影响用例（回归范围）**：{', '.join(f'`{u}`' for u in br['affected_use_cases']) or '无'}",
        f"- **受影响前端页面锚点**：{', '.join(f'`{t}`' for t in br['affected_ui_targets']) or '无'}",
        "",
        "## 2. 结构化 Delta 清单",
        "| 操作 | 类型 | 目标标识 | 变更详情 | 影响级别 |",
        "| :---: | :--- | :--- | :--- | :---: |",
    ]
    for c in diff["changes"]:
        detail = str(c["detail"]).replace("|", "\\|")
        lines.append(f"| `{c['op']}` | `{c['kind']}` | `{c['id']}` | {detail} | `{c['impact']}` |")
    if not diff["changes"]:
        lines.append("| - | - | - | 无结构性差异 | `LIGHT` |")
    lines.append("")
    lines.append("## 3. 存量兼容性 4 项硬核查与同步清单")
    lines.append("- [ ] **在途老数据兼容**：上线瞬间处于中间态的存量单据能否按旧口径走完闭环")
    lines.append("- [ ] **接口向后兼容**：新增字段均给默认值，旧版客户端请求不会 400/500")
    lines.append("- [ ] **DB DDL 变更风险**：核心大表加字段/唯一索引已评估在线 DDL 锁表与回填方案")
    lines.append("- [ ] **1 分钟一键回滚**：通过 Feature Flag 关闭即可切回旧逻辑且无脏数据反序列化崩溃")
    lines.append("- [ ] 运行 `spec_lint.py` 确认目标 Spec 0 P0 错误")
    lines.append("- [ ] 运行 `spec_to_prd.py` 同步更新 Markdown/HTML PRD、TS Guard 与测试用例")
    if br["requires_redteam_rereview"]:
        lines.append("- [ ] 触发 `/pm-redteam` 重审，并重跑 `gen_attack_tests.py` 更新测试套件")
    if br["affected_ui_targets"]:
        lines.append("- [ ] 更新受影响原型页面并运行 Playwright 回归测试")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="结构化比对两个 Spec YAML，生成影响面分析与 Delta 变更包")
    ap.add_argument("baseline", help="基线 baseline.spec.yaml 路径")
    ap.add_argument("target", help="目标 target.spec.yaml 路径")
    ap.add_argument("-o", "--output", default="", help="可选：输出 Delta Markdown 路径")
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON")
    args = ap.parse_args()

    b_path = Path(args.baseline).resolve()
    t_path = Path(args.target).resolve()
    if not b_path.exists() or not t_path.exists():
        print("❌ 找不到基线或目标 Spec 文件", file=sys.stderr)
        return 1

    base = loads_yaml(b_path.read_text(encoding="utf-8"))
    target = loads_yaml(t_path.read_text(encoding="utf-8"))
    if not isinstance(base, dict) or not isinstance(target, dict):
        print("❌ 基线与目标 Spec 根节点必须为字典对象", file=sys.stderr)
        return 1

    diff = diff_specs(base, target)

    if args.output:
        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_delta_markdown(diff), encoding="utf-8")
        print(f"✅ 已生成 Delta 变更包: {out_path}（定级：{diff['change_level']}，共 {diff['total_changes']} 项变更）")

    if args.json:
        print(json.dumps(diff, ensure_ascii=False, indent=2))
    elif not args.output:
        print(render_delta_markdown(diff))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
