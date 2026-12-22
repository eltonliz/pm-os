#!/usr/bin/env python3
"""
PM-OS Handoff Engine — 研发与测试交接包自动编译器
校验交付物齐套性，并从单一事实源 <feature>.spec.yaml 自动提取：
  1. 后端架构与数据库硬清单（实体/幂等键/金额精度/异步事件/越权表达式）
  2. 前端体验与异常四元组错误码映射表
  3. QA 回归清单与灰度 1 分钟回滚预案

用法：
  python3 scripts/build_handoff.py <feature.spec.yaml> -o docs/06-handoff/研发交接说明-v1.0.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MONEY_FIELD_RE = re.compile(r"(amount|price|fee|balance|cost|money|fen|yuan|pay|refund|total)", re.IGNORECASE)


def _cell(val: Any) -> str:
    return str(val if val is not None else "-").replace("|", "\\|").replace("\r\n", "<br/>").replace("\n", "<br/>")

_SELF_DIR = Path(__file__).resolve().parent
_PRD_SCRIPTS = _SELF_DIR.parent.parent / "pm-prd" / "scripts"
if str(_SELF_DIR) not in sys.path:
    sys.path.insert(0, str(_SELF_DIR))
if not (_SELF_DIR / "yaml_lite.py").is_file() and _PRD_SCRIPTS.exists() and str(_PRD_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_PRD_SCRIPTS))
from yaml_lite import loads_yaml


def _spec_sha256(spec_path: Optional[Path]) -> str:
    if spec_path is None or not spec_path.is_file():
        return ""
    return hashlib.sha256(spec_path.read_bytes()).hexdigest()[:12]


def _compiled_artifacts_fingerprint_ok(project_root: Path, expected_sha: str) -> bool:
    """校验已有编译产物（TS Guard / PRD / OpenAPI / JS 载荷）的源 Spec 指纹，拦截 starter-template 占位值。"""
    if not expected_sha:
        return True

    def same_sha(found: str) -> bool:
        f = str(found or "").strip().lower()
        e = expected_sha.strip().lower()
        n = min(len(f), len(e))
        return n >= 6 and f[:n] == e[:n]

    ok = True
    proto_dir = project_root / "prototype"
    ts_guard = proto_dir / "src" / "spec-generated.ts"
    if ts_guard.is_file():
        txt = ts_guard.read_text(encoding="utf-8", errors="ignore")
        if "starter-template" in txt:
            ok = False
        m = re.search(r"SOURCE_SPEC_SHA256\s*=\s*['\"]([^'\"]*)['\"]", txt)
        if not m or not same_sha(m.group(1)):
            ok = False
    docs_prd = project_root / "docs" / "02-prd"
    if docs_prd.is_dir():
        for md in sorted(docs_prd.glob("*.md")):
            if "prd" not in md.name.lower():
                continue
            txt = md.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"源规格指纹：`([^`]+)`", txt)
            if not m or not same_sha(m.group(1)):
                ok = False
    handoff_dir = project_root / "docs" / "06-handoff"
    openapi = handoff_dir / "openapi.yaml"
    if openapi.is_file():
        txt = openapi.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"x-source-spec-sha256\s*:\s*['\"]?([0-9a-fA-F]{6,})", txt)
        if not m or not same_sha(m.group(1)):
            ok = False
    if handoff_dir.is_dir():
        for hhtml in sorted(handoff_dir.glob("*.html")):
            txt = hhtml.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"源规格指纹[：:]\s*(?:<code[^>]*>|`)?([0-9a-fA-F]{6,})", txt)
            if m and not same_sha(m.group(1)):
                ok = False
    js_bundle = proto_dir / "spec-bundle.js"
    if js_bundle.is_file():
        txt = js_bundle.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'"sourceSha256"\s*:\s*"([^"]*)"', txt)
        if not m or not same_sha(m.group(1)):
            ok = False
    index_html = proto_dir / "index.html"
    if index_html.is_file():
        txt = index_html.read_text(encoding="utf-8", errors="ignore")
        has_injected_bundle = "window.__PM_OS_SPEC__ =" in txt or "PM_OS_SPEC_BUNDLE_START" in txt
        if has_injected_bundle and not js_bundle.is_file():
            m = re.search(r'"sourceSha256"\s*:\s*"([^"]*)"', txt)
            if not m or not same_sha(m.group(1)):
                ok = False
        elif "__PM_OS_SPEC__" in txt:
            m = re.search(r'"sourceSha256"\s*:\s*"([^"]*)"', txt)
            if m and not same_sha(m.group(1)):
                ok = False
    return ok


def sync_handoff_diagrams(project_root: Path, out_path: Optional[Path] = None) -> None:
    """显式同步 diagrams 到交接目录；该写副作用已从只读扫描函数移出。"""
    handoff_dir = project_root / "docs" / "06-handoff"
    src_diag_dir = project_root / "docs" / "02-prd" / "diagrams"
    out_in_handoff = bool(out_path and out_path.resolve().parent == handoff_dir.resolve())
    has_prd = any(handoff_dir.glob("PRD*.md")) if handoff_dir.is_dir() else False
    if handoff_dir.is_dir() and src_diag_dir.is_dir() and (has_prd or out_in_handoff):
        dst_diag_dir = handoff_dir / "diagrams"
        dst_diag_dir.mkdir(parents=True, exist_ok=True)
        for sf in src_diag_dir.glob("*.svg"):
            shutil.copy2(sf, dst_diag_dir / sf.name)


def _scan_project_checks(
    project_root: Path,
    spec_path: Optional[Path] = None,
    quick_prd: Optional[Path] = None,
    spec: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Tuple[str, bool]], str]:
    proto_dir = project_root / "prototype"
    is_singlefile = (proto_dir / "index.html").exists() and not (proto_dir / "package.json").exists()
    if spec is None and spec_path is not None and spec_path.is_file():
        try:
            spec = loads_yaml(spec_path.read_text(encoding="utf-8"))
        except Exception:
            spec = None
    spec_has_state_machines = bool(
        spec and any(isinstance(sm, dict) and sm.get("id") for sm in (spec.get("state_machines") or []))
    )
    guard_file = proto_dir / "src" / "spec-generated.ts"
    guard_file_txt = guard_file.read_text(encoding="utf-8", errors="ignore") if guard_file.is_file() else ""
    guard_placeholder = "starter-template" in guard_file_txt
    has_guard = guard_file.is_file() and not guard_placeholder
    if is_singlefile:
        html_txt = (proto_dir / "index.html").read_text(encoding="utf-8", errors="ignore")
        has_bundle_sm = (
            ("window.__PM_OS_SPEC__ =" in html_txt and '"stateMachines"' in html_txt)
            or (proto_dir / "spec-bundle.js").is_file()
        )
        single_guard_ok = ("STATE_MACHINES" in html_txt) or has_bundle_sm
        has_guard = single_guard_ok if spec_has_state_machines else True
    elif spec_has_state_machines:
        has_guard = has_guard and bool(spec_has_state_machines)

    expected_sha = _spec_sha256(spec_path)
    fingerprint_ok = _compiled_artifacts_fingerprint_ok(project_root, expected_sha)
    if expected_sha:
        # starter-template 占位指纹必须直接拦截，即使 Guard 文件存在。
        fingerprint_ok = fingerprint_ok and not guard_placeholder

    stray_scripts = []
    if (project_root / "scripts").is_dir():
        stray_scripts = [
            p for p in (project_root / "scripts").glob("apply_*.py")
            if not re.search(r"(migrat|seed|backfill|import_|export_|data[_-]?fix)", p.name, re.I)
        ]
    stray_doc_scripts = list((project_root / "docs").rglob("*.py")) if (project_root / "docs").is_dir() else []
    stray_doc_scripts = [p for p in stray_doc_scripts if "03-redteam" not in p.parts]
    stray_backend = (proto_dir / "backend").is_dir() and not (proto_dir / "backend" / "main.py").exists()

    handoff_dir = project_root / "docs" / "06-handoff"

    broken_handoff_links = False
    if handoff_dir.is_dir():
        for hmd in handoff_dir.glob("PRD*.md"):
            htxt = hmd.read_text(encoding="utf-8", errors="ignore")
            for rel_link in re.findall(r"\]\((?:\./)?(diagrams/[^)]+)\)", htxt):
                if not (handoff_dir / rel_link).exists():
                    broken_handoff_links = True
                    break

    workspace_clean = (not stray_scripts) and (not stray_doc_scripts) and (not stray_backend) and (not broken_handoff_links)
    has_html_prd = any(handoff_dir.glob("*.html")) if handoff_dir.is_dir() else False

    if quick_prd is not None:
        checks: List[Tuple[str, bool]] = [
            ("Quick 一页纸 PRD", quick_prd.exists()),
            ("HTML PRD", has_html_prd),
            ("目录洁净", workspace_clean),
            ("同源指纹一致", fingerprint_ok),
        ]
    else:
        redteam_dir = project_root / "docs" / "03-redteam"
        demo_dir = project_root / "docs" / "05-demo"
        has_redteam = redteam_dir.is_dir() and (any(redteam_dir.glob("*.md")) or any(redteam_dir.glob("*.json")))
        has_demo = demo_dir.is_dir() and any(demo_dir.glob("*.md"))
        checks = [
            ("Spec-IR 规格", bool(spec_path and spec_path.exists())),
            ("HTML PRD", has_html_prd),
            ("OpenAPI 契约", (handoff_dir / "openapi.yaml").exists()),
            ("状态机 Guard", has_guard),
            ("红队/测试用例", has_redteam),
            ("可运行原型", (proto_dir / "index.html").exists() if is_singlefile else proto_dir.is_dir()),
            ("Demo 验收报告", has_demo),
            ("目录洁净", workspace_clean),
            ("同源指纹一致", fingerprint_ok),
        ]

    if is_singlefile:
        launch_cmd = "`open prototype/index.html`（双击直开零构建单文件；或 `python3 -m http.server 5173 --directory prototype`）"
    elif proto_dir.is_dir():
        launch_cmd = "`cd prototype && npm install && npm run dev`（或双击离线打包单文件 `prototype/dist/index.html`）" + (
            "（后端：`cd prototype/backend && python3 main.py`）" if (proto_dir / "backend" / "main.py").exists() else ""
        )
    else:
        launch_cmd = "纯文档方案（未生成交互原型）"
    return checks, launch_cmd


def build_quick_handoff_markdown(quick_prd: Path, project_root: Path) -> Tuple[str, List[str]]:
    checks, launch_cmd = _scan_project_checks(project_root, quick_prd=quick_prd)
    failed = [name for name, ok in checks if not ok]
    check_line = " ｜ ".join(f"{'✅' if ok else '⚠️ 需关注'} {name}" for name, ok in checks)
    today = dt.date.today().isoformat()
    raw_txt = quick_prd.read_text(encoding="utf-8", errors="ignore")
    h1_m = re.search(r"^#\s+(.+)$", raw_txt, re.MULTILINE)
    title = h1_m.group(1).strip() if h1_m else quick_prd.stem
    ac_lines = [ln.strip() for ln in raw_txt.splitlines() if re.match(r"^\s*[-*]\s*\[[ x]\]", ln, re.IGNORECASE)]
    lines = [
        f"# {title} — Quick 档研发与测试交接说明",
        "",
        f"> 生成日期：`{today}` ｜ 需求卡片：`{quick_prd.name}` ｜ 模式：Quick 快闪档（无需完整 Spec-IR）",
        "",
        "## 1. 交付产物齐套性检查与本地启动",
        f"- **齐套性扫描**：{check_line}",
        f"- **原型/文档入口**：{launch_cmd}",
        "",
        "## 2. QA 核心验收检查项（提取自一页纸 PRD）",
    ]
    lines.extend(ac_lines or ["- [ ] 对照一页纸 PRD 的异常四元组与灰度开关逐条回归"])
    lines.append("")
    return "\n".join(lines), failed


def build_handoff_markdown_with_status(spec: Dict[str, Any], spec_path: Path, project_root: Path) -> Tuple[str, List[str]]:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    title = meta.get("title", "未命名需求")
    version = meta.get("version", "v1.0")
    today = dt.date.today().isoformat()
    proto_dir = project_root / "prototype"
    is_singlefile = (proto_dir / "index.html").exists() and not (proto_dir / "package.json").exists()

    checks, launch_cmd = _scan_project_checks(project_root, spec_path=spec_path, spec=spec)
    failed = [name for name, ok in checks if not ok]
    check_line = " ｜ ".join(f"{'✅' if ok else '⚠️ 需关注'} {name}" for name, ok in checks)

    lines: List[str] = [
        f"# {title} 研发与测试交接说明（{version}）",
        "",
        f"> 生成日期：`{today}` ｜ 单一事实源：`{spec_path.name}`（由 `build_handoff.py` 自动编译）",
        "",
        "## 1. 交付产物齐套性检查与本地启动",
        f"- **齐套性扫描**：{check_line}",
        f"- **原型启动**：{launch_cmd}",
        "",
        "## 2. 后端架构与数据库硬清单",
        "| 实体 ID | 幂等键 / 唯一约束 | 金额/精度字段 | 异步事件与补偿 |",
        "| :--- | :--- | :--- | :--- |",
    ]

    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    sm_entity_map = {
        str(sm.get("id")): str(sm.get("entity") or "")
        for sm in (spec.get("state_machines") or [])
        if isinstance(sm, dict) and sm.get("id")
    }

    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id", "-"))
        idem = _cell(ent.get("idempotency_key") or "-")
        uniques = [str(f.get("name")) for f in (ent.get("fields") or []) if isinstance(f, dict) and f.get("unique")]
        money_flds = [
            f"{f.get('name')}:{f.get('type')}({f.get('precision', '-')})"
            for f in (ent.get("fields") or [])
            if isinstance(f, dict) and (f.get("precision") or MONEY_FIELD_RE.search(str(f.get("name", ""))))
        ]
        rel_events = [
            e for e in events
            if sm_entity_map.get(str(e.get("state_machine") or "")) == eid
        ]
        ev_summary = "；".join(
            f"`{_cell(e.get('id'))}`({_cell(e.get('delivery_mode', '-'))}/{_cell(e.get('idempotency_key', '-'))})"
            for e in rel_events
        ) or "-"
        lines.append(
            f"| `{_cell(eid)}` | 幂等键 `{idem}`；唯一 `{_cell(', '.join(uniques) or '-')}` | "
            f"`{_cell(', '.join(money_flds) or '-')}` | {ev_summary} |"
        )

    entity_ids = {
        str(ent.get("id"))
        for ent in (spec.get("entities") or [])
        if isinstance(ent, dict) and ent.get("id")
    }
    unbound_events = [
        e for e in events
        if sm_entity_map.get(str(e.get("state_machine") or "")) not in entity_ids
    ]
    if unbound_events:
        lines.extend([
            "",
            "### 通用/跨实体事件（未绑定状态机）",
            "| 事件 ID | 名称 | 投递方式 | 幂等键 | 补偿 / 重试策略 |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for e in unbound_events:
            lines.append(
                f"| `{_cell(e.get('id'))}` | {_cell(e.get('name', '-'))} | {_cell(e.get('delivery_mode', '-'))} | "
                f"`{_cell(e.get('idempotency_key', '-'))}` | {_cell(e.get('compensation') or e.get('retry_policy') or '-')} |"
            )

    lines.extend(["", "### 越权校验与数据隔离表达式（RBAC）"])
    for r in spec.get("roles") or []:
        if not isinstance(r, dict):
            continue
        lines.append(f"- **`{r.get('id')}`（{r.get('name')}）**：`{r.get('data_scope', '-')}` ｜ 审批分离：{r.get('approval_separation', '-')}")

    lines.extend([
        "",
        "## 3. 前端体验与异常四元组速查表",
        "| 用例 | 类别 | 错误码 | 前端人话提示 | 后端处理与回滚 |",
        "| :--- | :---: | :--- | :--- | :--- |",
    ])
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict):
            continue
        uc_id = uc.get("id", "-")
        for ex in uc.get("exceptions") or []:
            if not isinstance(ex, dict):
                continue
            msg = _cell(ex.get("user_message", "-"))
            hdl = _cell(ex.get("handling", "-"))
            lines.append(
                f"| `{_cell(uc_id)}` | `{_cell(ex.get('category', '-'))}` | `{_cell(ex.get('error_code', '-'))}` | {msg} | {hdl} |"
            )

    rollout = meta.get("rollout") if isinstance(meta.get("rollout"), dict) else {}
    oos = meta.get("out_of_scope") or []
    qa_cmd_parts = []
    if is_singlefile:
        qa_cmd_parts.append("Playwright 真浏览器打开 `prototype/index.html` 全闭环验收 + `spec_lint.py --prototype-dir prototype/`")
    if (proto_dir / "tests" / "redteam.spec.ts").exists():
        qa_cmd_parts.append("`cd prototype && npx playwright test`")
    if (proto_dir / "backend" / "test_spec_attacks.py").exists():
        qa_cmd_parts.append("`pytest prototype/backend/test_spec_attacks.py`")
    qa_cmd = " + ".join(qa_cmd_parts) or "对照 `docs/03-redteam/test-cases.json` 执行回归测试"
    lines.extend([
        "",
        "## 4. QA 回归重点与灰度 1 分钟回滚",
        f"- **自动化回归**：{qa_cmd}",
        f"- **灰度开关（Feature Flag）**：`{rollout.get('feature_flag', '待配置')}`",
        f"- **存量兼容策略**：{rollout.get('legacy_migration', '-')}",
        f"- **1 分钟回滚预案**：{rollout.get('rollback_plan', '-')}",
        "",
        "### 本期明确不做（Out of Scope，严禁研发擅自扩 scope）",
    ])
    for item in oos:
        lines.append(f"- {item}")
    if not oos:
        lines.append("- 无")

    return "\n".join(lines) + "\n", failed


def build_handoff_markdown(spec: Dict[str, Any], spec_path: Path, project_root: Path) -> str:
    md, _ = build_handoff_markdown_with_status(spec, spec_path, project_root)
    return md


def main() -> int:
    ap = argparse.ArgumentParser(description="从 Spec IR 或 Quick PRD 自动编译《研发与测试交接说明》")
    ap.add_argument("spec", nargs="?", default="", help="输入 *.spec.yaml 路径（Quick 档可使用 --quick-prd 代替）")
    ap.add_argument("--quick-prd", default="", help="Quick 档一页纸 PRD 路径（无需 *.spec.yaml）")
    ap.add_argument("-o", "--output", required=True, help="输出 Markdown 路径")
    ap.add_argument("--project-root", help="项目根目录（用于齐套性扫描，默认自动从输出/当前目录推断）")
    ap.add_argument("--strict", action="store_true", help="严格交接门禁：任一齐套项缺失或目录不洁净则返回退出码 1")
    args = ap.parse_args()

    out = Path(args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.project_root:
        proj_root = Path(args.project_root).resolve()
    else:
        inferred = None
        for parent in [out.parent, *out.parents]:
            if (parent / "docs").is_dir() or (parent / "prototype").is_dir():
                inferred = parent
                break
        proj_root = inferred or Path.cwd()

    if args.quick_prd and not args.spec:
        qpath = Path(args.quick_prd).resolve()
        if not qpath.exists():
            print(f"❌ 找不到 Quick PRD 文件: {qpath}", file=sys.stderr)
            return 1
        sync_handoff_diagrams(proj_root, out)
        md_text, failed = build_quick_handoff_markdown(qpath, proj_root)
    elif args.spec:
        spec_path = Path(args.spec).resolve()
        if not spec_path.exists():
            print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
            return 1
        spec = loads_yaml(spec_path.read_text(encoding="utf-8"))
        if not isinstance(spec, dict):
            print("❌ Spec 根节点必须为映射对象", file=sys.stderr)
            return 1
        sync_handoff_diagrams(proj_root, out)
        md_text, failed = build_handoff_markdown_with_status(spec, spec_path, proj_root)
    else:
        print("❌ 请提供 <feature.spec.yaml> 或使用 --quick-prd <Quick-PRD.md>", file=sys.stderr)
        return 1

    out.write_text(md_text, encoding="utf-8")
    print(f"✅ 已编译研发与测试交接说明: {out}")
    if failed:
        print(f"⚠️ 齐套性缺失/待处理项：{', '.join(failed)}")
        if args.strict:
            print("❌ 严格交接门禁未通过（--strict），已阻断完成。", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
