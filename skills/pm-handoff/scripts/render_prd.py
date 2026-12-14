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
import re
import sys
from pathlib import Path
from typing import List, Tuple

SAFE_URL_RE = re.compile(r"^(?:https?://|mailto:|#|/|\./|\.\./|[A-Za-z0-9_.-]+(?:/|$))", re.IGNORECASE)
UNSAFE_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def _is_safe_url(url: str) -> bool:
    u = url.strip()
    if not u:
        return False
    if u.lower().startswith(("http://", "https://", "mailto:", "#", "/", "./", "../")):
        return True
    if UNSAFE_SCHEME_RE.match(u):
        return False
    return bool(SAFE_URL_RE.match(u))


def _apply_badges_and_emphasis(escaped: str) -> str:
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", s)
    s = re.sub(r"\b(P0)\b", r'<span class="badge badge-p0">\1</span>', s)
    s = re.sub(r"\b(P1)\b", r'<span class="badge badge-p1">\1</span>', s)
    s = re.sub(r"\b(P2)\b", r'<span class="badge badge-p2">\1</span>', s)
    s = re.sub(r"\b((?:UC|BR|FR|EVT|US)-[A-Za-z0-9_-]+)\b", r'<span class="badge badge-id">\1</span>', s)
    return s


def md_inline(text: str) -> str:
    """安全渲染行内 Markdown：隔离行内代码与链接属性，防止徽章/斜体破坏 DOM 与危险协议注入。"""
    tokens: List[str] = []

    def stash(html_snippet: str) -> str:
        idx = len(tokens)
        tokens.append(html_snippet)
        return f"\x00TOK{idx}\x00"

    def repl_code(m: re.Match[str]) -> str:
        return stash(f"<code>{html.escape(m.group(1))}</code>")

    work = re.sub(r"`([^`]+)`", repl_code, text)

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

    work = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl_link, work)
    work = _apply_badges_and_emphasis(html.escape(work))

    for idx, tok in enumerate(tokens):
        work = work.replace(f"\x00TOK{idx}\x00", tok)
    return work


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


def render_list_block(lines: List[str], start: int) -> Tuple[str, int]:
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
        html_parts.append(f"<li>{md_inline(content)}</li>")

    while stack:
        _, prev_tag = stack.pop()
        html_parts.append(f"</{prev_tag}>")

    return "".join(html_parts), i


def markdown_to_html(md_text: str) -> Tuple[str, List[Tuple[int, str, str]]]:
    lines = md_text.splitlines()
    out: List[str] = []
    toc: List[Tuple[int, str, str]] = []
    i, n, h_idx = 0, len(lines), 0

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            lang = stripped[3:].strip().lower()
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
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
                toc.append((lvl, hid, title))
            out.append(f'<h{lvl} id="{hid}">{md_inline(title)}</h{lvl}>')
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
            th = "".join(f"<th>{md_inline(h)}</th>" for h in headers)
            tbody = "".join("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{tbody}</tbody></table></div>')
            continue

        if stripped.startswith(">"):
            qs = []
            while i < n and lines[i].strip().startswith(">"):
                qs.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote>{'<br/>'.join(md_inline(x) for x in qs)}</blockquote>")
            continue

        if re.match(r"^\s*(?:[-*+]|\d+\.)\s+", line):
            list_html, i = render_list_block(lines, i)
            out.append(list_html)
            continue

        if not stripped:
            i += 1
            continue

        ps = [line]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#{1,6}\s|\s*```|>|\s*[-*+]\s|\s*\d+\.\s|[-*_]{3,}$)", lines[i]):
            if "|" in lines[i] and i + 1 < n and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
                break
            ps.append(lines[i])
            i += 1
        out.append(f"<p>{'<br/>'.join(md_inline(x) for x in ps)}</p>")

    return "\n".join(out), toc


def main() -> int:
    ap = argparse.ArgumentParser(description="将 Markdown PRD 渲染为单文件交互式 HTML PRD")
    ap.add_argument("input", help="输入 Markdown PRD 文件路径")
    ap.add_argument("-o", "--output", default="", help="输出 HTML 文件路径（默认同目录同名 .html）")
    ap.add_argument("--title", default="", help="自定义文档标题")
    args = ap.parse_args()

    src = Path(args.input).resolve()
    if not src.exists():
        print(f"❌ 找不到文件: {src}", file=sys.stderr)
        return 1

    out_path = Path(args.output).resolve() if args.output else src.with_suffix(".html")
    body_html, toc = markdown_to_html(src.read_text(encoding="utf-8"))
    doc_title = args.title or (toc[0][2] if toc else src.stem)
    toc_html = "\n".join(f'<a class="toc-l{l}" href="#{hid}">{html.escape(t)}</a>' for l, hid, t in toc)
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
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
  @media (max-width: 860px) {{ aside {{ display: none; }} main {{ padding: 20px; }} }}
  @media print {{ aside, .topbar .actions {{ display: none !important; }} main {{ max-width: 100%; padding: 0; }} }}
</style>
</head>
<body>
  <aside>
    <div class="brand">PM-OS 3.0 HTML PRD</div>
    <input class="search-box" id="tocSearch" placeholder="过滤目录章节..." />
    <nav class="toc" id="tocNav">{toc_html}</nav>
  </aside>
  <main>
    <div class="topbar">
      <span>源文件：{html.escape(src.name)} ｜ 生成时间：{now}</span>
      <div class="actions">
        <button class="btn" onclick="toggleTheme()">切换深浅色</button>
        <button class="btn" onclick="window.print()">打印 / 导出 PDF</button>
      </div>
    </div>
    <article>{body_html}</article>
  </main>
  <script type="module">
    async function loadMermaid() {{
      const cdns = [
        'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs',
        'https://unpkg.com/mermaid@11/dist/mermaid.esm.min.mjs'
      ];
      for (const url of cdns) {{
        try {{
          const mod = await import(url);
          mod.default.initialize({{ startOnLoad: false, theme: 'neutral' }});
          await mod.default.run({{ querySelector: '.mermaid' }});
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
    if (document.querySelector('.mermaid')) loadMermaid();
  </script>
  <script>
    function toggleTheme() {{
      const cur = document.documentElement.getAttribute('data-theme');
      document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
    }}
    document.getElementById('tocSearch')?.addEventListener('input', (e) => {{
      const q = e.target.value.toLowerCase();
      document.querySelectorAll('#tocNav a').forEach(a => {{
        a.style.display = a.textContent.toLowerCase().includes(q) ? 'block' : 'none';
      }});
    }});
  </script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print(f"✅ 已生成交互式 HTML PRD: {out_path}（共 {len(toc)} 个目录节点）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
