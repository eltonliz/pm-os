#!/usr/bin/env python3
"""
PM-OS 零依赖确定性矢量图（SVG）生成器与场景化图谱引擎
采用「动态业务场景跨角色泳道图（主体，不设固定数量）+ 按需工程结构与数据图（辅助，去伪存真）」架构：
- 为每个真实业务场景（business_flows / overview_flow）生成带角色泳道、多路判断菱形、
  正交无穿框连线、异常回流走廊与反向阻断提示的独立 SVG；
- 为功能树、真实交易时序、系统边界、全量实体 ER 关系（含 1:N/1:1 外键连线）与状态机提供高质量矢量图；
- 保持 DIAG-00 ~ DIAG-06 兼容契约（ensure_svg_diagrams），同时提供 build_diagram_catalog / ensure_all_diagrams。
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Set, Tuple


SVG_NS = 'xmlns="http://www.w3.org/2000/svg"'
FONT_FAMILY = "PingFang SC, Microsoft YaHei, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"


def _clean_text(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def _char_units(ch: str) -> int:
    return 2 if ord(ch) > 127 else 1


def _text_units(text: str) -> int:
    return sum(_char_units(c) for c in text)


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


def _safe_filename_part(raw: str, fallback: str = "flow") -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "", _clean_text(raw))
    return (s[:28] or fallback).strip("-_")


def _render_multiline_text(
    x: float,
    cy: float,
    lines: List[str],
    fill: str = "#0f172a",
    font_size: float = 11,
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
        f'<text x="{x:.1f}" y="{start_y:.1f}" text-anchor="{anchor}" fill="{fill}" font-size="{font_size}" font-weight="{font_weight}">'
    ]
    for i, ln in enumerate(lines):
        if i == 0:
            parts.append(f'<tspan x="{x:.1f}" dy="0">{html.escape(ln)}</tspan>')
        else:
            parts.append(f'<tspan x="{x:.1f}" dy="{line_height}">{html.escape(ln)}</tspan>')
    parts.append("</text>")
    return "".join(parts)


def _render_label_pill(cx: float, cy: float, text: str, stroke: str, fill: str = "#ffffff") -> str:
    """带纯白圆角衬底的连线标签，彻底防止连线或边框遮挡文字。"""
    clean = _clean_text(text)
    if not clean:
        return ""
    if len(clean) > 18:
        clean = clean[:17] + "…"
    units = _text_units(clean)
    pw = max(44, int(units * 5.6) + 14)
    ph = 18
    return (
        f'<rect x="{cx - pw / 2:.1f}" y="{cy - ph / 2:.1f}" width="{pw}" height="{ph}" rx="9" '
        f'fill="{fill}" fill-opacity="0.97" stroke="{stroke}" stroke-opacity="0.45" stroke-width="1"/>'
        f'<text x="{cx:.1f}" y="{cy + 3.5:.1f}" text-anchor="middle" fill="{stroke}" font-size="10" font-weight="600">{html.escape(clean)}</text>'
    )


def _svg_wrap(width: int, height: int, title: str, subtitle: str, body: List[str]) -> str:
    header = [
        f'<svg {SVG_NS} viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'style="max-width:100%;height:auto;background:#ffffff;border-radius:12px;font-family:{FONT_FAMILY};">',
        "<defs>",
        '  <marker id="arrow-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#2563eb"/></marker>',
        '  <marker id="arrow-indigo" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#4f46e5"/></marker>',
        '  <marker id="arrow-slate" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b"/></marker>',
        '  <marker id="arrow-rose" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#e11d48"/></marker>',
        '  <marker id="arrow-emerald" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#16a34a"/></marker>',
        '  <filter id="card-shadow" x="-5%" y="-5%" width="110%" height="115%">'
        '<feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.06"/></filter>',
        "</defs>",
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>',
        f'<rect x="0" y="0" width="{width}" height="60" rx="12" fill="#0f172a"/>',
        f'<rect x="0" y="48" width="{width}" height="12" fill="#0f172a"/>',
        f'<text x="24" y="29" fill="#ffffff" font-size="16" font-weight="700">{_esc(title, 64)}</text>',
        f'<text x="24" y="48" fill="#94a3b8" font-size="11">{_esc(subtitle, 110)}</text>',
    ]
    return "\n".join(header + body + ["</svg>\n"])


def _build_page_name_map(spec: Dict[str, Any]) -> Dict[str, str]:
    pmap: Dict[str, str] = {}
    for grp in spec.get("page_ledger") or []:
        if not isinstance(grp, dict):
            continue
        for pg in grp.get("pages") or []:
            if isinstance(pg, dict) and pg.get("id"):
                pmap[str(pg["id"])] = str(pg.get("name") or pg["id"])
    return pmap


def _build_role_name_map(spec: Dict[str, Any]) -> Dict[str, str]:
    rmap: Dict[str, str] = {}
    for r in spec.get("roles") or []:
        if isinstance(r, dict) and r.get("id"):
            rmap[str(r["id"])] = str(r.get("name") or r["id"])
    return rmap


def _is_enum_blob(text: str) -> bool:
    """判断说明文本是否为 '/' 分隔的纯枚举串（不适合直接当 ER 字段中文名）。"""
    t = _clean_text(text)
    return t.count("/") >= 2 and len(t) <= 60


def _human_field_label(fld: Dict[str, Any]) -> str:
    """提取适合在 ER 图上展示的简短中文业务字段名。"""
    lbl = _clean_text(fld.get("label") or "")
    if lbl:
        return lbl
    raw_desc = _clean_text(fld.get("description") or "")
    short = re.split(r"[（(：:，,；;]", raw_desc)[0].strip() if raw_desc else ""
    if short and not _is_enum_blob(short):
        return short
    # 兜底：基于常见英文后缀映射，避免把枚举值当字段名
    fn = str(fld.get("name") or "字段").lower()
    if fn == "status":
        return "当前状态"
    if fn == "stage":
        return "当前阶段"
    if fn == "priority":
        return "优先级"
    if fn == "category":
        return "类别"
    if fn == "type":
        return "类型"
    if fn.endswith("_id"):
        return f"关联 {fn[:-3]}"
    return str(fld.get("name") or "字段")


# ============================================================
# 核心引擎：真实跨角色泳道流程图（正交连线 + 异常回流走廊）
# ============================================================

def _extract_flow_edges(steps: List[Dict[str, Any]]) -> List[Tuple[str, str, str, bool, bool]]:
    """
    提取流程边列表：(src_id, dst_id, cond_label, is_exception_edge, is_explicit_return)。
    同时解析 branches[].to、next[] 和异常节点的 return_to。
    """
    step_map = {str(s.get("id")): s for s in steps if s.get("id")}
    edges: List[Tuple[str, str, str, bool, bool]] = []
    seen: Set[Tuple[str, str, str]] = set()

    def _add(src: str, dst: str, cond: str, is_exc: bool, is_ret: bool) -> None:
        if not src or not dst or src not in step_map or dst not in step_map or src == dst:
            return
        k = (src, dst, cond)
        if k in seen:
            return
        seen.add(k)
        edges.append((src, dst, _clean_text(cond), is_exc, is_ret))

    for st in steps:
        sid = str(st.get("id") or "")
        if not sid:
            continue
        skind = str(st.get("kind") or "action")
        for br in st.get("branches") or []:
            if isinstance(br, dict) and br.get("to"):
                is_exc = bool(br.get("is_exception")) or str(step_map.get(str(br["to"]), {}).get("kind") or "") == "exception"
                is_ret = bool(br.get("is_return")) or skind == "exception"
                _add(sid, str(br["to"]), str(br.get("condition") or ""), is_exc, is_ret)
        for nxt in st.get("next") or []:
            if not nxt:
                continue
            tid = str(nxt)
            tkind = str(step_map.get(tid, {}).get("kind") or "")
            is_exc = tkind == "exception" or skind == "exception"
            is_ret = skind == "exception" and tkind != "exception"
            _add(sid, tid, str(st.get("next_label") or ""), is_exc, is_ret)
        ret_to = st.get("return_to")
        if ret_to:
            for rt in ([ret_to] if isinstance(ret_to, str) else list(ret_to)):
                _add(sid, str(rt), str(st.get("return_label") or "修改后重提"), True, True)
    return edges


def _compute_swimlane_columns(
    steps: List[Dict[str, Any]],
    edges: List[Tuple[str, str, str, bool, bool]],
) -> Tuple[Dict[str, int], Set[Tuple[str, str, str]]]:
    """
    为泳道节点计算从左到右的拓扑列号 col[id]，并识别需要走底部回流走廊的回流边集合。
    """
    order_idx = {str(st["id"]): idx for idx, st in enumerate(steps) if st.get("id")}
    ids = [str(st["id"]) for st in steps if st.get("id")]
    step_map = {str(st["id"]): st for st in steps if st.get("id")}

    # 先按显式顺序和 is_ret 判定初版前向/回流边
    fwd_edges: List[Tuple[str, str]] = []
    return_keys: Set[Tuple[str, str, str]] = set()
    for src, dst, cond, _is_exc, is_ret in edges:
        if is_ret:
            return_keys.add((src, dst, cond))
            continue
        # 若显式声明在节点之后的回边且不是 exception 分支，则检查是否形成环
        fwd_edges.append((src, dst))

    # 简单环检测：按输入 order_idx 做 DFS 找回边
    adj_all: Dict[str, List[Tuple[str, str, str]]] = {i: [] for i in ids}
    for src, dst, cond, _is_exc, is_ret in edges:
        if not is_ret:
            adj_all[src].append((dst, cond, src))

    color: Dict[str, int] = {i: 0 for i in ids}  # 0=white,1=gray,2=black

    def _dfs(u: str) -> None:
        color[u] = 1
        for v, cond, s in adj_all.get(u, []):
            if color[v] == 1:
                return_keys.add((s, v, cond))
            elif color[v] == 0:
                _dfs(v)
        color[u] = 2

    for i in ids:
        if color[i] == 0:
            _dfs(i)

    # 若节点显式指定 col，则优先使用
    has_explicit_col = any(isinstance(st.get("col"), int) for st in steps)
    col: Dict[str, int] = {}
    if has_explicit_col:
        for idx, st in enumerate(steps):
            sid = str(st["id"])
            col[sid] = int(st["col"]) if isinstance(st.get("col"), int) else idx
    else:
        for i in ids:
            col[i] = 0
        dag_edges = [(s, d) for s, d, c, _e, r in edges if not r and (s, d, c) not in return_keys]
        for _ in range(len(ids) + 1):
            changed = False
            for s, d in dag_edges:
                if col[d] < col[s] + 1:
                    col[d] = col[s] + 1
                    changed = True
            if not changed:
                break
        # 孤立节点按原顺序靠右对齐，避免全挤在第 0 列
        linked = {s for s, _d in dag_edges} | {d for _s, d in dag_edges}
        for idx, i in enumerate(ids):
            if i not in linked:
                col[i] = min(idx, max(col.values(), default=0))

    # 压缩稀疏列号为连续 0..K
    uniq_cols = sorted(set(col.values()))
    remap = {c: idx for idx, c in enumerate(uniq_cols)}
    col = {k: remap[v] for k, v in col.items()}

    # 最终补标：凡 dst 列 <= src 列均走回流走廊
    for src, dst, cond, _is_exc, _is_ret in edges:
        if col[dst] <= col[src]:
            return_keys.add((src, dst, cond))

    return col, return_keys


def _render_scenario_swimlane(flow: Dict[str, Any], spec: Dict[str, Any]) -> str:
    """将单个业务场景渲染为真实跨角色泳道流程图（正交无穿框 + 多路菱形 + 异常回流走廊）。"""
    role_name_map = _build_role_name_map(spec)
    page_name_map = _build_page_name_map(spec)
    title = _clean_text(flow.get("name") or flow.get("id") or "业务场景流程图")
    subtitle = _clean_text(
        flow.get("summary")
        or flow.get("subtitle")
        or "蓝实线正向推进 · 黄菱形条件分流 · 红虚线驳回/异常回流"
    )
    steps = [s for s in (flow.get("steps") or []) if isinstance(s, dict) and s.get("id")]
    if not steps:
        return _svg_wrap(900, 260, title, subtitle, ['<text x="450" y="150" text-anchor="middle" fill="#64748b" font-size="13">暂无流程步骤</text>'])

    # 规范化泳道角色列表
    def _norm_role(raw: Any) -> str:
        r = _clean_text(raw)
        if not r:
            return "核心流程"
        return role_name_map.get(r, r)

    roles: List[str] = []
    for r in flow.get("roles") or []:
        rn = _norm_role(r)
        if rn not in roles:
            roles.append(rn)
    for st in steps:
        rn = _norm_role(st.get("role"))
        if rn not in roles:
            roles.append(rn)
    if not roles:
        roles = ["核心流程"]

    edges = _extract_flow_edges(steps)
    col_map, return_keys = _compute_swimlane_columns(steps, edges)
    n_cols = max(col_map.values(), default=0) + 1

    # 将节点分配到 (role_idx, col_idx) 槽位，计算每条泳道所需最大槽数
    role_idx_map = {r: i for i, r in enumerate(roles)}
    cell_nodes: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    for st in steps:
        ri = role_idx_map[_norm_role(st.get("role"))]
        ci = col_map[str(st["id"])]
        cell_nodes.setdefault((ri, ci), []).append(st)

    lane_max_slots: List[int] = []
    for ri in range(len(roles)):
        mx = max((len(cell_nodes.get((ri, ci), [])) for ci in range(n_cols)), default=1)
        lane_max_slots.append(max(1, mx))

    # 几何常量
    lane_label_w = 128
    pad_left = 28
    pad_right = 28
    col_w = 186
    gap_x = 76
    slot_h = 104
    lane_pad_y = 26
    nw_rect, nh_rect = 176, 68
    nw_diamond, nh_diamond = 176, 84

    width = max(1100, 20 + lane_label_w + pad_left + n_cols * col_w + max(0, n_cols - 1) * gap_x + pad_right + 20)
    # 水平居中网格（当总列宽小于画布时）
    grid_w = n_cols * col_w + max(0, n_cols - 1) * gap_x
    avail_w = width - 40 - lane_label_w
    grid_start_x = 20 + lane_label_w + max(pad_left, (avail_w - grid_w) // 2)

    # 泳道纵向位置
    top_y = 78
    lane_bounds: List[Tuple[int, int]] = []  # (y_top, height)
    cur_y = top_y
    for ri in range(len(roles)):
        lh = lane_pad_y * 2 + lane_max_slots[ri] * slot_h
        lane_bounds.append((cur_y, lh))
        cur_y += lh
    lanes_bottom = cur_y

    # 底部回流走廊预留高度
    return_edges = [e for e in edges if (e[0], e[1], e[2]) in return_keys]
    ret_corridor_h = (28 + len(return_edges) * 28 + 16) if return_edges else 14

    # 底部备注条（反向阻断 + 上下游联动闭环）
    rev_block_txt = _clean_text(flow.get("reverse_blocking") or "")
    closure_txt = _clean_text(flow.get("downstream_closure") or "")
    wrap_units = max(60, int((width - 96) / 6.2))
    rev_lines = _wrap_lines(f"反向阻断与风控护栏：{rev_block_txt}", max_units=wrap_units, max_lines=3) if rev_block_txt else []
    cls_lines = _wrap_lines(f"上下游联动闭环：{closure_txt}", max_units=wrap_units, max_lines=3) if closure_txt else []
    footer_y = lanes_bottom + ret_corridor_h
    footer_h = 0
    if rev_lines:
        footer_h += 18 + len(rev_lines) * 16 + 10
    if cls_lines:
        footer_h += 18 + len(cls_lines) * 16 + 10
    height = footer_y + footer_h + 18

    body: List[str] = []

    # 1. 绘制泳道背景与角色标签栏
    lane_bgs = ["#ffffff", "#f8fafc"]
    lane_label_bgs = ["#eff6ff", "#eef2ff", "#ecfdf5", "#fffbeb", "#f5f3ff", "#f1f5f9"]
    lane_label_tcs = ["#1e3a8a", "#312e81", "#065f46", "#92400e", "#5b21b6", "#334155"]
    for ri, rname in enumerate(roles):
        ly, lh = lane_bounds[ri]
        body.append(
            f'<rect x="20" y="{ly}" width="{width - 40}" height="{lh}" fill="{lane_bgs[ri % 2]}" stroke="#cbd5e1" stroke-width="1"/>'
        )
        body.append(
            f'<rect x="20" y="{ly}" width="{lane_label_w}" height="{lh}" fill="{lane_label_bgs[ri % len(lane_label_bgs)]}" stroke="#cbd5e1" stroke-width="1"/>'
        )
        r_lines = _wrap_lines(rname, max_units=12, max_lines=3)
        body.append(
            _render_multiline_text(
                20 + lane_label_w / 2,
                ly + lh / 2,
                r_lines,
                fill=lane_label_tcs[ri % len(lane_label_tcs)],
                font_size=12,
                font_weight="700",
                line_height=16,
            )
        )

    # 2. 计算每个节点精确中心和外接框
    # pos[id] = (x, y, w, h, kind, ri, ci)
    pos: Dict[str, Tuple[float, float, float, float, str, int, int]] = {}
    for (ri, ci), st_list in cell_nodes.items():
        ly, lh = lane_bounds[ri]
        cx = grid_start_x + ci * (col_w + gap_x) + col_w / 2
        total_h = len(st_list) * slot_h
        slot_start_y = ly + (lh - total_h) / 2
        for si, st in enumerate(st_list):
            sid = str(st["id"])
            kind = str(st.get("kind") or "action")
            cy = slot_start_y + si * slot_h + slot_h / 2
            w, h = (nw_diamond, nh_diamond) if kind == "decision" else (nw_rect, nh_rect)
            pos[sid] = (cx - w / 2, cy - h / 2, w, h, kind, ri, ci)

    # 3. 先绘制连线（后绘制节点和标签胶囊，保证层级干净）
    edge_svg: List[str] = []
    pill_svg: List[str] = []

    fwd_edges = [e for e in edges if (e[0], e[1], e[2]) not in return_keys]
    # 统计同一列间通道的使用计数，水平微偏移防止重合
    gap_counter: Dict[int, int] = {}
    for idx, (src, dst, cond, is_exc, _is_ret) in enumerate(fwd_edges):
        sx, sy, sw, sh, sk, sri, sci = pos[src]
        tx, ty, tw, th, tk, tri, tci = pos[dst]
        scx, scy = sx + sw / 2, sy + sh / 2
        tcx, tcy = tx + tw / 2, ty + th / 2

        stroke = "#e11d48" if is_exc else ("#4f46e5" if sri != tri else "#2563eb")
        marker = "url(#arrow-rose)" if is_exc else ("url(#arrow-indigo)" if sri != tri else "url(#arrow-blue)")
        dash = ' stroke-dasharray="5 3"' if is_exc else ""

        x_out = sx + sw
        y_out = scy
        x_in = tx
        y_in = tcy

        if sri == tri and tci == sci + 1 and abs(scy - tcy) < 4:
            # 同泳道相邻列直线
            edge_svg.append(
                f'<line x1="{x_out:.1f}" y1="{y_out:.1f}" x2="{x_in - 2:.1f}" y2="{y_in:.1f}" '
                f'stroke="{stroke}" stroke-width="1.7"{dash} marker-end="{marker}"/>'
            )
            if cond:
                pill_svg.append(_render_label_pill((x_out + x_in) / 2, y_out - 15, cond, stroke))
        elif sri == tri and tci > sci + 1:
            # 同泳道跨列跳线：走当前泳道上方安全走廊，绝不穿过中间节点
            ly, _lh = lane_bounds[sri]
            jump_idx = gap_counter.get(1000 + sri, 0)
            gap_counter[1000 + sri] = jump_idx + 1
            corridor_y = ly + 12 + (jump_idx % 2) * 14
            y_top_s = sy - (2 if sk == "decision" else 0)
            y_top_t = ty - (2 if tk == "decision" else 0)
            edge_svg.append(
                f'<path d="M {scx:.1f} {y_top_s:.1f} L {scx:.1f} {corridor_y:.1f} L {tcx:.1f} {corridor_y:.1f} L {tcx:.1f} {y_top_t - 2:.1f}" '
                f'fill="none" stroke="{stroke}" stroke-width="1.5"{dash} marker-end="{marker}"/>'
            )
            if cond:
                pill_svg.append(_render_label_pill((scx + tcx) / 2, corridor_y, cond, stroke))
        else:
            # 跨泳道正交折线（通过列间垂直通道，按计数错开 X）
            ch_key = sci
            ch_idx = gap_counter.get(ch_key, 0)
            gap_counter[ch_key] = ch_idx + 1
            offset_x = ((ch_idx % 3) - 1) * 12
            if tci > sci:
                mid_x = sx + sw + gap_x / 2 + offset_x
                edge_svg.append(
                    f'<path d="M {x_out:.1f} {y_out:.1f} L {mid_x:.1f} {y_out:.1f} L {mid_x:.1f} {y_in:.1f} L {x_in - 2:.1f} {y_in:.1f}" '
                    f'fill="none" stroke="{stroke}" stroke-width="1.6"{dash} marker-end="{marker}"/>'
                )
                if cond:
                    py_lbl = y_out + (y_in - y_out) * (0.45 if ch_idx % 2 == 0 else 0.72)
                    pill_svg.append(_render_label_pill(mid_x, py_lbl, cond, stroke))
            else:
                # 同列跨泳道：直接垂直连接上/下边
                if tri > sri:
                    edge_svg.append(
                        f'<line x1="{scx:.1f}" y1="{sy + sh:.1f}" x2="{tcx:.1f}" y2="{ty - 2:.1f}" '
                        f'stroke="{stroke}" stroke-width="1.6"{dash} marker-end="{marker}"/>'
                    )
                    if cond:
                        pill_svg.append(_render_label_pill((scx + tcx) / 2, (sy + sh + ty) / 2, cond, stroke))
                else:
                    edge_svg.append(
                        f'<line x1="{scx:.1f}" y1="{sy:.1f}" x2="{tcx:.1f}" y2="{ty + th + 2:.1f}" '
                        f'stroke="{stroke}" stroke-width="1.6"{dash} marker-end="{marker}"/>'
                    )
                    if cond:
                        pill_svg.append(_render_label_pill((scx + tcx) / 2, (sy + ty + th) / 2, cond, stroke))

    # 4. 绘制底部回流/驳回走廊（红虚线，独占通道，零穿框）
    for r_idx, (src, dst, cond, _is_exc, _is_ret) in enumerate(return_edges):
        sx, sy, sw, sh, _sk, _sri, _sci = pos[src]
        tx, ty, tw, th, _tk, _tri, _tci = pos[dst]
        scx = sx + sw / 2
        tcx = tx + tw / 2
        # 若源在同列偏左/右错开，避开中线重合
        x_start = scx + (r_idx % 2) * 10
        x_end = tcx - 12 - (r_idx % 2) * 10
        corridor_y = lanes_bottom + 24 + r_idx * 28
        edge_svg.append(
            f'<path d="M {x_start:.1f} {sy + sh:.1f} L {x_start:.1f} {corridor_y:.1f} '
            f'L {x_end:.1f} {corridor_y:.1f} L {x_end:.1f} {ty + th + 2:.1f}" '
            f'fill="none" stroke="#e11d48" stroke-width="1.5" stroke-dasharray="5 3" marker-end="url(#arrow-rose)"/>'
        )
        pill_lbl = cond or "驳回/异常回流修正"
        pill_svg.append(_render_label_pill((x_start + x_end) / 2, corridor_y, pill_lbl, "#e11d48"))

    body.extend(edge_svg)

    # 5. 绘制节点
    for st in steps:
        sid = str(st["id"])
        sx, sy, sw, sh, kind, _ri, _ci = pos[sid]
        cx, cy = sx + sw / 2, sy + sh / 2
        lbl_raw = _clean_text(st.get("label") or sid)
        page_id = str(st.get("page") or "")
        page_label = page_name_map.get(page_id, "") if page_id else ""

        if kind == "decision":
            pts = f"{cx:.1f},{sy:.1f} {sx + sw:.1f},{cy:.1f} {cx:.1f},{sy + sh:.1f} {sx:.1f},{cy:.1f}"
            body.append(f'<polygon points="{pts}" fill="#fffbeb" stroke="#d97706" stroke-width="1.7" filter="url(#card-shadow)"/>')
            d_lines = _wrap_lines(lbl_raw, max_units=16, max_lines=3)
            body.append(_render_multiline_text(cx, cy, d_lines, fill="#92400e", font_size=10.5, font_weight="700", line_height=13))
        elif kind == "start":
            body.append(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="30" fill="#eff6ff" stroke="#2563eb" stroke-width="1.8" filter="url(#card-shadow)"/>')
            s_lines = _wrap_lines(lbl_raw, max_units=22, max_lines=3)
            y_txt = cy - 7 if page_label else cy
            body.append(_render_multiline_text(cx, y_txt, s_lines, fill="#1e40af", font_size=11, font_weight="700", line_height=14))
            if page_label:
                body.append(f'<text x="{cx:.1f}" y="{sy + sh - 8:.1f}" text-anchor="middle" fill="#3b82f6" font-size="9.5">{_esc(page_label, 14)}</text>')
        elif kind == "end":
            body.append(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="30" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.8" filter="url(#card-shadow)"/>')
            e_lines = _wrap_lines(lbl_raw, max_units=22, max_lines=3)
            y_txt = cy - 7 if page_label else cy
            body.append(_render_multiline_text(cx, y_txt, e_lines, fill="#166534", font_size=11, font_weight="700", line_height=14))
            if page_label:
                body.append(f'<text x="{cx:.1f}" y="{sy + sh - 8:.1f}" text-anchor="middle" fill="#16a34a" font-size="9.5">{_esc(page_label, 14)}</text>')
        elif kind == "exception":
            body.append(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="10" fill="#fff1f2" stroke="#e11d48" stroke-width="1.5" stroke-dasharray="4 2"/>')
            x_lines = _wrap_lines(lbl_raw, max_units=22, max_lines=3)
            body.append(_render_multiline_text(cx, cy, x_lines, fill="#be123c", font_size=10.5, font_weight="600", line_height=14))
        elif kind == "handoff":
            body.append(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="10" fill="#f5f3ff" stroke="#7c3aed" stroke-width="1.6" filter="url(#card-shadow)"/>')
            h_lines = _wrap_lines(lbl_raw, max_units=22, max_lines=3)
            y_txt = cy - 7 if page_label else cy
            body.append(_render_multiline_text(cx, y_txt, h_lines, fill="#5b21b6", font_size=10.8, font_weight="600", line_height=14))
            if page_label:
                body.append(f'<text x="{cx:.1f}" y="{sy + sh - 8:.1f}" text-anchor="middle" fill="#7c3aed" font-size="9.5">{_esc(page_label, 14)}</text>')
        else:
            body.append(f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="10" fill="#ffffff" stroke="#3b82f6" stroke-width="1.5" filter="url(#card-shadow)"/>')
            a_lines = _wrap_lines(lbl_raw, max_units=22, max_lines=3)
            y_txt = cy - 7 if page_label else cy
            body.append(_render_multiline_text(cx, y_txt, a_lines, fill="#0f172a", font_size=10.8, font_weight="600", line_height=14))
            if page_label:
                body.append(f'<text x="{cx:.1f}" y="{sy + sh - 8:.1f}" text-anchor="middle" fill="#64748b" font-size="9.5">{_esc(page_label, 14)}</text>')

    body.extend(pill_svg)

    # 6. 底部说明条（反向阻断 + 上下游联动闭环）
    fy = footer_y
    if rev_lines:
        rh = 18 + len(rev_lines) * 16
        body.append(f'<rect x="20" y="{fy}" width="{width - 40}" height="{rh}" rx="8" fill="#fff7ed" stroke="#fdba74"/>')
        body.append(_render_multiline_text(34, fy + rh / 2, rev_lines, fill="#9a3412", font_size=11, font_weight="600", anchor="start", line_height=16))
        fy += rh + 10
    if cls_lines:
        ch = 18 + len(cls_lines) * 16
        body.append(f'<rect x="20" y="{fy}" width="{width - 40}" height="{ch}" rx="8" fill="#f0fdf4" stroke="#bbf7d0"/>')
        body.append(_render_multiline_text(34, fy + ch / 2, cls_lines, fill="#166534", font_size=11, font_weight="600", anchor="start", line_height=16))

    return _svg_wrap(width, height, title, subtitle, body)


# ============================================================
# DIAG-00：端到端业务全景总图（不再硬截断为 3 条）
# ============================================================

def _render_diag00_core_flow(spec: Dict[str, Any]) -> str:
    """绘制端到端业务全景总图；优先使用 overview_flow，否则完整呈现全部 business_flows 及回流线。"""
    ov = spec.get("overview_flow")
    if isinstance(ov, dict) and (ov.get("steps") or []):
        return _render_scenario_swimlane(ov, spec)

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
                    {"id": "S_ERR", "label": "人话拦截提示与回流修正", "kind": "exception", "return_to": "S1"},
                ],
            }
        ]

    # 全部渲染，不再 [:3] 硬截断；每条独立泳道/带回流画出
    sub_svgs: List[Tuple[str, int, int, str]] = []
    # 若仅 1 条场景，直接全屏泳道渲染
    if len(flows) == 1:
        return _render_scenario_swimlane(flows[0], spec)

    # 多条场景时生成「端到端场景衔接卡片 + 每条主链路（含异常回流）」
    nw, nh, gap_x, pad_x = 176, 76, 56, 44
    max_main_cnt = max(
        max(1, len([s for s in (fl.get("steps") or []) if isinstance(s, dict) and str(s.get("kind") or "") != "exception"]))
        for fl in flows
    )
    width = max(1120, pad_x * 2 + max_main_cnt * nw + max(0, max_main_cnt - 1) * gap_x)
    top_cursor = 78
    body: List[str] = []

    for f_idx, fl in enumerate(flows):
        fname = _clean_text(fl.get("name") or fl.get("id") or f"核心场景 {f_idx + 1}")
        steps = [s for s in (fl.get("steps") or []) if isinstance(s, dict) and s.get("id")]
        main_steps = [s for s in steps if str(s.get("kind") or "action") != "exception"] or steps
        exc_steps = [s for s in steps if str(s.get("kind") or "") == "exception"]
        edges = _extract_flow_edges(steps)
        exc_ids = {str(s["id"]) for s in exc_steps}
        main_idx_map = {str(s["id"]): i for i, s in enumerate(main_steps)}

        down_edges = [e for e in edges if e[1] in exc_ids and e[0] in main_idx_map]
        ret_edges = [e for e in edges if e[0] in exc_ids and e[1] in main_idx_map]
        row_y = top_cursor + 56
        exc_y = row_y + nh + (48 if exc_steps else 0)
        closure_note = _clean_text(fl.get("downstream_closure") or "")
        cls_lines = _wrap_lines(f"上下游联动：{closure_note}", max_units=int((width - 104) / 6.2), max_lines=2) if closure_note else []
        cls_h = (16 + len(cls_lines) * 15) if cls_lines else 0
        block_h = (exc_y - top_cursor) + (62 + 24 if exc_steps else nh - 8) + (cls_h + 14 if cls_lines else 0) + 18

        by = top_cursor
        top_cursor += block_h + 24

        body.append(f'<rect x="20" y="{by}" width="{width - 40}" height="{block_h}" rx="12" fill="#ffffff" stroke="#cbd5e1" filter="url(#card-shadow)"/>')
        body.append(f'<text x="38" y="{by + 28}" fill="#0f172a" font-size="13.5" font-weight="700">{_esc(fname, 64)}</text>')

        n_main = len(main_steps)
        row_total_w = n_main * nw + max(0, n_main - 1) * gap_x
        start_x = max(pad_x, (width - row_total_w) // 2)
        pos: Dict[str, Tuple[int, int, int, int, str]] = {}
        for idx, st in enumerate(main_steps):
            sid = str(st["id"])
            kind = str(st.get("kind") or ("start" if idx == 0 else ("end" if idx == n_main - 1 else "action")))
            pos[sid] = (start_x + idx * (nw + gap_x), row_y, nw, nh, kind)
        if exc_steps:
            exc_w, exc_gap = 216, 26
            exc_total_w = len(exc_steps) * exc_w + max(0, len(exc_steps) - 1) * exc_gap
            esx = max(pad_x, (width - exc_total_w) // 2)
            for ei, est in enumerate(exc_steps):
                pos[str(est["id"])] = (esx + ei * (exc_w + exc_gap), exc_y, exc_w, 60, "exception")

        # 连线：优先按显式 next / branches 拓扑连线，绝不把互斥分支强连成直线
        has_explicit_edges = any(e[0] in main_idx_map and e[1] in main_idx_map for e in edges)
        if has_explicit_edges:
            for src, dst, cond, _is_exc, _is_ret in edges:
                if src in main_idx_map and dst in main_idx_map and src != dst:
                    x1, y1, w1, h1, _ = pos[src]
                    x2, y2, w2, h2, _ = pos[dst]
                    if main_idx_map[dst] == main_idx_map[src] + 1:
                        body.append(f'<line x1="{x1 + w1}" y1="{y1 + h1 // 2}" x2="{x2 - 2}" y2="{y2 + h2 // 2}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>')
                        if cond:
                            body.append(_render_label_pill((x1 + w1 + x2) / 2, y1 + h1 // 2 - 14, cond, "#2563eb"))
                    else:
                        arc_y = row_y - 16
                        body.append(f'<path d="M {x1 + w1 // 2} {y1} L {x1 + w1 // 2} {arc_y} L {x2 + w2 // 2} {arc_y} L {x2 + w2 // 2} {y2 - 2}" fill="none" stroke="#2563eb" stroke-width="1.4" marker-end="url(#arrow-blue)"/>')
                        if cond:
                            body.append(_render_label_pill((x1 + x2 + w1) / 2, arc_y, cond, "#2563eb"))
        else:
            for i in range(n_main - 1):
                s1, s2 = str(main_steps[i]["id"]), str(main_steps[i + 1]["id"])
                x1, y1, w1, h1, _ = pos[s1]
                x2, y2, w2, h2, _ = pos[s2]
                body.append(f'<line x1="{x1 + w1}" y1="{y1 + h1 // 2}" x2="{x2 - 2}" y2="{y2 + h2 // 2}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>')
        for src, dst, cond, _is_exc, _is_ret in down_edges:
            sx, sy, sw, sh, sk = pos[src]
            tx, ty, tw, th, _ = pos[dst]
            body.append(
                f'<path d="M {sx + sw // 2} {sy + sh} L {sx + sw // 2} {row_y + nh + 24} L {tx + tw // 2} {row_y + nh + 24} L {tx + tw // 2} {ty - 2}" '
                f'fill="none" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#arrow-rose)"/>'
            )
            if cond:
                body.append(_render_label_pill((sx + sw // 2 + tx + tw // 2) / 2, row_y + nh + 24, cond, "#e11d48"))
        # 关键修复：完整绘制异常节点回流到上游节点的红虚线
        for r_idx, (src, dst, cond, _is_exc, _is_ret) in enumerate(ret_edges):
            sx, sy, sw, sh, _ = pos[src]
            tx, ty, tw, th, _ = pos[dst]
            ry_ret = exc_y + 60 + 18 + r_idx * 16
            body.append(
                f'<path d="M {sx + sw // 2} {sy + sh} L {sx + sw // 2} {ry_ret} L {tx + tw // 2} {ry_ret} L {tx + tw // 2} {ty + th + 2}" '
                f'fill="none" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#arrow-rose)"/>'
            )
            body.append(_render_label_pill((sx + sw // 2 + tx + tw // 2) / 2, ry_ret, cond or "回流修正", "#e11d48"))

        # 绘制节点
        for st in main_steps:
            sx, sy, sw, sh, kind = pos[str(st["id"])]
            cx, cy = sx + sw // 2, sy + sh // 2
            lbl = str(st.get("label") or st["id"])
            if kind == "decision":
                body.append(f'<polygon points="{cx},{sy - 6} {sx + sw},{cy} {cx},{sy + sh + 6} {sx},{cy}" fill="#fffbeb" stroke="#d97706" stroke-width="1.6"/>')
                body.append(_render_multiline_text(cx, cy, _wrap_lines(lbl, 16, 3), fill="#92400e", font_size=10.5, font_weight="700", line_height=13))
            else:
                rx_v = 30 if kind in ("start", "end") else 10
                fill_v = "#eff6ff" if kind == "start" else ("#f0fdf4" if kind == "end" else "#ffffff")
                stroke_v = "#2563eb" if kind == "start" else ("#16a34a" if kind == "end" else "#3b82f6")
                tc_v = "#1e40af" if kind == "start" else ("#166534" if kind == "end" else "#0f172a")
                body.append(f'<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="{rx_v}" fill="{fill_v}" stroke="{stroke_v}" stroke-width="1.6"/>')
                body.append(_render_multiline_text(cx, cy, _wrap_lines(lbl, 22, 3), fill=tc_v, font_size=10.8, font_weight="600", line_height=14))
        for est in exc_steps:
            ex, ey, ew, eh, _ = pos[str(est["id"])]
            body.append(f'<rect x="{ex}" y="{ey}" width="{ew}" height="{eh}" rx="10" fill="#fff1f2" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 2"/>')
            body.append(_render_multiline_text(ex + ew // 2, ey + eh // 2, _wrap_lines(est.get("label") or est["id"], 26, 2), fill="#be123c", font_size=10.8, font_weight="600", line_height=14))

        if cls_lines:
            cy_bar = by + block_h - cls_h - 10
            body.append(f'<rect x="36" y="{cy_bar}" width="{width - 72}" height="{cls_h}" rx="8" fill="#f0fdf4" stroke="#bbf7d0"/>')
            body.append(_render_multiline_text(48, cy_bar + cls_h / 2, cls_lines, fill="#166534", font_size=11, font_weight="600", anchor="start", line_height=15))

        # 场景间衔接虚线箭头
        if f_idx < len(flows) - 1:
            body.append(f'<line x1="{width // 2}" y1="{by + block_h}" x2="{width // 2}" y2="{by + block_h + 22}" stroke="#64748b" stroke-width="1.6" stroke-dasharray="4 3" marker-end="url(#arrow-slate)"/>')

    return _svg_wrap(width, max(360, top_cursor + 12), "核心业务闭环全景流程图", "完整呈现全部业务场景主链路、判断分支、异常回流与下游联动承接（各场景独立泳道图见下方目录）", body)


# ============================================================
# DIAG-01：业务功能树与页面总账
# ============================================================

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
            groups.append((label, pages[:10] or ["核心页面"]))
    else:
        by_role: Dict[str, List[str]] = {}
        for uc in spec.get("use_cases") or []:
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
    rx_w = min(width - 80, max(320, int(_text_units(title) * 7.6 + 52)))
    rx = width // 2 - rx_w // 2
    body.append(f'<rect x="{rx}" y="{root_y}" width="{rx_w}" height="44" rx="10" fill="#1d4ed8" filter="url(#card-shadow)"/>')
    body.append(f'<text x="{width // 2}" y="{root_y + 27}" text-anchor="middle" fill="#ffffff" font-size="14" font-weight="700">{_esc(title, 44)}</text>')
    body.append(f'<line x1="{width // 2}" y1="{root_y + 44}" x2="{width // 2}" y2="{grid_top - 16}" stroke="#94a3b8" stroke-width="1.5"/>')

    palette = ["#eff6ff", "#f0fdf4", "#fefce8", "#fdf4ff", "#ecfeff", "#fff7ed"]
    borders = ["#93c5fd", "#86efac", "#fde047", "#e879f9", "#67e8f9", "#fdba74"]
    titles_c = ["#1e40af", "#166534", "#854d0e", "#86198f", "#155e75", "#9a3412"]

    for idx, (gname, pages) in enumerate(groups):
        r, c = idx // cols, idx % cols
        x = pad_x + c * (card_w + gap_x)
        y = grid_top + r * (card_h + gap_y)
        ci = idx % len(palette)
        if r == 0:
            body.append(
                f'<path d="M {width // 2} {grid_top - 16} L {x + card_w // 2} {grid_top - 16} L {x + card_w // 2} {y}" '
                f'fill="none" stroke="#94a3b8" stroke-width="1.4" marker-end="url(#arrow-slate)"/>'
            )
        else:
            # 第二行及后续行接入左侧总线，避免卡片悬浮无连线
            bus_x = max(12, pad_x - 16)
            body.append(
                f'<path d="M {width // 2} {grid_top - 16} L {bus_x} {grid_top - 16} L {bus_x} {y + 18} L {x} {y + 18}" '
                f'fill="none" stroke="#cbd5e1" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#arrow-slate)"/>'
            )
        body.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="10" fill="#ffffff" stroke="{borders[ci]}" stroke-width="1.4" filter="url(#card-shadow)"/>')
        body.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="34" rx="10" fill="{palette[ci]}"/>')
        body.append(f'<rect x="{x}" y="{y + 24}" width="{card_w}" height="10" fill="{palette[ci]}"/>')
        body.append(f'<text x="{x + 12}" y="{y + 22}" fill="{titles_c[ci]}" font-size="12" font-weight="700">{_esc(gname, 16)}</text>')
        for p_idx, pname in enumerate(pages):
            py = y + 46 + p_idx * 30
            body.append(f'<rect x="{x + 12}" y="{py}" width="{card_w - 24}" height="24" rx="6" fill="#f8fafc" stroke="#e2e8f0"/>')
            body.append(f'<text x="{x + 20}" y="{py + 16}" fill="#334155" font-size="11">{_esc(pname, 16)}</text>')

    return _svg_wrap(width, height, "业务功能树与页面总账", "按业务域梳理全部一级模块与功能页面结构", body)


# ============================================================
# DIAG-02：跨角色业务泳道图（真正画跨泳道箭头，拒绝无连线清单）
# ============================================================

def _render_diag02_swimlane(spec: Dict[str, Any]) -> str:
    sw = spec.get("swimlane_flow")
    if isinstance(sw, dict) and (sw.get("steps") or []):
        return _render_scenario_swimlane(sw, spec)

    flows = [f for f in (spec.get("business_flows") or []) if isinstance(f, dict) and (f.get("steps") or [])]
    role_flows = [f for f in flows if any(isinstance(s, dict) and s.get("role") for s in (f.get("steps") or []))]
    if role_flows:
        # 优先选择角色最多的业务场景作为代表性跨角色泳道流程图
        best = max(role_flows, key=lambda f: len({str(s.get("role")) for s in (f.get("steps") or []) if isinstance(s, dict) and s.get("role")}))
        return _render_scenario_swimlane(best, spec)

    # 兜底：当 spec 完全未声明场景角色时退回职责分工卡片视图
    role_names = _build_role_name_map(spec)
    lanes: Dict[str, List[str]] = {}
    for uc in (spec.get("use_cases") or [])[:20]:
        if isinstance(uc, dict):
            rid = str(uc.get("role") or "系统")
            lanes.setdefault(role_names.get(rid, rid), []).append(str(uc.get("title") or uc.get("id")))
    if not lanes:
        lanes = {"业务操作人": ["发起业务申请", "提交审批"], "审批/复核人": ["校验规则并审批", "确认生效"]}

    lane_list = list(lanes.items())[:6]
    max_per_row = 4
    max_cols = min(max_per_row, max(len(v) for _, v in lane_list))
    node_w, node_h, gap_x, gap_y, lane_label_w = 218, 54, 18, 14, 156
    width = max(1080, lane_label_w + 64 + max_cols * node_w + max(0, max_cols - 1) * gap_x)
    body: List[str] = []
    cur_y = 78
    for l_idx, (rlabel, titles) in enumerate(lane_list):
        rows_in_lane = max(1, (len(titles) + max_per_row - 1) // max_per_row)
        lane_h = 22 + rows_in_lane * node_h + (rows_in_lane - 1) * gap_y + 22
        ly = cur_y
        cur_y += lane_h
        body.append(f'<rect x="20" y="{ly}" width="{width - 40}" height="{lane_h}" fill="{"#f8fafc" if l_idx % 2 == 0 else "#ffffff"}" stroke="#cbd5e1"/>')
        body.append(f'<rect x="20" y="{ly}" width="{lane_label_w}" height="{lane_h}" fill="#eff6ff" stroke="#cbd5e1"/>')
        body.append(_render_multiline_text(20 + lane_label_w / 2, ly + lane_h / 2, _wrap_lines(rlabel, 16, 3), fill="#1e3a8a", font_size=12, font_weight="700", line_height=16))
        for n_idx, t in enumerate(titles):
            nx = 20 + lane_label_w + 20 + (n_idx % max_per_row) * (node_w + gap_x)
            ny = ly + 22 + (n_idx // max_per_row) * (node_h + gap_y)
            body.append(f'<rect x="{nx}" y="{ny}" width="{node_w}" height="{node_h}" rx="9" fill="#ffffff" stroke="#3b82f6" stroke-width="1.3" filter="url(#card-shadow)"/>')
            body.append(_render_multiline_text(nx + node_w / 2, ny + node_h / 2, _wrap_lines(t, 28, 2), fill="#0f172a", font_size=11.5, font_weight="600", line_height=15))
    return _svg_wrap(width, cur_y + 24, "跨角色职责与业务泳道图", "按岗位职责分泳道呈现核心能力分工（建议在 business_flows 中为步骤补充 role 以生成跨泳道箭头）", body)


# ============================================================
# DIAG-03：核心业务交互时序图（真实 sequence_flows，绝不把人塞进外部系统）
# ============================================================

def _render_diag03_sequence(spec: Dict[str, Any]) -> str:
    seq_flows = [s for s in (spec.get("sequence_flows") or []) if isinstance(s, dict) and (s.get("messages") or [])]
    if seq_flows:
        sf = seq_flows[0]
        title = _clean_text(sf.get("name") or "核心交易交互时序图")
        subtitle = _clean_text(sf.get("summary") or "真实呈现各角色与服务之间的同步请求、状态校验、分支流转与异常回滚顺序")
        actors = [_clean_text(p) for p in (sf.get("participants") or []) if _clean_text(p)]
        msgs = [m for m in (sf.get("messages") or []) if isinstance(m, dict) and m.get("from") and m.get("to")]
        # 自动补充未显式声明在 participants 中的消息端点，避免静默篡改为第 0 列
        for m in msgs:
            for k in ("from", "to"):
                nm = _clean_text(m[k])
                if nm and nm not in actors:
                    actors.append(nm)
        act_idx = {a: i for i, a in enumerate(actors)}
        col_w = 212
        width = max(1080, 70 + len(actors) * col_w)
        top_y = 84
        row_h = 56
        height = top_y + 82 + len(msgs) * row_h + 44
        xs = [35 + col_w / 2 + i * col_w for i in range(len(actors))]

        body: List[str] = []
        # 可选阶段分组背景条
        cur_group = ""
        grp_start = -1
        groups_to_draw: List[Tuple[str, int, int]] = []
        for idx, m in enumerate(msgs):
            g = _clean_text(m.get("group") or "")
            if g != cur_group:
                if cur_group and grp_start >= 0:
                    groups_to_draw.append((cur_group, grp_start, idx - 1))
                cur_group = g
                grp_start = idx
        if cur_group and grp_start >= 0:
            groups_to_draw.append((cur_group, grp_start, len(msgs) - 1))

        for gname, gs, ge in groups_to_draw:
            gy1 = top_y + 62 + gs * row_h
            gy2 = top_y + 62 + (ge + 1) * row_h - 6
            body.append(f'<rect x="22" y="{gy1}" width="{width - 44}" height="{gy2 - gy1}" rx="8" fill="#f1f5f9" fill-opacity="0.65" stroke="#cbd5e1" stroke-dasharray="4 3"/>')
            g_w = max(84, _text_units(gname) * 6 + 18)
            body.append(f'<rect x="22" y="{gy1}" width="{g_w}" height="20" rx="6" fill="#334155"/>')
            body.append(f'<text x="{22 + g_w / 2:.1f}" y="{gy1 + 13.5}" text-anchor="middle" fill="#ffffff" font-size="10" font-weight="600">{_esc(gname, 22)}</text>')

        for i, act in enumerate(actors):
            x = xs[i]
            body.append(f'<rect x="{x - 86:.1f}" y="{top_y}" width="172" height="44" rx="8" fill="#1e293b" filter="url(#card-shadow)"/>')
            body.append(_render_multiline_text(x, top_y + 22, _wrap_lines(act, 20, 2), fill="#ffffff", font_size=11.5, font_weight="600", line_height=14))
            body.append(f'<line x1="{x:.1f}" y1="{top_y + 44}" x2="{x:.1f}" y2="{height - 22}" stroke="#cbd5e1" stroke-width="1.5" stroke-dasharray="5 4"/>')

        for m_idx, m in enumerate(msgs):
            s_i = act_idx.get(_clean_text(m["from"]), 0)
            d_i = act_idx.get(_clean_text(m["to"]), 0)
            kind = str(m.get("kind") or "sync")
            label = f"{m_idx + 1}. {_clean_text(m.get('label') or '处理')}"
            y = top_y + 92 + m_idx * row_h
            x1, x2 = xs[s_i], xs[d_i]
            color = "#e11d48" if kind == "error" else ("#64748b" if kind == "return" else ("#7c3aed" if kind == "async" else "#2563eb"))
            marker = "url(#arrow-rose)" if kind == "error" else ("url(#arrow-slate)" if kind == "return" else "url(#arrow-blue)")
            dash = ' stroke-dasharray="5 3"' if kind in ("return", "error", "async") else ""

            if s_i == d_i:
                # 自调用环（限制标注宽 <= col_w - 24 避免盖住相邻生命线；最右列朝左展开）
                s_lines = _wrap_lines(label, 22, 2)
                bh = 10 + len(s_lines) * 14
                bw = min(max(100, col_w - 24), max(100, max(_text_units(ln) for ln in s_lines) * 5.8 + 16))
                if s_i == len(actors) - 1:
                    body.append(
                        f'<path d="M {x1:.1f} {y - 8} L {x1 - 42:.1f} {y - 8} L {x1 - 42:.1f} {y + 12} L {x1 - 2:.1f} {y + 12}" '
                        f'fill="none" stroke="{color}" stroke-width="1.7"{dash} marker-end="{marker}"/>'
                    )
                    bx = x1 - 48 - bw
                else:
                    body.append(
                        f'<path d="M {x1:.1f} {y - 8} L {x1 + 42:.1f} {y - 8} L {x1 + 42:.1f} {y + 12} L {x1 + 2:.1f} {y + 12}" '
                        f'fill="none" stroke="{color}" stroke-width="1.7"{dash} marker-end="{marker}"/>'
                    )
                    bx = x1 + 48
                body.append(f'<rect x="{bx:.1f}" y="{y - bh / 2:.1f}" width="{bw}" height="{bh}" rx="5" fill="#ffffff" stroke="{color}" stroke-opacity="0.28"/>')
                body.append(_render_multiline_text(bx + bw / 2, y, s_lines, fill=color, font_size=10.5, font_weight="600", line_height=14))
            else:
                body.append(f'<line x1="{x1:.1f}" y1="{y}" x2="{x2:.1f}" y2="{y}" stroke="{color}" stroke-width="1.8"{dash} marker-end="{marker}"/>')
                mid_x = (x1 + x2) / 2
                s_lines = _wrap_lines(label, 36, 2)
                bh = 10 + len(s_lines) * 14
                bw = min(300, max(140, max(_text_units(ln) for ln in s_lines) * 6 + 22))
                body.append(f'<rect x="{mid_x - bw / 2:.1f}" y="{y - bh - 4:.1f}" width="{bw}" height="{bh}" rx="5" fill="#ffffff" fill-opacity="0.96"/>')
                body.append(_render_multiline_text(mid_x, y - bh / 2 - 4, s_lines, fill=color, font_size=10.8, font_weight="600", line_height=14))

        return _svg_wrap(width, height, title, subtitle, body)

    # 无 sequence_flows 时的干净兜底：绝不再把内部岗位塞进"外部协同系统"列
    role_name_map = _build_role_name_map(spec)
    ucs = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
    primary_actor = role_name_map.get(str(ucs[0].get("role")), str(ucs[0].get("role"))) if (ucs and ucs[0].get("role")) else "业务操作人"
    deps = [d for d in ((spec.get("meta") or {}).get("dependencies") or []) if isinstance(d, dict) and d.get("item")]
    ext_actor = re.split(r"[（(+]", str(deps[0]["item"]))[0].strip() if deps else ""

    actors = [primary_actor, "业务工作台前端", "核心业务服务", "业务数据与账本"]
    has_ext = bool(ext_actor and ext_actor not in actors)
    if has_ext:
        actors.append(ext_actor)

    steps: List[Tuple[int, int, str, str]] = []
    if ucs:
        u0 = ucs[0]
        u_title = _clean_text(u0.get("title") or "核心操作")
        post_raw = _clean_text((u0.get("postconditions") or ["更新业务状态并落库"])[0])
        post_txt = re.sub(r"\b[a-z_]+=[a-z0-9_]+\b", "", post_raw).strip(" ，；且") or "更新业务状态并落库"
        next_txt = _clean_text(u0.get("downstream_effect") or u0.get("next_step") or "刷新页面并展示最新结果")
        steps = [
            (0, 1, f"1. 发起「{u_title}」", "sync"),
            (1, 2, "2. 校验权限、必填项与防重提交", "sync"),
            (2, 3, f"3. {post_txt}", "sync"),
            (3, 2, "4. 返回最新业务状态与记录", "return"),
        ]
        if has_ext:
            steps.append((2, 4, "5. 异步通知外部系统协同", "async"))
            steps.append((4, 2, "6. 幂等回写外部执行结果", "return"))
        steps.append((2, 1, f"{len(steps) + 1}. {next_txt}", "return"))
    else:
        steps = [
            (0, 1, "1. 发起业务操作请求", "sync"),
            (1, 2, "2. 权限与规则校验", "sync"),
            (2, 3, "3. 保存业务单据与审计日志", "sync"),
            (3, 2, "4. 返回保存成功", "return"),
            (2, 1, "5. 刷新页面并提示下一步", "return"),
        ]

    col_w = 224
    width = max(1060, 60 + len(actors) * col_w)
    top_y, row_h = 84, 58
    height = top_y + 72 + len(steps) * row_h + 40
    xs = [30 + col_w / 2 + i * col_w for i in range(len(actors))]
    body = []
    for i, act in enumerate(actors):
        x = xs[i]
        body.append(f'<rect x="{x - 86:.1f}" y="{top_y}" width="172" height="44" rx="8" fill="#1e293b" filter="url(#card-shadow)"/>')
        body.append(_render_multiline_text(x, top_y + 22, _wrap_lines(act, 22, 2), fill="#ffffff", font_size=11.5, font_weight="600", line_height=14))
        body.append(f'<line x1="{x:.1f}" y1="{top_y + 44}" x2="{x:.1f}" y2="{height - 22}" stroke="#cbd5e1" stroke-width="1.5" stroke-dasharray="5 4"/>')
    for idx, (s_i, d_i, label, kind) in enumerate(steps):
        y = top_y + 84 + idx * row_h
        x1, x2 = xs[s_i], xs[d_i]
        color = "#64748b" if kind == "return" else ("#7c3aed" if kind == "async" else "#2563eb")
        marker = "url(#arrow-slate)" if kind == "return" else "url(#arrow-blue)"
        dash = ' stroke-dasharray="5 3"' if kind in ("return", "async") else ""
        body.append(f'<line x1="{x1:.1f}" y1="{y}" x2="{x2:.1f}" y2="{y}" stroke="{color}" stroke-width="1.8"{dash} marker-end="{marker}"/>')
        mid_x = (x1 + x2) / 2
        s_lines = _wrap_lines(label, 34, 2)
        bh = 10 + len(s_lines) * 14
        bw = min(280, max(160, max(_text_units(ln) for ln in s_lines) * 6 + 22))
        body.append(f'<rect x="{mid_x - bw / 2:.1f}" y="{y - bh - 4:.1f}" width="{bw}" height="{bh}" rx="5" fill="#ffffff" fill-opacity="0.96"/>')
        body.append(_render_multiline_text(mid_x, y - bh / 2 - 4, s_lines, fill=color, font_size=11, font_weight="600", line_height=14))
    return _svg_wrap(width, height, "核心业务交互时序图", "呈现用户操作、业务校验、数据落库与协同的时间顺序（仅当存在真实外部依赖时显示外部列）", body)


# ============================================================
# DIAG-04：系统边界与数据流架构图（不虚构不存在的移动端）
# ============================================================

def _render_diag04_arch(spec: Dict[str, Any]) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    systems = [s for s in (meta.get("systems") or []) if isinstance(s, dict)]
    sys_names = [str(s.get("name") or "Web 业务工作台") for s in systems[:4]] or ["Web 业务工作台（PC 端）"]
    ents = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
    if len(ents) <= 6:
        ent_names = [str(e.get("name") or e.get("id")) for e in ents] or ["核心业务单据", "操作审计日志"]
    else:
        # 超过 6 个实体时分组打包全部呈现，不再硬截断前 4 个
        ent_names = []
        chunk = 4
        for i in range(0, len(ents), chunk):
            names = [str(e.get("name") or e.get("id")) for e in ents[i : i + chunk]]
            ent_names.append(" / ".join(names))
    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    deps = [d for d in (meta.get("dependencies") or []) if isinstance(d, dict) and d.get("item")]
    ext_names = [str(d["item"]) for d in deps[:4]] or ["独立运行 · 暂无强耦合外部系统"]

    cw, gx, sx = 240, 26, 26
    width = sx * 2 + 4 * cw + 3 * gx
    cols = [
        ("实际业务入口", "#eff6ff", "#93c5fd", "#1e40af", sys_names),
        ("核心业务服务层", "#f0fdf4", "#86efac", "#166534", ["角色权限与数据范围校验", "多级审批与制审分离引擎", "状态流转与反向阻断校验", "审计日志与指标聚合服务"]),
        ("数据存储与异步事件", "#fefce8", "#fde047", "#854d0e", ent_names + (["异步通知与超时扫描任务"] if events else [])),
        ("外部依赖与集成边界", "#fdf4ff", "#e879f9", "#86198f", ext_names),
    ]
    item_h = 58
    max_items = max(len(c[4][:6]) for c in cols)
    ch = 62 + max_items * (item_h + 10) + 12
    height = 90 + ch + 28
    body: List[str] = []

    for idx, (ctitle, bg, bd, tc, items) in enumerate(cols):
        x = sx + idx * (cw + gx)
        y = 90
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="12" fill="#ffffff" stroke="{bd}" stroke-width="1.5" filter="url(#card-shadow)"/>')
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="38" rx="12" fill="{bg}"/>')
        body.append(f'<rect x="{x}" y="{y + 26}" width="{cw}" height="12" fill="{bg}"/>')
        body.append(f'<text x="{x + cw / 2:.1f}" y="{y + 24}" text-anchor="middle" fill="{tc}" font-size="13" font-weight="700">{_esc(ctitle, 16)}</text>')
        for i_idx, item in enumerate(items[:6]):
            iy = y + 52 + i_idx * (item_h + 10)
            body.append(f'<rect x="{x + 12}" y="{iy}" width="{cw - 24}" height="{item_h}" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>')
            body.append(_render_multiline_text(x + cw / 2, iy + item_h / 2, _wrap_lines(item, 28, 3), fill="#334155", font_size=10.8, font_weight="500", line_height=14))
        if idx < len(cols) - 1:
            ax1 = x + cw
            ax2 = ax1 + gx - 2
            body.append(f'<line x1="{ax1}" y1="{y + ch / 2:.1f}" x2="{ax2}" y2="{y + ch / 2:.1f}" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow-blue)"/>')

    return _svg_wrap(width, height, "系统边界与数据流架构图", "严格依据实际交付端与全部核心业务数据对象绘制边界（不虚构未规划终端）", body)


# ============================================================
# DIAG-05：全量核心实体 ER 与主子表关系图（含真实 1:N / 1:1 外键连线）
# ============================================================

def _extract_er_relations(entities: List[Dict[str, Any]]) -> List[Tuple[str, str, str]]:
    """
    从 foreign_key 或 *_id 命名推导主子表关系：(parent_eid, child_eid, fk_label)。
    """
    ent_ids = {str(e.get("id")) for e in entities if e.get("id")}
    ent_names = {str(e.get("id")): str(e.get("name") or e.get("id")) for e in entities if e.get("id")}
    rels: List[Tuple[str, str, str]] = []
    seen: Set[Tuple[str, str]] = set()

    for ent in entities:
        cid = str(ent.get("id") or "")
        if not cid:
            continue
        for fld in ent.get("fields") or []:
            if not isinstance(fld, dict):
                continue
            fk = _clean_text(fld.get("foreign_key") or "")
            parent_eid = ""
            if fk:
                cand = fk.split(".")[0].strip()
                if cand in ent_ids and cand != cid:
                    parent_eid = cand
            if not parent_eid:
                fn = str(fld.get("name") or "")
                if fn.endswith("_id") and not fld.get("unique") and not fld.get("primary_key"):
                    cand = "ENT_" + fn[:-3].upper()
                    if cand in ent_ids and cand != cid:
                        parent_eid = cand
            if parent_eid and (parent_eid, cid) not in seen:
                seen.add((parent_eid, cid))
                rels.append((parent_eid, cid, _human_field_label(fld)))
    return rels


def _render_diag05_er(spec: Dict[str, Any]) -> str:
    """全量核心业务实体 ER 图：不截断实体、清洗枚举串字段名、绘制真实 1:N 外键关系连线与关系汇总栏。"""
    entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
    if not entities:
        entities = [{"id": "ENT_MAIN", "name": "核心业务单据", "fields": [{"name": "id", "label": "单据编号", "required": True}, {"name": "status", "label": "当前状态", "required": True}]}]

    ent_name_map = {str(e.get("id") or ""): str(e.get("name") or e.get("id") or "实体") for e in entities}
    rels = _extract_er_relations(entities)

    cols = min(4, max(2, len(entities)))
    rows_cnt = (len(entities) + cols - 1) // cols
    cw, ch, gx, gy, px = 252, 204, 34, 34, 28
    width = max(1120, px * 2 + cols * cw + (cols - 1) * gx)
    top_y = 84
    grid_bottom = top_y + rows_cnt * ch + (rows_cnt - 1) * gy

    # 底部关系总览清单（每行 2 条，研发一眼看清全部 1:N 主子关系）
    rel_rows = (len(rels) + 1) // 2 if rels else 0
    rel_box_h = (40 + rel_rows * 22 + 12) if rels else 0
    height = grid_bottom + (rel_box_h + 26 if rel_box_h else 30)

    pos: Dict[str, Tuple[int, int]] = {}
    body: List[str] = []
    edge_svg: List[str] = []

    for idx, ent in enumerate(entities):
        r, c = idx // cols, idx % cols
        x = px + c * (cw + gx)
        y = top_y + r * (ch + gy)
        eid = str(ent.get("id") or f"E{idx}")
        pos[eid] = (x, y)

    # 先在背景层画最多 12 条清晰外键关系线（同排水平或跨排通道，避免把画布变成蜘蛛网）
    for r_idx, (pid, cid, _flbl) in enumerate(rels[:12]):
        if pid not in pos or cid not in pos:
            continue
        x1, y1 = pos[pid]
        x2, y2 = pos[cid]
        if abs(y1 - y2) < 4:
            # 同行连接：走卡片顶部/底部微通道
            cx1 = x1 + cw / 2
            cx2 = x2 + cw / 2
            if abs(x2 - x1) == cw + gx:
                lx1, lx2 = (x1 + cw, x2) if x2 > x1 else (x1, x2 + cw)
                ly = y1 + ch / 2 + ((r_idx % 3) - 1) * 14
                edge_svg.append(f'<line x1="{lx1}" y1="{ly:.1f}" x2="{lx2}" y2="{ly:.1f}" stroke="#6366f1" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#arrow-indigo)"/>')
                edge_svg.append(f'<text x="{lx1 + (10 if x2 > x1 else -10)}" y="{ly - 4:.1f}" text-anchor="middle" fill="#4f46e5" font-size="9" font-weight="700">1</text>')
                edge_svg.append(f'<text x="{lx2 + (-10 if x2 > x1 else 10)}" y="{ly - 4:.1f}" text-anchor="middle" fill="#4f46e5" font-size="9" font-weight="700">N</text>')
            else:
                ry_ch = y1 - 12 - (r_idx % 2) * 8
                edge_svg.append(
                    f'<path d="M {cx1:.1f} {y1} L {cx1:.1f} {ry_ch} L {cx2:.1f} {ry_ch} L {cx2:.1f} {y2 - 2}" '
                    f'fill="none" stroke="#6366f1" stroke-width="1.2" stroke-opacity="0.7" stroke-dasharray="4 3" marker-end="url(#arrow-indigo)"/>'
                )
        else:
            # 跨行连接：从父表下边/侧边走垂直间隙到子表上边
            cx1 = x1 + cw / 2 + ((r_idx % 3) - 1) * 16
            cx2 = x2 + cw / 2 + ((r_idx % 3) - 1) * 16
            mid_y = (y1 + ch + y2) / 2 if y2 > y1 else (y2 + ch + y1) / 2
            y_start = y1 + ch if y2 > y1 else y1
            y_end = y2 - 2 if y2 > y1 else y2 + ch + 2
            edge_svg.append(
                f'<path d="M {cx1:.1f} {y_start} L {cx1:.1f} {mid_y:.1f} L {cx2:.1f} {mid_y:.1f} L {cx2:.1f} {y_end}" '
                f'fill="none" stroke="#6366f1" stroke-width="1.2" stroke-opacity="0.65" stroke-dasharray="4 3" marker-end="url(#arrow-indigo)"/>'
            )

    body.extend(edge_svg)

    # 绘制全部实体表卡片
    for idx, ent in enumerate(entities):
        eid = str(ent.get("id") or f"E{idx}")
        x, y = pos[eid]
        ename = str(ent.get("name") or eid)
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="10" fill="#ffffff" stroke="#93c5fd" stroke-width="1.4" filter="url(#card-shadow)"/>')
        body.append(f'<rect x="{x}" y="{y}" width="{cw}" height="34" rx="10" fill="#1e3a8a"/>')
        body.append(f'<rect x="{x}" y="{y + 24}" width="{cw}" height="10" fill="#1e3a8a"/>')
        body.append(f'<text x="{x + 12}" y="{y + 22}" fill="#ffffff" font-size="12.2" font-weight="700">{_esc(ename, 18)}</text>')
        fields = [f for f in (ent.get("fields") or []) if isinstance(f, dict)][:6]
        for f_idx, fld in enumerate(fields):
            fy = y + 54 + f_idx * 24
            short_desc = _human_field_label(fld)
            is_pk = bool(fld.get("primary_key")) or f_idx == 0 and str(fld.get("name") or "").endswith("_id")
            is_fk = bool(fld.get("foreign_key"))
            tag = "PK" if is_pk else ("FK" if is_fk else ("必填" if fld.get("required") else "选填"))
            tag_bg = "#dbeafe" if is_pk else ("#e0e7ff" if is_fk else ("#fee2e2" if fld.get("required") else "#f1f5f9"))
            tag_c = "#1d4ed8" if is_pk else ("#4338ca" if is_fk else ("#b91c1c" if fld.get("required") else "#64748b"))
            body.append(f'<text x="{x + 12}" y="{fy}" fill="#334155" font-size="11">{_esc(short_desc, 16)}</text>')
            body.append(f'<rect x="{x + cw - 44}" y="{fy - 11}" width="32" height="16" rx="4" fill="{tag_bg}"/>')
            body.append(f'<text x="{x + cw - 28}" y="{fy + 0.5}" text-anchor="middle" fill="{tag_c}" font-size="9.5" font-weight="600">{tag}</text>')

    # 底部主子表关系清单（确保每条 1:N 关系都可读无误）
    if rels:
        ry = grid_bottom + 20
        body.append(f'<rect x="{px}" y="{ry}" width="{width - px * 2}" height="{rel_box_h}" rx="10" fill="#eef2ff" stroke="#c7d2fe"/>')
        body.append(f'<text x="{px + 16}" y="{ry + 24}" fill="#312e81" font-size="12" font-weight="700">主子表外键关联关系（共 {len(rels)} 条 · 全部 {len(entities)} 个核心实体）</text>')
        half_w = (width - px * 2 - 32) / 2
        for i, (pid, cid, flbl) in enumerate(rels):
            col_i = i % 2
            row_i = i // 2
            tx = px + 16 + col_i * half_w
            ty = ry + 48 + row_i * 22
            rel_text = f"• {ent_name_map.get(pid, pid)} (1) ── ({flbl}) ──> (N) {ent_name_map.get(cid, cid)}"
            body.append(f'<text x="{tx:.1f}" y="{ty}" fill="#3730a3" font-size="11">{_esc(rel_text, 48)}</text>')

    return _svg_wrap(width, height, "核心业务实体与主子表关系图（ER）", f"全量展示 {len(entities)} 个核心实体、PK/FK/必填标识及 {len(rels)} 条 1:N 外键关联关系", body)


# ============================================================
# DIAG-06：核心实体状态机与正逆流转图（放宽条件标签，支持跨状态机联动说明）
# ============================================================

def _render_diag06_statemachine(spec: Dict[str, Any]) -> str:
    sms = [s for s in (spec.get("state_machines") or []) if isinstance(s, dict)][:6]
    if not sms:
        sms = [{"name": "业务单据生命周期", "states": [{"id": "草稿", "label": "草稿"}, {"id": "处理中", "label": "处理中"}, {"id": "已完成", "label": "已完成"}], "transitions": [{"from": "草稿", "to": "处理中", "trigger": "提交"}, {"from": "处理中", "to": "已完成", "trigger": "审核通过"}]}]

    all_sm_raw = [sm for sm in (spec.get("state_machines") or []) if isinstance(sm, dict)]
    nw_std, min_gap = 152, 114
    max_st = max(len([st for st in (sm.get("states") or []) if isinstance(st, dict)][:8]) for sm in sms)
    width = max(1120, 120 + max_st * nw_std + max(0, max_st - 1) * min_gap)
    nh = 64

    # 预计算每张状态机卡片的动态高度（每条跨步/逆向折线独占独立通道，杜绝压字重叠）
    layouts: List[Dict[str, Any]] = []
    cur_y = 80
    for sm in sms:
        all_states_raw = [st for st in (sm.get("states") or []) if isinstance(st, dict)]
        states = all_states_raw[:8]
        all_trs_raw = [tr for tr in (sm.get("transitions") or []) if isinstance(tr, dict)]
        trs = all_trs_raw[:16]
        idx_map = {str(st.get("id")): i for i, st in enumerate(states)}
        n_fwd_jump = 0
        n_rev = 0
        for tr in trs:
            fr, to = str(tr.get("from") or ""), str(tr.get("to") or "")
            if fr not in idx_map or to not in idx_map or fr == to:
                continue
            if idx_map[to] > idx_map[fr]:
                if idx_map[to] - idx_map[fr] > 1:
                    n_fwd_jump += 1
            else:
                n_rev += 1
        top_pad = 58 + n_fwd_jump * 26
        bot_pad = 44 + n_rev * 26
        sm_h = max(260, top_pad + nh + bot_pad + (18 if (len(all_states_raw) > len(states) or len(all_trs_raw) > len(trs)) else 0))
        layouts.append({"sm": sm, "by": cur_y, "h": sm_h, "top_pad": top_pad, "states": states, "all_states_raw": all_states_raw, "trs": trs, "all_trs_raw": all_trs_raw})
        cur_y += sm_h + 22
    height = cur_y + 18
    body: List[str] = []

    for lay in layouts:
        sm = lay["sm"]
        by = lay["by"]
        sm_h = lay["h"]
        sm_name = str(sm.get("name") or sm.get("id") or "核心状态机")
        cross_trig = _clean_text(sm.get("cross_trigger") or "")
        body.append(f'<rect x="20" y="{by}" width="{width - 40}" height="{sm_h}" rx="12" fill="#ffffff" stroke="#cbd5e1" filter="url(#card-shadow)"/>')
        body.append(f'<text x="36" y="{by + 28}" fill="#0f172a" font-size="14" font-weight="700">{_esc(sm_name, 48)}</text>')
        if cross_trig:
            body.append(f'<text x="{width - 36}" y="{by + 27}" text-anchor="end" fill="#4f46e5" font-size="10.5" font-weight="600">{_esc("联动：" + cross_trig, 56)}</text>')

        all_states_raw = lay["all_states_raw"]
        states = lay["states"]
        all_trs_raw = lay["all_trs_raw"]
        if len(all_states_raw) > len(states) or len(all_trs_raw) > len(lay["trs"]):
            body.append(f'<text x="36" y="{by + sm_h - 10}" fill="#64748b" font-size="10">注：已展示前 {len(states)} 个状态与前 16 条流转，其余详见正文状态机明细表</text>')
        if not states:
            continue
        lbl_map = {str(st.get("id")): str(st.get("label") or st.get("id")) for st in states}
        nw = nw_std
        gap = max(min_gap, (width - 120 - len(states) * nw) // max(1, len(states) - 1)) if len(states) > 1 else min_gap
        row_total = len(states) * nw + max(0, len(states) - 1) * gap
        start_x = (width - row_total) // 2

        pos: Dict[str, Tuple[int, int]] = {}
        sy = by + lay["top_pad"]
        for idx, st in enumerate(states):
            sid = str(st.get("id"))
            sx = start_x + idx * (nw + gap)
            pos[sid] = (sx, sy)
            stype = str(st.get("type") or "")
            fill = "#eff6ff" if stype == "initial" else ("#f0fdf4" if stype == "terminal" else "#ffffff")
            stroke = "#2563eb" if stype == "initial" else ("#16a34a" if stype == "terminal" else "#64748b")
            body.append(f'<rect x="{sx}" y="{sy}" width="{nw}" height="{nh}" rx="28" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
            body.append(_render_multiline_text(sx + nw / 2, sy + nh / 2, _wrap_lines(lbl_map[sid], 18, 3), fill="#0f172a", font_size=11.5, font_weight="600", line_height=15))

        rev_y_offset = 0
        fwd_jump_offset = 0
        adj_idx = 0
        for tr in lay["trs"]:
            if not isinstance(tr, dict):
                continue
            fr, to = str(tr.get("from") or ""), str(tr.get("to") or "")
            if fr not in pos or to not in pos or fr == to:
                continue
            x1, y1 = pos[fr]
            x2, y2 = pos[to]
            trig = _clean_text(tr.get("short_trigger") or tr.get("trigger") or "流转")
            if len(trig) > 16:
                trig = _clean_text(re.split(r"[（(，,；;]", trig)[0]) or trig
            if len(trig) > 16:
                trig = trig[:15] + "…"
            if x2 > x1:
                if x2 - (x1 + nw) <= gap + 8:
                    body.append(f'<line x1="{x1 + nw}" y1="{y1 + nh // 2}" x2="{x2 - 2}" y2="{y2 + nh // 2}" stroke="#2563eb" stroke-width="1.6" marker-end="url(#arrow-blue)"/>')
                    pill_dy = -21 if (adj_idx % 2 == 0) else 21
                    adj_idx += 1
                    body.append(_render_label_pill((x1 + nw + x2) / 2, y1 + nh / 2 + pill_dy, trig, "#2563eb"))
                else:
                    arc_y = sy - 26 - fwd_jump_offset * 26
                    fwd_jump_offset += 1
                    body.append(
                        f'<path d="M {x1 + nw // 2} {y1} L {x1 + nw // 2} {arc_y} L {x2 + nw // 2} {arc_y} L {x2 + nw // 2} {y2 - 2}" '
                        f'fill="none" stroke="#2563eb" stroke-width="1.5" marker-end="url(#arrow-blue)"/>'
                    )
                    body.append(_render_label_pill((x1 + x2 + nw) / 2, arc_y, trig, "#2563eb"))
            else:
                arc_y = sy + nh + 26 + rev_y_offset * 26
                rev_y_offset += 1
                body.append(
                    f'<path d="M {x1 + nw // 2} {y1 + nh} L {x1 + nw // 2} {arc_y} L {x2 + nw // 2} {arc_y} L {x2 + nw // 2} {y2 + nh + 2}" '
                    f'fill="none" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 3" marker-end="url(#arrow-rose)"/>'
                )
                body.append(_render_label_pill((x1 + x2 + nw) / 2, arc_y, trig, "#e11d48"))

    return _svg_wrap(width, height, "核心实体状态机与正逆流转图", "蓝色实线表示正向流转，红色虚线表示驳回、取消、退回或冲正等逆向路径", body)


# ============================================================
# 兼容注册表 + 动态场景图谱目录 API
# ============================================================

DIAGRAM_SPECS = [
    ("DIAG-00", "00-DIAG-00-核心业务闭环流程图.svg", "核心业务闭环流程图", _render_diag00_core_flow),
    ("DIAG-01", "01-DIAG-01-业务功能树与页面总账.svg", "业务功能树与页面总账", _render_diag01_tree),
    ("DIAG-02", "02-DIAG-02-端到端跨角色业务泳道流程图.svg", "跨角色职责与业务泳道图", _render_diag02_swimlane),
    ("DIAG-03", "03-DIAG-03-核心业务交互时序图.svg", "核心业务交互时序图", _render_diag03_sequence),
    ("DIAG-04", "04-DIAG-04-系统边界与数据流架构图.svg", "系统边界与数据流架构图", _render_diag04_arch),
    ("DIAG-05", "05-DIAG-05-核心实体ER与主子表关系图.svg", "核心实体 ER 与主子表关系图", _render_diag05_er),
    ("DIAG-06", "06-DIAG-06-核心实体状态机与正逆流转图.svg", "核心实体状态机与正逆流转图", _render_diag06_statemachine),
]


def _make_flow_renderer(flow: Dict[str, Any]) -> Callable[[Dict[str, Any]], str]:
    def _render(sp: Dict[str, Any]) -> str:
        return _render_scenario_swimlane(flow, sp)
    return _render


def build_diagram_catalog(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    构建按真实业务场景驱动的完整图表目录：
    - group='scenario'：DIAG-00 全景总图 + spec.business_flows 中的全部 N 个独立场景跨角色泳道图；
    - group='structure'：功能树、ER 关系图、状态机图，以及未被 diagrams_config.hide 隐藏的可选视图。
    """
    cfg = spec.get("diagrams_config") if isinstance(spec.get("diagrams_config"), dict) else {}
    hidden = {str(x).upper() for x in (cfg.get("hide") or []) if x}
    catalog: List[Dict[str, Any]] = []

    ov = spec.get("overview_flow")
    ov_name = _clean_text(ov.get("name") or "端到端业务全景总图") if isinstance(ov, dict) else "核心业务闭环全景图"
    ov_desc = (
        _clean_text(ov.get("summary") or ov.get("downstream_closure") or "串联全部核心业务阶段、跨模块衔接与风控闭环。")
        if isinstance(ov, dict)
        else "串联全部业务场景主链路、判断分支、异常回流与上下游联动承接。"
    )
    catalog.append({
        "id": "DIAG-00",
        "filename": "00-DIAG-00-核心业务闭环流程图.svg",
        "group": "scenario",
        "name": ov_name,
        "desc": ov_desc,
        "renderer": _render_diag00_core_flow,
    })

    flows = [f for f in (spec.get("business_flows") or []) if isinstance(f, dict) and (f.get("steps") or [])]
    for idx, fl in enumerate(flows):
        fid = str(fl.get("id") or f"FLOW-{idx + 1:03d}")
        fname = _clean_text(fl.get("name") or fid)
        safe_nm = _safe_filename_part(fname, fid)
        catalog.append({
            "id": fid,
            "filename": f"{10 + idx:02d}-{fid}-{safe_nm}.svg",
            "group": "scenario",
            "name": fname,
            "desc": _clean_text(fl.get("summary") or fl.get("downstream_closure") or f"独立业务场景「{fname}」跨角色泳道流程图。"),
            "renderer": _make_flow_renderer(fl),
        })

    struct_meta = {
        "DIAG-01": ("01-DIAG-01-业务功能树与页面总账.svg", "业务功能树与页面总账", "按业务域梳理全部一级模块与功能页面结构。", _render_diag01_tree),
        "DIAG-02": ("02-DIAG-02-端到端跨角色业务泳道流程图.svg", "跨角色协同泳道总图", "跨岗位呈现代表性主闭环、条件分支与逆向回流。", _render_diag02_swimlane),
        "DIAG-03": ("03-DIAG-03-核心业务交互时序图.svg", "核心交易交互时序图", "按时间顺序呈现真实角色与核心服务的请求、校验、账本事务与异常回滚。", _render_diag03_sequence),
        "DIAG-04": ("04-DIAG-04-系统边界与数据流架构图.svg", "系统边界与数据流架构图", "严格依据实际交付端与全部业务数据对象绘制边界。", _render_diag04_arch),
        "DIAG-05": ("05-DIAG-05-核心实体ER与主子表关系图.svg", "核心实体关系图（ER）", "全量展示所有核心实体、PK/FK/必填标识及 1:N 主子表关系。", _render_diag05_er),
        "DIAG-06": ("06-DIAG-06-核心实体状态机与正逆流转图.svg", "状态机正逆流转图", "蓝实线正向流转、红虚线驳回/重提/终止等逆向路径。", _render_diag06_statemachine),
    }
    for did, (fn, name, desc, rnd) in struct_meta.items():
        if did in hidden:
            continue
        catalog.append({
            "id": did,
            "filename": fn,
            "group": "structure",
            "name": name,
            "desc": desc,
            "renderer": rnd,
        })
    return catalog


def _spec_fingerprint(spec: Dict[str, Any]) -> str:
    raw = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _is_builtin_svg(p: Path) -> bool:
    try:
        return "pm-os-spec-sha:" in p.read_text(encoding="utf-8", errors="ignore")[:4096]
    except Exception:
        return False


def ensure_svg_diagrams(
    spec: Dict[str, Any],
    diagrams_dir: Path,
    preserve_custom_svg: bool = False,
) -> Dict[str, str]:
    """
    确保 diagrams_dir 中存在 7 类基础兼容 .svg 矢量图（保持老单测与历史项目契约不变）。
    返回 { "DIAG-00": "filename.svg", ... }（固定 7 项）。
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
        for dup in matches:
            if dup == out_file:
                continue
            if _is_builtin_svg(dup):
                dup.unlink()

    return result


def ensure_all_diagrams(
    spec: Dict[str, Any],
    diagrams_dir: Path,
    preserve_custom_svg: bool = False,
) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """
    先生成 7 张基础兼容图（ensure_svg_diagrams），再为全部 business_flows 生成独立场景泳道 SVG。
    返回 (svg_map, catalog)。
    """
    svg_map = ensure_svg_diagrams(spec, diagrams_dir, preserve_custom_svg=preserve_custom_svg)
    spec_sha = _spec_fingerprint(spec)
    catalog = build_diagram_catalog(spec)
    keep_flow_files: Set[str] = set()

    for item in catalog:
        did = item["id"]
        if did.startswith("DIAG-"):
            continue
        out_file = diagrams_dir / item["filename"]
        keep_flow_files.add(out_file.name)
        if preserve_custom_svg and out_file.exists() and not _is_builtin_svg(out_file):
            svg_map[did] = out_file.name
            continue
        svg_body = item["renderer"](spec)
        out_file.write_text(f"<!-- pm-os-spec-sha: {spec_sha} -->\n{svg_body}", encoding="utf-8")
        svg_map[did] = out_file.name

    # 清理过期旧内置流程 SVG（覆盖 FLOW- 及自定义 ID 旧图，不动无指纹手工图）
    builtin_base_names = {item[1] for item in DIAGRAM_SPECS}
    for p in diagrams_dir.glob("*.svg"):
        if p.name not in keep_flow_files and p.name not in builtin_base_names and _is_builtin_svg(p):
            p.unlink()

    return svg_map, catalog
