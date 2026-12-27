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
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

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


_ID_TOKEN_CACHE: Dict[str, re.Pattern[str]] = {}


def _contains_id_token(text: str, entity_id: str) -> bool:
    if not entity_id:
        return False
    pat = _ID_TOKEN_CACHE.get(entity_id)
    if pat is None:
        pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(entity_id) + r"(?![A-Za-z0-9_])")
        _ID_TOKEN_CACHE[entity_id] = pat
    return bool(pat.search(text))


def impact_list(base, target, affected, entities, roles, shared):
    """从两份规格提取变更和关联项。删除、改名也要保留旧侧回归入口。"""
    def fields(doc):
        return {str(ent["id"]) + "." + f["name"]: f for ent in doc.get("entities") or []
                if isinstance(ent, dict) and ent.get("id") for f in ent.get("fields") or []
                if isinstance(f, dict) and isinstance(f.get("name"), str)}

    def pages(doc):
        return {p["id"]: p for group in doc.get("page_ledger") or [] if isinstance(group, dict)
                for p in group.get("pages") or [] if isinstance(p, dict) and p.get("id")}

    def delta(a, b):
        return {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}

    changed_fields = delta(fields(base), fields(target))
    changed_entities = set(entities) | {k.split(".")[0] for k in changed_fields}
    changed_pages = delta(pages(base), pages(target))
    touched = set(affected)
    docs = (base, target)
    for doc in docs:
        for pid, page in pages(doc).items():
            if pid in changed_pages:
                touched.update(page.get("uc_refs") or [])
        for uid, uc in _index_by_id(doc.get("use_cases") or []).items():
            text = json.dumps(uc, ensure_ascii=False)
            if any(_contains_id_token(text, eid) for eid in changed_entities):
                touched.add(uid)

    out = dict(fields=changed_fields, pages=changed_pages, roles=set(roles), interfaces=set(), tests=set(),
               verify=set())
    prd = _SELF_DIR.parent.parent / "pm-prd/scripts"
    if str(prd) not in sys.path:
        sys.path.insert(0, str(prd))
    for doc in docs:
        for pid, page in pages(doc).items():
            if touched.intersection(page.get("uc_refs") or []):
                out["pages"].add(pid)
        involved = set(changed_entities)
        for uid, uc in _index_by_id(doc.get("use_cases") or []).items():
            if uid not in touched:
                continue
            if uc.get("ui_target"):
                out["pages"].add(str(uc["ui_target"]).split("#")[0])
            if uc.get("role"):
                out["roles"].add(str(uc["role"]))
            out["roles"].update(uc.get("role_refs") or [])
            text = json.dumps(uc, ensure_ascii=False)
            for eid in _index_by_id(doc.get("entities") or []):
                if _contains_id_token(text, eid):
                    involved.add(eid)
        try:
            from spec_to_prd import compile_openapi, compile_test_cases
            out["tests"].update(c["case_id"] for c in compile_test_cases(doc)["cases"] if c["uc_id"] in touched)
            slugs = {"/api/v1/" + eid.removeprefix("ENT_").lower().replace("_", "-") for eid in involved}
            for path in compile_openapi(doc)["paths"]:
                if any(path == slug or path.startswith(slug + "/") for slug in slugs):
                    out["interfaces"].add(path)
        except (ImportError, TypeError, ValueError, KeyError, AttributeError):
            out["verify"].add("缺少编译器或规格不完整，人工核对接口与测试清单")
    if shared and not touched:
        out["verify"].add("共享变更未定位到具体用例，需确认回归范围")
    if touched and not out["interfaces"]:
        out["verify"].add("用例未定位到生成接口，需核对实际契约")
    return {key: sorted(values) for key, values in out.items()}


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

    if (base.get("meta") or {}).get("value_review") != (target.get("meta") or {}).get("value_review"):
        record("~", "value_review", "scope", "目标、成功标准或范围决策变化", "HEAVY")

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
                    if bt[edge].get("side_effects") != tt[edge].get("side_effects"):
                        record("~", "transition_side_effect", f"{smid}:{edge}", "状态转换副作用 / 联动动作变更", "HEAVY")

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
            bdm, tdm = b_dms[dmid], t_dms[dmid]
            for axis_field in ("name", "x_axis", "y_axis", "x_values", "y_values"):
                if bdm.get(axis_field) != tdm.get(axis_field):
                    record("~", "decision_matrix_axis", dmid, f"二维决策矩阵 {axis_field} 维度/轴定义变更", "HEAVY")
            if (not isinstance(bdm.get("cells"), dict) or not isinstance(tdm.get("cells"), dict)) and bdm.get("cells") != tdm.get("cells"):
                record("~", "decision_matrix_cells", dmid, "二维决策矩阵 cells 非字典结构或结构变更", "HEAVY")
            bc = bdm.get("cells") if isinstance(bdm.get("cells"), dict) else {}
            tc = tdm.get("cells") if isinstance(tdm.get("cells"), dict) else {}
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
        elif (
            b_brs[brid].get("rule") != t_brs[brid].get("rule")
            or b_brs[brid].get("description") != t_brs[brid].get("description")
        ):
            changed_brs.add(brid)
            record("~", "business_rule", brid, f"业务规则约束/说明变更：{t_brs[brid].get('title')}", "HEAVY")

    # 7.5 Other Spec-IR blocks: full semantic coverage (no silent skips)
    def _index_fallback(items: Any, key_fields: Tuple[str, ...], prefix: str) -> Dict[str, Dict[str, Any]]:
        indexed: Dict[str, Dict[str, Any]] = {}
        for i, item in enumerate(items or []):
            if not isinstance(item, dict):
                continue
            key = next((str(item.get(f)).strip() for f in key_fields if str(item.get(f) or "").strip()), "")
            indexed[key or f"{prefix}[{i}]"] = item
        return indexed

    b_flows = _index_by_id(base.get("business_flows") or [])
    t_flows = _index_by_id(target.get("business_flows") or [])
    for fid in sorted(set(b_flows) | set(t_flows)):
        if fid not in b_flows:
            record("+", "business_flow", fid, f"新增核心业务闭环流程 {t_flows[fid].get('name', fid)}", "HEAVY")
        elif fid not in t_flows:
            record("-", "business_flow", fid, f"删除核心业务闭环流程 {b_flows[fid].get('name', fid)}", "HEAVY")
        elif b_flows[fid] != t_flows[fid]:
            record("~", "business_flow", fid, f"业务闭环步骤/分支/交接点变更：{t_flows[fid].get('name', fid)}", "HEAVY")

    b_algos = _index_by_id(base.get("algorithms") or [])
    t_algos = _index_by_id(target.get("algorithms") or [])
    for aid in sorted(set(b_algos) | set(t_algos)):
        if aid not in b_algos:
            record("+", "algorithm", aid, f"新增核心算法 {t_algos[aid].get('name', aid)}", "HEAVY")
        elif aid not in t_algos:
            record("-", "algorithm", aid, f"删除核心算法 {b_algos[aid].get('name', aid)}", "HEAVY")
        elif b_algos[aid] != t_algos[aid]:
            record("~", "algorithm", aid, f"核心算法公式/边界条件变更：{t_algos[aid].get('name', aid)}", "HEAVY")

    b_acct = _index_fallback(base.get("accounting_rules"), ("id", "scene"), "accounting_rules")
    t_acct = _index_fallback(target.get("accounting_rules"), ("id", "scene"), "accounting_rules")
    for aid in sorted(set(b_acct) | set(t_acct)):
        if aid not in b_acct:
            record("+", "accounting_rule", aid, f"新增业财/记账规则 {aid}", "HEAVY")
        elif aid not in t_acct:
            record("-", "accounting_rule", aid, f"删除业财/记账规则 {aid}", "HEAVY")
        elif b_acct[aid] != t_acct[aid]:
            record("~", "accounting_rule", aid, f"业财/记账规则变更：{aid}", "HEAVY")

    b_cfgs = _index_fallback(base.get("configs"), ("key", "id"), "configs")
    t_cfgs = _index_fallback(target.get("configs"), ("key", "id"), "configs")
    for cid in sorted(set(b_cfgs) | set(t_cfgs)):
        if cid not in b_cfgs:
            record("+", "config", cid, f"新增集中业务配置 {cid}", "STANDARD")
        elif cid not in t_cfgs:
            record("-", "config", cid, f"删除集中业务配置 {cid}", "STANDARD")
        elif b_cfgs[cid] != t_cfgs[cid]:
            record("~", "config", cid, f"集中业务配置项变更：{cid}", "STANDARD")

    b_mets = _index_fallback(base.get("metrics_catalog"), ("id", "name"), "metrics_catalog")
    t_mets = _index_fallback(target.get("metrics_catalog"), ("id", "name"), "metrics_catalog")
    for mid in sorted(set(b_mets) | set(t_mets)):
        if mid not in b_mets:
            record("+", "metric", mid, f"新增统计指标口径 {mid}", "STANDARD")
        elif mid not in t_mets:
            record("-", "metric", mid, f"删除统计指标口径 {mid}", "STANDARD")
        elif b_mets[mid] != t_mets[mid]:
            record("~", "metric", mid, f"统计指标公式/粒度变更：{mid}", "STANDARD")

    b_master = _index_fallback(base.get("master_data"), ("entity_ref", "id"), "master_data")
    t_master = _index_fallback(target.get("master_data"), ("entity_ref", "id"), "master_data")
    for kid in sorted(set(b_master) | set(t_master)):
        if kid not in b_master:
            record("+", "master_data", kid, f"新增基础资料 {kid}", "STANDARD")
        elif kid not in t_master:
            record("-", "master_data", kid, f"删除基础资料 {kid}", "HEAVY")
        elif b_master[kid] != t_master[kid]:
            record("~", "master_data", kid, f"基础资料范围/操作规则变更：{kid}", "STANDARD")

    b_pages: Dict[str, Dict[str, Any]] = {}
    t_pages: Dict[str, Dict[str, Any]] = {}
    for doc, bucket in ((base, b_pages), (target, t_pages)):
        for grp in (doc.get("page_ledger") or []):
            if not isinstance(grp, dict):
                continue
            for pg in (grp.get("pages") or []):
                if isinstance(pg, dict) and pg.get("id"):
                    bucket[str(pg["id"])] = {
                        **pg,
                        "_l1": grp.get("l1"), "_l2": grp.get("l2"), "_system_id": grp.get("system_id"),
                    }
    page_changed = False
    for pid in sorted(set(b_pages) | set(t_pages)):
        if pid not in b_pages:
            page_changed = True
            record("+", "page", pid, f"新增页面总账条目 {t_pages[pid].get('name', pid)}", "STANDARD")
        elif pid not in t_pages:
            page_changed = True
            record("-", "page", pid, f"删除页面总账条目 {b_pages[pid].get('name', pid)}", "STANDARD")
        elif b_pages[pid] != t_pages[pid]:
            page_changed = True
            record("~", "page", pid, f"页面总账/入口/默认态变更：{pid}", "STANDARD")
    if not page_changed and base.get("page_ledger") != target.get("page_ledger"):
        record("~", "page_ledger", "page_ledger", "页面总账分组或页面元数据变更", "STANDARD")

    if base.get("nfr_sla") != target.get("nfr_sla"):
        record("~", "nfr_sla", "nfr_sla", "非功能指标与 SLA 变更", "STANDARD")

    b_meta = base.get("meta") if isinstance(base.get("meta"), dict) else {}
    t_meta = target.get("meta") if isinstance(target.get("meta"), dict) else {}
    for key, label in (("waived_assertions", "豁免范围"), ("tier", "需求档位"),
                       ("user_custom_features", "个性化需求"), ("excluded_standard_modules", "裁剪模块"),
                       ("metrics", "目标与护栏指标")):
        if b_meta.get(key) != t_meta.get(key):
            severity = "HEAVY" if key in ("waived_assertions", "tier") else "STANDARD"
            record("~", key, f"meta.{key}", f"{label}变更", severity)
    b_sys = _index_fallback(b_meta.get("systems"), ("id", "name"), "systems")
    t_sys = _index_fallback(t_meta.get("systems"), ("id", "name"), "systems")
    for sid in sorted(set(b_sys) | set(t_sys)):
        if sid not in b_sys:
            record("+", "system", sid, f"新增业务系统/终端 {sid}", "STANDARD")
        elif sid not in t_sys:
            record("-", "system", sid, f"删除业务系统/终端 {sid}", "STANDARD")
        elif b_sys[sid] != t_sys[sid]:
            record("~", "system", sid, f"业务系统/终端边界变更：{sid}", "STANDARD")
    b_oos = {json.dumps(x, ensure_ascii=False, sort_keys=True) for x in (b_meta.get("out_of_scope") or [])}
    t_oos = {json.dumps(x, ensure_ascii=False, sort_keys=True) for x in (t_meta.get("out_of_scope") or [])}
    for item in sorted(t_oos - b_oos):
        record("+", "out_of_scope", item, f"新增不做范围边界：{item}", "STANDARD")
    for item in sorted(b_oos - t_oos):
        record("-", "out_of_scope", item, f"移出不做范围边界：{item}", "STANDARD")
    if b_meta.get("rollout") != t_meta.get("rollout"):
        record("~", "rollout", "meta.rollout", "灰度发布/存量迁移/回滚预案变更", "STANDARD")
    b_risks = _index_fallback(b_meta.get("accepted_risks"), ("id", "scene"), "accepted_risks")
    t_risks = _index_fallback(t_meta.get("accepted_risks"), ("id", "scene"), "accepted_risks")
    for rid in sorted(set(b_risks) | set(t_risks)):
        if rid not in b_risks:
            record("+", "accepted_risk", rid, f"新增已接受风险 {rid}", "STANDARD")
        elif rid not in t_risks:
            record("-", "accepted_risk", rid, f"移除已接受风险 {rid}", "STANDARD")
        elif b_risks[rid] != t_risks[rid]:
            record("~", "accepted_risk", rid, f"已接受风险/用户决策变更：{rid}", "STANDARD")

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

    # 8.5 Notifications & Tracking Events
    b_notifs = _index_fallback(base.get("notifications"), ("id", "event_or_state", "event"), "notifications")
    t_notifs = _index_fallback(target.get("notifications"), ("id", "event_or_state", "event"), "notifications")
    for nid in sorted(set(b_notifs) | set(t_notifs)):
        if nid not in b_notifs:
            record("+", "notification", nid, f"新增跨角色通知契约 {nid}", "STANDARD")
        elif nid not in t_notifs:
            record("-", "notification", nid, f"删除跨角色通知契约 {nid}", "STANDARD")
        elif b_notifs[nid] != t_notifs[nid]:
            record("~", "notification", nid, f"跨角色通知渠道/频控/降级策略变更：{nid}", "STANDARD")

    b_tracks = _index_fallback(base.get("tracking_events"), ("name", "event", "id"), "tracking_events")
    t_tracks = _index_fallback(target.get("tracking_events"), ("name", "event", "id"), "tracking_events")
    for tid in sorted(set(b_tracks) | set(t_tracks)):
        if tid not in b_tracks:
            record("+", "tracking_event", tid, f"新增行为埋点事件 {tid}", "STANDARD")
        elif tid not in t_tracks:
            record("-", "tracking_event", tid, f"删除行为埋点事件 {tid}", "STANDARD")
        elif b_tracks[tid] != t_tracks[tid]:
            record("~", "tracking_event", tid, f"行为埋点事件定义变更：{tid}", "STANDARD")

    # 9. Use Cases & Blast Radius
    b_ucs = _index_by_id(base.get("use_cases") or [])
    t_ucs = _index_by_id(target.get("use_cases") or [])
    affected_ucs: Set[str] = set()
    affected_ui_targets: Set[str] = set()

    # 权限、联动和页面约束按新旧两端回溯。独立安装 pm-change 时仍保留保守降级。
    prd = str(_SELF_DIR.parent.parent / "pm-prd/scripts")
    if prd not in sys.path:
        sys.path.insert(0, prd)
    try:
        from business_checks import references, HIGH_RISK
    except ImportError:
        def references(doc, row):
            return set(row.get("uc_refs") or [])
        HIGH_RISK = re.compile(".")
    linked_roles, linked_pages, unmapped = set(), set(), set()
    for key in ("action_permission_matrix", "cross_module_linkages", "page_ledger"):
        for doc, other, pages, opposite in ((base,target,b_pages,t_pages),(target,base,t_pages,b_pages)):
            if key == "page_ledger":
                rows = [dict(page, page=pid) for pid, page in pages.items() if page != opposite.get(pid)]
            else:
                rows = [row for row in doc.get(key) or [] if isinstance(row, dict) and row not in (other.get(key) or [])]
            for row in rows:
                ident = str(row.get("id") or row.get("page") or key)
                refs = references(doc, row)
                affected_ucs.update(refs)
                linked_roles.update(row.get("allowed_roles") or [])
                linked_roles.update(row.get("denied_roles") or [])
                linked_pages.update(row.get("page_refs") or [])
                if row.get("page"):
                    linked_pages.add(row["page"])
                # 仅按有变化的属性判断风险，避免“退款页”的普通默认态调整被升档。
                if key == "page_ledger":
                    other_page = opposite.get(ident, {})
                    delta = {k: v for k, v in row.items() if k != "page" and other_page.get(k) != v}
                    if not HIGH_RISK.search(json.dumps(delta, ensure_ascii=False)):
                        continue
                    action = "页面高风险规则 " + "、".join(sorted(delta))
                else:
                    action = row.get("action") or row.get("trigger") or ident
                if not refs:
                    unmapped.add(ident)
                detail = f"{action}，关联用例 " + ("、".join(sorted(refs)) or "待核对")
                if key == "action_permission_matrix":
                    detail += "，允许 " + "、".join(row.get("allowed_roles") or [])
                record("-" if doc is base else "+", key, ident, detail, "HEAVY")

    before = _index_by_id(b_meta.get("requirements") or [])
    after = _index_by_id(t_meta.get("requirements") or [])
    unknown_algorithms = []
    for aid in sorted(b_algos.keys() | t_algos.keys()):
        if b_algos.get(aid) == t_algos.get(aid):
            continue
        for algos, ucs in ((b_algos, b_ucs), (t_algos, t_ucs)):
            if aid not in algos:
                continue
            refs = algos[aid].get("uc_refs") or []
            if not refs or any(uid not in ucs for uid in refs):
                unknown_algorithms.append(aid)
            affected_ucs.update(refs)
    for rid in sorted(before.keys() | after.keys()):
        if before.get(rid) == after.get(rid):
            continue
        op = "+" if rid not in before else "-" if rid not in after else "~"
        record(op, "requirement", rid, "必做需求或验收范围变更", "STANDARD")
        for reqs in (before, after):
            affected_ucs.update(reqs.get(rid, {}).get("uc_refs", []))
    for uid in affected_ucs:
        for ucs in (b_ucs, t_ucs):
            if ucs.get(uid, {}).get("ui_target"):
                affected_ui_targets.add(ucs[uid]["ui_target"])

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
            protected = any(b_ucs[ucid].get(k) for k in ("browser_checks", "effect_deltas", "high_risk", "race_strategy"))
            record("-", "use_case", ucid, f"删除用例 {b_ucs[ucid].get('title')}", "HEAVY" if protected else "STANDARD")
        else:
            if b_ucs[ucid] != t_ucs[ucid]:
                affected_ucs.add(ucid)
                if t_ucs[ucid].get("ui_target"):
                    affected_ui_targets.add(str(t_ucs[ucid]["ui_target"]))
                keys = set(b_ucs[ucid]) | set(t_ucs[ucid])
                changed = {k for k in keys if b_ucs[ucid].get(k) != t_ucs[ucid].get(k)}
                protected = {"role", "role_refs", "permissions", "data_scope", "approval_separation",
                             "balance_groups", "effect_sample", "effect_deltas", "expected_state", "trace_count", "operation", "high_risk",
                             "browser_checks", "race_strategy", "cross_object", "layout_actions", "layout_states"}
                def branch_contract(uc):
                    return [{k:v for k,v in ex.items() if k != "user_message"}
                            for ex in uc.get("exceptions") or [] if isinstance(ex, dict)]
                if changed & protected or branch_contract(b_ucs[ucid]) != branch_contract(t_ucs[ucid]):
                    lvl = "HEAVY"
                elif changed <= {"title", "description", "summary"}:
                    lvl = "LIGHT"
                else:
                    lvl = "STANDARD"
                record("~", "use_case", ucid, f"用例内容变更：{t_ucs[ucid].get('title')}", lvl)

    changed_evts = {c["id"] for c in changes if c["kind"] == "event"}
    changed_roles = {c["id"] for c in changes if c["kind"].startswith("role")}
    changed_sms = {
        c["id"].split(".")[0].split(":")[0]
        for c in changes
        if "state" in c["kind"] or c["kind"].startswith("transition")
    }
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
        hit_ent = any(_contains_id_token(uc_text, eid) for eid in changed_ents)
        if (
            (set(uc.get("rules") or []) & changed_brs)
            or (set(uc.get("events") or []) & changed_evts)
            or (uc.get("role") in changed_roles)
            or bool(set(uc.get("role_refs") or []) & changed_roles)
            or hit_ent
        ):
            affected_ucs.add(ucid)
            if uc.get("ui_target"):
                affected_ui_targets.add(str(uc["ui_target"]))

    # 无法把共享规则的变化可靠定位到单个需求时，保留人工复核。
    shared = [k for k in sorted(base.keys() | target.keys())
              if k not in ("meta", "use_cases") and base.get(k) != target.get(k)]
    shared += ["meta." + k for k in sorted(b_meta.keys() | t_meta.keys())
               if k not in ("requirements", "version") and b_meta.get(k) != t_meta.get(k)]
    scoped = (not unmapped and affected_ucs and
              set(shared) <= {"action_permission_matrix", "cross_module_linkages", "page_ledger"})
    reusable, pending = [], []
    for rid in sorted(before.keys() | after.keys()):
        req = after.get(rid, {})
        refs = req.get("uc_refs") or []
        confirmed = all(str(req.get(k) or "").strip() for k in ("source", "confirmed_by"))
        if ((not shared or (scoped and not affected_ucs.intersection(refs))) and confirmed and before.get(rid) == req and refs
                and all(uid in b_ucs and b_ucs[uid] == t_ucs.get(uid) for uid in refs)):
            reusable.append(f"{rid} {req.get('title', '')}（{req['source']}，{req['confirmed_by']}）")
        else:
            pending.append(f"{rid} {(req or before.get(rid, {})).get('title', '')}" + ("（移除）" if not req else ""))
    if shared and not changes:
        record("~", "shared", ",".join(shared), "共享配置变更，需复核影响范围", "STANDARD")
    impact = impact_list(base, target, affected_ucs, changed_ents, changed_roles | linked_roles, shared)
    impact["pages"] = sorted(set(impact["pages"]) | linked_pages)
    for ident in sorted(unmapped):
        impact["verify"].append(f"{ident} 缺少用例关联，禁止缩减回归，需补齐 uc_refs")
    return {
        "impact": impact,
        "pm_review": {"reuse": reusable, "confirm": pending, "shared_changes": shared},
        "baseline_id": (base.get("meta") or {}).get("id", ""),
        "target_id": (target.get("meta") or {}).get("id", ""),
        "change_level": level,
        "total_changes": len(changes),
        "changes": changes,
        "blast_radius": {
            "unmapped_algorithms": sorted(set(unknown_algorithms)),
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
    missing = br.get("unmapped_algorithms", [])
    fallback = "影响未确定" if missing else "无"
    lines = [
        f"# 需求变更 Delta 包（{diff['change_level']}）",
        "",
        f"> 生成日期：`{today}` ｜ 基线：`{diff['baseline_id']}` → 目标：`{diff['target_id']}` ｜ 变更项：`{diff['total_changes']}`",
        "",
        "## PM 评审摘要",
        "- 本轮变化：" + ("、".join(c["id"] + " " + c["detail"] for c in diff["changes"][:5]) or "无"),
        "- 风险：" + ("需红队复审" if br["requires_redteam_rereview"] else "按影响范围复核") + "，共享变化：" + ("、".join(diff["pm_review"]["shared_changes"]) or "无"),
        "- 待拍板：" + ("、".join(diff["pm_review"]["confirm"]) or "无"),
        "- 沿用确认：" + ("、".join(diff["pm_review"]["reuse"]) or "无"),
        "",
        "## 影响清单",
        "接口为规格编译后的关联候选，测试含变更前后的分支。删除项需核对旧入口是否关闭。",
        *[f"- {label}　" + ("、".join(diff["impact"][key]) or "未定位到") for key, label in (
            ("pages", "页面"), ("fields", "变更字段"), ("interfaces", "关联接口"),
            ("roles", "角色"), ("tests", "测试编号"))],
        *["- 待核对　" + msg for msg in diff["impact"]["verify"]],
        "",
        "## 1. 变更定级与影响面评估",
        f"- **变更级别**：`{diff['change_level']}`",
        f"- **是否需触发红队重审**：{'是（涉及状态机/公式/权限/AI安全/核心逆向逻辑变更）' if br['requires_redteam_rereview'] else '否'}",
        f"- **是否涉及数据库迁移**：{'是（存在破坏性实体/字段/约束变更）' if br['requires_db_migration'] else '否'}",
        f"- **受影响用例（回归范围）**：{', '.join(f'`{u}`' for u in br['affected_use_cases']) or fallback}",
        f"- **受影响前端页面锚点**：{', '.join(f'`{t}`' for t in br['affected_ui_targets']) or fallback}",
        "",
        "## 2. 结构化 Delta 清单",
        "| 操作 | 类型 | 目标标识 | 变更详情 | 影响级别 |",
        "| :---: | :--- | :--- | :--- | :---: |",
    ]
    if missing:
        lines.insert(6, f"- 算法影响未确定，请补充 uc_refs 并核对回归范围　{'、'.join(missing)}")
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
