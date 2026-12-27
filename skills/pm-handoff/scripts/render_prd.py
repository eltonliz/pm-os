#!/usr/bin/env python3
"""
PM-OS 自包含交互式 HTML PRD 渲染器（零第三方依赖）
将任意 Markdown PRD 一键转换为自带目录侧边栏、章节搜索、Mermaid 图表渲染、
P0/UC/BR 徽章高亮、深浅色切换与打印 PDF 样式的单文件 HTML。

用法：
  python3 <skill_dir>/scripts/render_prd.py <input.md> [-o <output.html>] [--title "文档标题"]
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import hashlib
import re
import sys
from pathlib import Path
from typing import List, Tuple

SAFE_REL_URL_RE = re.compile(r"^[A-Za-z0-9_.-]+(?:[/?#][^\s]*)?$")
UNSAFE_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
BADGE_ID_CODE_RE = re.compile(r"^(?:UC|BR|FR|EVT|US|SM|ENT|DM|ROLE)[-_][A-Za-z0-9_-]+$")
_SVG_INSTANCE_SEQ = 0


def _next_svg_prefix() -> str:
    global _SVG_INSTANCE_SEQ
    _SVG_INSTANCE_SEQ += 1
    return f"svg{_SVG_INSTANCE_SEQ}_"


def _namespace_svg_ids(svg: str) -> str:
    """为每份内联 SVG 的 id 与 url(#id)/href=\"#id\"/<style>#id 引用做单遍唯一前缀改写，避免 DOM ID 冲突。"""
    prefix = _next_svg_prefix()
    id_map: dict[str, str] = {}
    for m in re.finditer(r"(?<![A-Za-z0-9_-])id\s*=\s*([\"'])([^\"']+)\1", svg):
        old = m.group(2)
        if old and old not in id_map:
            id_map[old] = prefix + old
    if not id_map:
        return svg

    def _repl_id_attr(m: re.Match[str]) -> str:
        old = m.group(3)
        return f"{m.group(1)}{m.group(2)}{id_map.get(old, old)}{m.group(2)}"

    def _repl_url(m: re.Match[str]) -> str:
        old = m.group(2)
        if old not in id_map:
            return m.group(0)
        q = m.group(1) or ""
        return f"url({q}#{id_map[old]}{q})"

    def _repl_href(m: re.Match[str]) -> str:
        old = m.group(3)
        if old not in id_map:
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}#{id_map[old]}{m.group(2)}"

    svg = re.sub(r"((?<![A-Za-z0-9_-])id\s*=\s*)([\"'])([^\"']+)\2", _repl_id_attr, svg)
    svg = re.sub(r"url\(\s*([\"']?)#([^\"')\s]+)\1\s*\)", _repl_url, svg)
    svg = re.sub(r"((?<![A-Za-z0-9_-])(?:xlink:)?href\s*=\s*)([\"'])#([^\"']+)\2", _repl_href, svg)

    def _repl_style_block(sm: re.Match[str]) -> str:
        css = sm.group(2)
        css = re.sub(
            r"#([A-Za-z_][A-Za-z0-9_-]*)",
            lambda cm: f"#{id_map[cm.group(1)]}" if cm.group(1) in id_map else cm.group(0),
            css,
        )
        return f"{sm.group(1)}{css}{sm.group(3)}"

    svg = re.sub(r"(<style\b[^>]*>)([\s\S]*?)(</style>)", _repl_style_block, svg, flags=re.IGNORECASE)
    return svg


def _is_safe_url(url: str) -> bool:
    u = url.strip()
    if not u or u.startswith("//"):
        return False
    if u.lower().startswith(("http://", "https://", "mailto:", "#", "./", "../")):
        return True
    if u.startswith("/"):
        return True
    if UNSAFE_SCHEME_RE.match(u):
        return False
    return bool(SAFE_REL_URL_RE.match(u))


def _sanitize_svg(svg: str) -> str:
    """净化内联 SVG，移除脚本、foreignObject、动画劫持、外链样式、事件处理属性及危险协议 URI。"""
    s = re.sub(r"<script\b[\s\S]*?</script>", "", svg, flags=re.IGNORECASE)
    s = re.sub(r"<foreignObject\b[\s\S]*?</foreignObject>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<(?:iframe|object|embed)\b[\s\S]*?(?:</(?:iframe|object|embed)>|/?>)", "", s, flags=re.IGNORECASE)
    s = re.sub(r"</?(?:animate|set)\b[^>]*>", "", s, flags=re.IGNORECASE)
    s = re.sub(
        r"<style\b[^>]*>([\s\S]*?)</style>",
        lambda m: "<style>" + re.sub(r"url\s*\([^)]*\)", "none", re.sub(r"@import[^;]*;?", "", m.group(1), flags=re.IGNORECASE), flags=re.IGNORECASE) + "</style>",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"\s+on[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", s, flags=re.IGNORECASE)

    def _clean_href(m: re.Match[str]) -> str:
        attr = m.group(1)
        val = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else (m.group(4) or ""))
        norm = re.sub(r"[\x00-\x20]+", "", html.unescape(val)).lower()
        if norm.startswith(("javascript:", "vbscript:", "data:text/html", "data:image/svg+xml")):
            return f'{attr}=""'
        return m.group(0)

    s = re.sub(r"""\b(href|xlink:href)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", _clean_href, s, flags=re.IGNORECASE)
    return s


def _apply_badges_and_emphasis(escaped: str) -> str:
    s = re.sub(r"&lt;br\s*/?&gt;", "<br/>", escaped, flags=re.IGNORECASE)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    # 避免把乘法公式（如 单价*数量 - 优惠*折扣）误解析成斜体 <em>
    s = re.sub(r"(?:^|(?<=[\s(\[（【，。；：、!！?？]))\*(?!\s)([^*\n]+?)(?<!\s)\*(?=[\s)\]}）】，。；：、.,!！?？]|$)", r"<em>\1</em>", s)
    s = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", s)
    s = re.sub(r"\b((?:UC|BR|FR|EVT|US|SM|ENT|DM|ROLE)[-_][A-Za-z0-9_-]+)\b", r'<span class="badge badge-id">\1</span>', s)
    s = re.sub(r"(?<![A-Za-z0-9_-])(P0)(?![A-Za-z0-9_-])", r'<span class="badge badge-p0">\1</span>', s)
    s = re.sub(r"(?<![A-Za-z0-9_-])(P1)(?![A-Za-z0-9_-])", r'<span class="badge badge-p1">\1</span>', s)
    s = re.sub(r"(?<![A-Za-z0-9_-])(P2)(?![A-Za-z0-9_-])", r'<span class="badge badge-p2">\1</span>', s)
    return s


def md_inline(text: str, base_dir: Path | None = None, diagrams_dir: Path | None = None) -> str:
    """安全渲染行内 Markdown：隔离行内代码与链接属性，支持本地 .svg 矢量图自动内联，保留 ID 徽章高亮并防危险协议注入。"""
    tokens: List[str] = []

    def stash(html_snippet: str) -> str:
        idx = len(tokens)
        tokens.append(html_snippet)
        return f"\x00TOK{idx}\x00"

    def repl_code(m: re.Match[str]) -> str:
        inner = m.group(1)
        if BADGE_ID_CODE_RE.match(inner):
            return stash(f'<code class="badge badge-id">{html.escape(inner)}</code>')
        return stash(f"<code>{html.escape(inner)}</code>")

    work = re.sub(r"`([^`]+)`", repl_code, text)

    def repl_image(m: re.Match[str]) -> str:
        alt_raw = m.group(1)
        url_raw = m.group(2).strip()
        if not _is_safe_url(url_raw):
            return stash(html.escape(alt_raw or "[image]"))
        if url_raw.lower().endswith(".svg") and not url_raw.lower().startswith(("http://", "https://")):
            cand_pairs: List[Tuple[Path, Path]] = []
            if base_dir:
                b_res = base_dir.resolve()
                cand_pairs.append((b_res, (b_res / url_raw).resolve()))
            if diagrams_dir:
                d_res = diagrams_dir.resolve()
                cand_pairs.append((d_res, (d_res / Path(url_raw).name).resolve()))
            for root_res, cp in cand_pairs:
                # 严禁路径穿越读取基目录外的宿主机任意 .svg 文件
                if not cp.is_relative_to(root_res):
                    continue
                if cp.is_file():
                    raw_svg = cp.read_text(encoding="utf-8", errors="ignore")
                    m_svg = re.search(r"(<svg\b[\s\S]*?</svg>)", raw_svg, flags=re.IGNORECASE)
                    if m_svg:
                        svg_instance = _namespace_svg_ids(_sanitize_svg(m_svg.group(1)))
                        return stash(
                            f'<div class="inline-svg-box" style="margin:14px 0;padding:12px;background:#fff;border:1px solid var(--border);border-radius:10px;overflow-x:auto;">'
                            f'{svg_instance}</div>'
                        )
        safe_src = html.escape(url_raw, quote=True)
        safe_alt = html.escape(alt_raw, quote=True)
        return stash(f'<img src="{safe_src}" alt="{safe_alt}" style="max-width:100%;border-radius:8px;" />')

    work = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", repl_image, work)

    def repl_link(m: re.Match[str]) -> str:
        label_raw = m.group(1)
        url_raw = m.group(2).strip()
        label_html = _apply_badges_and_emphasis(html.escape(label_raw))
        for idx, tok in enumerate(tokens):
            label_html = label_html.replace(f"\x00TOK{idx}\x00", tok)
        if not _is_safe_url(url_raw):
            return stash(label_html)
        safe_href = html.escape(url_raw, quote=True)
        return stash(f'<a href="{safe_href}" target="_blank" rel="noopener noreferrer">{label_html}</a>')

    work = re.sub(r"\[([^\]]+)\]\(((?:[^()]|\([^()]*\))+)\)", repl_link, work)
    work = _apply_badges_and_emphasis(html.escape(work))

    for idx, tok in enumerate(tokens):
        work = work.replace(f"\x00TOK{idx}\x00", tok)
    return work


def _clean_toc_title(raw: str) -> str:
    s = re.sub(r"`([^`]+)`", r"\1", raw)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    return s.strip()


def split_table_row(line: str) -> List[str]:
    """切分 Markdown 表格行，正确忽略反引号内及转义 \\| 的竖线。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells: List[str] = []
    buf: List[str] = []
    in_code = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def render_list_block(
    lines: List[str],
    start: int,
    base_dir: Path | None = None,
    diagrams_dir: Path | None = None,
) -> Tuple[str, int]:
    """支持缩进嵌套的有序/无序列表渲染。"""
    n = len(lines)
    i = start
    items: List[Tuple[int, str, str]] = []
    while i < n:
        ln = lines[i]
        m_ul = re.match(r"^(\s*)[-*+]\s+(.*)$", ln)
        m_ol = re.match(r"^(\s*)\d+\.\s+(.*)$", ln)
        if m_ul:
            indent = len(m_ul.group(1).replace("\t", "  "))
            t = m_ul.group(2)
            t = re.sub(r"^\[x\]\s*", "✅ ", t, flags=re.IGNORECASE)
            t = re.sub(r"^\[\s\]\s*", "⬜ ", t)
            items.append((indent, "ul", t))
            i += 1
        elif m_ol:
            indent = len(m_ol.group(1).replace("\t", "  "))
            items.append((indent, "ol", m_ol.group(2)))
            i += 1
        elif items and ln.startswith("  ") and ln.strip():
            # 缩进续行说明并入上一列表项，避免切断 <ol> 重置编号
            prev_ind, prev_tag, prev_txt = items[-1]
            items[-1] = (prev_ind, prev_tag, prev_txt + " " + ln.strip())
            i += 1
        else:
            break

    html_parts: List[str] = []
    stack: List[Tuple[int, str]] = []

    for indent, tag, content in items:
        if not stack or indent > stack[-1][0]:
            html_parts.append(f"<{tag}>")
            stack.append((indent, tag))
        else:
            while len(stack) > 1 and indent < stack[-1][0]:
                _, prev_tag = stack.pop()
                html_parts.append(f"</{prev_tag}>")
            if stack[-1][1] != tag:
                _, prev_tag = stack.pop()
                html_parts.append(f"</{prev_tag}><{tag}>")
                stack.append((indent, tag))
        html_parts.append(f"<li>{md_inline(content, base_dir=base_dir, diagrams_dir=diagrams_dir)}</li>")

    while stack:
        _, prev_tag = stack.pop()
        html_parts.append(f"</{prev_tag}>")

    return "".join(html_parts), i


def markdown_to_html(
    md_text: str,
    base_dir: Path | None = None,
    diagrams_dir: Path | None = None,
) -> Tuple[str, List[Tuple[int, str, str]]]:
    lines = md_text.splitlines()
    out: List[str] = []
    toc: List[Tuple[int, str, str]] = []
    i, n, h_idx = 0, len(lines), 0

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if re.match(r"^<details(?:\s+open)?\s*>$", stripped, flags=re.IGNORECASE):
            out.append(stripped)
            i += 1
            continue
        if stripped.lower() == "</details>":
            out.append("</details>")
            i += 1
            continue
        if stripped.lower().startswith("<summary>") and stripped.lower().endswith("</summary>"):
            summary_inner = stripped[len("<summary>"):-len("</summary>")]
            out.append(f"<summary>{md_inline(summary_inner, base_dir=base_dir, diagrams_dir=diagrams_dir)}</summary>")
            i += 1
            continue

        fence_m = re.match(r"^(`{3,})(.*)$", stripped)
        if fence_m:
            fence_len = len(fence_m.group(1))
            lang = fence_m.group(2).strip().lower()
            code_lines = []
            i += 1
            close_re = re.compile(rf"^`{{{fence_len},}}\s*$")
            while i < n and not close_re.match(lines[i].strip()):
                code_lines.append(lines[i])
                i += 1
            i += 1
            code = "\n".join(code_lines)
            if lang == "mermaid":
                out.append(f'<div class="mermaid-wrap"><div class="mermaid">{html.escape(code)}</div></div>')
            else:
                out.append(f'<pre><code class="lang-{html.escape(lang)}">{html.escape(code)}</code></pre>')
            continue

        hm = re.match(r"^(#{1,6})\s+(.+)$", line)
        if hm:
            lvl = len(hm.group(1))
            title = hm.group(2).strip()
            h_idx += 1
            hid = f"sec-{h_idx}"
            if lvl <= 3:
                toc.append((lvl, hid, _clean_toc_title(title)))
            out.append(f'<h{lvl} id="{hid}">{md_inline(title, base_dir=base_dir, diagrams_dir=diagrams_dir)}</h{lvl}>')
            i += 1
            continue

        if re.match(r"^[-*_]{3,}\s*$", stripped):
            out.append("<hr />")
            i += 1
            continue

        if "|" in line and i + 1 < n and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
            headers = split_table_row(line)
            col_count = len(headers)
            i += 2
            rows = []
            while i < n and "|" in lines[i] and lines[i].strip():
                r = split_table_row(lines[i])
                if len(r) < col_count:
                    r.extend([""] * (col_count - len(r)))
                elif len(r) > col_count:
                    r = r[:col_count]
                rows.append(r)
                i += 1
            th = "".join(f"<th>{md_inline(h, base_dir=base_dir, diagrams_dir=diagrams_dir)}</th>" for h in headers)
            tbody = "".join("<tr>" + "".join(f"<td>{md_inline(c, base_dir=base_dir, diagrams_dir=diagrams_dir)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{tbody}</tbody></table></div>')
            continue

        if stripped.startswith(">"):
            qs = []
            while i < n and lines[i].strip().startswith(">"):
                qs.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote>{'<br/>'.join(md_inline(x, base_dir=base_dir, diagrams_dir=diagrams_dir) for x in qs)}</blockquote>")
            continue

        if re.match(r"^\s*(?:[-*+]|\d+\.)\s+", line):
            list_html, i = render_list_block(lines, i, base_dir=base_dir, diagrams_dir=diagrams_dir)
            out.append(list_html)
            continue

        if not stripped:
            i += 1
            continue

        ps = [line]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#{1,6}\s|\s*```|>|\s*[-*+]\s|\s*\d+\.\s|[-*_]{3,}$|<details>|</details>|<summary>)", lines[i]):
            if "|" in lines[i] and i + 1 < n and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
                break
            ps.append(lines[i])
            i += 1
        out.append(f"<p>{'<br/>'.join(md_inline(x, base_dir=base_dir, diagrams_dir=diagrams_dir) for x in ps)}</p>")

    return "\n".join(out), toc


def _load_embedded_diagrams(diagrams_dir: Path | None) -> str:
    """提取 diagrams 目录下的纯 *.svg（兼容 *.html 内联 <svg>），注入单文件 HTML PRD，彻底摆脱离线 CDN 依赖。"""
    if not diagrams_dir or not diagrams_dir.is_dir():
        return ""
    cards: List[Tuple[str, str, str]] = []
    seen_stems = set()
    svg_files = sorted(diagrams_dir.glob("*.svg"))
    has_flow_scenes = any(re.search(r"^\d+-FLOW-", fp.stem) for fp in svg_files)
    for fp in svg_files:
        if has_flow_scenes and re.match(r"^\d+-DIAG-02-", fp.stem):
            continue
        raw = fp.read_text(encoding="utf-8", errors="ignore")
        svg_m = re.search(r"(<svg\b[\s\S]*?</svg>)", raw, flags=re.IGNORECASE)
        if not svg_m:
            continue
        clean_title = re.sub(r"^\d+-(?:DIAG-\d+|FLOW-[A-Za-z0-9]+)-", "", fp.stem)
        cards.append((fp.stem, clean_title or fp.stem, _namespace_svg_ids(_sanitize_svg(svg_m.group(1)))))
        seen_stems.add(fp.stem)
    for fp in sorted(diagrams_dir.glob("*.html")):
        if fp.stem in seen_stems:
            continue
        raw = fp.read_text(encoding="utf-8", errors="ignore")
        svg_m = re.search(r"(<svg\b[\s\S]*?</svg>)", raw, flags=re.IGNORECASE)
        if not svg_m:
            continue
        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", raw, flags=re.IGNORECASE | re.DOTALL)
        title_txt = re.sub(r"<[^>]+>", "", h1_m.group(1)).strip() if h1_m else fp.stem
        cards.append((fp.stem, title_txt, _namespace_svg_ids(_sanitize_svg(svg_m.group(1)))))
    if not cards:
        return ""
    tab_btns = "\n".join(
        f'<button type="button" class="btn diag-tab{" active" if i == 0 else ""}" onclick="showDiag({i})">{html.escape(title)}</button>'
        for i, (_, title, _) in enumerate(cards)
    )
    panels = "\n".join(
        f'<div class="diag-panel" data-diag-idx="{i}" style="display:{"block" if i == 0 else "none"};">'
        f'<div style="font-size:13px;font-weight:600;margin-bottom:10px;color:var(--accent);">{html.escape(title)}</div>'
        f'<div style="overflow-x:auto;background:#fff;padding:12px;border-radius:8px;border:1px solid var(--border);">{svg}</div></div>'
        for i, (stem, title, svg) in enumerate(cards)
    )
    return (
        '<section id="diag-gallery" style="margin:20px 0 28px;padding:18px;border:1px solid var(--border);border-radius:12px;background:var(--surface);">'
        '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px;">'
        f'<strong style="font-size:15px;">核心业务与架构矢量图（共 {len(cards)} 张，离线直显）</strong>'
        f'<div>{tab_btns}</div></div>{panels}</section>'
    )


def render_prd_file(
    src: Path,
    out_path: Path | None = None,
    title: str = "",
    diagrams_dir: Path | None = None,
) -> Tuple[Path, int]:
    src = src.resolve()
    target_out = out_path.resolve() if out_path is not None else src.with_suffix(".html")
    diag_dir: Path | None = None
    if diagrams_dir is not None:
        diag_dir = diagrams_dir.resolve()
    elif (src.parent / "diagrams").is_dir():
        diag_dir = src.parent / "diagrams"
    elif (target_out.parent.parent / "02-prd" / "diagrams").is_dir():
        diag_dir = target_out.parent.parent / "02-prd" / "diagrams"

    # 一次渲染内从头编号，保证画廊与正文每次内联 SVG 的实例前缀全局唯一且输出可复现。
    global _SVG_INSTANCE_SEQ
    _SVG_INSTANCE_SEQ = 0
    diagrams_html = _load_embedded_diagrams(diag_dir)
    raw_bytes = src.read_bytes()
    body_html, toc = markdown_to_html(raw_bytes.decode("utf-8"), base_dir=src.parent, diagrams_dir=diag_dir)
    doc_title = title or (toc[0][2] if toc else src.stem)
    toc_html = "\n".join(f'<a class="toc-l{l}" href="#{hid}">{html.escape(t)}</a>' for l, hid, t in toc)
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    src_sha = hashlib.sha256(raw_bytes).hexdigest()

    page = _build_html_page(src.name, src_sha, doc_title, toc_html, now, diagrams_html, body_html)
    target_out.parent.mkdir(parents=True, exist_ok=True)
    target_out.write_text(page, encoding="utf-8")
    return target_out, len(toc)


def _build_html_page(
    src_name: str,
    src_sha: str,
    doc_title: str,
    toc_html: str,
    now: str,
    diagrams_html: str,
    body_html: str,
) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="pm-os-source-md" content="{src_sha}" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%232563eb'/%3E%3Ctext x='16' y='21' text-anchor='middle' font-size='13' font-weight='800' fill='white' font-family='sans-serif'%3EPM%3C/text%3E%3C/svg%3E" />
<title>{html.escape(doc_title)} — PM-OS HTML PRD</title>
<style>
  :root {{
    --bg: #f8fafc; --surface: #ffffff; --text: #0f172a; --muted: #64748b;
    --border: #e2e8f0; --accent: #2563eb; --accent-soft: #eff6ff; --code-bg: #f1f5f9;
  }}
  [data-theme="dark"] {{
    --bg: #0b1120; --surface: #111827; --text: #e2e8f0; --muted: #94a3b8;
    --border: #1e293b; --accent: #60a5fa; --accent-soft: #172554; --code-bg: #1e293b;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Segoe UI", sans-serif;
         background: var(--bg); color: var(--text); line-height: 1.7; display: flex; min-height: 100vh; }}
  aside {{ width: 280px; flex-shrink: 0; background: var(--surface); border-right: 1px solid var(--border);
          position: sticky; top: 0; height: 100vh; overflow-y: auto; padding: 20px 16px; }}
  .brand {{ font-weight: 700; font-size: 15px; color: var(--accent); margin-bottom: 12px; }}
  .search-box {{ width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px;
                 background: var(--bg); color: var(--text); margin-bottom: 12px; font-size: 13px; }}
  .toc a {{ display: block; text-decoration: none; color: var(--muted); padding: 4px 8px; border-radius: 6px; font-size: 13px; }}
  .toc a:hover {{ background: var(--accent-soft); color: var(--accent); }}
  .toc .toc-l1 {{ font-weight: 600; color: var(--text); margin-top: 6px; }}
  .toc .toc-l2 {{ padding-left: 14px; }}
  .toc .toc-l3 {{ padding-left: 26px; font-size: 12px; }}
  main {{ flex: 1; max-width: 980px; margin: 0 auto; padding: 36px 48px 80px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 16px;
             margin-bottom: 24px; border-bottom: 1px solid var(--border); font-size: 13px; color: var(--muted); }}
  .btn {{ border: 1px solid var(--border); background: var(--surface); color: var(--text); padding: 6px 12px;
          border-radius: 8px; cursor: pointer; font-size: 12px; margin-left: 6px; }}
  .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .diag-tab.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  h1 {{ font-size: 28px; margin-top: 0; }}
  h2 {{ font-size: 21px; margin-top: 36px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }}
  h3 {{ font-size: 17px; margin-top: 24px; }}
  h4, h5, h6 {{ font-size: 15px; margin-top: 18px; }}
  code {{ background: var(--code-bg); padding: 2px 6px; border-radius: 5px; font-size: 0.9em; }}
  pre {{ background: var(--code-bg); padding: 14px 16px; border-radius: 10px; overflow-x: auto; border: 1px solid var(--border); }}
  pre code {{ background: none; padding: 0; }}
  blockquote {{ margin: 14px 0; padding: 10px 16px; border-left: 4px solid var(--accent); background: var(--accent-soft); border-radius: 0 8px 8px 0; }}
  .table-wrap {{ overflow-x: auto; margin: 16px 0; }}
  table {{ width: 100%; border-collapse: collapse; background: var(--surface); }}
  th, td {{ border: 1px solid var(--border); padding: 10px 12px; text-align: left; font-size: 14px; }}
  th {{ background: var(--code-bg); font-weight: 600; }}
  .badge {{ display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
  .badge-p0 {{ background: #fee2e2; color: #b91c1c; }}
  .badge-p1 {{ background: #fef3c7; color: #b45309; }}
  .badge-p2 {{ background: #e0f2fe; color: #0369a1; }}
  .badge-id {{ background: var(--accent-soft); color: var(--accent); font-family: ui-monospace, monospace; }}
  .mermaid-wrap {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin: 16px 0; overflow-x: auto; }}
  details {{ margin: 10px 0 18px; padding: 10px 14px; background: var(--surface); border: 1px dashed var(--border); border-radius: 8px; }}
  details summary {{ cursor: pointer; font-size: 12px; color: var(--muted); font-weight: 600; }}
  @media (max-width: 860px) {{ aside {{ display: none; }} main {{ padding: 20px; }} }}
  @media print {{
    aside, .topbar .actions, .diag-tab {{ display: none !important; }}
    main {{ max-width: 100%; padding: 0; }}
    .diag-panel {{ display: block !important; break-inside: avoid; margin-bottom: 18px; }}
    details {{ break-inside: avoid; }}
  }}
</style>
</head>
<body>
  <aside>
    <div class="brand">产品需求规格书</div>
    <input class="search-box" id="tocSearch" placeholder="搜索目录与正文关键字..." />
    <nav class="toc" id="tocNav">{toc_html}</nav>
  </aside>
  <main>
    <div class="topbar">
      <span>源文件：{html.escape(src_name)} ｜ 生成时间：{now}</span>
      <div class="actions">
        <button class="btn" onclick="toggleTheme()">切换深浅色</button>
        <button class="btn" onclick="window.print()">打印 / 导出 PDF</button>
      </div>
    </div>
    <article>{diagrams_html}{body_html}</article>
  </main>
  <script type="module">
    let mermaidMod = null;
    document.querySelectorAll('.mermaid').forEach((el) => {{
      el.dataset.src = el.textContent || '';
    }});
    async function renderMermaidForTheme(theme) {{
      if (!mermaidMod) return;
      document.querySelectorAll('.mermaid').forEach((el) => {{
        el.removeAttribute('data-processed');
        el.textContent = el.dataset.src || '';
      }});
      mermaidMod.initialize({{ startOnLoad: false, theme: theme === 'dark' ? 'dark' : 'neutral' }});
      await mermaidMod.run({{ querySelector: '.mermaid' }});
    }}
    window.__renderMermaidForTheme = renderMermaidForTheme;
    async function loadMermaid() {{
      const cdns = [
        'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs',
        'https://unpkg.com/mermaid@11/dist/mermaid.esm.min.mjs'
      ];
      for (const url of cdns) {{
        try {{
          const mod = await import(url);
          mermaidMod = mod.default;
          const curTheme = document.documentElement.getAttribute('data-theme') || 'light';
          await renderMermaidForTheme(curTheme);
          return;
        }} catch (_) {{ /* try next CDN */ }}
      }}
      document.querySelectorAll('.mermaid-wrap').forEach((el) => {{
        const tip = document.createElement('div');
        tip.style.cssText = 'font-size:12px;color:#b45309;margin-bottom:8px;';
        tip.textContent = '⚠️ 当前为离线/受限网络环境，Mermaid 渲染器未能加载，以下保留原始图表定义源码：';
        el.prepend(tip);
      }});
    }}
    // Offline by default. The compiled SVG gallery remains available without a CDN.
    if (document.querySelector('.mermaid')) {{
      const button = document.createElement('button');
      button.className = 'btn';
      button.textContent = '联网渲染 Mermaid';
      button.title = '从 jsDelivr 或 unpkg 加载渲染工具';
      button.onclick = () => {{ button.disabled = true; loadMermaid(); }};
      document.querySelector('.topbar .actions').prepend(button);
    }}
  </script>
  <script>
    function showDiag(idx) {{
      document.querySelectorAll('.diag-panel').forEach((el, i) => {{ el.style.display = i === idx ? 'block' : 'none'; }});
      document.querySelectorAll('.diag-tab').forEach((el, i) => {{ el.classList.toggle('active', i === idx); }});
    }}
    function toggleTheme() {{
      const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      if (typeof window.__renderMermaidForTheme === 'function') {{
        window.__renderMermaidForTheme(next);
      }}
    }}
    document.getElementById('tocSearch')?.addEventListener('input', (e) => {{
      const q = e.target.value.trim().toLowerCase();
      document.querySelectorAll('#tocNav a').forEach(a => {{
        a.style.display = (!q || a.textContent.toLowerCase().includes(q)) ? 'block' : 'none';
      }});
      document.querySelectorAll('article h1, article h2, article h3, article p, article li, article tbody tr, article blockquote').forEach(el => {{
        el.style.outline = (q && el.textContent.toLowerCase().includes(q)) ? '2px solid var(--accent)' : '';
      }});
    }});
  </script>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="将 Markdown PRD 渲染为单文件交互式 HTML PRD")
    ap.add_argument("input", help="输入 Markdown PRD 文件路径")
    ap.add_argument("-o", "--output", default="", help="输出 HTML 文件路径（默认同目录同名 .html）")
    ap.add_argument("--title", default="", help="自定义文档标题")
    ap.add_argument("--diagrams-dir", default="", help="可选：diagram-design 图表目录（内联嵌入 SVG）")
    args = ap.parse_args()

    src = Path(args.input).resolve()
    if not src.exists():
        print(f"❌ 找不到文件: {src}", file=sys.stderr)
        return 1
    out_p = Path(args.output).resolve() if args.output else None
    diag_p = Path(args.diagrams_dir).resolve() if args.diagrams_dir else None
    final_out, toc_count = render_prd_file(src, out_path=out_p, title=args.title, diagrams_dir=diag_p)
    print(f"✅ 已生成交互式 HTML PRD: {final_out}（共 {toc_count} 个目录节点）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
