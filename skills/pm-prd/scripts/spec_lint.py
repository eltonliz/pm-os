#!/usr/bin/env python3
"""
PM-OS Spec Engine — 确定性 Spec IR 静态校验器（图论 + 引用完整性 + 行业红线断言 + 原型 UC 覆盖率）

用法：
  python3 scripts/spec_lint.py <feature.spec.yaml> [--prototype-dir prototype/] [--json]

退出码：
  0 = 无 P0 阻断错误（可能含 P1 警告）
  1 = 存在 P0 阻断错误或 Spec 解析失败
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from yaml_lite import loads_yaml

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSERTIONS_FILE = SKILL_DIR / "references" / "domain-assertions.yml"

PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME)\b|待补充|待完善|详见独立产物|详见单独文件")
MONEY_FIELD_RE = re.compile(r"(?:amount|price|fee|balance|cost|money|yuan|fen|金额|余额|费用|单价|实付|退款额)", re.IGNORECASE)
FLOAT_TYPE_RE = re.compile(r"^(?:float|double|number|float32|float64)$", re.IGNORECASE)


def walk_strings(obj: Any, path: str = "") -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if isinstance(obj, str):
        out.append((path, obj))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            out.extend(walk_strings(item, f"{path}[{idx}]"))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{path}.{k}" if path else str(k)
            out.extend(walk_strings(v, sub))
    return out


class LintReport:
    def __init__(self) -> None:
        self.findings: List[Dict[str, str]] = []
        self.stats: Dict[str, Any] = {}

    def add(self, code: str, severity: str, location: str, message: str, fix_hint: str = "") -> None:
        self.findings.append(
            {
                "code": code,
                "severity": severity,
                "location": location,
                "message": message,
                "fix_hint": fix_hint,
            }
        )

    @property
    def p0_count(self) -> int:
        return sum(1 for f in self.findings if f["severity"] == "P0")

    @property
    def p1_count(self) -> int:
        return sum(1 for f in self.findings if f["severity"] == "P1")


def check_placeholders_and_ids(spec: Dict[str, Any], report: LintReport) -> None:
    for p, val in walk_strings(spec):
        if PLACEHOLDER_RE.search(val):
            report.add(
                "SPEC-PH-01",
                "P0",
                p,
                f"字段包含未清理占位符：{val[:60]}",
                "补齐完整业务定义，禁止在 Spec IR 中残留占位符。",
            )

    for section, prefix in [
        ("roles", "ROLE_"),
        ("entities", "ENT_"),
        ("state_machines", "SM_"),
        ("events", "EVT-"),
        ("business_rules", "BR-"),
        ("use_cases", "UC-"),
        ("decision_matrices", "DM-"),
    ]:
        seen: Set[str] = set()
        for item in spec.get(section) or []:
            if not isinstance(item, dict):
                continue
            iid = str(item.get("id") or "").strip()
            if not iid:
                report.add("SPEC-ID-01", "P0", section, f"{section} 中存在缺少 id 的条目")
                continue
            if iid in seen:
                report.add("SPEC-ID-02", "P0", f"{section}.{iid}", f"重复的 ID：{iid}")
            seen.add(iid)


def check_state_machines(spec: Dict[str, Any], report: LintReport) -> None:
    entity_ids = {e.get("id") for e in (spec.get("entities") or []) if isinstance(e, dict)}
    for sm in spec.get("state_machines") or []:
        if not isinstance(sm, dict):
            continue
        sm_id = str(sm.get("id") or "SM_UNKNOWN")
        loc = f"state_machines.{sm_id}"
        ent = sm.get("entity")
        if ent and entity_ids and ent not in entity_ids:
            report.add("SM-REF-01", "P0", loc, f"状态机关联了未定义的实体：{ent}")

        states = sm.get("states") or []
        state_map: Dict[str, Dict[str, Any]] = {}
        for st in states:
            if isinstance(st, dict) and st.get("id"):
                state_map[str(st["id"])] = st

        initial = str(sm.get("initial") or "")
        terminals = {str(t) for t in (sm.get("terminals") or [])}
        for sid, st in state_map.items():
            if st.get("type") == "terminal":
                terminals.add(sid)

        if not initial or initial not in state_map:
            report.add("SM-INIT-01", "P0", loc, f"状态机初始态 initial='{initial}' 未在 states 中声明")
            continue

        for t in terminals:
            if t not in state_map:
                report.add("SM-TERM-01", "P0", loc, f"终态 '{t}' 未在 states 中声明")

        adj: Dict[str, List[Dict[str, Any]]] = {sid: [] for sid in state_map}
        transitions = sm.get("transitions") or []
        for idx, tr in enumerate(transitions):
            if not isinstance(tr, dict):
                continue
            src = str(tr.get("from") or "")
            dst = str(tr.get("to") or "")
            if src not in state_map:
                report.add("SM-EDGE-01", "P0", f"{loc}.transitions[{idx}]", f"转换起点 '{src}' 未在 states 中声明")
                continue
            if dst not in state_map:
                report.add("SM-EDGE-02", "P0", f"{loc}.transitions[{idx}]", f"转换终点 '{dst}' 未在 states 中声明")
                continue
            if not str(tr.get("guard") or "").strip():
                report.add("SM-GUARD-01", "P1", f"{loc}.transitions[{idx}]", f"转换 {src}→{dst} 缺少前置条件 guard")
            adj[src].append(tr)

        # 1. BFS 可达性检测（孤岛状态）
        visited: Set[str] = {initial}
        q: deque[str] = deque([initial])
        while q:
            cur = q.popleft()
            for tr in adj.get(cur, []):
                nxt = str(tr["to"])
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        islands = sorted(set(state_map.keys()) - visited)
        for isl in islands:
            report.add(
                "SM-ISLAND-01",
                "P0",
                f"{loc}.states.{isl}",
                f"发现孤岛状态 '{isl}'（从初始态 '{initial}' 不可达）",
                "补充到达该状态的合法转换边，或删除冗余状态。",
            )

        # 2. 死锁检测（非终态无出边）
        for sid, st in state_map.items():
            if sid in terminals:
                continue
            out_edges = adj.get(sid, [])
            if not out_edges:
                report.add(
                    "SM-DEADLOCK-01",
                    "P0",
                    f"{loc}.states.{sid}",
                    f"发现死锁状态 '{sid}'（非终态但没有任何出边）",
                    "为该状态补充推进/取消/超时兜底边，或明确将其标记为 terminal。",
                )
            # 3. 中间态卡死风险检测（intermediate 必须有 timeout_rule 或反向/失败回滚边）
            if st.get("type") == "intermediate":
                has_timeout = bool(str(st.get("timeout_rule") or "").strip())
                has_escape = any(tr.get("is_reverse") or "失败" in str(tr.get("trigger") or "") for tr in out_edges)
                if not has_timeout:
                    report.add(
                        "SM-TIMEOUT-01",
                        "P0",
                        f"{loc}.states.{sid}",
                        f"中间态 '{sid}' 缺少超时兜底规则（timeout_rule），存在永久卡死风险",
                        "在 states 中为该中间态补充 timeout_rule（如超时自动取消或主动查单补偿）。",
                    )
                elif not has_escape and len(out_edges) < 2:
                    report.add(
                        "SM-ESCAPE-01",
                        "P1",
                        f"{loc}.states.{sid}",
                        f"中间态 '{sid}' 仅有单一推进边，缺少失败/取消逃生路径",
                        "补充异常失败或超时取消的出边。",
                    )


def check_referential_integrity(spec: Dict[str, Any], report: LintReport) -> None:
    tier = str((spec.get("meta") or {}).get("tier") or "standard").lower()
    role_ids = {str(r.get("id")) for r in (spec.get("roles") or []) if isinstance(r, dict)}
    br_ids = {str(b.get("id")) for b in (spec.get("business_rules") or []) if isinstance(b, dict)}
    evt_map = {str(e.get("id")): e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("id")}
    sm_ids = {str(s.get("id")) for s in (spec.get("state_machines") or []) if isinstance(s, dict)}

    # 1. 事件正逆配对与引用检查
    for eid, ev in evt_map.items():
        sm_ref = ev.get("state_machine")
        if sm_ref and sm_ids and sm_ref not in sm_ids:
            report.add("EVT-REF-01", "P0", f"events.{eid}", f"事件引用了不存在的状态机：{sm_ref}")
        for br in ev.get("rules") or []:
            if br not in br_ids:
                report.add("EVT-REF-02", "P0", f"events.{eid}", f"事件引用了未定义的业务规则：{br}")
        paired = str(ev.get("paired_event") or "").strip()
        if paired:
            if paired not in evt_map:
                report.add("EVT-PAIR-01", "P0", f"events.{eid}", f"配对事件 '{paired}' 未定义")
            elif ev.get("direction") == evt_map[paired].get("direction"):
                report.add("EVT-PAIR-02", "P0", f"events.{eid}", f"事件 '{eid}' 与 '{paired}' 方向相同，未构成正逆配对")
        elif tier == "deep" and ev.get("direction") == "forward":
            report.add(
                "EVT-PAIR-03",
                "P0",
                f"events.{eid}",
                f"Deep 档正向事件 '{eid}' 缺少逆向配对事件（paired_event）",
                "为每个正向资产/状态事件成对定义逆向事件（退款/取消/回滚）。",
            )

    # 2. 二维决策矩阵笛卡尔积完整性检查
    for dm in spec.get("decision_matrices") or []:
        if not isinstance(dm, dict):
            continue
        dm_id = str(dm.get("id") or "DM_UNKNOWN")
        xs = [str(x) for x in (dm.get("x_values") or [])]
        ys = [str(y) for y in (dm.get("y_values") or [])]
        cells = dm.get("cells") or {}
        for y in ys:
            for x in xs:
                key = f"{y}|{x}"
                val = str(cells.get(key) or "").strip()
                if not val:
                    report.add(
                        "DM-CELL-01",
                        "P0",
                        f"decision_matrices.{dm_id}",
                        f"二维决策矩阵缺少格子定义：'{key}'",
                        f"在 cells 中补齐 '{key}' 对应的明确动作。",
                    )

    # 3. 用例引用、异常分支与 UI 锚点检查
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict):
            continue
        uc_id = str(uc.get("id") or "UC_UNKNOWN")
        loc = f"use_cases.{uc_id}"
        prio = str(uc.get("priority") or "P1").upper()

        role_ref = uc.get("role")
        if role_ref and role_ids and role_ref not in role_ids:
            report.add("UC-REF-01", "P0", loc, f"用例引用了未定义角色：{role_ref}")
        for br in uc.get("rules") or []:
            if br not in br_ids:
                report.add("UC-REF-02", "P0", loc, f"用例引用了未定义业务规则：{br}")
        for ev in uc.get("events") or []:
            if ev not in evt_map:
                report.add("UC-REF-03", "P0", loc, f"用例引用了未定义事件：{ev}")

        if prio == "P0":
            excs = uc.get("exceptions") or []
            cats = {str(e.get("category") or "").lower() for e in excs if isinstance(e, dict) and e.get("category")}
            if len(cats) < 3:
                report.add(
                    "UC-EXC-01",
                    "P0",
                    loc,
                    f"P0 用例 '{uc_id}' 异常分支仅覆盖 {len(cats)} 类（{sorted(cats)}），要求至少覆盖 3 类（data/concurrency/permission/boundary）",
                    "在 exceptions 中补齐数据异常、并发幂等、越权或极值边界分支。",
                )
            if not str(uc.get("ui_target") or "").strip():
                report.add(
                    "UC-UI-01",
                    "P1",
                    loc,
                    f"P0 用例 '{uc_id}' 缺少 ui_target 页面元素锚点，无法自动对齐原型 [?] 验收卡",
                    "补充 ui_target（例如 OrderDetailPage#btn-refund）。",
                )


def check_domain_assertions(spec: Dict[str, Any], report: LintReport) -> List[str]:
    if not ASSERTIONS_FILE.exists():
        return []
    cfg = loads_yaml(ASSERTIONS_FILE.read_text(encoding="utf-8")) or {}
    assertions = cfg.get("assertions") or []

    full_text = json.dumps(spec, ensure_ascii=False).lower()
    meta = spec.get("meta") or {}
    declared_domains = {str(d).lower() for d in (meta.get("domains") or [])}
    product_type = str(meta.get("product_type") or "standard").lower()
    is_ai_product = product_type == "ai" or bool(spec.get("ai_spec")) or "ai_product" in declared_domains
    triggered: List[str] = []

    for rule in assertions:
        rid = str(rule["id"])
        sev = str(rule.get("severity") or "P0")
        kws = [str(k).lower() for k in (rule.get("trigger_keywords") or [])]
        sec_kws = [str(k).lower() for k in (rule.get("secondary_keywords") or [])]

        primary_hit = any(k in full_text for k in kws) or (str(rule.get("domain", "")).lower() in declared_domains and not sec_kws)
        if is_ai_product and rid in ("DOM-AI-01", "DOM-AI-02", "DOM-AI-05"):
            primary_hit = True
        secondary_hit = (not sec_kws) or any(k in full_text for k in sec_kws)
        if not (primary_hit and secondary_hit):
            continue
        triggered.append(rid)

        ctype = rule.get("check_type")
        if ctype == "no_float_money":
            for ent in spec.get("entities") or []:
                for fld in (ent.get("fields") or []):
                    fname = str(fld.get("name") or "")
                    ftype = str(fld.get("type") or "")
                    if MONEY_FIELD_RE.search(fname) and FLOAT_TYPE_RE.match(ftype):
                        report.add(rid, sev, f"entities.{ent.get('id')}.{fname}", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_idempotency_key":
            has_idem = any(str(e.get("idempotency_key") or "").strip() for e in (spec.get("entities") or []) if isinstance(e, dict))
            if not has_idem:
                report.add(rid, sev, "entities", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_2d_matrix":
            if not (spec.get("decision_matrices") or []):
                report.add(rid, sev, "decision_matrices", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_reverse_compensation_and_negative_handling":
            rev_events = [e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("direction") == "reverse"]
            has_neg_policy = any(k in full_text for k in ("负分", "负数", "冻结", "拦截", "扣为0", "不足"))
            if not rev_events or not has_neg_policy:
                report.add(rid, sev, "events", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_warning_before_revocation":
            has_warn_state = any(
                st.get("type") == "warning" or "预警" in str(st.get("label") or "")
                for sm in (spec.get("state_machines") or [])
                for st in (sm.get("states") or [])
                if isinstance(st, dict)
            )
            has_warn_notice = any("预警" in str(e.get("notification") or "") for e in (spec.get("events") or []) if isinstance(e, dict))
            if not (has_warn_state or has_warn_notice):
                report.add(rid, sev, "state_machines", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_intermediate_timeout":
            inter_states = [
                (sm.get("id"), st)
                for sm in (spec.get("state_machines") or [])
                for st in (sm.get("states") or [])
                if isinstance(st, dict) and st.get("type") == "intermediate"
            ]
            if inter_states and not any(str(st.get("timeout_rule") or "").strip() for _, st in inter_states):
                report.add(rid, sev, "state_machines", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_reverse_event_for_erp":
            rev_events = [e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("direction") == "reverse"]
            if not rev_events:
                report.add(rid, sev, "events", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_concurrency_exception":
            p0_ucs = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict) and str(u.get("priority", "")).upper() == "P0"]
            has_conc = any(
                str(ex.get("category", "")).lower() == "concurrency"
                for u in p0_ucs
                for ex in (u.get("exceptions") or [])
                if isinstance(ex, dict)
            )
            if p0_ucs and not has_conc:
                report.add(rid, sev, "use_cases", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_tenant_isolation":
            has_tenant_field = any(
                "tenant" in str(f.get("name") or "").lower()
                for e in (spec.get("entities") or [])
                for f in (e.get("fields") or [])
                if isinstance(f, dict)
            )
            has_tenant_scope = any("租户" in str(r.get("data_scope") or "") for r in (spec.get("roles") or []) if isinstance(r, dict))
            if not (has_tenant_field and has_tenant_scope):
                report.add(rid, sev, "roles/entities", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_spec_block":
            ai_spec = spec.get("ai_spec")
            if not isinstance(ai_spec, dict) or not ai_spec.get("interaction_paradigm") or not ai_spec.get("model_routing"):
                report.add(rid, sev, "ai_spec", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_eval_gate":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            eg = ai_spec.get("eval_gates") if isinstance(ai_spec.get("eval_gates"), dict) else {}
            if not eg or not eg.get("golden_dataset_size") or not eg.get("pass_thresholds") or not eg.get("release_blocker"):
                report.add(rid, sev, "ai_spec.eval_gates", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_rag_acl_and_citation":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            rc = ai_spec.get("rag_config") if isinstance(ai_spec.get("rag_config"), dict) else {}
            if not rc or not str(rc.get("acl_filter") or "").strip() or rc.get("citation_required") is not True or not rc.get("min_score_threshold"):
                report.add(rid, sev, "ai_spec.rag_config", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_tool_human_confirm":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            tools = ai_spec.get("agent_tools") or []
            write_tools = [t for t in tools if isinstance(t, dict) and str(t.get("access") or "").lower() in ("write", "write_high_risk", "mutate")]
            if write_tools:
                missing_confirm = any(t.get("require_human_confirm") is not True for t in write_tools)
                missing_steps = any(not t.get("max_steps") for t in write_tools)
                if missing_confirm or missing_steps:
                    report.add(rid, sev, "ai_spec.agent_tools", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_fallback_and_budget":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            mr = ai_spec.get("model_routing") if isinstance(ai_spec.get("model_routing"), dict) else {}
            cs = ai_spec.get("cost_sla") if isinstance(ai_spec.get("cost_sla"), dict) else {}
            if not mr.get("fallback_model") or not cs.get("max_tokens_per_run"):
                report.add(rid, sev, "ai_spec.model_routing/cost_sla", rule["description"], rule.get("fix_hint", ""))

    return triggered


def check_prototype_coverage(spec: Dict[str, Any], proto_dir: Path, report: LintReport) -> Dict[str, Any]:
    p0_ucs = [str(u.get("id")) for u in (spec.get("use_cases") or []) if isinstance(u, dict) and str(u.get("priority", "")).upper() == "P0"]
    found_ucs: Set[str] = set()
    if proto_dir.exists():
        for ext in ("*.tsx", "*.jsx", "*.vue", "*.ts", "*.js", "*.html"):
            for fp in proto_dir.rglob(ext):
                if "node_modules" in fp.parts or "dist" in fp.parts:
                    continue
                txt = fp.read_text(encoding="utf-8", errors="ignore")
                for m in re.findall(r'(?:data-uc|ucId|uc-id)\s*=\s*["\'](UC-[A-Za-z0-9_-]+)["\']', txt):
                    found_ucs.add(m)
    missing = [u for u in p0_ucs if u not in found_ucs]
    for m_uc in missing:
        report.add(
            "PROTO-COV-01",
            "P1",
            f"prototype/{m_uc}",
            f"原型代码中未检测到 P0 用例 '{m_uc}' 的 data-uc / ucId 验收卡锚点",
            f"在对应页面组件中添加 UseCaseBadge（ucId=\"{m_uc}\"）。",
        )
    cov = (len(p0_ucs) - len(missing)) / len(p0_ucs) * 100.0 if p0_ucs else 100.0
    return {"p0_total": len(p0_ucs), "covered": len(p0_ucs) - len(missing), "missing": missing, "coverage_pct": round(cov, 1)}


def lint_spec(spec_path: Path, proto_dir: Path | None = None) -> LintReport:
    report = LintReport()
    spec = loads_yaml(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        report.add("SPEC-PARSE-01", "P0", str(spec_path), "Spec YAML 根节点必须为对象")
        return report

    check_placeholders_and_ids(spec, report)
    check_state_machines(spec, report)
    check_referential_integrity(spec, report)
    triggered = check_domain_assertions(spec, report)

    report.stats = {
        "spec_id": (spec.get("meta") or {}).get("id", ""),
        "tier": (spec.get("meta") or {}).get("tier", "standard"),
        "product_type": (spec.get("meta") or {}).get("product_type", "standard"),
        "entities": len(spec.get("entities") or []),
        "state_machines": len(spec.get("state_machines") or []),
        "events": len(spec.get("events") or []),
        "decision_matrices": len(spec.get("decision_matrices") or []),
        "use_cases": len(spec.get("use_cases") or []),
        "triggered_domain_assertions": triggered,
        "p0_errors": report.p0_count,
        "p1_warnings": report.p1_count,
    }
    if proto_dir is not None:
        report.stats["prototype_coverage"] = check_prototype_coverage(spec, proto_dir, report)
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS Spec IR 确定性静态校验器（图论+引用+行业红线）")
    ap.add_argument("spec", help="输入 *.spec.yaml 文件路径")
    ap.add_argument("--prototype-dir", default="", help="可选：原型目录路径，校验 P0 UC data-uc 覆盖率")
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    if not spec_path.exists():
        print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
        return 1

    proto = Path(args.prototype_dir).resolve() if args.prototype_dir else None
    report = lint_spec(spec_path, proto)

    if args.json:
        print(json.dumps({"stats": report.stats, "findings": report.findings}, ensure_ascii=False, indent=2))
    else:
        st = report.stats
        print(f"🔍 PM-OS Spec Lint 报告：{spec_path.name} ({st.get('spec_id')} | {st.get('tier')} 档)")
        print(
            f"   规模：{st['entities']} 实体 / {st['state_machines']} 状态机 / {st['events']} 事件 / "
            f"{st['decision_matrices']} 二维矩阵 / {st['use_cases']} 用例"
        )
        print(f"   命中行业红线断言：{', '.join(st['triggered_domain_assertions']) or '无'}")
        if not report.findings:
            print("✅ 校验通过：0 P0 阻断错误，0 P1 警告！")
        else:
            print(f"⚠️ 发现 {report.p0_count} 个 P0 阻断项，{report.p1_count} 个 P1 警告：")
            for f in report.findings:
                icon = "🛑" if f["severity"] == "P0" else "🟡"
                print(f"  {icon} [{f['code']}][{f['severity']}] {f['location']} — {f['message']}")
                if f["fix_hint"]:
                    print(f"       ↳ 修复建议：{f['fix_hint']}")
    return 1 if report.p0_count > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
