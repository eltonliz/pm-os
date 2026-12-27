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

MONEY_FIELD_RE = re.compile(r"(amount|price|fee|cost|money|fen|yuan|pay|refund|amt)", re.IGNORECASE)
_QTY_FIELD_RE = re.compile(r"(?:^|_)(?:qty|count|num|days|size|limit)$|^balance_after$", re.IGNORECASE)


def _cell(val: Any) -> str:
    return str(val if val is not None else "-").replace("|", "\\|").replace("\r\n", "<br/>").replace("\n", "<br/>")

_SELF_DIR = Path(__file__).resolve().parent
_PRD_SCRIPTS = _SELF_DIR.parent.parent / "pm-prd" / "scripts"
if str(_SELF_DIR) not in sys.path:
    sys.path.insert(0, str(_SELF_DIR))
if not (_SELF_DIR / "yaml_lite.py").is_file() and _PRD_SCRIPTS.exists() and str(_PRD_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_PRD_SCRIPTS))
from yaml_lite import loads_yaml, dumps_yaml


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
        if file.name == "package-lock.json":
            continue
        if file.suffix.lower() not in {".html", ".js", ".jsx", ".ts", ".tsx", ".vue", ".css", ".mjs", ".cjs", ".scss", ".json", ".svg"}:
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
            if str(c["priority"]).upper() == "P0" or c["requirement_ids"] or c.get("risk_required")]


def _template(root: Path, spec: Dict[str, Any], sha: str, stage: str) -> Dict[str, Any]:
    import review_records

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
        data["evidence_policy"] = "sha256-v1"
        data["prototype_sha256"] = _prototype_sha(root / "prototype")
        data["ux_status"] = "pending"
        data["cases"] = [dict(c, status="pending", method="browser", actual="", evidence="")
                         for c in _required_cases(spec)]
        from outcome_checks import blank
        for case in data["cases"]:
            if "outcome_rule" in case:
                case["outcome"] = blank(case["outcome_rule"])
        from outcome_checks import layout_plan
        refs = sorted({c["uc_id"] for c in data["cases"] if c.get("outcome_rule",{}).get("linked")})
        if refs:
            data["reference_plan"] = refs
            data["references"] = []
        if any("outcome_rule" in c for c in data["cases"]) or spec.get("page_ledger"):
            data["layout_plan"] = layout_plan(spec, data["cases"])
            if data["layout_plan"]:
                data["layout"] = []
    data["members"] = review_records.templates(spec, stage, data)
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


def _is_safe_regular_file(base: Path, target: Path) -> bool:
    """兼容 macOS /tmp -> /private/tmp 符号链根目录，同时严格阻止 base 内任意符号链接逃逸。"""
    try:
        if not target.resolve().is_relative_to(base.resolve()):
            return False
        rel = target.relative_to(base)
        cur = base
        for part in rel.parts:
            cur = cur / part
            if cur.is_symlink():
                return False
        return target.is_file()
    except (OSError, ValueError, RuntimeError):
        return False


_IMG_MAGIC = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".webp": (b"RIFF",),
}


def _proof_exists(folder: Path, value: str) -> bool:
    rel = Path(value)
    sfx = rel.suffix.lower()
    if (rel.is_absolute() or any(p.startswith(".") for p in rel.parts)
            or sfx not in {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm", ".txt", ".log"}):
        return False
    p = folder / rel
    if not _is_safe_regular_file(folder, p):
        return False
    try:
        if p.stat().st_size <= 0:
            return False
        if sfx in (".mp4", ".webm") or sfx in _IMG_MAGIC:
            with p.open("rb") as stream:
                head = stream.read(12)
            if sfx == ".mp4":
                return head[4:8] == b"ftyp"
            if sfx == ".webm":
                return head.startswith(bytes.fromhex("1a45dfa3"))
            if not any(head.startswith(mg) for mg in _IMG_MAGIC[sfx]):
                return False
            if sfx == ".webp" and head[8:12] != b"WEBP":
                return False
        elif sfx in {".txt", ".log"}:
            if not p.read_text(encoding="utf-8", errors="ignore").strip():
                return False
        return True
    except (OSError, ValueError, RuntimeError):
        return False


def _outcome_log(path: Path, row: dict, spec_sha: str, proto_sha: str) -> bool:
    """One independent observation per case in a shared JSONL execution log."""
    if path.suffix.lower() not in (".log", ".txt"):
        return False
    matches = []
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.lstrip().startswith("{"):
                    continue
                item = json.loads(line)
                if isinstance(item, dict) and item.get("case_id") == row["case_id"]:
                    matches.append(item)
        if len(matches) != 1:
            return False
        item = matches[0]
        return (item.get("source_spec_sha256") == spec_sha and item.get("prototype_sha256") == proto_sha
                and item.get("actual") == row["actual"]
                and json.dumps(item.get("outcome"), sort_keys=True) == json.dumps(row["outcome"], sort_keys=True))
    except (OSError, ValueError, RecursionError):
        return False


def _text_proof(path: Path, cid: str, actual: str) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
        return bool(re.search(r"(?<![A-Za-z0-9_-])" + re.escape(cid) + r"(?![A-Za-z0-9_-])", text)
                    and actual.strip() in text)
    except (OSError, ValueError):
        return False


_HEX_COLOR_RE = re.compile(r"^[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3}(?:[0-9a-fA-F]{2})?)?$")
_SPEC_BUNDLE_BLOCK_RE = re.compile(
    r"//\s*PM_OS_SPEC_BUNDLE_START[\s\S]*?//\s*PM_OS_SPEC_BUNDLE_END",
    re.MULTILINE,
)
_IGNORE_DOM_DIRS = {".git", "node_modules", "dist", "build", "coverage", "playwright-report", "tests"}


def _collect_prototype_dom_ids(proto_dir: Path) -> Tuple[set[str], set[str], str]:
    """收集原型手写源码中的真实 DOM ID 与动态前缀；自动剥离编译注入的 Spec 载荷防止自我污染。"""
    static_ids: set[str] = set()
    dynamic_prefixes: set[str] = set()
    source_parts: List[str] = []
    if not proto_dir.is_dir():
        return static_ids, dynamic_prefixes, ""
    for fp in sorted(proto_dir.rglob("*")):
        if not fp.is_file() or fp.is_symlink():
            continue
        rel = fp.relative_to(proto_dir)
        if any(part in _IGNORE_DOM_DIRS for part in rel.parts):
            continue
        if rel.as_posix() in {"src/spec-generated.ts", "spec-bundle.js"}:
            continue
        if fp.suffix.lower() not in {".html", ".js", ".jsx", ".ts", ".tsx", ".vue"}:
            continue
        try:
            raw = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        cleaned = _SPEC_BUNDLE_BLOCK_RE.sub("", raw) if fp.suffix.lower() == ".html" else raw
        source_parts.append(cleaned)
        for m in re.finditer(r"""\bid\s*=\s*["']([A-Za-z][A-Za-z0-9_-]{1,})["']""", cleaned):
            static_ids.add(m.group(1))
        for m in re.finditer(r"""\bid\s*=\s*["'`]([A-Za-z][A-Za-z0-9_-]*-)\$\{""", cleaned):
            dynamic_prefixes.add(m.group(1))
    return static_ids, dynamic_prefixes, "\n".join(source_parts)


def _phantom_selectors_in_text(text: str, cid: str, proto_dir: Path) -> List[str]:
    """校验 QA 日志中与指定 case_id 同行的 DOM 选择器是否真实存在于原型中。"""
    if not proto_dir.is_dir() or not text:
        return []
    cid_re = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(cid) + r"(?![A-Za-z0-9_-])")
    matched_lines = [ln for ln in text.splitlines() if cid_re.search(ln)]
    if not matched_lines:
        return []
    candidates: List[Tuple[str, str]] = []
    seen_disp: set[str] = set()
    for ln in matched_lines:
        for m in re.finditer(r"(?<![A-Za-z0-9_/-])([a-z][a-z0-9_-]*#([A-Za-z][A-Za-z0-9_-]{2,}))", ln):
            full_ref, elem_id = m.group(1), m.group(2)
            if full_ref not in seen_disp:
                seen_disp.add(full_ref)
                candidates.append((full_ref, elem_id))
        for m in re.finditer(r"(?<![A-Za-z0-9_/-])#([a-z][a-z0-9]*-[a-z0-9_-]{2,})", ln):
            elem_id = m.group(1)
            full_ref = f"#{elem_id}"
            if _HEX_COLOR_RE.fullmatch(elem_id):
                continue
            if full_ref not in seen_disp and not any(d.endswith(full_ref) for d in seen_disp):
                seen_disp.add(full_ref)
                candidates.append((full_ref, elem_id))
    if not candidates:
        return []
    static_ids, dynamic_prefixes, hand_source = _collect_prototype_dom_ids(proto_dir)
    phantoms: List[str] = []
    for full_ref, elem_id in candidates:
        if elem_id in static_ids:
            continue
        if any(elem_id.startswith(pref) for pref in dynamic_prefixes):
            continue
        if re.search(rf"""['"`]{re.escape(elem_id)}['"`]""", hand_source):
            continue
        phantoms.append(full_ref)
    return phantoms


def _browser_proof(root: Path, path: Path, case: dict, sha: str) -> bool:
    """逐项比对 Playwright 实际观测值，不接受通用截图替代已声明的自动断言。"""
    data = _read_json(path)
    if (data.get("case_id") != case["case_id"] or data.get("status") != "passed"
            or data.get("source_spec_sha256") != sha or not case.get("expected")
            or data.get("race_checked") is not bool(case.get("race"))):
        return False
    if case.get("race"):
        from outcome_checks import STRATEGIES
        wanted = STRATEGIES[case["outcome_rule"]["strategy"]]
        race = data.get("race_results")
        if (not isinstance(race, list) or len(race) != 2 or not all(isinstance(r, dict) for r in race)
                or [r.get("actor") for r in race] != ["first", "second"]
                or [r.get("result") for r in race] not in (wanted, wanted[::-1])
                or not all(isinstance(r.get("message"), str) and r["message"].strip() for r in race)):
            return False
    proto = root / "prototype"
    if not (proto / "package.json").is_file():
        index = proto / "index.html"
        if not index.is_file() or data.get("entry_sha256") != hashlib.sha256(index.read_bytes()).hexdigest():
            return False
    rows = data.get("observations")
    if not isinstance(rows, list) or len(rows) != len(case["expected"]):
        return False
    for row, (op, selector, value) in zip(rows, case["expected"]):
        if not isinstance(row, list) or len(row) != 3 or row[:2] != [op, selector]:
            return False
        if op == "count":
            if type(row[2]) is not int or row[2] != value:
                return False
        elif op not in ("expect", "exact") or row[2] != value:
            return False
    return True


def _evidence_manifest(folder: Path, record: dict) -> dict:
    """对已核验的当期记录生成证据指纹清单；允许统一 QA 日志按 case_id 共享，以及同一 UC 分支共享截图。"""
    if record.get("evidence_policy") != "sha256-v1":
        raise ValueError("旧版验收记录缺少证据指纹，请重新生成 Demo 模板并实测")
    hashes = {}
    media_uc_by_hash: Dict[str, str] = {}
    for row in record["cases"]:
        if row["status"] == "reused":
            continue
        if row["status"] != "passed" or not _proof_exists(folder, row["evidence"]):
            raise ValueError(f"{row['case_id']} 未通过或缺少证据")
        ev_path = folder / row["evidence"]
        digest = hashlib.sha256()
        with ev_path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        value = digest.hexdigest()
        sfx = ev_path.suffix.lower()
        uc_id = str(row.get("uc_id") or row["case_id"])
        # 自动化 browser.log 仍逐条独立；非日志类截图/录屏允许同一 UC 内分支共用，禁止跨不同 UC 拿同一张图糊弄
        if row.get("type") == "browser":
            if value in hashes.values():
                raise ValueError(f"{row['case_id']} 与其他浏览器场景证据内容相同，需提供独立运行日志")
        elif sfx not in (".txt", ".log"):
            prev_uc = media_uc_by_hash.get(value)
            if prev_uc is not None and prev_uc != uc_id:
                raise ValueError(f"{row['case_id']} 与其他用例（{prev_uc}）复用了相同截图/录屏，请按用例分别留证")
            media_uc_by_hash[value] = uc_id
        hashes[row["case_id"]] = value
    payload = json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return {"acceptance_sha256": hashlib.sha256(payload).hexdigest(), "cases": hashes}


def _check_evidence(folder: Path, record: dict, *, finalize: bool = False) -> dict:
    lock = folder / "evidence.lock.json"
    if folder.resolve() != folder.absolute() or lock.is_symlink():
        raise ValueError("验收目录与证据清单不得为链接")
    manifest = _evidence_manifest(folder, record)
    if finalize and not lock.exists():
        # 只有本轮严格交接成功后才可创建，禁止读取旧基线时补签或覆盖。
        with lock.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    if _read_json(lock) != manifest:
        raise ValueError("验收记录或证据与定稿不一致，或原始证据清单缺失，请归档后全量重测")
    return manifest["cases"]


def _reuse_candidates(root: Path, spec: dict, version: str, mode="multi-agent") -> dict:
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
        if not all(ok for _, ok in _review_checks(old, prior, sha, stage, mode)):
            raise ValueError("基线评审、验收或证据不完整")
    verified = _check_evidence(folder, previous)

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
                bundle = compile_js_bundle(doc, fingerprint, inline_diagrams=b"// PM_OS_INLINE_DIAGRAMS" in data).encode()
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
            candidates[cid] = dict(case, status="reused", method="browser", actual=row["actual"],
                                   evidence=row["evidence"], reused_from=version,
                                   evidence_sha256=verified[cid])
            if "outcome_rule" in case:
                candidates[cid]["outcome"] = row["outcome"]
    return candidates


def _review_checks(root: Path, spec: Dict[str, Any], sha: str, stage: str, mode="multi-agent") -> List[Tuple[str, bool]]:
    import review_records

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
    if mode != "single-agent":
        checks.extend(review_records.check_members(folder, expected["members"], result))
    if stage == "redteam":
        return checks

    checks.append(("UX 复评通过", result.get("ux_status") == "passed"))
    from outcome_checks import errors, layout_errors, reference_errors, value_errors, operation, text
    for uc in spec.get("use_cases", []):
        if operation(uc) == "quantity" and not text(uc.get("effect_sample")):
            checks.append((str(uc.get("id")) + " 量化用例缺少 effect_sample 输入样例", False))
    checks.extend((issue, False) for issue in value_errors(spec))
    for key, check in (("references", reference_errors), ("layout", layout_errors)):
        if key in expected:
            plan = expected["reference_plan" if key == "references" else "layout_plan"]
            checks.extend((issue, False) for issue in check(result.get(key), plan))
    rows = result.get("cases")
    required = {c["case_id"]: c for c in expected["cases"]}
    if not isinstance(rows, list):
        rows = []
    by_id = {c["case_id"]: c for c in rows if isinstance(c, dict) and isinstance(c.get("case_id"), str)}
    checks.append(("必测清单完整且无重复", bool(required) and len(rows) == len(by_id) == len(expected["cases"]) and set(by_id) == set(required)))
    inherited = {}
    if "baseline_version" in result:
        try:
            inherited = _reuse_candidates(root, spec, result["baseline_version"], mode)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
            checks.append(("增量验收基线不可用，请全量重测", False))
    seen_browser_files = set()
    seen_media_uc: Dict[Path, str] = {}
    count = 0
    for cid, case in required.items():
        row = by_id.get(cid, {})
        evidence = row.get("evidence")
        ev_resolved = (folder / evidence).resolve() if isinstance(evidence, str) and evidence else None
        ev_sfx = Path(evidence).suffix.lower() if isinstance(evidence, str) else ""
        uc_id = str(case.get("uc_id") or cid)
        if not current:
            reason = "版本过期或文件缺失"
        elif row.get("status") == "reused" or "reused_from" in row:
            if row == inherited.get(cid):
                count += 1
                continue
            reason = "复用记录过期或受变更影响，请重测"
        elif isinstance(row.get("outcome"), dict) and row["outcome"].get("level") in ("failed","integration_pending","simulated"):
            reason = "模拟、待联调或失败记录不能记为实测通过"
        elif row.get("status") != "passed":
            reason = row.get("status", "缺少记录")
        elif "outcome_rule" in case and (issues := errors(case["outcome_rule"], row.get("outcome"))):
            reason = "业务结果未通过：" + "、".join(issues)
        elif any(row.get(k) != v for k, v in case.items() if k not in ("status", "actual", "evidence", "outcome")):
            reason = "用例、预期或执行方式不一致"
        elif not case.get("expected") or not isinstance(row.get("actual"), str) or not row["actual"].strip():
            reason = "缺少预期或实际结果"
        elif row["actual"].strip().lower() in {"-", "—", "待测", "未测", "待验收", "未执行", "未验证", "未通过",
                                               "失败", "跳过", "pending", "failed", "skipped", "todo", "tbd"}:
            reason = "实际结果仍是占位或失败状态"
        elif not isinstance(evidence, str) or not _proof_exists(folder, evidence):
            reason = "缺少浏览器证据"
        elif case.get("type") == "browser" and not _browser_proof(root, folder / evidence, case, sha):
            reason = "自动化观测记录与本轮规格、原型或断言不符，请重新运行浏览器测试"
        elif case.get("race") and sorted(r["result"] for r in _read_json(folder / evidence)["race_results"]) != sorted(row["outcome"]["results"]):
            reason = "并发提交结果与浏览器日志不符"
        elif (case.get("type") != "browser" and "outcome_rule" in case
              and not _outcome_log(folder / evidence, row, sha, expected["prototype_sha256"])):
            reason = "高风险分支需要唯一、同版本且与实测结果一致的 JSON 行日志"
        elif (case.get("type") != "browser" and "outcome_rule" not in case and ev_sfx in (".log", ".txt")
              and not _text_proof(folder / evidence, cid, row["actual"])):
            reason = "文字证据需包含对应分支编号和实际结果"
        elif (case.get("type") != "browser" and ev_sfx in (".log", ".txt")
              and (root / "prototype").is_dir()
              and (phantoms := _phantom_selectors_in_text(
                  (folder / evidence).read_text(encoding="utf-8", errors="ignore"),
                  cid,
                  root / "prototype",
              ))):
            reason = f"文字证据引用了原型中不存在的元素（{', '.join(phantoms[:3])}），请基于真实界面重测"
        elif case.get("type") == "browser" and ev_resolved in seen_browser_files:
            reason = "与其他浏览器场景复用同一证据文件"
        elif (case.get("type") != "browser" and ev_sfx not in (".log", ".txt")
              and ev_resolved in seen_media_uc and seen_media_uc[ev_resolved] != uc_id):
            reason = "与其他用例复用同一截图/录屏文件"
        else:
            if case.get("type") == "browser" and ev_resolved is not None:
                seen_browser_files.add(ev_resolved)
            elif ev_sfx not in (".log", ".txt") and ev_resolved is not None:
                seen_media_uc[ev_resolved] = uc_id
            count += 1
            continue
        checks.append((f"{cid}（{reason}）", False))
    checks.append((f"必测分支验收 {count}/{len(required)}", count == len(required)))
    lock = folder / "evidence.lock.json"
    if all(ok for _, ok in checks):
        try:
            if lock.exists() or lock.is_symlink():
                _check_evidence(folder, result)
            else:
                _evidence_manifest(folder, result)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            checks.append((f"验收证据核对失败（{exc}）", False))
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
    mode: str = "multi-agent",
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
        has_tests = contract_ok = False
        if spec and isinstance(cases, list) and cases and (_PRD_SCRIPTS / "spec_to_prd.py").is_file():
            if str(_PRD_SCRIPTS) not in sys.path:
                sys.path.insert(0, str(_PRD_SCRIPTS))
            from spec_to_prd import compile_test_cases, compile_openapi
            api = handoff_dir / "openapi.yaml"
            contract_ok = (_is_safe_regular_file(handoff_dir, api)
                           and api.read_text(encoding="utf-8") == dumps_yaml(compile_openapi(spec, expected_sha)))
            has_tests = tests == compile_test_cases(spec, expected_sha)
        prd_dir = project_root / "docs" / "02-prd"
        checks = [
            ("Spec-IR 规格", bool(spec_path and spec_path.exists())),
            ("HTML PRD", has_html_prd),
            ("OpenAPI 契约", contract_ok),
            ("状态机 Guard", has_guard),
            ("Markdown PRD", any(f.is_file() for f in prd_dir.glob("PRD*.md"))),
            ("同源测试用例", has_tests),
            ("原型入口", (proto_dir / "index.html").is_file() and (proto_dir / "index.html").stat().st_size > 0),
            ("目录洁净", workspace_clean),
            ("同源指纹一致", fingerprint_ok),
        ]

        if spec and spec_path:
            checks.extend(_review_checks(project_root, spec, expected_sha, "redteam", mode))
            checks.extend(_review_checks(project_root, spec, expected_sha, "demo", mode))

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


def build_handoff_markdown_with_status(
    spec: Dict[str, Any], spec_path: Path, project_root: Path, *, lint_report=None, mode: str = "multi-agent"
) -> Tuple[str, List[str]]:
    import review_records

    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    title = meta.get("title", "未命名需求")
    version = meta.get("version", "v1.0")
    today = dt.date.today().isoformat()
    proto_dir = project_root / "prototype"
    is_singlefile = (proto_dir / "index.html").exists() and not (proto_dir / "package.json").exists()

    checks, launch_cmd = _scan_project_checks(project_root, spec_path=spec_path, spec=spec, mode=mode)
    if (_PRD_SCRIPTS / "spec_lint.py").is_file():
        if str(_PRD_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(_PRD_SCRIPTS))
        from spec_lint import lint_spec
        report = lint_report if lint_report is not None else lint_spec(spec_path, proto_dir=proto_dir)
        checks.append(("规格与原型无 P0", not report.p0_count))
    else:
        checks.append(("需要 pm-prd 校验规格与原型", False))
    failed = [name for name, ok in checks if not ok]
    check_line = " ｜ ".join(f"{'✅' if ok else '⚠️ 需关注'} {name}" for name, ok in checks)
    if mode == "single-agent":
        check_line += " ｜ ⏭ 单代理模式跳过独立成员回执，仍核验两份报告、逐条结果及证据"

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
            if isinstance(f, dict) and (
                f.get("precision")
                or (
                    MONEY_FIELD_RE.search(str(f.get("name", "")))
                    and not _QTY_FIELD_RE.search(str(f.get("name", "")))
                )
            )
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

    if mode == "single-agent":
        lines.insert(0, "> 评审模式为 single-agent，未核验独立评审人回执。\n")
    lines.extend(["", "## 评审与问题处理" if mode == "single-agent" else "## 独立评审与问题处理", ""])
    for stage, filename in (("redteam", "review.json"), ("demo", "acceptance.json")):
        folder = _report_dir(project_root, stage)
        if mode == "single-agent":
            lines.append(f"- {folder.name} · 单代理自检 · {filename}")
            continue
        members = _read_json(folder / filename).get("members")
        if not isinstance(members, dict):
            continue
        for reviewer in review_records.required_members(spec, stage):
            item = members.get(reviewer)
            if not isinstance(item, dict):
                continue
            receipt_rel = f"{folder.name}/receipts/{reviewer}.json"
            ref_loc = receipt_rel if (folder / "receipts" / f"{reviewer}.json").is_file() else f"{folder.name}/{filename}#members.{reviewer}"
            lines.append(f"- {reviewer} · {_cell(item.get('summary'))} · {ref_loc}")
            issues = item.get("issues")
            for issue in issues if isinstance(issues, list) else []:
                if isinstance(issue, dict):
                    lines.append("  - " + " ｜ ".join(label + _cell(issue.get(key)) for key, label in (
                        ("id", ""), ("severity", ""), ("summary", ""), ("owner", "负责人 "),
                        ("decision", "决定 "), ("status", "状态 "), ("fix", "处理 "),
                        ("recheck", "复审 "), ("residual", "遗留风险 "), ("approved_by", "风险确认人 "))))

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
            verdicts = {}
            for case in cases:
                cid = case["case_id"]
                status = results.get(cid, {}).get("status")
                level = results.get(cid, {}).get("outcome")
                level = level.get("level") if isinstance(level, dict) else None
                if status == "failed" or level == "failed":
                    verdicts[cid] = "失败"
                elif level in ("simulated", "integration_pending"):
                    verdicts[cid] = "模拟验证" if level == "simulated" else "待联调"
                elif status not in ("passed", "reused"):
                    verdicts[cid] = "待测"
                elif failed:
                    verdicts[cid] = "待核验"
                else:
                    verdicts[cid] = "复用" if status == "reused" else "通过"
            labels = list(verdicts.values())
            if failed:
                summary = (f"交接未完成。记录失败 {labels.count('失败')} 条，待测 {labels.count('待测')} 条，"
                           f"待核验 {labels.count('待核验')} 条，模拟验证 {labels.count('模拟验证')} 条，"
                           f"待联调 {labels.count('待联调')} 条。")
            else:
                summary = f"本轮实测 {labels.count('通过')} 条，历史复用 {labels.count('复用')} 条，未通过 0 条。"
            if any("outcome_rule" in case for case in cases):
                summary += " 原型实测仅覆盖浏览器行为，服务端事务、权限和外部回调须另行联调。"
            lines.insert(len(lines) - 3, summary)
            for case in cases:
                cid = case["case_id"]
                reqs = "、".join(f"{rid} {titles[rid]}" for rid in case["requirement_ids"])
                result = results.get(cid, {})
                verdict = verdicts[cid]
                if verdict == "复用":
                    verdict += " " + str(result["reused_from"])
                values = [reqs or "—", case["uc_id"], case["ui_target"], cid, case.get("scenario", "正常路径"),
                          verdict, result.get("evidence")]
                lines.append("| " + " | ".join(_cell(v) for v in values) + " |")

    return "\n".join(lines) + "\n", failed


def build_handoff_markdown(spec: Dict[str, Any], spec_path: Path, project_root: Path) -> str:
    md, _ = build_handoff_markdown_with_status(spec, spec_path, project_root)
    return md


def _render_quick(card: Path, root: Path) -> None:
    from spec_lint import quick_risk, quick_display

    raw = card.read_text(encoding="utf-8")
    titles = re.findall(r"(?m)^# +(.+)$", raw)
    days = re.findall(r"预计人日[：:]\s*([^｜|\n]*)", raw)
    if (len(days) != 1 or not re.fullmatch(r"\d+(?:\.\d+)?", days[0].strip())
            or not 0 < float(days[0]) <= 3):
        raise ValueError("Quick 需唯一的预计人日，大于 0 且不超过 3")
    if len(titles) != 1 or not quick_display(titles[0].split("·")[-1].strip()):
        raise ValueError("Quick 标题需明确单点展示调整，如“订单页 · 改按钮文案”")
    if re.search(r"<[^!<>\n][^<>\n]*>|待填写|待补充|待确认|TODO|TBD", raw, re.I):
        raise ValueError("Quick 卡仍有未填写内容")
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


def _retire(out: Path) -> None:
    """只归档有本工具标记的正式件，不改动手工文档和草稿。"""
    if not out or not out.is_file() or out.is_symlink():
        return
    data = out.read_bytes()
    # 同号旧构建尚无标记，只识别工具自身固定的标题和来源行。
    header = data[:2048].decode("utf-8", errors="ignore").splitlines()
    legacy = (len(header) >= 3 and header[0].startswith("# ") and "研发与测试交接说明" in header[0]
              and header[2].startswith("> 生成日期：") and
              ("由 `build_handoff.py` 自动编译" in header[2] or "模式：Quick 快闪档" in header[2]))
    if not data.endswith(_FINAL_MARK) and not legacy:
        return
    history = out.parent / "history"
    if history.is_symlink() or not history.resolve().is_relative_to(out.parent.resolve()):
        raise ValueError("交接历史目录不得经过链接")
    history.mkdir(exist_ok=True)
    name = f"{out.stem}-{dt.datetime.now():%Y%m%d-%H%M%S-%f}.md"
    out.rename(history / name)


def _resume(root, spec, source, mode="multi-agent"):
    """根据实际文件推算恢复点，不写入工作区，不授予签核。"""
    from spec_lint import lint_spec

    completed = []

    def result(step, pending):
        return dict(spec_id=spec["meta"]["id"], version=spec["meta"].get("version"),
                    completed=completed, next=step, pending=pending)

    snapshot = root / "docs/02-prd/source.spec.yaml"
    if not snapshot.is_file() or snapshot.read_bytes() != source.read_bytes():
        return result("compile", ["本版本尚未编译或规格已变更"])
    failures = [f["code"] for f in lint_spec(source).findings if f["severity"] == "P0"]
    if failures:
        return result("spec", failures)
    completed.append("spec")
    checks = dict(_scan_project_checks(root, spec_path=source, spec=spec, mode=mode)[0])
    failures = [key for key in ("Markdown PRD", "HTML PRD", "OpenAPI 契约", "同源测试用例", "同源指纹一致")
                if not checks.get(key)]
    if failures:
        return result("compile", failures)
    completed.append("compile")
    for stage in ("redteam", "demo"):
        if stage == "demo":
            if not checks["原型入口"] or not checks["状态机 Guard"]:
                return result("prototype", ["补齐原型及状态机并重编"])
            fails = [f["code"] for f in lint_spec(source, proto_dir=root / "prototype").findings
                     if f["severity"] == "P0"]
            if fails:
                return result("prototype", fails)
            completed.append("prototype")
        failed = [label for label, ok in _review_checks(root, spec, _spec_sha256(source), stage, mode) if not ok]
        if failed:
            return result("ux" if stage == "demo" and any(
                s.startswith(("UX ", "ux-reviewer ")) for s in failed) else stage, failed)
        completed.append(stage)
    doc = root / "docs/06-handoff/研发交接说明.md"
    if not checks["目录洁净"]:
        return result("handoff", ["核对交付目录"])
    if not (root / "docs/05-demo/evidence.lock.json").is_file() or not doc.is_file() or doc.is_symlink():
        return result("handoff", ["待执行严格交接"])
    md, failed = build_handoff_markdown_with_status(spec, source, root, mode=mode)
    # 日期不参与恢复判断，避免隔天重复交付。
    expected = md.encode() + _FINAL_MARK
    if failed or _without_date(doc.read_bytes()) != _without_date(expected):
        return result("handoff", failed or ["正式交接说明需要更新"])
    completed.append("handoff")
    return result("done", [])


def _without_date(data):
    return re.sub(rb"(?m)^> " + "生成日期：".encode() + rb"`\d{4}-\d\d-\d\d`", b"DATE", data, count=1)


_FINAL_MARK = b"\n<!-- pm-os:strict-handoff-371 -->\n"


def main() -> int:
    targets = []
    try:
        status = _run(targets)
    except Exception:
        for target in targets:
            _retire(target)
        raise
    if status:
        for target in targets:
            _retire(target)
    return status


def _run(targets) -> int:
    ap = argparse.ArgumentParser(description="从 Spec IR 或 Quick PRD 自动编译《研发与测试交接说明》")
    ap.add_argument("spec", nargs="?", default="", help="输入 *.spec.yaml 路径（Quick 档可使用 --quick-prd 代替）")
    ap.add_argument("--quick-prd", default="", help="Quick 档一页纸 PRD 路径（无需 *.spec.yaml）")
    ap.add_argument("--template", choices=["redteam", "demo"], help="仅输出当前版本待填的评审或验收 JSON")
    ap.add_argument("-o", "--output", help="输出 Markdown 路径")
    ap.add_argument("--reuse-from", help="生成 Demo 模板时指定同一需求的全量验收版本")
    ap.add_argument("--workspace", help="与编译时相同的项目根目录")
    ap.add_argument("--project-root", help="项目根目录（用于齐套性扫描，默认自动从输出/当前目录推断）")
    ap.add_argument("--audit-demo", action="store_true", help="只读复核验收证据，不签发或撤回交接文件")
    ap.add_argument("--resume", action="store_true", help="只读检查工作区并显示下一步")
    ap.add_argument("--strict", action="store_true", help="严格交接门禁：任一齐套项缺失或目录不洁净则返回退出码 1")
    ap.add_argument("--mode", choices=["multi-agent", "single-agent"], default="multi-agent",
                    help="评审模式：multi-agent（默认，强验多 Subagent 隔离回传）/ single-agent（面向无 Subagent 的轻量 IDE，验全量确定性门禁并显式标注单代理自检）")
    args = ap.parse_args()

    if args.audit_demo and (not args.spec or not (args.project_root or args.workspace)
                            or args.output or args.quick_prd or args.template or args.resume
                            or args.reuse_from or args.strict):
        ap.error("--audit-demo 仅配合 Spec 与 --project-root 或 --workspace 使用")
    if args.resume and (not args.workspace or args.template or args.strict or args.reuse_from):
        ap.error("--resume 仅用于 <spec> --workspace <项目目录>")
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
        if args.resume:
            print(json.dumps(_resume(root, loads_yaml(source.decode("utf-8"), strict=True),
                                     Path(args.spec), args.mode), ensure_ascii=False))
            return 0
        if args.strict:
            targets.append(root / "docs/06-handoff/研发交接说明.md")
        if (root / "docs/02-prd/source.spec.yaml").read_bytes() != source:
            raise ValueError("规格已变更，请先重新编译当前工作区")
        args.project_root = root
        if not args.template and not args.audit_demo:
            filename = "研发交接说明.md" if args.strict else "研发交接草稿.md"
            args.output = root / "docs/06-handoff" / filename
            if args.output.is_symlink():
                raise ValueError("交接文件不得为符号链接")
    if args.audit_demo:
        source = Path(args.spec)
        spec = loads_yaml(source.read_text(encoding="utf-8"), strict=True)
        checks = _review_checks(Path(args.project_root).resolve(), spec, _spec_sha256(source), "demo", args.mode)
        failures = [name for name, ok in checks if not ok]
        print(json.dumps({"stage": "demo", "mode": args.mode, "passed": not failures,
                          "checks": [name for name, ok in checks if ok], "failures": failures},
                         ensure_ascii=False, indent=2))
        return int(bool(failures))
    if bool(args.template) == bool(args.output) or (args.template and (not args.spec or args.strict)):
        ap.error("交接需指定 -o，生成待填记录仅使用 <spec> --template redteam|demo")
    if bool(args.spec) == bool(args.quick_prd):
        ap.error("Spec 与 --quick-prd 不能同时使用")
    if args.output and Path(args.output).is_symlink():
        raise ValueError("交接输出不得为符号链接")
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
        if not targets:
            targets.append(out)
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
                candidates = _reuse_candidates(proj_root, spec, args.reuse_from, args.mode)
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
        md_text, failed = build_handoff_markdown_with_status(
            spec, spec_path, proj_root, lint_report=report if args.strict else None, mode=args.mode)

    else:
        print("❌ 请提供 <feature.spec.yaml> 或使用 --quick-prd <Quick-PRD.md>", file=sys.stderr)
        return 1

    if failed:
        print(f"交接未通过：{'、'.join(failed)}", file=sys.stderr)
        if args.strict:
            return 1
    if args.spec:
        if args.strict:
            folder = _report_dir(proj_root, "demo")
            _check_evidence(folder, _read_json(folder / "acceptance.json"), finalize=True)
        sync_handoff_diagrams(proj_root, out)
    if not args.strict:
        md_text = "> 评审草稿，未执行严格交接。\n\n" + md_text
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(md_text.encode("utf-8") + (_FINAL_MARK if args.strict else b""))
    print(f"已编译研发与测试交接说明: {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, subprocess.CalledProcessError) as exc:
        print(f"交接输入或编译失败：{exc}", file=sys.stderr)
        raise SystemExit(1)
