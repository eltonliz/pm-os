#!/usr/bin/env python3
"""
PM-OS 零依赖确定性矢量图（SVG）生成器与抽取器
为 Spec-IR 的 7 类核心视图（核心业务闭环流程图、功能树与页面总账、跨角色职责与泳道图、
核心交互时序图、系统边界与数据流架构图、核心实体 ER 图、核心实体状态机图）生成纯中文独立 .svg，
内置中英文等宽智能多行折行（<tspan>）与跨节点绕行通道，彻底避免文字截断与线段穿框遮挡。
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple


SVG_NS = 'xmlns="http://www.w3.org/2000/svg"'
FONT_FAMILY = "PingFang SC, Microsoft YaHei, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"


def _clean_text(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def _char_units(ch: str) -> int:
    return 2 if ord(ch) > 127 else 1


def _wrap_lines(val: Any, max_units: int = 20, max_lines: int = 3) -> List[str]:
    """按中英文视觉宽度智能折行（中文=2单位，ASCII=1单位），尽量避免截断。"""
    text = _clean_text(val)
    if not text:
        return [""]
    lines: List[str] = []
    cur = ""
    units = 0
    for ch in text:
        u = _char_units(ch)
        if units + u > max_units and cur:
            lines.append(cur.strip())
            cur = ch
            units = u
        else:
            cur += ch
            units += u
    if cur.strip():
        lines.append(cur.strip())
    if len(lines) > max_lines:
        kept = lines[:max_lines]
        last = kept[-1]
        if len(last) > 1:
            kept[-1] = last[:-1] + "…"
        return kept
    return lines


def _esc(val: Any, limit: int = 120) -> str:
    s = _clean_text(val)
    if len(s) > limit:
        s = s[: limit - 1] + "…"
    return html.escape(s)


def _render_multiline_text(
    x: int,
    cy: int,
    lines: List[str],
    fill: str = "#0f172a",
    font_size: int = 11,
    font_weight: str = "600",
    anchor: str = "middle",
    line_height: int = 15,
) -> str:
    """在指定中心纵坐标 cy 处垂直居中渲染多行 SVG <text><tspan>."""
    if not lines:
        return ""
    total_h = (len(lines) - 1) * line_height
    start_y = cy - total_h / 2 + font_size * 0.36
    parts = [
        f'<text x="{x}" y="{start_y:.1f}" text-anchor="{anchor}" fill="{fill}" font-size="{font_size}" font-weight="{font_weight}">'
    ]
    for i, ln in enumerate(lines):
        if i == 0:
            parts.append(f'<tspan x="{x}" dy="0">{html.escape(ln)}</tspan>')
        else:
            parts.append(f'<tspan x="{x}" dy="{line_height}">{html.escape(ln)}</tspan>')
    parts.append("</text>")
    return "".join(parts)


def _render_label_pill(cx: int, cy: int, text: str, stroke: str, fill: str = "#ffffff") -> str:
    """带纯白圆角衬底的连线标签，彻底防止连线或边框遮挡文字。"""
    clean = _clean_text(text)
    if not clean:
        return ""
    units = sum(_char_units(c) for c in clean)
    pw = max(48, int(units * 5.6) + 14)
    ph = 18
    return (
        f'<rect x="{cx - pw // 2}" y="{cy - ph // 2}" width="{pw}" height="{ph}" rx="9" '
        f'fill="{fill}" fill-opacity="0.96" stroke="{stroke}" stroke-opacity="0.35" stroke-width="1"/>'
        f'<text x="{cx}" y="{cy + 3.5}" text-anchor="middle" fill="{stroke}" font-size="10" font-weight="600">{html.escape(clean)}</text>'
    )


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
        f'<text x="24" y="47" fill="#94a3b8" font-size="11">{_esc(subtitle, 100)}</text>',
    ]
    return "\n".join(header + body + ["</svg>\n"])


def _render_diag00_core_flow(spec: Dict[str, Any]) -> str:
    """绘制核心业务闭环流程图（多行无截断 + 跨节点上方绕行走廊 + 错层异常分支，零穿框遮挡）。"""
    flows = [f for f in (spec.get("business_flows") or []) if isinstance(f, dict) and (f.get("steps") or [])]
    if not flows:
        ucs = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
        u0 = ucs[0] if ucs else {}
        u_title = str(u0.get("title") or "发起核心业务操作")
        pre = "；".join(str(x) for x in (u0.get("preconditions") or [])[:2]) or "校验权限与必填规则"
        post = "；".join(str(x) for x in (u0.get("postconditions") or [])[:2]) or "数据落库并更新业务状态"
        ex_list = [ex for ex in (u0.get("exceptions") or []) if isinstance(ex, dict)]
        ex_msg = str(ex_list[0].get("scenario") or "校验不通过") if ex_list else "校验不通过"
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

    flow_list = flows[:3]
    # 根据最多主节点数动态确定画布宽度，绝不截断结束节点
    nw, nh = 176, 82
    gap_x = 60
    pad_x = 44
    max_main_cnt = max(
        max(1, len([s for s in (fl.get("steps") or []) if isinstance(s, dict) and str(s.get("kind") or "") != "exception"]))
        for fl in flow_list
    )
    width = max(1120, pad_x * 2 + max_main_cnt * nw + max(0, max_main_cnt - 1) * gap_x)

    block_gap = 22
    top_cursor = 78
    body: List[str] = []

    for fl in flow_list:
        fname = str(fl.get("name") or fl.get("id") or "核心业务流程")
        closure_note = _clean_text(fl.get("downstream_closure") or "")
        steps = [s for s in (fl.get("steps") or []) if isinstance(s, dict)]
        main_steps = [s for s in steps if str(s.get("kind") or "action") != "exception"]
        exc_steps = [s for s in steps if str(s.get("kind") or "") == "exception"]
        if not main_steps:
            main_steps = steps

        # 统计需要上方绕行的跨节点跳线数、下方异常连线数，提前分配独立高度走廊
        main_idx_map = {str(s.get("id") or f"M{i}"): i for i, s in enumerate(main_steps)}
        exc_id_set = {str(s.get("id") or f"E{i}") for i, s in enumerate(exc_steps)}
        jump_edges: List[Tuple[str, str, str, bool]] = []
        down_edges: List[Tuple[str, str, str, bool]] = []
        adj_edges: List[Tuple[str, str, str, bool]] = []
        seen_e = set()

        for st in main_steps:
            sid = str(st.get("id") or "")
            targets: List[Tuple[str, str, bool]] = []
            for br in (st.get("branches") or []):
                if isinstance(br, dict) and br.get("to"):
                    targets.append((str(br["to"]), str(br.get("condition") or ""), bool(br.get("is_exception"))))
            for nxt in (st.get("next") or []):
                targets.append((str(nxt), "", False))
            for tid, cond, is_exc in targets:
                if (sid, tid) in seen_e:
                    continue
                seen_e.add((sid, tid))
                if tid in exc_id_set:
                    down_edges.append((sid, tid, cond, True))
                elif tid in main_idx_map and sid in main_idx_map:
                    diff = main_idx_map[tid] - main_idx_map[sid]
                    if diff == 1:
                        adj_edges.append((sid, tid, cond, is_exc))
                    elif diff != 0:
                        jump_edges.append((sid, tid, cond, is_exc))

        top_corridor = 34 + len(jump_edges) * 28
        row_y = top_cursor + 46 + top_corridor
        down_corridor = (34 + len(down_edges) * 24) if exc_steps else 0
        exc_h = 68 if exc_steps else 0
        exc_y = row_y + nh + down_corridor
        closure_lines = _wrap_lines(f"上下游联动闭环：{closure_note}", max_units=int((width - 104) / 6.2), max_lines=4) if closure_note else []
        closure_h = (16 + len(closure_lines) * 16) if closure_lines else 0

        block_h = (row_y - top_cursor) + nh + (down_corridor + exc_h if exc_steps else 0) + (closure_h + 24 if closure_lines else 0) + 22
        by = top_cursor
        top_cursor += block_h + block_gap

        body.append(
            f'<rect x="20" y="{by}" width="{width - 40}" height="{block_h}" rx="12" fill="#ffffff" stroke="#cbd5e1" filter="url(#card-shadow)"/>'
        )
        body.append(f'<text x="38" y="{by + 28}" fill="#0f172a" font-size="14" font-weight="700">{_esc(fname, 60)}</text>')

        # 排布主节点（水平居中分布）
        n_main = len(main_steps)
        row_total_w = n_main * nw + max(0, n_main - 1) * gap_x
        start_x = max(pad_x, (width - row_total_w) // 2)
        pos: Dict[str, Tuple[int, int, int, int, str]] = {}

        for idx, st in enumerate(main_steps):
            sid = str(st.get("id") or f"M{idx}")
            kind = str(st.get("kind") or ("start" if idx == 0 else ("end" if idx == n_main - 1 else "action")))
            sx = start_x + idx * (nw + gap_x)
            pos[sid] = (sx, row_y, nw, nh, kind)

        # 排布异常节点（均匀分布在第二行，对齐各自首个上游触发点并防重叠）
        exc_w = 216
        exc_gap = 28
        if exc_steps:
            exc_total_w = len(exc_steps) * exc_w + max(0, len(exc_steps) - 1) * exc_gap
            exc_start_x = max(pad_x, (width - exc_total_w) // 2)
            for e_idx, est in enumerate(exc_steps):
                eid = str(est.get("id") or f"E{e_idx}")
                ex = exc_start_x + e_idx * (exc_w + exc_gap)
                pos[eid] = (ex, exc_y, exc_w, exc_h, "exception")

        # 先画所有连线，再画节点与标签胶囊，保证视觉层次清晰、绝不遮挡节点文字
        edge_svg: List[str] = []
        pill_svg: List[str] = []

        # 1. 相邻主节点直线
        for sid, tid, cond, is_exc in adj_edges:
            sx, sy, sw, sh, _ = pos[sid]
            tx, ty, tw, th, _ = pos[tid]
            stroke = "#e11d48" if is_exc else "#2563eb"
            marker = "url(#arrow-rose)" if is_exc else "url(#arrow-blue)"
            dash = ' stroke-dasharray="4 3"' if is_exc else ""
            edge_svg.append(
                f'<line x1="{sx + sw}" y1="{sy + sh // 2}" x2="{tx - 2}" y2="{ty + th // 2}" stroke="{stroke}" stroke-width="1.6"{dash} marker-end="{marker}"/>'
            )
            if cond:
                pill_svg.append(_render_label_pill((sx + sw + tx) // 2, sy + sh // 2 - 18, cond, stroke))

        # 2. 跨节点跳线（走上方专用绕行走廊，彻底杜绝穿框遮字）
        for j_idx, (sid, tid, cond, is_exc) in enumerate(jump_edges):
            sx, sy, sw, sh, sk = pos[sid]
            tx, ty, tw, th, tk = pos[tid]
            stroke = "#e11d48" if is_exc else "#2563eb"
            marker = "url(#arrow-rose)" if is_exc else "url(#arrow-blue)"
            dash = ' stroke-dasharray="4 3"' if is_exc else ""
            x1 = sx + sw // 2
            x2 = tx + tw // 2
            y_start = sy - (8 if sk == "decision" else 0)
            y_end = ty - (8 if tk == "decision" else 2)
            corridor_y = row_y - 26 - j_idx * 26
            edge_svg.append(
                f'<path d="M {x1} {y_start} L {x1} {corridor_y} L {x2} {corridor_y} L {x2} {y_end}" '
                f'fill="none" stroke="{stroke}" stroke-width="1.5"{dash} marker-end="{marker}"/>'
            )
            if cond:
                pill_svg.append(_render_label_pill((x1 + x2) // 2, corridor_y, cond, stroke))

        # 3. 下行异常分支（每条线独占一个水平高度层，互不重叠）
        for d_idx, (sid, tid, cond, _is_exc) in enumerate(down_edges):
            sx, sy, sw, sh, sk = pos[sid]
            tx, ty, tw, th, _ = pos[tid]
            x1 = sx + sw // 2
            x2 = tx + tw // 2 + ((d_idx % 3) - 1) * 18
            y_start = sy + sh + (8 if sk == "decision" else 0)
            lane_y = row_y + nh + 22 + d_idx * 22
            edge_svg.append(
                f'<path d="M {x1} {y_start} L {x1} {lane_y} L {x2} {lane_y} L {x2} {ty - 2}" '
                f'fill="none" stroke="#e11d48" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#arrow-rose)"/>'
            )
            if cond:
                pill_svg.append(_render_label_pill((x1 + x2) // 2, lane_y, cond, "#e11d48"))

        # 兜底：若主链路未显式连线，按顺序连接相邻主节点
        if not adj_edges and not jump_edges and len(main_steps) > 1:
            for idx in range(len(main_steps) - 1):
                s1 = str(main_steps[idx].get("id") or f"M{idx}")
                s2 = str(main_steps[idx + 1].get("id") or f"M{idx + 1}")
                x1, y1, w1, h1, _ = pos[s1]
                x2, y2, w2, h2, _ = pos[s2]
                edge_svg.append(
                    f'<line x1="{x1 + w1}" y1="{y1 + h1 // 2}" x2="{x2 - 2}" y2="{y2 + h2 // 2}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>'
                )

        body.extend(edge_svg)

        # 绘制主节点（多行自动折行，绝不截断、绝不冲出菱形）
        for idx, st in enumerate(main_steps):
            sid = str(st.get("id") or f"M{idx}")
            sx, sy, sw, sh, kind = pos[sid]
            cx, cy = sx + sw // 2, sy + sh // 2
            lbl_raw = str(st.get("label") or sid)
            if kind == "decision":
                pts = f"{cx},{sy - 10} {sx + sw},{cy} {cx},{sy + sh + 10} {sx},{cy}"
                body.append(f'<polygon points="{pts}" fill="#fffbeb" stroke="#d97706" stroke-width="1.6" filter="url(#card-shadow)"/>')
                lines = _wrap_lines(lbl_raw, max_units=18, max_lines=4)
                body.append(_render_multiline_text(cx, cy, lines, fill="#92400e", font_size=10.5, font_weight="700", line_height=13))
            elif kind == "start":
                body.append(f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="34" fill="#eff6ff" stroke="#2563eb" stroke-width="1.7"/>')
                lines = _wrap_lines(lbl_raw, max_units=22, max_lines=4)
                body.append(_render_multiline_text(cx, cy, lines, fill="#1e40af", font_size=11, font_weight="700", line_height=14))
            elif kind == "end":
                body.append(f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="34" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.7"/>')
                lines = _wrap_lines(lbl_raw, max_units=22, max_lines=4)
                body.append(_render_multiline_text(cx, cy, lines, fill="#166534", font_size=11, font_weight="700", line_height=14))
            elif kind == "handoff":
                body.append(f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="10" fill="#f5f3ff" stroke="#7c3aed" stroke-width="1.6" filter="url(#card-shadow)"/>')
                lines = _wrap_lines(lbl_raw, max_units=24, max_lines=4)
                body.append(_render_multiline_text(cx, cy, lines, fill="#5b21b6", font_size=11, font_weight="600", line_height=14))
            else:
                body.append(f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="10" fill="#ffffff" stroke="#3b82f6" stroke-width="1.5" filter="url(#card-shadow)"/>')
                lines = _wrap_lines(lbl_raw, max_units=24, max_lines=4)
                body.append(_render_multiline_text(cx, cy, lines, fill="#0f172a", font_size=11, font_weight="600", line_height=14))

        # 绘制异常节点（多行自动折行）
        for e_idx, est in enumerate(exc_steps):
            eid = str(est.get("id") or f"E{e_idx}")
            ex, ey, ew, eh, _ = pos[eid]
            body.append(
                f'<rect x="{ex}" y="{ey}" width="{ew}" height="{eh}" rx="10" fill="#fff1f2" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 2"/>'
            )
            elines = _wrap_lines(est.get("label") or eid, max_units=28, max_lines=4)
            body.append(_render_multiline_text(ex + ew // 2, ey + eh // 2, elines, fill="#be123c", font_size=11, font_weight="600", line_height=14))

        body.extend(pill_svg)

        if closure_lines:
            cy_bar = by + block_h - closure_h - 14
            body.append(f'<rect x="36" y="{cy_bar}" width="{width - 72}" height="{closure_h}" rx="8" fill="#f0fdf4" stroke="#bbf7d0"/>')
            body.append(
                _render_multiline_text(
                    48,
                    cy_bar + closure_h // 2,
                    closure_lines,
                    fill="#166534",
                    font_size=11,
                    font_weight="600",
                    anchor="start",
                    line_height=16,
                )
            )

    height = max(340, top_cursor + 12)
    return _svg_wrap(width, height, "核心业务闭环流程图", "呈现核心业务主链路、条件判断分支、异常拦截回流与下游联动承接闭环", body)


def _render_diag01_tree(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    title = str(meta.get("title") or "业务系统")
    ledger = [g for g in (spec.get("page_ledger") or []) if isinstance(g, dict)]
    groups: List[Tuple[str, List[str]]] = []
    if ledger:
        for grp in ledger[:12]:
            l1 = str(grp.get("l1") or "核心模块")
            l2 = str(grp.get("l2") or "")
            label = f"{l1} · {l2}" if l2 and l2 != l1 else l1
            pages = [str(pg.get("name") or pg.get("id") or "页面") for pg in (grp.get("pages") or []) if isinstance(pg, dict)]
            groups.append((label, pages[:8] or ["核心页面"]))
    else:
        by_role: Dict[str, List[str]] = {}
        for uc in (spec.get("use_cases") or []):
            if isinstance(uc, dict):
                k = str(uc.get("terminal") or uc.get("role") or "核心功能")
                by_role.setdefault(k, []).append(str(uc.get("title") or uc.get("id")))
        for k, vals in list(by_role.items())[:8]:
            groups.append((k, vals[:8]))
    if not groups:
        groups = [("核心业务域", ["首页概览", "业务办理", "统计报表"])]

    cols = min(4, max(2, len(groups)))
    rows_cnt = (len(groups) + cols - 1) // cols
    card_w, gap_x, pad_x = 250, 20, 28
    width = max(900, pad_x * 2 + cols * card_w + (cols - 1) * gap_x)
    max_items = max(len(ps) for _, ps in groups)
    card_h = 54 + max_items * 30
    gap_y = 22
    root_y = 82
    grid_top = 158
    height = grid_top + rows_cnt * card_h + (rows_cnt - 1) * gap_y + 34

    body: List[str] = []
    rx = width // 2 - 160
    body.append(f'<rect x="{rx}" y="{root_y}" width="320" height="44" rx="10" fill="#1d4ed8" filter="url(#card-shadow)"/>')
    body.append(
        f'<text x="{width // 2}" y="{root_y + 27}" text-anchor="middle" fill="#ffffff" font-size="14" font-weight="700">{_esc(title, 26)}</text>'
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
        body.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="34" rx="10" fill="{palette[ci]}"/>')
        body.append(f'<rect x="{x}" y="{y + 24}" width="{card_w}" height="10" fill="{palette[ci]}"/>')
        body.append(f'<text x="{x + 12}" y="{y + 22}" fill="{titles_c[ci]}" font-size="12" font-weight="700">{_esc(gname, 20)}</text>')
        for p_idx, pname in enumerate(pages):
            py = y + 46 + p_idx * 30
            body.append(f'<rect x="{x + 12}" y="{py}" width="{card_w - 24}" height="24" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
            body.append(f'<text x="{x + 20}" y="{py + 16}" fill="#334155" font-size="11">{_esc(pname, 20)}</text>')

    return _svg_wrap(width, height, "业务功能树与页面总账", "按业务域梳理全部一级模块与功能页面结构", body)


def _render_diag02_swimlane(spec: Dict[str, Any]) -> str:
    """跨角色职责与业务泳道图（多行卡片无截断、不给并列功能乱连假箭头）。"""
    roles_all = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
    role_names = {str(r.get("id")): str(r.get("name") or r.get("id")) for r in roles_all if r.get("id")}
    ucs_all = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
    lanes: Dict[str, List[str]] = {}
    for uc in ucs_all[:20]:
        rid = str(uc.get("role") or "系统")
        rlabel = role_names.get(rid, rid)
        lanes.setdefault(rlabel, []).append(str(uc.get("title") or uc.get("id")))
    if not lanes:
        lanes = {"业务操作人": ["发起业务申请", "提交审批"], "审批/复核人": ["校验规则并审批", "确认生效"]}

    lane_list = list(lanes.items())[:6]
    max_per_row = 4
    max_cols = min(max_per_row, max(len(v) for _, v in lane_list))
    node_w, node_h, gap_x, gap_y = 218, 54, 18, 14
    lane_label_w = 156
    width = max(1080, lane_label_w + 64 + max_cols * node_w + max(0, max_cols - 1) * gap_x)
    top_y = 78

    body: List[str] = []
    lane_bgs = ["#f8fafc", "#ffffff"]
    cur_y = top_y

    for l_idx, (rlabel, titles) in enumerate(lane_list):
        rows_in_lane = max(1, (len(titles) + max_per_row - 1) // max_per_row)
        lane_h = 22 + rows_in_lane * node_h + (rows_in_lane - 1) * gap_y + 22
        ly = cur_y
        cur_y += lane_h

        body.append(
            f'<rect x="20" y="{ly}" width="{width - 40}" height="{lane_h}" fill="{lane_bgs[l_idx % 2]}" stroke="#cbd5e1" stroke-width="1"/>'
        )
        body.append(f'<rect x="20" y="{ly}" width="{lane_label_w}" height="{lane_h}" fill="#eff6ff" stroke="#cbd5e1"/>')
        r_lines = _wrap_lines(rlabel, max_units=16, max_lines=3)
        body.append(_render_multiline_text(20 + lane_label_w // 2, ly + lane_h // 2, r_lines, fill="#1e3a8a", font_size=12, font_weight="700", line_height=16))

        for n_idx, t in enumerate(titles):
            r_sub = n_idx // max_per_row
            c_sub = n_idx % max_per_row
            nx = 20 + lane_label_w + 20 + c_sub * (node_w + gap_x)
            ny = ly + 22 + r_sub * (node_h + gap_y)
            body.append(
                f'<rect x="{nx}" y="{ny}" width="{node_w}" height="{node_h}" rx="9" fill="#ffffff" stroke="#3b82f6" stroke-width="1.3" filter="url(#card-shadow)"/>'
            )
            t_lines = _wrap_lines(t, max_units=28, max_lines=2)
            body.append(_render_multiline_text(nx + node_w // 2, ny + node_h // 2, t_lines, fill="#0f172a", font_size=11.5, font_weight="600", line_height=15))

    rev_evts = [e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("direction") == "reverse"]
    rev_txt = "、".join(str(e.get("name") or "") for e in rev_evts[:6] if e.get("name")) or "审批驳回、撤回取消、超时释放与逆向冲正"
    rev_lines = _wrap_lines(f"逆向与异常兜底闭环：{rev_txt}", max_units=int((width - 80) / 6.4), max_lines=3)
    rev_h = 18 + len(rev_lines) * 16
    ry = cur_y + 14
    height = ry + rev_h + 18
    body.append(f'<rect x="20" y="{ry}" width="{width - 40}" height="{rev_h}" rx="8" fill="#fff1f2" stroke="#fda4af"/>')
    body.append(_render_multiline_text(36, ry + rev_h // 2, rev_lines, fill="#be123c", font_size=11.5, font_weight="600", anchor="start", line_height=16))
    return _svg_wrap(width, height, "跨角色职责与业务泳道图", "按岗位职责分泳道呈现核心能力分工与逆向兜底闭环（先后流转详见 DIAG-00 核心业务流程图）", body)


def _render_diag03_sequence(spec: Dict[str, Any]) -> str:
    """核心业务交互时序图（修复角色列错位 + 多行标签无截断）。"""
    roles_all = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
    primary_actor = str(roles_all[0].get("name") or "业务操作人") if roles_all else "业务操作人"
    deps = [d for d in ((spec.get("meta") or {}).get("dependencies") or []) if isinstance(d, dict)]
    ext_actor = ""
    if deps:
        raw_ext = str(deps[0].get("item") or "")
        ext_actor = re.split(r"[（(+]", raw_ext)[0].strip() or raw_ext
    if not ext_actor and len(roles_all) >= 2:
        ext_actor = str(roles_all[1].get("name") or "")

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
        u_title = _clean_text(u0.get("title") or "核心操作")
        post_raw = _clean_text((u0.get("postconditions") or ["更新业务状态并记账"])[0])
        # 清洗偶发的技术赋值片段，保持中文产品化可读性
        post_txt = re.sub(r"\b[a-z_]+=[a-z0-9_]+\b", "", post_raw).strip(" ，；且") or "更新业务状态并落库"
        next_txt = _clean_text(u0.get("downstream_effect") or u0.get("next_step") or "刷新页面并展示最新结果")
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
        steps.append((svc_idx, db_idx, f"异常补偿：{_clean_text(rev_evts[0].get('name') or '逆向回滚与冲正')}", False))

    col_w = 218
    width = max(1060, 60 + len(actors) * col_w)
    top_y = 84
    row_h = 58
    height = top_y + 72 + len(steps) * row_h + 40
    xs = [30 + col_w // 2 + i * col_w for i in range(len(actors))]

    body: List[str] = []
    for i, act in enumerate(actors):
        x = xs[i]
        body.append(f'<rect x="{x - 86}" y="{top_y}" width="172" height="44" rx="8" fill="#1e293b" filter="url(#card-shadow)"/>')
        a_lines = _wrap_lines(act, max_units=22, max_lines=2)
        body.append(_render_multiline_text(x, top_y + 22, a_lines, fill="#ffffff", font_size=11.5, font_weight="600", line_height=14))
        body.append(
            f'<line x1="{x}" y1="{top_y + 44}" x2="{x}" y2="{height - 22}" stroke="#cbd5e1" stroke-width="1.5" stroke-dasharray="5 4"/>'
        )

    for s_idx, (src_i, dst_i, label, is_ret) in enumerate(steps):
        y = top_y + 84 + s_idx * row_h
        x1, x2 = xs[src_i], xs[dst_i]
        is_rev = label.startswith("异常")
        color = "#e11d48" if is_rev else ("#64748b" if is_ret else "#2563eb")
        marker = "url(#arrow-rose)" if is_rev else ("url(#arrow-slate)" if is_ret else "url(#arrow-blue)")
        dash = ' stroke-dasharray="5 3"' if is_ret or is_rev else ""
        body.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="1.8"{dash} marker-end="{marker}"/>')
        mid_x = (x1 + x2) // 2
        s_lines = _wrap_lines(label, max_units=34, max_lines=2)
        box_h = 12 + len(s_lines) * 14
        box_w = min(280, max(160, max(sum(_char_units(c) for c in ln) for ln in s_lines) * 6 + 22))
        body.append(f'<rect x="{mid_x - box_w // 2}" y="{y - box_h - 4}" width="{box_w}" height="{box_h}" rx="5" fill="#ffffff" fill-opacity="0.95"/>')
        body.append(_render_multiline_text(mid_x, y - box_h // 2 - 4, s_lines, fill=color, font_size=11, font_weight="600", line_height=14))

    return _svg_wrap(width, height, "核心业务交互时序图", "呈现用户操作、业务校验、数据落库、外部协同与异常补偿的时间顺序", body)


def _render_diag04_arch(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    systems = [s for s in (meta.get("systems") or []) if isinstance(s, dict)]
    sys_names = [str(s.get("name") or "业务工作台") for s in systems[:4]] or ["管理后台（PC端）", "移动工作台（H5/小程序）"]
    ents = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
    ent_names = [str(e.get("name") or e.get("id")) for e in ents[:4]] or ["核心业务单据", "操作审计账本"]
    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    deps = [d for d in (meta.get("dependencies") or []) if isinstance(d, dict)]
    ext_names = [str(d.get("item") or "外部协同系统") for d in deps[:4]] or ["消息通知与外部渠道"]

    cw, gx, sx = 232, 26, 26
    width = sx * 2 + 4 * cw + 3 * gx
    cols = [
        ("多端用户入口", "#eff6ff", "#93c5fd", "#1e40af", sys_names),
        ("核心业务服务层", "#f0fdf4", "#86efac", "#166534", ["角色权限与数据范围校验", "状态流转与防重提交控制", "业务规则计算与审批引擎"]),
        ("数据存储与异步协同", "#fefce8", "#fde047", "#854d0e", ent_names + (["异步消息与超时补偿队列"] if events else [])),
        ("外部依赖与协同系统", "#fdf4ff", "#e879f9", "#86198f", ext_names),
    ]
    item_h = 58
    max_items = max(len(c[4][:5]) for c in cols)
    ch = 62 + max_items * (item_h + 10) + 12
    height = 88 + ch + 28
    body: List[str] = []

    for idx, (ctitle, bg, bd, tc, items) in enumerate(cols):
        x = sx + idx * (cw + gx)
        y = 88
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="12" fill="#ffffff" stroke="{bd}" stroke-width="1.5" filter="url(#card-shadow)"/>')
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="38" rx="12" fill="{bg}"/>')
        body.append(f'<rect x="{x}" y="{y + 26}" width="{cw}" height="12" fill="{bg}"/>')
        body.append(f'<text x="{x + cw // 2}" y="{y + 24}" text-anchor="middle" fill="{tc}" font-size="13" font-weight="700">{_esc(ctitle, 16)}</text>')
        for i_idx, item in enumerate(items[:5]):
            iy = y + 52 + i_idx * (item_h + 10)
            body.append(f'<rect x="{x + 12}" y="{iy}" width="{cw - 24}" height="{item_h}" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>')
            ilines = _wrap_lines(item, max_units=28, max_lines=3)
            body.append(_render_multiline_text(x + cw // 2, iy + item_h // 2, ilines, fill="#334155", font_size=11, font_weight="500", line_height=14))
        if idx < len(cols) - 1:
            ax1 = x + cw
            ax2 = ax1 + gx - 2
            body.append(f'<line x1="{ax1}" y1="{y + ch // 2}" x2="{ax2}" y2="{y + ch // 2}" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow-blue)"/>')

    return _svg_wrap(width, height, "系统边界与数据流架构图", "明确多端入口、核心业务服务、数据存储、异步补偿与外部系统边界", body)


def _render_diag05_er(spec: Dict[str, Any]) -> str:
    """核心业务实体与主子表关系图（提取简短字段业务名，彻底避免 20+ 处长句截断）。"""
    entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict)][:8]
    if not entities:
        entities = [{"name": "核心业务单据", "fields": [{"description": "单据编号", "required": True}, {"description": "当前状态", "required": True}]}]

    cols = min(4, max(2, len(entities)))
    rows_cnt = (len(entities) + cols - 1) // cols
    cw, gx, gy, px = 252, 20, 22, 24
    width = max(1060, px * 2 + cols * cw + (cols - 1) * gx)
    ch = 204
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
        body.append(f'<text x="{x + 12}" y="{y + 22}" fill="#ffffff" font-size="12.5" font-weight="700">{_esc(ename, 18)}</text>')
        fields = [f for f in (ent.get("fields") or []) if isinstance(f, dict)][:6]
        for f_idx, fld in enumerate(fields):
            fy = y + 54 + f_idx * 24
            raw_desc = str(fld.get("label") or fld.get("description") or fld.get("name") or "字段")
            # 优先取括号/冒号/逗号前的简短字段业务名，避免长注释把 ER 卡片撑爆截断
            short_desc = re.split(r"[（(：:，,；;]", raw_desc)[0].strip() or raw_desc
            req_tag = "必填" if fld.get("required") else "选填"
            tag_bg = "#fee2e2" if fld.get("required") else "#f1f5f9"
            tag_c = "#b91c1c" if fld.get("required") else "#64748b"
            body.append(f'<text x="{x + 12}" y="{fy}" fill="#334155" font-size="11">{_esc(short_desc, 16)}</text>')
            body.append(f'<rect x="{x + cw - 44}" y="{fy - 11}" width="32" height="16" rx="4" fill="{tag_bg}"/>')
            body.append(f'<text x="{x + cw - 28}" y="{fy + 0.5}" text-anchor="middle" fill="{tag_c}" font-size="9.5">{req_tag}</text>')

    return _svg_wrap(width, height, "核心业务实体与主子表关系图（ER）", "以中文业务口径呈现核心业务对象、主子表归属及关键必填属性", body)


def _render_diag06_statemachine(spec: Dict[str, Any]) -> str:
    """核心实体状态机与正逆流转图（加宽状态胶囊 + 多行折行 + 标签白底衬底）。"""
    sms = [s for s in (spec.get("state_machines") or []) if isinstance(s, dict)][:3]
    if not sms:
        sms = [{"name": "业务单据生命周期", "states": [{"id": "草稿", "label": "草稿"}, {"id": "处理中", "label": "处理中"}, {"id": "已完成", "label": "已完成"}], "transitions": [{"from": "草稿", "to": "处理中", "trigger": "提交"}, {"from": "处理中", "to": "已完成", "trigger": "审核通过"}]}]

    block_h = 236
    width = 1080
    height = 84 + len(sms) * (block_h + 18) + 20
    body: List[str] = []

    for s_idx, sm in enumerate(sms):
        by = 80 + s_idx * (block_h + 18)
        sm_name = str(sm.get("name") or sm.get("id") or "核心状态机")
        body.append(f'<rect x="20" y="{by}" width="{width - 40}" height="{block_h}" rx="12" fill="#ffffff" stroke="#cbd5e1" filter="url(#card-shadow)"/>')
        body.append(f'<text x="36" y="{by + 28}" fill="#0f172a" font-size="13.5" font-weight="700">{_esc(sm_name, 46)}</text>')

        states = [st for st in (sm.get("states") or []) if isinstance(st, dict)][:6]
        if not states:
            continue
        lbl_map = {str(st.get("id")): str(st.get("label") or st.get("id")) for st in states}
        nw, nh = 168, 66
        gap = max(36, (width - 112 - len(states) * nw) // max(1, len(states) - 1)) if len(states) > 1 else 36
        if len(states) * nw + (len(states) - 1) * gap > width - 112:
            nw = max(136, (width - 112 - (len(states) - 1) * 24) // len(states))
            gap = 24
        row_total = len(states) * nw + max(0, len(states) - 1) * gap
        start_x = (width - row_total) // 2

        pos: Dict[str, Tuple[int, int]] = {}
        sy = by + 76
        for idx, st in enumerate(states):
            sid = str(st.get("id"))
            sx = start_x + idx * (nw + gap)
            pos[sid] = (sx, sy)
            stype = str(st.get("type") or "")
            fill = "#eff6ff" if stype == "initial" else ("#f0fdf4" if stype == "terminal" else "#ffffff")
            stroke = "#2563eb" if stype == "initial" else ("#16a34a" if stype == "terminal" else "#64748b")
            body.append(f'<rect x="{sx}" y="{sy}" width="{nw}" height="{nh}" rx="30" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
            st_lines = _wrap_lines(lbl_map[sid], max_units=20, max_lines=3)
            body.append(_render_multiline_text(sx + nw // 2, sy + nh // 2, st_lines, fill="#0f172a", font_size=10.5, font_weight="600", line_height=14))

        rev_y_offset = 0
        fwd_jump_offset = 0
        for tr in (sm.get("transitions") or [])[:12]:
            if not isinstance(tr, dict):
                continue
            fr, to = str(tr.get("from") or ""), str(tr.get("to") or "")
            if fr not in pos or to not in pos or fr == to:
                continue
            x1, y1 = pos[fr]
            x2, y2 = pos[to]
            trig_short = re.split(r"[（(，,；;]", str(tr.get("trigger") or "流转"))[0].strip()
            trig = _clean_text(trig_short or tr.get("trigger") or "流转")
            if x2 > x1:
                if x2 - (x1 + nw) <= gap + 8:
                    body.append(f'<line x1="{x1 + nw}" y1="{y1 + nh // 2}" x2="{x2 - 2}" y2="{y2 + nh // 2}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>')
                    body.append(_render_label_pill((x1 + nw + x2) // 2, y1 + nh // 2 - 18, trig, "#2563eb"))
                else:
                    arc_y = sy - 22 - fwd_jump_offset * 22
                    fwd_jump_offset += 1
                    body.append(
                        f'<path d="M {x1 + nw // 2} {y1} L {x1 + nw // 2} {arc_y} L {x2 + nw // 2} {arc_y} L {x2 + nw // 2} {y2 - 2}" '
                        f'fill="none" stroke="#2563eb" stroke-width="1.5" marker-end="url(#arrow-blue)"/>'
                    )
                    body.append(_render_label_pill((x1 + x2 + nw) // 2, arc_y, trig, "#2563eb"))
            else:
                arc_y = sy + nh + 28 + rev_y_offset * 24
                rev_y_offset += 1
                body.append(
                    f'<path d="M {x1 + nw // 2} {y1 + nh} L {x1 + nw // 2} {arc_y} L {x2 + nw // 2} {arc_y} L {x2 + nw // 2} {y2 + nh + 2}" '
                    f'fill="none" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#arrow-rose)"/>'
                )
                body.append(_render_label_pill((x1 + x2 + nw) // 2, arc_y, trig, "#e11d48"))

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


def _spec_fingerprint(spec: Dict[str, Any]) -> str:
    raw = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ensure_svg_diagrams(
    spec: Dict[str, Any],
    diagrams_dir: Path,
    preserve_custom_svg: bool = False,
) -> Dict[str, str]:
    """
    确保 diagrams_dir 中存在 7 类纯 .svg 矢量图：
    1. 默认按最新 spec 覆盖重生成内置 DIAG-00 ~ DIAG-06（写 pm-os-spec-sha 指纹注释）；
    2. preserve_custom_svg=True 时仅保留无内置指纹的手工 diagram-design 产物；
    3. 若已有 diagram-design 生成的 *.html，可在保留模式下提取内联 <svg> 另存为同名 .svg。
    返回 { "DIAG-00": "filename.svg", ... }。
    """
    diagrams_dir.mkdir(parents=True, exist_ok=True)
    result: Dict[str, str] = {}
    spec_sha = _spec_fingerprint(spec)

    for hf in sorted(diagrams_dir.glob("*.html")):
        raw = hf.read_text(encoding="utf-8", errors="ignore")
        m_svg = re.search(r"(<svg\b[\s\S]*?</svg>)", raw, flags=re.IGNORECASE)
        if not m_svg:
            continue
        svg_txt = m_svg.group(1)
        if "xmlns=" not in svg_txt[:160]:
            svg_txt = re.sub(r"<svg\b", f"<svg {SVG_NS}", svg_txt, count=1, flags=re.IGNORECASE)
        svg_file = hf.with_suffix(".svg")
        if preserve_custom_svg and not svg_file.exists():
            svg_file.write_text(svg_txt, encoding="utf-8")

    existing_svgs = sorted(diagrams_dir.glob("*.svg"))
    for diag_id, default_name, _title, renderer in DIAGRAM_SPECS:
        matches = [p for p in existing_svgs if diag_id in p.name.upper()]
        default_path = diagrams_dir / default_name

        def _is_builtin_svg(p: Path) -> bool:
            try:
                return "pm-os-spec-sha:" in p.read_text(encoding="utf-8", errors="ignore")[:4096]
            except Exception:
                return False

        custom_matches = [p for p in matches if not _is_builtin_svg(p)]
        if preserve_custom_svg and custom_matches:
            kept = custom_matches[0]
            result[diag_id] = kept.name
            for dup in matches:
                if dup != kept and _is_builtin_svg(dup):
                    dup.unlink()
            continue

        if default_path in matches:
            out_file = default_path
        else:
            builtin_matches = [p for p in matches if _is_builtin_svg(p)]
            out_file = builtin_matches[0] if builtin_matches else default_path

        svg_body = renderer(spec)
        out_file.write_text(f"<!-- pm-os-spec-sha: {spec_sha} -->\n{svg_body}", encoding="utf-8")
        result[diag_id] = out_file.name
        # 清理同名 DIAG 的多余旧内置副本，避免画廊重复；不误删手工无指纹 SVG（除非与 out_file 同名）
        for dup in matches:
            if dup == out_file:
                continue
            if _is_builtin_svg(dup):
                dup.unlink()

    return result
