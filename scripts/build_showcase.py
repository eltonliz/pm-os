#!/usr/bin/env python3
"""
PM-OS 在线成品展厅构建脚本（零第三方依赖）
基于纯净 B2B 销售转化型 SCRM（云效 SCRM）确定性编译组装展厅产物：
  - showcase/b2b-scrm/prd.html       （交互式单文件 HTML PRD，动态内联纯中文 SVG：业务场景流程 + 结构与数据图）
  - showcase/b2b-scrm/prototype.html （已注入真实 window.__PM_OS_SPEC__ 与分组纯中文 base64 SVG）
  - showcase/b2b-scrm/artifacts.html （OpenAPI 3.0.3 / TS Guard / Pytest & Playwright 攻击测试 / Spec）

用法：
  python3 scripts/build_showcase.py
"""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
CASE_DIR = ROOT / "showcase" / "b2b-scrm"
SPEC_PATH = CASE_DIR / "scrm-b2b.spec.yaml"
PROTO_PATH = CASE_DIR / "prototype.html"
PRD_HTML_PATH = CASE_DIR / "prd.html"
ARTIFACTS_PATH = CASE_DIR / "artifacts.html"

SPEC_LINT = ROOT / "skills" / "pm-prd" / "scripts" / "spec_lint.py"
SPEC_TO_PRD = ROOT / "skills" / "pm-prd" / "scripts" / "spec_to_prd.py"
GEN_ATTACK = ROOT / "skills" / "pm-redteam" / "scripts" / "gen_attack_tests.py"

if str(ROOT / "skills" / "pm-prd" / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "skills" / "pm-prd" / "scripts"))
from yaml_lite import loads_yaml  # noqa: E402


def _atomic_write_text(path: Path, content: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def inject_proto_backlink(proto_html_path: Path) -> None:
    text = proto_html_path.read_text(encoding="utf-8")
    text = re.sub(r'<style id="pmos-backlink-pad">[\s\S]*?</style>\n?', '', text)
    text = re.sub(r'<a id="pmos-proto-backlink"[\s\S]*?</a>\n?', '', text)
    badge = (
        '<style id="pmos-backlink-pad">.sidebar{padding-bottom:46px !important;}</style>\n'
        '<a id="pmos-proto-backlink" href="../index.html" '
        'style="position:fixed;left:12px;bottom:10px;z-index:990;padding:4px 11px;'
        'border-radius:999px;background:rgba(12,36,93,0.92);color:#e2e8f0;font-size:11px;'
        'font-weight:600;text-decoration:none;border:1px solid rgba(165,180,252,0.35);'
        'box-shadow:0 4px 12px rgba(15,23,42,0.22);backdrop-filter:blur(6px);">'
        '← 返回展厅</a>\n'
    )
    text = re.sub(r"(</body>)", badge + r"\1", text, count=1, flags=re.IGNORECASE)
    _atomic_write_text(proto_html_path, text)


def inject_prd_topbar(prd_html_path: Path) -> None:
    text = prd_html_path.read_text(encoding="utf-8")
    favicon = """  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%236d79ff'/%3E%3Ctext x='16' y='21' text-anchor='middle' font-size='13' font-weight='800' fill='white' font-family='sans-serif'%3E%E4%BA%91%3C/text%3E%3C/svg%3E" />\n"""
    if 'rel="icon"' not in text:
        text = re.sub(r"(<head[^>]*>\s*)", r"\1" + favicon, text, count=1, flags=re.IGNORECASE)
    nav_bar = """<div id="pmos-showcase-bar" style="position:fixed;top:0;left:0;right:0;min-height:44px;z-index:999;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:8px 18px;background:#0C245D;color:#E2E8F0;font-size:12.5px;box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
    <a href="../index.html" style="color:#A5B4FC;text-decoration:none;font-weight:600;">← 返回 PM-OS 展厅</a>
    <span style="color:rgba(255,255,255,0.28);">|</span>
    <span>云效 SCRM — B2B 客户与销售管理平台 · 交互式 HTML PRD</span>
  </div>
  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
    <a href="./prototype.html" style="padding:5px 12px;border-radius:7px;background:#6D79FF;color:#fff;text-decoration:none;font-weight:600;">试玩商业级交互原型 →</a>
    <a href="./artifacts.html" style="padding:5px 12px;border-radius:7px;background:rgba(255,255,255,0.1);color:#fff;border:1px solid rgba(255,255,255,0.18);text-decoration:none;">查看 OpenAPI 与红队测试</a>
  </div>
</div>
<style>
  body { padding-top: 44px; }
  aside { top: 44px !important; height: calc(100vh - 44px) !important; }
  @media print { #pmos-showcase-bar { display:none !important; } body { padding-top: 0 !important; } aside { top: 0 !important; height: auto !important; } }
</style>
"""
    if "pmos-showcase-bar" not in text:
        text = re.sub(r"(<body[^>]*>)", r"\1\n" + nav_bar, text, count=1, flags=re.IGNORECASE)
        _atomic_write_text(prd_html_path, text)


def build_artifacts_html(spec_data: dict, tabs: List[Tuple[str, str, str]]) -> None:
    entities_n = len(spec_data.get("entities") or [])
    sms_n = len(spec_data.get("state_machines") or [])
    ucs_n = len(spec_data.get("use_cases") or [])
    flows_n = len(spec_data.get("business_flows") or [])

    btn_html = "".join(
        f'<button class="tab-btn{" active" if i == 0 else ""}" data-tab="{html.escape(tid)}" onclick="switchTab(\'{html.escape(tid)}\')">{html.escape(label)}</button>'
        for i, (tid, label, _) in enumerate(tabs)
    )
    panel_html = "".join(
        f'<section class="tab-panel{" active" if i == 0 else ""}" id="panel-{html.escape(tid)}">'
        f'<div class="panel-head"><span>{html.escape(label)}</span>'
        f'<button class="copy-btn" onclick="copyCode(\'code-{html.escape(tid)}\', this)">复制全部代码</button></div>'
        f'<pre><code id="code-{html.escape(tid)}">{html.escape(content)}</code></pre></section>'
        for i, (tid, label, content) in enumerate(tabs)
    )

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%236d79ff'/%3E%3Ctext x='16' y='21' text-anchor='middle' font-size='13' font-weight='800' fill='white' font-family='sans-serif'%3E%E4%BA%91%3C/text%3E%3C/svg%3E" />
  <title>云效 SCRM — 研发契约与红队攻击测试</title>
  <style>
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:#F6F6F9; color:#1B2340; font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif; }}
    .topbar {{ position:sticky; top:0; z-index:20; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; padding:10px 20px; background:#0C245D; color:#f8fafc; font-size:13px; }}
    .topbar a {{ color:#A5B4FC; text-decoration:none; font-weight:600; }}
    .topbar .btn {{ padding:5px 12px; border-radius:8px; background:#6D79FF; color:#fff; font-weight:600; }}
    .topbar .btn.sec {{ background:rgba(255,255,255,0.1); border:1px solid rgba(255,255,255,0.18); color:#fff; }}
    .wrap {{ max-width:1180px; margin:24px auto; padding:0 16px 40px; }}
    .hero {{ background:#fff; border:1px solid #EAEBF0; border-radius:14px; padding:22px 24px; margin-bottom:16px; }}
    .hero h1 {{ margin:0 0 6px; font-size:20px; }}
    .hero p {{ margin:0; color:#525B75; font-size:13px; line-height:1.6; }}
    .badges {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }}
    .badge {{ padding:4px 11px; border-radius:9999px; font-size:12px; font-weight:600; background:#F2F6FF; color:#4338CA; border:1px solid #DDE3FF; }}
    .tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px; }}
    .tab-btn {{ padding:8px 14px; border-radius:9px; border:1px solid #D5D8E2; background:#fff; color:#525B75; font-size:13px; font-weight:500; cursor:pointer; }}
    .tab-btn.active {{ background:#6D79FF; color:#fff; border-color:#6D79FF; }}
    .tab-panel {{ display:none; background:#0F172A; border-radius:14px; overflow:hidden; border:1px solid #1E293B; }}
    .tab-panel.active {{ display:block; }}
    .panel-head {{ display:flex; align-items:center; justify-content:space-between; padding:10px 16px; background:#1E293B; color:#E2E8F0; font-size:12px; font-weight:600; }}
    .copy-btn {{ padding:4px 10px; border-radius:6px; border:1px solid #475569; background:#0F172A; color:#E2E8F0; font-size:12px; cursor:pointer; }}
    pre {{ margin:0; padding:16px; overflow:auto; max-height:70vh; color:#E2E8F0; font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace; font-size:12px; line-height:1.6; }}
  </style>
</head>
<body>
  <div class="topbar">
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
      <a href="../index.html">← 返回 PM-OS 展厅</a>
      <span style="color:rgba(255,255,255,0.28);">|</span>
      <span>云效 SCRM — 研发契约与红队攻击测试</span>
    </div>
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
      <a class="btn sec" href="./prd.html">看 HTML PRD</a>
      <a class="btn" href="./prototype.html">试玩商业级原型 →</a>
    </div>
  </div>
  <div class="wrap">
    <div class="hero">
      <h1>研发契约与红队攻击测试（Spec-IR 同源编译）</h1>
      <p>以下所有接口契约、类型守卫与攻击测试均由同一份 <code>scrm-b2b.spec.yaml</code> 确定性编译生成，研发与测试可直接接手落地。</p>
      <div class="badges">
        <span class="badge">纯净 B2B 销售转化型 SCRM · Deep 档</span>
        <span class="badge">0 P0 / 0 P1 Lint 通过</span>
        <span class="badge">{entities_n} 个数据实体</span>
        <span class="badge">{sms_n} 个状态机</span>
        <span class="badge">{ucs_n} 条核心用例</span>
        <span class="badge">{flows_n} 条业务闭环</span>
      </div>
    </div>
    <div class="tabs">{btn_html}</div>
    {panel_html}
  </div>
  <script>
    function switchTab(id) {{
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === id));
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + id));
    }}
    function copyCode(id, btn) {{
      const txt = document.getElementById(id).textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(txt).then(() => {{
          const orig = btn.textContent; btn.textContent = '已复制'; setTimeout(() => btn.textContent = orig, 1500);
        }});
      }}
    }}
  </script>
</body>
</html>
"""
    _atomic_write_text(ARTIFACTS_PATH, page)


def main() -> int:
    if not SPEC_PATH.is_file() or not PROTO_PATH.is_file():
        print(f"❌ 缺少源文件: {SPEC_PATH} 或 {PROTO_PATH}", file=sys.stderr)
        return 1

    # 1. Spec Lint 校验（0 P0 才允许编译）
    subprocess.run([sys.executable, str(SPEC_LINT), str(SPEC_PATH)], check=True)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        md_out = tmp / "prd.md"
        prd_tmp = tmp / "prd.html"
        proto_tmp = tmp / "prototype.html"
        shutil.copy2(PROTO_PATH, proto_tmp)
        openapi_out = tmp / "openapi.yaml"
        ts_out = tmp / "spec-generated.ts"
        tests_out = tmp / "test-cases.json"
        pytest_out = tmp / "test_redteam_attack.py"
        pw_out = tmp / "redteam_attack.spec.ts"

        # 2. 同源编译 HTML PRD + 场景化纯中文 SVG + 注入原型 Spec Bundle（全部先落临时文件）
        subprocess.run(
            [
                sys.executable, str(SPEC_TO_PRD), str(SPEC_PATH),
                "-o", str(md_out),
                "--html", str(prd_tmp),
                "--openapi-out", str(openapi_out),
                "--ts-out", str(ts_out),
                "--tests-out", str(tests_out),
                "--inject-html", str(proto_tmp),
            ],
            check=True,
        )
        inject_prd_topbar(prd_tmp)
        inject_proto_backlink(proto_tmp)
        _atomic_write_text(PRD_HTML_PATH, prd_tmp.read_text(encoding="utf-8"))
        _atomic_write_text(PROTO_PATH, proto_tmp.read_text(encoding="utf-8"))

        # 3. 生成 Pytest + Playwright 攻击测试并组装 artifacts.html
        subprocess.run(
            [
                sys.executable, str(GEN_ATTACK), str(SPEC_PATH),
                "--playwright-out", str(pw_out),
                "--pytest-out", str(pytest_out),
            ],
            check=True,
        )
        spec_text = SPEC_PATH.read_text(encoding="utf-8")
        spec_data = loads_yaml(spec_text)
        tabs = [
            ("openapi", "OpenAPI 3.0.3 契约", openapi_out.read_text(encoding="utf-8")),
            ("ts", "TypeScript 状态机 Guard", ts_out.read_text(encoding="utf-8")),
            ("pytest", "Pytest 后端攻击测试", pytest_out.read_text(encoding="utf-8")),
            ("playwright", "Playwright E2E 攻击测试", pw_out.read_text(encoding="utf-8")),
            ("spec", "Spec-IR 源规格 YAML", spec_text),
        ]
        build_artifacts_html(spec_data, tabs)

    print(f"✅ 已完成云效 SCRM 展厅同源编译:")
    for fp in (PRD_HTML_PATH, PROTO_PATH, ARTIFACTS_PATH):
        print(f"   - {fp.relative_to(ROOT)} ({fp.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
