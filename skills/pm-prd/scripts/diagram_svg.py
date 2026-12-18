#!/usr/bin/env python3
"""
PM-OS 零依赖确定性矢量图（SVG）生成器与抽取器
为 Spec-IR 的 7 类核心视图（核心业务闭环流程图、功能树与页面总账、跨角色泳道流程图、
核心交互时序图、系统边界与数据流架构图、核心实体 ER 图、核心实体状态机图）生成纯中文独立 .svg，
或从 diagram-design 输出的 .html 中自动抽取纯 .svg，确保在所有 AI 工具的
Markdown 预览、GitHub 与离线 HTML PRD 中直接展示矢量图而不乱码。
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple


SVG_NS = 'xmlns="http://www.w3.org/2000/svg"'
FONT_FAMILY = "PingFang SC, Microsoft YaHei, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"


def _esc(val: Any, limit: int = 36) -> str:
    s = re.sub(r"\s+", " ", str(val or "")).strip()
    if len(s) > limit:
        s = s[: limit - 1] + "…"
    return html.escape(s)


def _svg_wrap(width: int, height: int, title: str, subtitle: str, body: List[str]) -> str:
    header = [
        f'<svg {SVG_NS} viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'style="max-width:100%;height:auto;background:#ffffff;border-radius:12px;font-family:{FONT_FAMILY};">',
        "<defs>",
        '  <marker id="arrow-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#2563eb"/></marker>',
        '  <marker id="arrow-slate" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b"/></marker>',
        '  <marker id="arrow-rose" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#e11d48"/></marker>',
        '  <filter id="card-shadow" x="-5%" y="-5%" width="110%" height="115%">'
        '<feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.06"/></filter>',
        "</defs>",
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>',
        f'<rect x="0" y="0" width="{width}" height="58" rx="12" fill="#0f172a"/>',
        f'<rect x="0" y="46" width="{width}" height="12" fill="#0f172a"/>',
        f'<text x="24" y="29" fill="#ffffff" font-size="16" font-weight="700">{_esc(title, 60)}</text>',
        f'<text x="24" y="47" fill="#94a3b8" font-size="11">{_esc(subtitle, 96)}</text>',
    ]
    return "\n".join(header + body + ["</svg>\n"])


def _render_diag00_core_flow(spec: Dict[str, Any]) -> str:
    """绘制核心业务闭环流程图（含开始/操作/判断菱形/分支/异常回退/下游承接闭环）。"""
    flows = [f for f in (spec.get("business_flows") or []) if isinstance(f, dict) and (f.get("steps") or [])]
    if not flows:
        # 兼容未声明 business_flows 的旧 Spec：从首条核心用例与事件推断标准业务闭环流程
        ucs = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
        u0 = ucs[0] if ucs else {}
        u_title = str(u0.get("title") or "发起核心业务操作")
        pre = "；".join(str(x) for x in (u0.get("preconditions") or [])[:2]) or "校验权限与必填规则"
        post = "；".join(str(x) for x in (u0.get("postconditions") or [])[:2]) or "数据落库并更新业务状态"
        ex_list = [ex for ex in (u0.get("exceptions") or []) if isinstance(ex, dict)]
        ex_msg = str(ex_list[0].get("scenario") or "参数或状态校验不通过") if ex_list else "校验不通过或触发风控拦截"
        downstream = str(u0.get("downstream_effect") or u0.get("next_step") or "同步联动下游统计/账本/通知并刷新页面")
        flows = [
            {
                "id": "FLOW-001",
                "name": f"{u_title} — 核心业务闭环流程",
                "downstream_closure": downstream,
                "steps": [
                    {"id": "S1", "label": u_title, "kind": "start", "next": ["S2"]},
                    {
                        "id": "S2",
                        "label": pre,
                        "kind": "decision",
                        "branches": [
                            {"condition": "通过", "to": "S3"},
                            {"condition": ex_msg, "to": "S_ERR", "is_exception": True},
                        ],
                    },
                    {"id": "S3", "label": post, "kind": "action", "next": ["S4"]},
                    {"id": "S4", "label": downstream, "kind": "end"},
                    {"id": "S_ERR", "label": "人话拦截提示与回流修正", "kind": "exception"},
                ],
            }
        ]

    flow_list = flows[:2]
    width = 1040
    block_gap = 20
    top_cursor = 78
    body: List[str] = []

    for fl in flow_list:
        fname = str(fl.get("name") or fl.get("id") or "核心业务流程")
        closure_note = str(fl.get("downstream_closure") or "").strip()
        steps = [s for s in (fl.get("steps") or []) if isinstance(s, dict)]
        main_steps = [s for s in steps if str(s.get("kind") or "action") != "exception"][:6]
        exc_steps = [s for s in steps if str(s.get("kind") or "") == "exception"][:3]
        if not main_steps:
            main_steps = steps[:5]

        has_exc = bool(exc_steps)
        block_h = 210 + (62 if has_exc else 0) + (38 if closure_note else 0)
        by = top_cursor
        top_cursor += block_h + block_gap

        body.append(
            f'<rect x="20" y="{by}" width="{width - 40}" height="{block_h}" rx="12" fill="#ffffff" stroke="#cbd5e1" filter="url(#card-shadow)"/>'
        )
        body.append(
            f'<text x="38" y="{by + 28}" fill="#0f172a" font-size="13.5" font-weight="700">{_esc(fname, 44)}</text>'
        )

        n_main = max(1, len(main_steps))
        nw, nh = 136, 50
        usable_w = width - 96
        gap = max(24, (usable_w - n_main * nw) // max(1, n_main - 1)) if n_main > 1 else 24
        if n_main * nw + (n_main - 1) * gap > usable_w:
            nw = max(112, (usable_w - (n_main - 1) * 20) // n_main)
            gap = 20

        pos: Dict[str, Tuple[int, int, str]] = {}
        row_y = by + 72
        for idx, st in enumerate(main_steps):
            sid = str(st.get("id") or f"M{idx}")
            kind = str(st.get("kind") or ("start" if idx == 0 else ("end" if idx == n_main - 1 else "action")))
            sx = 48 + idx * (nw + gap)
            pos[sid] = (sx, row_y, kind)
            lbl = _esc(st.get("label") or sid, 12)
            cx, cy = sx + nw // 2, row_y + nh // 2
            if kind == "decision":
                pts = f"{cx},{row_y - 6} {sx + nw},{cy} {cx},{row_y + nh + 6} {sx},{cy}"
                body.append(f'<polygon points="{pts}" fill="#fffbeb" stroke="#d97706" stroke-width="1.6" filter="url(#card-shadow)"/>')
                body.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="#92400e" font-size="11" font-weight="700">{lbl}</text>')
            elif kind == "start":
                body.append(f'<rect x="{sx}" y="{row_y}" width="{nw}" height="{nh}" rx="25" fill="#eff6ff" stroke="#2563eb" stroke-width="1.7"/>')
                body.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="#1e40af" font-size="11.5" font-weight="700">{lbl}</text>')
            elif kind == "end":
                body.append(f'<rect x="{sx}" y="{row_y}" width="{nw}" height="{nh}" rx="25" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.7"/>')
                body.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="#166534" font-size="11.5" font-weight="700">{lbl}</text>')
            elif kind == "handoff":
                body.append(f'<rect x="{sx}" y="{row_y}" width="{nw}" height="{nh}" rx="8" fill="#f5f3ff" stroke="#7c3aed" stroke-width="1.6" filter="url(#card-shadow)"/>')
                body.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="#5b21b6" font-size="11.5" font-weight="600">{lbl}</text>')
            else:
                body.append(f'<rect x="{sx}" y="{row_y}" width="{nw}" height="{nh}" rx="8" fill="#ffffff" stroke="#3b82f6" stroke-width="1.5" filter="url(#card-shadow)"/>')
                body.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="#0f172a" font-size="11.5" font-weight="600">{lbl}</text>')

        # 异常/回流节点放第二行
        exc_y = row_y + nh + 52
        for e_idx, est in enumerate(exc_steps):
            eid = str(est.get("id") or f"E{e_idx}")
            ex = 48 + min(n_main - 1, e_idx + 1) * (nw + gap)
            pos[eid] = (ex, exc_y, "exception")
            body.append(f'<rect x="{ex}" y="{exc_y}" width="{nw + 24}" height="40" rx="8" fill="#fff1f2" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 2"/>')
            body.append(f'<text x="{ex + (nw + 24) // 2}" y="{exc_y + 24}" text-anchor="middle" fill="#be123c" font-size="11" font-weight="600">{_esc(est.get("label") or eid, 14)}</text>')

        # 连线：支持 next 和 branches
        drawn_edges = set()
        for st in main_steps:
            sid = str(st.get("id") or "")
            if sid not in pos:
                continue
            sx, sy, _sk = pos[sid]
            targets: List[Tuple[str, str, bool]] = []
            for br in (st.get("branches") or []):
                if isinstance(br, dict) and br.get("to"):
                    targets.append((str(br["to"]), str(br.get("condition") or ""), bool(br.get("is_exception"))))
            for nxt in (st.get("next") or []):
                targets.append((str(nxt), "", False))

            for tid, cond, is_exc in targets:
                if tid not in pos or (sid, tid) in drawn_edges:
                    continue
                drawn_edges.add((sid, tid))
                tx, ty, tk = pos[tid]
                is_rose = is_exc or tk == "exception"
                stroke = "#e11d48" if is_rose else "#2563eb"
                marker = "url(#arrow-rose)" if is_rose else "url(#arrow-blue)"
                dash = ' stroke-dasharray="4 3"' if is_rose else ""
                if ty == sy and tx > sx:
                    body.append(f'<line x1="{sx + nw}" y1="{sy + nh // 2}" x2="{tx - 2}" y2="{ty + nh // 2}" stroke="{stroke}" stroke-width="1.6"{dash} marker-end="{marker}"/>')
                    if cond:
                        body.append(f'<text x="{(sx + nw + tx) // 2}" y="{sy + nh // 2 - 8}" text-anchor="middle" fill="{stroke}" font-size="10">{_esc(cond, 10)}</text>')
                elif ty > sy:
                    x_start = sx + nw // 2
                    x_end = tx + (nw + 24) // 2 if tk == "exception" else tx + nw // 2
                    body.append(f'<path d="M {x_start} {sy + nh + 4} L {x_start} {ty - 14} L {x_end} {ty - 14} L {x_end} {ty - 2}" fill="none" stroke="{stroke}" stroke-width="1.5"{dash} marker-end="{marker}"/>')
                    if cond:
                        body.append(f'<text x="{(x_start + x_end) // 2 + 8}" y="{ty - 18}" text-anchor="middle" fill="{stroke}" font-size="10">{_esc(cond, 14)}</text>')
                elif tx < sx:
                    arc_y = sy - 22
                    body.append(f'<path d="M {sx + nw // 2} {sy} Q {(sx + tx + nw) // 2} {arc_y} {tx + nw // 2} {ty}" fill="none" stroke="{stroke}" stroke-width="1.4"{dash} marker-end="{marker}"/>')
                    if cond:
                        body.append(f'<text x="{(sx + tx + nw) // 2}" y="{arc_y - 2}" text-anchor="middle" fill="{stroke}" font-size="10">{_esc(cond, 12)}</text>')

        # 兜底：若主链路未显式连线，按顺序连接相邻主节点
        if not drawn_edges and len(main_steps) > 1:
            for idx in range(len(main_steps) - 1):
                s1 = str(main_steps[idx].get("id") or f"M{idx}")
                s2 = str(main_steps[idx + 1].get("id") or f"M{idx + 1}")
                x1, y1, _ = pos[s1]
                x2, y2, _ = pos[s2]
                body.append(f'<line x1="{x1 + nw}" y1="{y1 + nh // 2}" x2="{x2 - 2}" y2="{y2 + nh // 2}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>')

        if closure_note:
            cy_bar = by + block_h - 40
            body.append(f'<rect x="36" y="{cy_bar}" width="{width - 72}" height="28" rx="6" fill="#f0fdf4" stroke="#bbf7d0"/>')
            body.append(f'<text x="48" y="{cy_bar + 18}" fill="#166534" font-size="11" font-weight="600">上下游联动闭环：{_esc(closure_note, 68)}</text>')

    height = max(320, top_cursor + 12)
    return _svg_wrap(width, height, "核心业务闭环流程图", "呈现核心业务主链路、条件判断分支、异常拦截回流与下游联动承接闭环", body)


def _render_diag01_tree(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    title = str(meta.get("title") or "业务系统")
    ledger = [g for g in (spec.get("page_ledger") or []) if isinstance(g, dict)]
    groups: List[Tuple[str, List[str]]] = []
    if ledger:
        for grp in ledger[:10]:
            l1 = str(grp.get("l1") or "核心模块")
            l2 = str(grp.get("l2") or "")
            label = f"{l1} · {l2}" if l2 and l2 != l1 else l1
            pages = [str(pg.get("name") or pg.get("id") or "页面") for pg in (grp.get("pages") or []) if isinstance(pg, dict)]
            groups.append((label, pages[:6] or ["核心页面"]))
    else:
        by_role: Dict[str, List[str]] = {}
        for uc in (spec.get("use_cases") or []):
            if isinstance(uc, dict):
                k = str(uc.get("terminal") or uc.get("role") or "核心功能")
                by_role.setdefault(k, []).append(str(uc.get("title") or uc.get("id")))
        for k, vals in list(by_role.items())[:8]:
            groups.append((k, vals[:6]))
    if not groups:
        groups = [("核心业务域", ["首页概览", "业务办理", "统计报表"])]

    cols = min(4, max(2, len(groups)))
    rows_cnt = (len(groups) + cols - 1) // cols
    card_w, gap_x, pad_x = 240, 20, 28
    width = max(860, pad_x * 2 + cols * card_w + (cols - 1) * gap_x)
    max_items = max(len(ps) for _, ps in groups)
    card_h = 54 + max_items * 28
    gap_y = 22
    root_y = 82
    grid_top = 158
    height = grid_top + rows_cnt * card_h + (rows_cnt - 1) * gap_y + 34

    body: List[str] = []
    rx = width // 2 - 150
    body.append(
        f'<rect x="{rx}" y="{root_y}" width="300" height="44" rx="10" fill="#1d4ed8" filter="url(#card-shadow)"/>'
    )
    body.append(
        f'<text x="{width // 2}" y="{root_y + 27}" text-anchor="middle" fill="#ffffff" font-size="14" font-weight="700">{_esc(title, 22)}</text>'
    )
    body.append(f'<line x1="{width // 2}" y1="{root_y + 44}" x2="{width // 2}" y2="{grid_top - 16}" stroke="#94a3b8" stroke-width="1.5"/>')

    palette = ["#eff6ff", "#f0fdf4", "#fefce8", "#fdf4ff", "#ecfeff", "#fff7ed"]
    borders = ["#93c5fd", "#86efac", "#fde047", "#e879f9", "#67e8f9", "#fdba74"]
    titles_c = ["#1e40af", "#166534", "#854d0e", "#86198f", "#155e75", "#9a3412"]

    for idx, (gname, pages) in enumerate(groups):
        r = idx // cols
        c = idx % cols
        x = pad_x + c * (card_w + gap_x)
        y = grid_top + r * (card_h + gap_y)
        ci = idx % len(palette)
        if r == 0:
            body.append(
                f'<path d="M {width // 2} {grid_top - 16} L {x + card_w // 2} {grid_top - 16} L {x + card_w // 2} {y}" '
                f'fill="none" stroke="#94a3b8" stroke-width="1.4" marker-end="url(#arrow-slate)"/>'
            )
        body.append(
            f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="10" fill="#ffffff" stroke="{borders[ci]}" stroke-width="1.4" filter="url(#card-shadow)"/>'
        )
        body.append(
            f'<rect x="{x}" y="{y}" width="{card_w}" height="34" rx="10" fill="{palette[ci]}"/>'
        )
        body.append(f'<rect x="{x}" y="{y + 24}" width="{card_w}" height="10" fill="{palette[ci]}"/>')
        body.append(
            f'<text x="{x + 12}" y="{y + 22}" fill="{titles_c[ci]}" font-size="12" font-weight="700">{_esc(gname, 17)}</text>'
        )
        for p_idx, pname in enumerate(pages):
            py = y + 46 + p_idx * 28
            body.append(f'<rect x="{x + 12}" y="{py}" width="{card_w - 24}" height="22" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
            body.append(f'<text x="{x + 22}" y="{py + 15}" fill="#334155" font-size="11">{_esc(pname, 18)}</text>')

    return _svg_wrap(width, height, "业务功能树与页面总账", "按业务域梳理全部一级模块与功能页面结构", body)


def _render_diag02_swimlane(spec: Dict[str, Any]) -> str:
    roles_all = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
    role_names = {str(r.get("id")): str(r.get("name") or r.get("id")) for r in roles_all if r.get("id")}
    ucs_all = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
    lanes: Dict[str, List[str]] = {}
    for uc in ucs_all[:15]:
        rid = str(uc.get("role") or "系统")
        rlabel = role_names.get(rid, rid)
        lanes.setdefault(rlabel, []).append(str(uc.get("title") or uc.get("id")))
    if not lanes:
        lanes = {"业务操作人": ["发起业务申请", "提交审批"], "审批/复核人": ["校验规则并审批", "确认生效"]}

    # 防单角色糖葫芦畸形宽图：每个泳道每行最多 5 个节点，超出自动折行排布
    lane_list = list(lanes.items())[:6]
    max_per_row = 5
    max_cols = min(max_per_row, max(len(v) for _, v in lane_list))
    node_w, node_h, gap_x, gap_y = 166, 44, 28, 18
    lane_label_w = 136
    width = max(960, lane_label_w + 56 + max_cols * (node_w + gap_x))
    top_y = 78

    body: List[str] = []
    lane_bgs = ["#f8fafc", "#ffffff"]
    cur_y = top_y

    for l_idx, (rlabel, titles) in enumerate(lane_list):
        rows_in_lane = max(1, (len(titles) + max_per_row - 1) // max_per_row)
        lane_h = 28 + rows_in_lane * node_h + (rows_in_lane - 1) * gap_y + 18
        ly = cur_y
        cur_y += lane_h

        body.append(
            f'<rect x="20" y="{ly}" width="{width - 40}" height="{lane_h}" fill="{lane_bgs[l_idx % 2]}" stroke="#cbd5e1" stroke-width="1"/>'
        )
        body.append(f'<rect x="20" y="{ly}" width="{lane_label_w}" height="{lane_h}" fill="#eff6ff" stroke="#cbd5e1"/>')
        body.append(
            f'<text x="{20 + lane_label_w // 2}" y="{ly + lane_h // 2 + 4}" text-anchor="middle" fill="#1e3a8a" font-size="12" font-weight="700">{_esc(rlabel, 10)}</text>'
        )
        for n_idx, t in enumerate(titles):
            r_sub = n_idx // max_per_row
            c_sub = n_idx % max_per_row
            nx = 20 + lane_label_w + 24 + c_sub * (node_w + gap_x)
            ny = ly + 22 + r_sub * (node_h + gap_y)
            body.append(
                f'<rect x="{nx}" y="{ny}" width="{node_w}" height="{node_h}" rx="8" fill="#ffffff" stroke="#3b82f6" stroke-width="1.4" filter="url(#card-shadow)"/>'
            )
            body.append(
                f'<text x="{nx + node_w // 2}" y="{ny + 26}" text-anchor="middle" fill="#0f172a" font-size="11.5" font-weight="600">{_esc(t, 13)}</text>'
            )
            # 仅在多角色协同（>=2 泳道）且同一行相邻时画流转箭头，避免单角色功能并列误连成串
            if len(lane_list) >= 2 and c_sub > 0 and n_idx < max_per_row:
                px = nx - gap_x
                body.append(
                    f'<line x1="{px}" y1="{ny + node_h // 2}" x2="{nx - 2}" y2="{ny + node_h // 2}" '
                    f'stroke="#2563eb" stroke-width="1.5" marker-end="url(#arrow-blue)"/>'
                )

    rev_evts = [e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("direction") == "reverse"]
    rev_txt = "、".join(str(e.get("name") or "") for e in rev_evts[:4] if e.get("name")) or "审批驳回、撤回取消、超时释放与逆向冲正"
    ry = cur_y + 14
    height = ry + 58
    body.append(f'<rect x="20" y="{ry}" width="{width - 40}" height="40" rx="8" fill="#fff1f2" stroke="#fda4af"/>')
    body.append(
        f'<text x="36" y="{ry + 24}" fill="#be123c" font-size="12" font-weight="600">逆向与异常兜底闭环：{_esc(rev_txt, 66)}</text>'
    )
    return _svg_wrap(width, height, "跨角色职责与业务泳道图", "按岗位职责呈现核心能力分工、协同流转与逆向兜底闭环", body)


def _render_diag03_sequence(spec: Dict[str, Any]) -> str:
    roles_all = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
    primary_actor = str(roles_all[0].get("name") or "业务操作人") if roles_all else "业务操作人"
    deps = [d for d in ((spec.get("meta") or {}).get("dependencies") or []) if isinstance(d, dict)]
    ext_actor = str(deps[0].get("item") or "") if deps else ""
    if not ext_actor and len(roles_all) >= 2:
        ext_actor = str(roles_all[1].get("name") or "")

    # 固定角色列语义，彻底修复多角色时索引错位（如用户直接调定时任务）的 Bug
    actors: List[str] = [primary_actor, "业务应用前端", "核心业务服务", "业务数据与账本"]
    has_ext = bool(ext_actor and ext_actor not in actors)
    if has_ext:
        actors.append(ext_actor)

    ucs = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    steps: List[Tuple[int, int, str, bool]] = []
    fe_idx, svc_idx, db_idx, ext_idx = 1, 2, 3, 4

    if ucs:
        u0 = ucs[0]
        u_title = _esc(u0.get("title") or "核心操作", 16)
        post_txt = _esc((u0.get("postconditions") or ["更新业务状态并记账"])[0], 18)
        next_txt = _esc(u0.get("downstream_effect") or u0.get("next_step") or "刷新页面并展示最新结果", 18)
        steps.append((0, fe_idx, f"1. 发起「{u_title}」", False))
        steps.append((fe_idx, svc_idx, "2. 校验权限、必填项与防重提交", False))
        steps.append((svc_idx, db_idx, f"3. {post_txt}", False))
        steps.append((db_idx, svc_idx, "4. 返回最新业务状态与记录", True))
        if has_ext:
            steps.append((svc_idx, ext_idx, "5. 异步触发下游/定时协同", False))
            steps.append((ext_idx, svc_idx, "6. 幂等回写执行结果", True))
        steps.append((svc_idx, fe_idx, f"7. {next_txt}", True))
    else:
        steps = [
            (0, fe_idx, "1. 发起业务操作请求", False),
            (fe_idx, svc_idx, "2. 权限与规则校验", False),
            (svc_idx, db_idx, "3. 保存业务单据与日志", False),
            (db_idx, svc_idx, "4. 返回处理成功", True),
            (svc_idx, fe_idx, "5. 刷新页面并提示下一步", True),
        ]
    rev_evts = [e for e in events if e.get("direction") == "reverse"]
    if rev_evts:
        steps.append((svc_idx, db_idx, f"异常补偿：{_esc(rev_evts[0].get('name') or '逆向回滚与冲正', 18)}", False))

    col_w = 195
    width = max(920, 60 + len(actors) * col_w)
    top_y = 84
    row_h = 50
    height = top_y + 60 + len(steps) * row_h + 44
    xs = [30 + col_w // 2 + i * col_w for i in range(len(actors))]

    body: List[str] = []
    for i, act in enumerate(actors):
        x = xs[i]
        body.append(
            f'<rect x="{x - 74}" y="{top_y}" width="148" height="38" rx="8" fill="#1e293b" filter="url(#card-shadow)"/>'
        )
        body.append(
            f'<text x="{x}" y="{top_y + 23}" text-anchor="middle" fill="#ffffff" font-size="12" font-weight="600">{_esc(act, 10)}</text>'
        )
        body.append(
            f'<line x1="{x}" y1="{top_y + 38}" x2="{x}" y2="{height - 26}" stroke="#cbd5e1" stroke-width="1.5" stroke-dasharray="5 4"/>'
        )

    for s_idx, (src_i, dst_i, label, is_ret) in enumerate(steps):
        y = top_y + 72 + s_idx * row_h
        x1, x2 = xs[src_i], xs[dst_i]
        is_rev = label.startswith("异常")
        color = "#e11d48" if is_rev else ("#64748b" if is_ret else "#2563eb")
        marker = "url(#arrow-rose)" if is_rev else ("url(#arrow-slate)" if is_ret else "url(#arrow-blue)")
        dash = ' stroke-dasharray="5 3"' if is_ret or is_rev else ""
        body.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="1.8"{dash} marker-end="{marker}"/>')
        mid_x = (x1 + x2) // 2
        body.append(
            f'<rect x="{mid_x - 110}" y="{y - 22}" width="220" height="19" rx="4" fill="#ffffff" fill-opacity="0.92"/>'
        )
        body.append(
            f'<text x="{mid_x}" y="{y - 9}" text-anchor="middle" fill="{color}" font-size="11.5" font-weight="600">{_esc(label, 22)}</text>'
        )

    return _svg_wrap(width, height, "核心业务交互时序图", "呈现用户操作、业务校验、数据落库、外部协同与异常补偿的时间顺序", body)


def _render_diag04_arch(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    systems = [s for s in (meta.get("systems") or []) if isinstance(s, dict)]
    sys_names = [str(s.get("name") or "业务工作台") for s in systems[:3]] or ["管理后台（PC端）", "移动工作台（H5/小程序）"]
    ents = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
    ent_names = [str(e.get("name") or e.get("id")) for e in ents[:4]] or ["核心业务单据", "操作审计账本"]
    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    deps = [d for d in (meta.get("dependencies") or []) if isinstance(d, dict)]
    ext_names = [str(d.get("item") or "外部协同系统") for d in deps[:3]] or ["消息通知与外部渠道"]

    width, height = 960, 420
    body: List[str] = []
    cols = [
        ("多端用户入口", "#eff6ff", "#93c5fd", "#1e40af", sys_names),
        ("核心业务服务层", "#f0fdf4", "#86efac", "#166534", ["角色权限与数据范围校验", "状态流转与防重提交控制", "业务规则计算与审批引擎"]),
        ("数据存储与异步协同", "#fefce8", "#fde047", "#854d0e", ent_names + (["异步消息与超时补偿队列"] if events else [])),
        ("外部依赖与协同系统", "#fdf4ff", "#e879f9", "#86198f", ext_names),
    ]
    cw, gx, sx = 205, 28, 28
    for idx, (ctitle, bg, bd, tc, items) in enumerate(cols):
        x = sx + idx * (cw + gx)
        y = 88
        ch = 292
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="12" fill="#ffffff" stroke="{bd}" stroke-width="1.5" filter="url(#card-shadow)"/>')
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="38" rx="12" fill="{bg}"/>')
        body.append(f'<rect x="{x}" y="{y + 26}" width="{cw}" height="12" fill="{bg}"/>')
        body.append(f'<text x="{x + cw // 2}" y="{y + 24}" text-anchor="middle" fill="{tc}" font-size="13" font-weight="700">{_esc(ctitle, 14)}</text>')
        for i_idx, item in enumerate(items[:5]):
            iy = y + 54 + i_idx * 44
            body.append(f'<rect x="{x + 14}" y="{iy}" width="{cw - 28}" height="34" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>')
            body.append(f'<text x="{x + cw // 2}" y="{iy + 21}" text-anchor="middle" fill="#334155" font-size="11.5">{_esc(item, 15)}</text>')
        if idx < len(cols) - 1:
            ax1 = x + cw
            ax2 = ax1 + gx - 2
            body.append(f'<line x1="{ax1}" y1="{y + 145}" x2="{ax2}" y2="{y + 145}" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow-blue)"/>')

    return _svg_wrap(width, height, "系统边界与数据流架构图", "明确多端入口、核心业务服务、数据存储、异步补偿与外部系统边界", body)


def _render_diag05_er(spec: Dict[str, Any]) -> str:
    entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict)][:8]
    if not entities:
        entities = [{"name": "核心业务单据", "fields": [{"description": "单据编号", "required": True}, {"description": "当前状态", "required": True}]}]

    cols = min(4, max(2, len(entities)))
    rows_cnt = (len(entities) + cols - 1) // cols
    cw, gx, gy, px = 222, 22, 24, 24
    width = max(920, px * 2 + cols * cw + (cols - 1) * gx)
    ch = 186
    top_y = 82
    height = top_y + rows_cnt * ch + (rows_cnt - 1) * gy + 28

    body: List[str] = []
    for idx, ent in enumerate(entities):
        r, c = idx // cols, idx % cols
        x = px + c * (cw + gx)
        y = top_y + r * (ch + gy)
        ename = str(ent.get("name") or ent.get("id") or "业务实体")
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="10" fill="#ffffff" stroke="#93c5fd" stroke-width="1.4" filter="url(#card-shadow)"/>')
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="34" rx="10" fill="#1e3a8a"/>')
        body.append(f'<rect x="{x}" y="{y + 24}" width="{cw}" height="10" fill="#1e3a8a"/>')
        body.append(f'<text x="{x + 12}" y="{y + 22}" fill="#ffffff" font-size="12.5" font-weight="700">{_esc(ename, 15)}</text>')
        fields = [f for f in (ent.get("fields") or []) if isinstance(f, dict)][:6]
        for f_idx, fld in enumerate(fields):
            fy = y + 52 + f_idx * 22
            desc = str(fld.get("description") or fld.get("label") or fld.get("name") or "字段")
            req_tag = "必填" if fld.get("required") else "选填"
            tag_bg = "#fee2e2" if fld.get("required") else "#f1f5f9"
            tag_c = "#b91c1c" if fld.get("required") else "#64748b"
            body.append(f'<text x="{x + 12}" y="{fy}" fill="#334155" font-size="11">{_esc(desc, 14)}</text>')
            body.append(f'<rect x="{x + cw - 42}" y="{fy - 11}" width="32" height="15" rx="4" fill="{tag_bg}"/>')
            body.append(f'<text x="{x + cw - 26}" y="{fy}" text-anchor="middle" fill="{tag_c}" font-size="9.5">{req_tag}</text>')

    return _svg_wrap(width, height, "核心业务实体与主子表关系图（ER）", "以中文业务口径呈现核心业务对象、主子表归属及关键必填属性", body)


def _render_diag06_statemachine(spec: Dict[str, Any]) -> str:
    sms = [s for s in (spec.get("state_machines") or []) if isinstance(s, dict)][:2]
    if not sms:
        sms = [{"name": "业务单据生命周期", "states": [{"id": "草稿", "label": "草稿"}, {"id": "处理中", "label": "处理中"}, {"id": "已完成", "label": "已完成"}], "transitions": [{"from": "草稿", "to": "处理中", "trigger": "提交"}, {"from": "处理中", "to": "已完成", "trigger": "审核通过"}]}]

    block_h = 200
    width = 960
    height = 84 + len(sms) * (block_h + 18) + 20
    body: List[str] = []

    for s_idx, sm in enumerate(sms):
        by = 80 + s_idx * (block_h + 18)
        sm_name = str(sm.get("name") or sm.get("id") or "核心状态机")
        body.append(f'<rect x="20" y="{by}" width="{width - 40}" height="{block_h}" rx="12" fill="#ffffff" stroke="#cbd5e1" filter="url(#card-shadow)"/>')
        body.append(f'<text x="36" y="{by + 28}" fill="#0f172a" font-size="13.5" font-weight="700">{_esc(sm_name, 36)}</text>')

        states = [st for st in (sm.get("states") or []) if isinstance(st, dict)][:6]
        if not states:
            continue
        lbl_map = {str(st.get("id")): str(st.get("label") or st.get("id")) for st in states}
        nw = 116
        gap = max(24, (width - 100 - len(states) * nw) // max(1, len(states) - 1)) if len(states) > 1 else 24
        pos: Dict[str, Tuple[int, int]] = {}
        sy = by + 74
        for idx, st in enumerate(states):
            sid = str(st.get("id"))
            sx = 46 + idx * (nw + gap)
            pos[sid] = (sx, sy)
            stype = str(st.get("type") or "")
            fill = "#eff6ff" if stype == "initial" else ("#f0fdf4" if stype == "terminal" else "#ffffff")
            stroke = "#2563eb" if stype == "initial" else ("#16a34a" if stype == "terminal" else "#64748b")
            body.append(f'<rect x="{sx}" y="{sy}" width="{nw}" height="44" rx="22" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
            body.append(f'<text x="{sx + nw // 2}" y="{sy + 26}" text-anchor="middle" fill="#0f172a" font-size="11.5" font-weight="600">{_esc(lbl_map[sid], 8)}</text>')

        rev_y_offset = 0
        for tr in (sm.get("transitions") or [])[:10]:
            if not isinstance(tr, dict):
                continue
            fr, to = str(tr.get("from") or ""), str(tr.get("to") or "")
            if fr not in pos or to not in pos or fr == to:
                continue
            x1, y1 = pos[fr]
            x2, y2 = pos[to]
            trig = _esc(tr.get("trigger") or "流转", 10)
            if x2 > x1:
                body.append(f'<line x1="{x1 + nw}" y1="{y1 + 22}" x2="{x2 - 2}" y2="{y2 + 22}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>')
                body.append(f'<text x="{(x1 + nw + x2) // 2}" y="{y1 + 14}" text-anchor="middle" fill="#1d4ed8" font-size="10">{trig}</text>')
            else:
                arc_y = sy + 64 + rev_y_offset * 18
                rev_y_offset = (rev_y_offset + 1) % 2
                body.append(
                    f'<path d="M {x1 + nw // 2} {y1 + 44} Q {(x1 + x2 + nw) // 2} {arc_y + 18} {x2 + nw // 2} {y2 + 44}" '
                    f'fill="none" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#arrow-rose)"/>'
                )
                body.append(f'<text x="{(x1 + x2 + nw) // 2}" y="{arc_y + 12}" text-anchor="middle" fill="#be123c" font-size="10">{trig}</text>')

    return _svg_wrap(width, height, "核心实体状态机与正逆流转图", "蓝色实线表示正向流转，红色虚线表示驳回、取消、退回或冲正等逆向路径", body)


DIAGRAM_SPECS = [
    ("DIAG-00", "00-DIAG-00-核心业务闭环流程图.svg", "核心业务闭环流程图", _render_diag00_core_flow),
    ("DIAG-01", "01-DIAG-01-业务功能树与页面总账.svg", "业务功能树与页面总账", _render_diag01_tree),
    ("DIAG-02", "02-DIAG-02-端到端跨角色业务泳道流程图.svg", "跨角色职责与业务泳道图", _render_diag02_swimlane),
    ("DIAG-03", "03-DIAG-03-核心业务交互时序图.svg", "核心业务交互时序图", _render_diag03_sequence),
    ("DIAG-04", "04-DIAG-04-系统边界与数据流架构图.svg", "系统边界与数据流架构图", _render_diag04_arch),
    ("DIAG-05", "05-DIAG-05-核心实体ER与主子表关系图.svg", "核心实体 ER 与主子表关系图", _render_diag05_er),
    ("DIAG-06", "06-DIAG-06-核心实体状态机与正逆流转图.svg", "核心实体状态机与正逆流转图", _render_diag06_statemachine),
]


def ensure_svg_diagrams(spec: Dict[str, Any], diagrams_dir: Path) -> Dict[str, str]:
    """
    确保 diagrams_dir 中存在 6 类纯 .svg 矢量图：
    1. 若已有 diagram-design 生成的 *.html，自动提取内联 <svg> 另存为同名 .svg；
    2. 对缺失的视图，使用内置零依赖矢量引擎确定性生成中文 .svg 保底。
    返回 { "DIAG-01": "filename.svg", ... }。
    """
    diagrams_dir.mkdir(parents=True, exist_ok=True)
    result: Dict[str, str] = {}

    # 1. Extract <svg> from any existing diagram-design HTML files first
    for hf in sorted(diagrams_dir.glob("*.html")):
        raw = hf.read_text(encoding="utf-8", errors="ignore")
        m_svg = re.search(r"(<svg\b[\s\S]*?</svg>)", raw, flags=re.IGNORECASE)
        if not m_svg:
            continue
        svg_txt = m_svg.group(1)
        if "xmlns=" not in svg_txt[:160]:
            svg_txt = re.sub(r"<svg\b", f"<svg {SVG_NS}", svg_txt, count=1, flags=re.IGNORECASE)
        svg_file = hf.with_suffix(".svg")
        if not svg_file.exists():
            svg_file.write_text(svg_txt, encoding="utf-8")

    # 2. Match existing .svg files to DIAG-01..DIAG-06
    existing_svgs = sorted(diagrams_dir.glob("*.svg"))
    for diag_id, default_name, _title, renderer in DIAGRAM_SPECS:
        matched = next((p for p in existing_svgs if diag_id in p.name.upper()), None)
        if matched:
            result[diag_id] = matched.name
        else:
            out_file = diagrams_dir / default_name
            out_file.write_text(renderer(spec), encoding="utf-8")
            result[diag_id] = out_file.name

    return result
