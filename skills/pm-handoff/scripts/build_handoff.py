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
import json
import subprocess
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


def _prototype_sha(proto: Path) -> str:
    # 仅绑定可运行的原型源码，测试脚本、依赖、构建缓存不影响验收版本。
    digest = hashlib.sha256()
    for file in sorted(proto.rglob("*")):
        rel = file.relative_to(proto)
        if any(p.startswith(".") or p in {"tests", "node_modules", "dist", "build", "coverage", "playwright-report"} for p in rel.parts):
            continue
        if file.suffix.lower() not in {".html", ".js", ".jsx", ".ts", ".tsx", ".vue", ".css", ".mjs", ".scss"}:
            continue
        if file.is_file() and not file.is_symlink():
            digest.update(rel.as_posix().encode() + b"\0" + hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def _report_dir(root: Path, stage: str) -> Path:
    return root / "docs" / ("03-redteam" if stage == "redteam" else "05-demo")


def _required_cases(spec: Dict[str, Any]) -> List[dict]:
    if not (_PRD_SCRIPTS / "spec_to_prd.py").is_file():
        raise ValueError("生成逐分支清单需要安装 pm-prd")
    if str(_PRD_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_PRD_SCRIPTS))
    from spec_to_prd import compile_test_cases
    return [c for c in compile_test_cases(spec)["cases"]
            if str(c["priority"]).upper() == "P0" or c["requirement_ids"]]


def _template(root: Path, spec: Dict[str, Any], sha: str, stage: str) -> Dict[str, Any]:
    folder = _report_dir(root, stage)
    pattern = "红队评审报告*.md" if stage == "redteam" else "Demo验收报告*.md"
    reports = [p for p in folder.glob(pattern) if p.is_file() and not p.is_symlink()]
    if len(reports) != 1:
        raise ValueError(f"{folder} 应有且仅有一份 {pattern}，请将历史报告另行归档")
    doc = reports[0]
    data = {"spec_id": spec["meta"]["id"], "source_spec_sha256": sha,
            "report": doc.name, "report_sha256": hashlib.sha256(doc.read_bytes()).hexdigest(),
            "open_p0": None, "status": "pending"}
    if stage == "demo":
        data["prototype_sha256"] = _prototype_sha(root / "prototype")
        data["ux_status"] = "pending"
        data["cases"] = [dict(c, status="pending", method="browser", actual="", evidence="")
                         for c in _required_cases(spec)]
    return data


def _read_json(path: Path) -> Dict[str, Any]:
    if path.is_file() and not path.is_symlink():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict):
                return value
        except (ValueError, OSError):
            pass
    return {}


def _proof_exists(folder: Path, value: str) -> bool:
    rel = Path(value)
    if (rel.is_absolute() or any(p.startswith(".") for p in rel.parts)
            or rel.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm", ".txt", ".log"}):
        return False
    p = folder / rel
    try:
        return p.resolve() == p.absolute() and p.is_file() and p.stat().st_size > 0
    except (OSError, ValueError, RuntimeError):
        return False


def _reuse_candidates(root: Path, spec: dict, version: str) -> dict:
    """只允许从同需求的一份完整实测记录继承，禁止多跳继承。"""
    from spec_to_prd import feature_root, compile_js_bundle, compile_typescript
    if root.parent.parent.name != "pm-os-features" or not isinstance(version, str):
        raise ValueError("增量验收需要工作区与基线版本号")
    workspace = root.parents[2]
    if feature_root(workspace, spec) != root:
        raise ValueError("当前版本目录不匹配")
    old = feature_root(workspace, {"meta": dict(spec["meta"], version=version)})
    if old == root:
        raise ValueError("不能复用当前版本")
    source = old / "docs/02-prd/source.spec.yaml"
    prior = loads_yaml(source.read_text(encoding="utf-8"), strict=True)
    sha = _spec_sha256(source)
    folder = _report_dir(old, "demo")
    previous = _read_json(folder / "acceptance.json")
    if "baseline_version" in previous or any("reused_from" in r for r in previous.get("cases") or []):
        raise ValueError("基线必须为全量实测版本")
    for stage in ("redteam", "demo"):
        if not all(ok for _, ok in _review_checks(old, prior, sha, stage)):
            raise ValueError("基线评审、验收或证据不完整")

    # 只排除版本号和异常提示。预期、角色、规则、步骤等任何变化均全测。
    def shared(doc):
        return dict(doc, meta=dict(doc["meta"], version=None), use_cases=[
            dict(uc, exceptions=[dict(ex, user_message=None) for ex in uc.get("exceptions") or []])
            for uc in doc["use_cases"]])

    if json.dumps(shared(prior), sort_keys=True) != json.dumps(shared(spec), sort_keys=True):
        return {}
    # 仅剔除编译器可逐字复现的产物，保留手写代码和文件路径。
    def sources(path, doc, fingerprint):
        proto = path / "prototype"
        files = {}
        for file in sorted(proto.rglob("*")):
            rel = file.relative_to(proto)
            if any(p in {"node_modules", "dist", "build", "coverage", "playwright-report", "tests", ".git"} for p in rel.parts):
                continue
            if file.is_symlink():
                raise ValueError("原型存在链接，需全测")
            if not file.is_file():
                continue
            data = file.read_bytes()
            if rel.as_posix() == "src/spec-generated.ts":
                if data != compile_typescript(doc, fingerprint).encode():
                    raise ValueError("生成文件不一致")
                data = b""
            elif rel.as_posix() == "index.html":
                bundle = compile_js_bundle(doc, fingerprint).encode()
                if data.count(bundle) != 1:
                    raise ValueError("无法核对内嵌规格")
                data = data.replace(bundle, b"")
            files[rel] = hashlib.sha256(data).digest()
        return files

    current_sha = _spec_sha256(root / "docs/02-prd/source.spec.yaml")
    if sources(old, prior, sha) != sources(root, spec, current_sha):
        return {}
    prior_cases = {c["case_id"]: c for c in _required_cases(prior)}
    rows = {r["case_id"]: r for r in previous["cases"]}
    candidates = {}
    for case in _required_cases(spec):
        cid = case["case_id"]
        if case == prior_cases.get(cid):
            row = rows[cid]
            proof = folder / row["evidence"]
            candidates[cid] = dict(case, status="reused", method="browser", actual=row["actual"],
                                   evidence=row["evidence"], reused_from=version,
                                   evidence_sha256=hashlib.sha256(proof.read_bytes()).hexdigest())
    return candidates


def _review_checks(root: Path, spec: Dict[str, Any], sha: str, stage: str) -> List[Tuple[str, bool]]:
    folder = _report_dir(root, stage)
    name = "review.json" if stage == "redteam" else "acceptance.json"
    result = _read_json(folder / name)
    try:
        expected = _template(root, spec, sha, stage)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        return [(f"{name} 无法核对报告或规格（{exc}）", False)]
    fields = ["spec_id", "source_spec_sha256", "report", "report_sha256"]
    if stage == "demo":
        fields.append("prototype_sha256")
    current = all(result.get(k) == expected[k] for k in fields)
    report = (folder / expected["report"]).read_text(encoding="utf-8")
    verdicts = re.findall(r"^交接结论[：:][ \t]*(.*)$", report, re.M)
    passed = (result.get("status") == "passed" and type(result.get("open_p0")) is int
              and result["open_p0"] == 0 and [v.strip() for v in verdicts] == ["通过"])
    checks = [(f"{name} 版本与报告一致", current), (f"{name} 与报告交接结论均通过且无遗留 P0", passed)]
    if stage == "redteam":
        return checks

    checks.append(("UX 复评通过", result.get("ux_status") == "passed"))
    rows = result.get("cases")
    required = {c["case_id"]: c for c in expected["cases"]}
    if not isinstance(rows, list):
        rows = []
    by_id = {c["case_id"]: c for c in rows if isinstance(c, dict) and isinstance(c.get("case_id"), str)}
    checks.append(("必测清单完整且无重复", len(rows) == len(by_id) and set(by_id) == set(required)))
    inherited = {}
    if "baseline_version" in result:
        try:
            inherited = _reuse_candidates(root, spec, result["baseline_version"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
            checks.append(("增量验收基线不可用，请全量重测", False))
    seen = set()
    count = 0
    for cid, case in required.items():
        row = by_id.get(cid, {})
        evidence = row.get("evidence")
        if not current:
            reason = "版本过期或文件缺失"
        elif row.get("status") == "reused" or "reused_from" in row:
            if row == inherited.get(cid):
                count += 1
                continue
            reason = "复用记录过期或受变更影响，请重测"
        elif row.get("status") != "passed":
            reason = row.get("status", "缺少记录")
        elif any(row.get(k) != v for k, v in case.items() if k not in ("status", "actual", "evidence")):
            reason = "用例、预期或执行方式不一致"
        elif not case.get("expected") or not isinstance(row.get("actual"), str) or not row["actual"].strip():
            reason = "缺少预期或实际结果"
        elif not isinstance(evidence, str) or not _proof_exists(folder, evidence):
            reason = "缺少浏览器证据"
        elif (folder / evidence).resolve() in seen:
            reason = "与其他测试复用同一证据文件"
        else:
            seen.add((folder / evidence).resolve())
            count += 1
            continue
        checks.append((f"{cid}（{reason}）", False))
    checks.append((f"必测分支验收 {count}/{len(required)}", count == len(required)))
    return checks


def _compiled_artifacts_fingerprint_ok(project_root: Path, expected_sha: str) -> bool:
    """校验已有编译产物（TS Guard / PRD / OpenAPI / JS 载荷）的源 Spec 指纹，拦截 starter-template 占位值。"""
    if not expected_sha:
        return True

    def same_sha(found: str) -> bool:
        f = str(found or "").strip().lower()
        e = expected_sha.strip().lower()
        return len(f) >= len(e) and f.startswith(e)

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
            if not m or not same_sha(m.group(1)):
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
            spec = loads_yaml(spec_path.read_text(encoding="utf-8"), strict=True)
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
                # 严格检查通过后才复制同源 SVG，避免失败时覆盖上次交付。
                src = project_root / "docs" / "02-prd" / rel_link
                can_sync = (spec_path is not None and re.fullmatch(r"diagrams/[^/]+\.svg", rel_link)
                            and src.is_file())
                if not (handoff_dir / rel_link).is_file() and not can_sync:
                    broken_handoff_links = True
                    break

    workspace_clean = (not stray_scripts) and (not stray_doc_scripts) and (not stray_backend) and (not broken_handoff_links)
    has_html_prd = any(p.is_file() for p in handoff_dir.glob("*.html"))

    if quick_prd is not None:
        html = handoff_dir / (quick_prd.stem + ".html")
        md_sha = hashlib.sha256(quick_prd.read_bytes()).hexdigest()
        has_html_prd = html.is_file() and f'name="pm-os-source-md" content="{md_sha}"' in html.read_text(encoding="utf-8")
        checks: List[Tuple[str, bool]] = [
            ("Quick 一页纸 PRD", quick_prd.exists()),
            ("HTML PRD", has_html_prd),
            ("目录洁净", workspace_clean),
        ]
    else:
        redteam_dir = project_root / "docs" / "03-redteam"
        tests = _read_json(redteam_dir / "test-cases.json")
        cases = tests.get("cases")
        has_tests = False
        if spec and isinstance(cases, list) and cases and (_PRD_SCRIPTS / "spec_to_prd.py").is_file():
            if str(_PRD_SCRIPTS) not in sys.path:
                sys.path.insert(0, str(_PRD_SCRIPTS))
            from spec_to_prd import compile_test_cases
            has_tests = tests == compile_test_cases(spec, expected_sha)
        prd_dir = project_root / "docs" / "02-prd"
        checks = [
            ("Spec-IR 规格", bool(spec_path and spec_path.exists())),
            ("HTML PRD", has_html_prd),
            ("OpenAPI 契约", (handoff_dir / "openapi.yaml").exists()),
            ("状态机 Guard", has_guard),
            ("Markdown PRD", any(f.is_file() for f in prd_dir.glob("PRD*.md"))),
            ("同源测试用例", has_tests),
            ("原型入口", (proto_dir / "index.html").is_file() and (proto_dir / "index.html").stat().st_size > 0),
            ("目录洁净", workspace_clean),
            ("同源指纹一致", fingerprint_ok),
        ]

        if spec and spec_path:
            checks.extend(_review_checks(project_root, spec, expected_sha, "redteam"))
            checks.extend(_review_checks(project_root, spec, expected_sha, "demo"))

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
        "- 以上结果仅核对规格与原型验收记录。真实后端联调、线上模型效果和生产发布需另行验证。",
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

    if spec.get("use_cases"):
        lines.extend(["", "## 需求与原型验收追溯", "逐条核对必测正常路径及异常分支。",
                      "", "| 需求 | 用例 | 页面锚点 | 测试编号 | 场景 | 验收 | 证据（相对实测版本的 docs/05-demo） |",
                      "|---|---|---|---|---|---|---|"])
        titles = {r["id"]: r["title"] for r in meta.get("requirements", [])}
        records = _read_json(project_root / "docs/05-demo/acceptance.json").get("cases")
        results = {r["case_id"]: r for r in (records if isinstance(records, list) else [])
                   if isinstance(r, dict) and isinstance(r.get("case_id"), str)}
        if (_PRD_SCRIPTS / "spec_to_prd.py").is_file():
            cases = _required_cases(spec)
            if not failed:
                reused = sum(results.get(c["case_id"], {}).get("status") == "reused" for c in cases)
                lines.insert(len(lines) - 3, f"本轮实测 {len(cases) - reused} 条，历史复用 {reused} 条，未通过 0 条。")
            for case in cases:
                cid = case["case_id"]
                reqs = "、".join(f"{rid} {titles[rid]}" for rid in case["requirement_ids"])
                result = results.get(cid, {})
                verdict = "复用 " + str(result["reused_from"]) if "reused_from" in result else "通过"
                values = [reqs or "—", case["uc_id"], case["ui_target"], cid, case.get("scenario", "正常路径"),
                          "待核验" if failed else verdict, result.get("evidence")]
                lines.append("| " + " | ".join(_cell(v) for v in values) + " |")

    return "\n".join(lines) + "\n", failed


def build_handoff_markdown(spec: Dict[str, Any], spec_path: Path, project_root: Path) -> str:
    md, _ = build_handoff_markdown_with_status(spec, spec_path, project_root)
    return md


def _render_quick(card: Path, root: Path) -> None:
    from spec_lint import quick_risk

    raw = card.read_text(encoding="utf-8")
    risk = quick_risk(raw)
    if risk:
        raise ValueError(f"检测到{risk}，请核实影响范围，涉及高风险变更至少走 Standard")
    if re.findall(r"(?m)^风险范围[：:][ \t]*(.*)$", raw) != ["低风险"]:
        raise ValueError("Quick 卡需单独一行明确风险范围：低风险")
    if not re.search(r"(?m)^# +\S", raw) or not re.search(r"(?m)^[-*] +\[[ xX]\] +\S", raw):
        raise ValueError("Quick 卡需有标题和至少一条可验收的检查项")
    html = root / "docs" / "06-handoff" / (card.stem + ".html")
    if html.is_symlink() or (html.exists() and 'name="pm-os-source-md"' not in html.read_text(encoding="utf-8")):
        raise ValueError(f"同名 HTML 非本工具生成，请先归档：{html}")
    try:
        import render_prd as _rp_mod
        _rp_mod.render_prd_file(card, out_path=html)
    except Exception:
        subprocess.run([sys.executable, str(_SELF_DIR / "render_prd.py"), str(card), "-o", str(html)], check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="从 Spec IR 或 Quick PRD 自动编译《研发与测试交接说明》")
    ap.add_argument("spec", nargs="?", default="", help="输入 *.spec.yaml 路径（Quick 档可使用 --quick-prd 代替）")
    ap.add_argument("--quick-prd", default="", help="Quick 档一页纸 PRD 路径（无需 *.spec.yaml）")
    ap.add_argument("--template", choices=["redteam", "demo"], help="仅输出当前版本待填的评审或验收 JSON")
    ap.add_argument("-o", "--output", help="输出 Markdown 路径")
    ap.add_argument("--reuse-from", help="生成 Demo 模板时指定同一需求的全量验收版本")
    ap.add_argument("--workspace", help="与编译时相同的项目根目录")
    ap.add_argument("--project-root", help="项目根目录（用于齐套性扫描，默认自动从输出/当前目录推断）")
    ap.add_argument("--strict", action="store_true", help="严格交接门禁：任一齐套项缺失或目录不洁净则返回退出码 1")
    args = ap.parse_args()

    if args.reuse_from is not None and (not args.workspace or args.template != "demo"):
        ap.error("--reuse-from 仅用于 --workspace 和 --template demo")
    if args.workspace:
        if not args.spec or args.quick_prd or args.output or args.project_root:
            ap.error("--workspace 仅配合 Spec，输出路径自动确定")
        if str(_PRD_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(_PRD_SCRIPTS))
        if not (_PRD_SCRIPTS / "spec_to_prd.py").is_file():
            raise ValueError("工作区交接需要安装 pm-prd")
        from spec_to_prd import feature_root
        source = Path(args.spec).read_bytes()
        root = feature_root(args.workspace, loads_yaml(source.decode("utf-8"), strict=True))
        if (root / "docs/02-prd/source.spec.yaml").read_bytes() != source:
            raise ValueError("规格已变更，请先重新编译当前工作区")
        args.project_root = root
        if not args.template:
            filename = "研发交接说明.md" if args.strict else "研发交接草稿.md"
            args.output = root / "docs/06-handoff" / filename
            if args.output.is_symlink():
                raise ValueError("交接文件不得为符号链接")
    if bool(args.template) == bool(args.output) or (args.template and (not args.spec or args.strict)):
        ap.error("交接需指定 -o，生成待填记录仅使用 <spec> --template redteam|demo")
    if bool(args.spec) == bool(args.quick_prd):
        ap.error("Spec 与 --quick-prd 不能同时使用")
    out = Path(args.output or args.spec).resolve()
    if args.project_root:
        proj_root = Path(args.project_root).resolve()
    else:
        inferred = None
        for parent in [out.parent, *out.parents]:
            if (parent / "docs").is_dir() or (parent / "prototype").is_dir():
                inferred = parent
                break
        proj_root = inferred or Path.cwd()

    if args.output and (out == Path(args.spec or args.quick_prd).resolve() or out.suffix.lower() != ".md"):
        raise ValueError("交接说明应输出到独立的 Markdown 文件")
    if args.strict:
        if not (_PRD_SCRIPTS / "spec_lint.py").is_file():
            raise ValueError("严格交接需同时安装 pm-prd")
        sys.path.insert(0, str(_PRD_SCRIPTS))
    if args.quick_prd and not args.spec:
        qpath = Path(args.quick_prd).resolve()
        if not qpath.exists():
            print(f"❌ 找不到 Quick PRD 文件: {qpath}", file=sys.stderr)
            return 1
        if args.strict:
            if not dict(_scan_project_checks(proj_root, quick_prd=qpath)[0])["目录洁净"]:
                raise ValueError("交接目录未通过洁净检查，未更新 HTML")
            _render_quick(qpath, proj_root)
        md_text, failed = build_quick_handoff_markdown(qpath, proj_root)
    elif args.spec:
        spec_path = Path(args.spec).resolve()
        if not spec_path.exists():
            print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
            return 1
        spec = loads_yaml(spec_path.read_text(encoding="utf-8"), strict=True)
        if not isinstance(spec, dict):
            print("❌ Spec 根节点必须为映射对象", file=sys.stderr)
            return 1
        if args.template:
            template = _template(proj_root, spec, _spec_sha256(spec_path), args.template)
            if args.reuse_from is not None:
                candidates = _reuse_candidates(proj_root, spec, args.reuse_from)
                if candidates:
                    template["baseline_version"] = args.reuse_from
                    template["cases"] = [candidates.get(c["case_id"], c) for c in template["cases"]]
            print(json.dumps(template, ensure_ascii=False, indent=2))
            return 0
        if args.strict:
            from spec_lint import lint_spec
            report = lint_spec(spec_path, proto_dir=proj_root / "prototype")
            if report.p0_count:
                for finding in report.findings:
                    if finding["severity"] == "P0":
                        print(f"{finding['code']} {finding['location']} {finding['message']}", file=sys.stderr)
                return 1
        md_text, failed = build_handoff_markdown_with_status(spec, spec_path, proj_root)
    else:
        print("❌ 请提供 <feature.spec.yaml> 或使用 --quick-prd <Quick-PRD.md>", file=sys.stderr)
        return 1

    if failed:
        print(f"交接未通过：{'、'.join(failed)}", file=sys.stderr)
        if args.strict:
            return 1
    if args.spec:
        sync_handoff_diagrams(proj_root, out)
    if not args.strict:
        md_text = "> 评审草稿，未执行严格交接。\n\n" + md_text
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md_text, encoding="utf-8")
    print(f"已编译研发与测试交接说明: {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        print(f"交接输入或编译失败：{exc}", file=sys.stderr)
        raise SystemExit(1)
