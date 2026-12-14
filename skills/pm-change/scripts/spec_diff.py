#!/usr/bin/env python3
"""
PM-OS Spec Engine — 结构化 Spec Diff 与影响面自动定级器
精确比对 <baseline.spec.yaml> 与 <target.spec.yaml>，自动计算：
  - 变更分级：LIGHT（仅文案/元数据/非破坏性补充）/ STANDARD（新增字段/规则/用例）/ HEAVY（改状态机/删改核心字段/改逆向事件或决策矩阵）
  - 影响面清单（受影响实体、状态机、事件、二维决策格、UC、UI 锚点与回归测试范围）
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / 'pm-prd' / 'scripts'))
from yaml_lite import loads_yaml


def _index_by_id(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {str(x["id"]): x for x in (items or []) if isinstance(x, dict) and x.get("id")}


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

    # 1. Entities & fields
    b_ents = _index_by_id(base.get("entities") or [])
    t_ents = _index_by_id(target.get("entities") or [])
    for eid in sorted(set(b_ents) | set(t_ents)):
        if eid not in b_ents:
            record("+", "entity", eid, f"新增实体 {t_ents[eid].get('name', eid)}", "STANDARD")
        elif eid not in t_ents:
            record("-", "entity", eid, f"删除实体 {b_ents[eid].get('name', eid)}（破坏性变更）", "HEAVY")
        else:
            bf = {f["name"]: f for f in (b_ents[eid].get("fields") or []) if isinstance(f, dict) and f.get("name")}
            tf = {f["name"]: f for f in (t_ents[eid].get("fields") or []) if isinstance(f, dict) and f.get("name")}
            for fn in sorted(set(bf) | set(tf)):
                if fn not in bf:
                    lvl = "HEAVY" if tf[fn].get("required") else "STANDARD"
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
                    elif bf[fn].get("required") != tf[fn].get("required"):
                        record("~", "field", f"{eid}.{fn}", f"必填约束变更: {bf[fn].get('required')} → {tf[fn].get('required')}", "STANDARD")

    # 2. State machines (any state/transition delta is HEAVY)
    b_sms = _index_by_id(base.get("state_machines") or [])
    t_sms = _index_by_id(target.get("state_machines") or [])
    for smid in sorted(set(b_sms) | set(t_sms)):
        if smid not in b_sms:
            record("+", "state_machine", smid, f"新增状态机 {t_sms[smid].get('name', smid)}", "HEAVY")
        elif smid not in t_sms:
            record("-", "state_machine", smid, f"删除状态机 {b_sms[smid].get('name', smid)}", "HEAVY")
        else:
            bs = {s["id"] for s in (b_sms[smid].get("states") or []) if isinstance(s, dict) and s.get("id")}
            ts = {s["id"] for s in (t_sms[smid].get("states") or []) if isinstance(s, dict) and s.get("id")}
            for s in sorted(ts - bs):
                record("+", "state", f"{smid}.{s}", f"新增状态节点 '{s}'", "HEAVY")
            for s in sorted(bs - ts):
                record("-", "state", f"{smid}.{s}", f"移除状态节点 '{s}'（需迁移存量数据）", "HEAVY")

            bt = {f"{x.get('from')}->{x.get('to')}": x for x in (b_sms[smid].get("transitions") or [])}
            tt = {f"{x.get('from')}->{x.get('to')}": x for x in (t_sms[smid].get("transitions") or [])}
            for edge in sorted(set(bt) | set(tt)):
                if edge not in bt:
                    record("+", "transition", f"{smid}:{edge}", f"新增状态转换（trigger: {tt[edge].get('trigger')}）", "HEAVY")
                elif edge not in tt:
                    record("-", "transition", f"{smid}:{edge}", "删除状态转换边", "HEAVY")
                elif bt[edge].get("guard") != tt[edge].get("guard"):
                    record("~", "transition", f"{smid}:{edge}", f"Guard 条件变更：{bt[edge].get('guard')} → {tt[edge].get('guard')}", "HEAVY")

    # 3. Events
    b_evts = _index_by_id(base.get("events") or [])
    t_evts = _index_by_id(target.get("events") or [])
    for eid in sorted(set(b_evts) | set(t_evts)):
        if eid not in b_evts:
            record("+", "event", eid, f"新增事件 {t_evts[eid].get('name')} ({t_evts[eid].get('direction')})", "STANDARD")
        elif eid not in t_evts:
            record("-", "event", eid, f"删除事件 {b_evts[eid].get('name')}", "HEAVY")
        elif b_evts[eid].get("compensation") != t_evts[eid].get("compensation") or b_evts[eid].get("paired_event") != t_evts[eid].get("paired_event"):
            record("~", "event", eid, "事件配对或逆向补偿规则变更", "HEAVY")

    # 4. Decision matrices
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

    # 5. Business Rules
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
        elif b_brs[brid].get("formula_or_constraint") != t_brs[brid].get("formula_or_constraint"):
            changed_brs.add(brid)
            record("~", "business_rule", brid, f"规则口径变更：{t_brs[brid].get('title')}", "STANDARD")

    # 6. Use Cases & Blast Radius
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
                ) else "STANDARD"
                record("~", "use_case", ucid, f"用例内容变更：{t_ucs[ucid].get('title')}", lvl)

    # Propagate changed BRs/events to impacted UCs
    changed_evts = {c["id"] for c in changes if c["kind"] == "event"}
    for ucid, uc in t_ucs.items():
        if (set(uc.get("rules") or []) & changed_brs) or (set(uc.get("events") or []) & changed_evts):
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
            "requires_db_migration": any(c["kind"] in ("entity", "field") and c["impact"] == "HEAVY" for c in changes),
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
        f"- **是否需触发红队重审**：{'是（涉及状态机/核心逆向逻辑变更）' if br['requires_redteam_rereview'] else '否'}",
        f"- **是否涉及数据库迁移**：{'是（存在破坏性实体/字段变更）' if br['requires_db_migration'] else '否'}",
        f"- **受影响用例（回归范围）**：{', '.join(f'`{u}`' for u in br['affected_use_cases']) or '无'}",
        f"- **受影响前端页面锚点**：{', '.join(f'`{t}`' for t in br['affected_ui_targets']) or '无'}",
        "",
        "## 2. 结构化 Delta 清单",
        "| 操作 | 类型 | 目标标识 | 变更详情 | 影响级别 |",
        "| :---: | :--- | :--- | :--- | :---: |",
    ]
    for c in diff["changes"]:
        lines.append(f"| `{c['op']}` | `{c['kind']}` | `{c['id']}` | {c['detail']} | `{c['impact']}` |")
    if not diff["changes"]:
        lines.append("| - | - | - | 无结构性差异 | `LIGHT` |")
    lines.append("")
    lines.append("## 3. 同步与回归检查清单")
    lines.append("- [ ] 运行 `spec_lint.py` 确认目标 Spec 0 P0 错误")
    lines.append("- [ ] 运行 `spec_to_prd.py` 同步更新 Markdown/HTML PRD、TS Guard 与测试用例")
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

    base = loads_yaml(b_path.read_text(encoding="utf-8")) or {}
    target = loads_yaml(t_path.read_text(encoding="utf-8")) or {}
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
