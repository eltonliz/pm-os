#!/usr/bin/env python3
"""
PM-OS Brownfield Engine — 存量代码库基线提取器（支持 OpenAPI 3.x / Swagger 2.0 + SQL + Prisma + TS + API 路由）
从真实工程目录中自动提取 OpenAPI/Swagger 契约、SQL DDL、Prisma Schema、TypeScript Interface、
FastAPI/Express 路由及前端 data-uc 锚点，生成结构化 baseline.spec.yaml，供 spec_diff.py 做精确影响面分析。

用法：
  python3 scripts/baseline_extract.py <project_dir> -o docs/00-discover/baseline.spec.yaml
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

_SELF_DIR = Path(__file__).resolve().parent
if (_SELF_DIR / "yaml_lite.py").exists():
    sys.path.insert(0, str(_SELF_DIR))
else:
    sys.path.insert(0, str(_SELF_DIR.parent.parent / "pm-prd" / "scripts"))
from yaml_lite import dumps_yaml, loads_yaml

IGNORE_DIRS = {"node_modules", ".git", "dist", "build", "__pycache__", "venv", ".venv", ".next"}
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def _iter_files(root: Path, suffixes: tuple[str, ...]) -> List[Path]:
    out: List[Path] = []
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        try:
            rel_parts = p.relative_to(root).parts
        except ValueError:
            continue
        if any(part in IGNORE_DIRS for part in rel_parts):
            continue
        if p.suffix.lower() in suffixes or (".prisma" in suffixes and p.name == "schema.prisma"):
            out.append(p)
    return out


def _pascal_to_ent_id(name: str) -> str:
    if name.startswith("ENT_"):
        return name.upper()
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).upper()
    if snake.startswith("ENT_"):
        return snake
    return f"ENT_{snake}"


def _openapi_field_type(fdef: Dict[str, Any]) -> str:
    fmt = str(fdef.get("format") or "").lower()
    tp = str(fdef.get("type") or "string").lower()
    if tp == "integer":
        if fmt == "int64":
            return "bigint"
        if fmt == "int32":
            return "int"
        return "int"
    return fmt or tp or "string"


def extract_openapi(root: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """原生解析 OpenAPI 3.x / Swagger 2.0 导出文件，跨 Java/Go/Node/Python 精准提取实体与接口。"""
    entities: List[Dict[str, Any]] = []
    routes: List[Dict[str, Any]] = []
    seen_ents: Set[str] = set()

    for fp in _iter_files(root, (".yaml", ".yml", ".json")):
        low = fp.name.lower()
        if not any(k in low for k in ("openapi", "swagger", "api-doc", "apidoc")):
            continue
        try:
            raw = fp.read_text(encoding="utf-8", errors="ignore")
            doc = json.loads(raw) if fp.suffix.lower() == ".json" else loads_yaml(raw)
        except Exception:
            continue
        if not isinstance(doc, dict) or ("openapi" not in doc and "swagger" not in doc):
            continue

        rel_src = str(fp.relative_to(root))
        schemas = (doc.get("components") or {}).get("schemas") or doc.get("definitions") or {}
        if isinstance(schemas, dict):
            for sname, sdef in schemas.items():
                if not isinstance(sdef, dict):
                    continue
                props = sdef.get("properties") or {}
                if not isinstance(props, dict) or not props:
                    continue
                eid = sname if sname.startswith("ENT_") else _pascal_to_ent_id(sname)
                if eid in seen_ents:
                    continue
                seen_ents.add(eid)
                req_set = set(sdef.get("required") or [])
                fields: List[Dict[str, Any]] = []
                for fname, fdef in props.items():
                    if not isinstance(fdef, dict):
                        continue
                    ftype = _openapi_field_type(fdef)
                    fld: Dict[str, Any] = {
                        "name": fname,
                        "type": ftype,
                        "required": fname in req_set,
                        "description": str(fdef.get("description") or f"extracted from {rel_src}"),
                    }
                    if fdef.get("x-precision"):
                        fld["precision"] = str(fdef["x-precision"])
                    fields.append(fld)
                ent_obj: Dict[str, Any] = {
                    "id": eid,
                    "name": str(sdef.get("title") or sname),
                    "source": rel_src,
                    "fields": fields,
                }
                if sdef.get("x-idempotency-key"):
                    ent_obj["idempotency_key"] = str(sdef["x-idempotency-key"])
                entities.append(ent_obj)

        paths = doc.get("paths") or {}
        if isinstance(paths, dict):
            for path_str, ops in paths.items():
                if not isinstance(ops, dict):
                    continue
                for method, op_def in ops.items():
                    if method.lower() not in HTTP_METHODS or not isinstance(op_def, dict):
                        continue
                    routes.append(
                        {
                            "method": method.upper(),
                            "path": str(path_str),
                            "summary": str(op_def.get("summary") or op_def.get("operationId") or ""),
                            "source": rel_src,
                        }
                    )

    return entities, routes


def _extract_balanced_blocks(text: str, header_re: re.Pattern[str], open_ch: str = "(", close_ch: str = ")") -> List[Tuple[str, str]]:
    """使用括号深度扫描准确提取 CREATE TABLE(...) 或 interface {...} 块，不被内部括号截断。"""
    results: List[Tuple[str, str]] = []
    for m in header_re.finditer(text):
        name = m.group(1)
        start = m.end() - 1
        depth = 0
        in_sq = False
        in_dq = False
        i = start
        end = -1
        while i < len(text):
            ch = text[i]
            if ch == "'" and not in_dq and (i == 0 or text[i - 1] != "\\"):
                in_sq = not in_sq
            elif ch == '"' and not in_sq and (i == 0 or text[i - 1] != "\\"):
                in_dq = not in_dq
            elif not in_sq and not in_dq:
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            i += 1
        if end > start:
            results.append((name, text[start + 1 : end]))
    return results


def _split_top_level_commas(body: str) -> List[str]:
    """按顶层逗号切分 SQL 字段定义，忽略 DECIMAL(12,2) 等括号内逗号。"""
    items: List[str] = []
    buf: List[str] = []
    depth = 0
    in_sq = False
    in_dq = False
    for ch in body:
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth = max(0, depth - 1)
            elif ch == "," and depth == 0:
                items.append("".join(buf).strip())
                buf = []
                continue
        buf.append(ch)
    if buf:
        items.append("".join(buf).strip())
    return [x for x in items if x]


def extract_sql_entities(root: Path) -> List[Dict[str, Any]]:
    entities: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    header_re = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[`\"']?[A-Za-z0-9_]+[`\"']?\.)?[`\"']?([A-Za-z0-9_]+)[`\"']?\s*\(",
        re.IGNORECASE,
    )
    for fp in _iter_files(root, (".sql", ".py")):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for tname, body in _extract_balanced_blocks(txt, header_re, "(", ")"):
            eid = f"ENT_{tname.upper()}"
            if eid in seen:
                continue
            seen.add(eid)
            fields: List[Dict[str, Any]] = []
            for raw_item in _split_top_level_commas(body):
                # 去掉单行注释
                clean_lines = [ln for ln in raw_item.splitlines() if not ln.strip().startswith("--")]
                line = " ".join(x.strip() for x in clean_lines).strip()
                if not line or line.upper().startswith(("PRIMARY", "FOREIGN", "UNIQUE", "KEY", "INDEX", "CONSTRAINT", "CHECK")):
                    continue
                fm = re.match(r"^[`\"']?([A-Za-z0-9_]+)[`\"']?\s+([A-Za-z0-9_]+(?:\s*\([^)]*\))?)(.*)$", line)
                if fm:
                    fname, ftype, rest = fm.group(1), re.sub(r"\s+", "", fm.group(2).lower()), fm.group(3).upper()
                    fields.append(
                        {
                            "name": fname,
                            "type": ftype,
                            "required": "NOT NULL" in rest or "PRIMARY KEY" in rest,
                            "unique": "UNIQUE" in rest or "PRIMARY KEY" in rest,
                            "description": f"extracted from {fp.relative_to(root)}",
                        }
                    )
            if fields:
                entities.append({"id": eid, "name": tname, "source": str(fp.relative_to(root)), "fields": fields})
    return entities


def extract_prisma_entities(root: Path) -> List[Dict[str, Any]]:
    entities: List[Dict[str, Any]] = []
    model_re = re.compile(r"model\s+([A-Za-z0-9_]+)\s*\{([^}]+)\}", re.DOTALL)
    for fp in _iter_files(root, (".prisma",)):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for m in model_re.finditer(txt):
            mname = m.group(1)
            fields: List[Dict[str, Any]] = []
            for raw in m.group(2).splitlines():
                line = raw.strip()
                if not line or line.startswith(("//", "@@")):
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    fname, ftype = parts[0], parts[1]
                    fields.append(
                        {
                            "name": fname,
                            "type": ftype.rstrip("?"),
                            "required": not ftype.endswith("?"),
                            "unique": "@id" in line or "@unique" in line,
                            "description": f"extracted from {fp.relative_to(root)}",
                        }
                    )
            if fields:
                entities.append({"id": _pascal_to_ent_id(mname), "name": mname, "source": str(fp.relative_to(root)), "fields": fields})
    return entities


def extract_ts_interfaces(root: Path) -> List[Dict[str, Any]]:
    entities: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    iface_re = re.compile(r"export\s+interface\s+([A-Za-z0-9_]+)(?:\s+extends\s+[A-Za-z0-9_,\s<>]+)?\s*\{")
    for fp in _iter_files(root, (".ts", ".tsx")):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for iname, body in _extract_balanced_blocks(txt, iface_re, "{", "}"):
            if iname.endswith("Props") or iname in ("State",):
                continue
            eid = _pascal_to_ent_id(iname)
            if eid in seen:
                continue
            seen.add(eid)
            fields: List[Dict[str, Any]] = []
            for raw in body.splitlines():
                line = re.sub(r"//.*$", "", raw).strip().rstrip(";,")
                if not line or line.startswith(("/*", "*")):
                    continue
                fm = re.match(r"^(?:readonly\s+)?([A-Za-z0-9_]+)(\?)?\s*:\s*(.+)$", line)
                if fm:
                    fields.append(
                        {
                            "name": fm.group(1),
                            "type": fm.group(3).strip(),
                            "required": fm.group(2) != "?",
                            "description": f"extracted from {fp.relative_to(root)}",
                        }
                    )
            if fields:
                entities.append({"id": eid, "name": iname, "source": str(fp.relative_to(root)), "fields": fields})
    return entities


def extract_api_routes(root: Path) -> List[Dict[str, Any]]:
    routes: List[Dict[str, Any]] = []
    py_route_re = re.compile(r"@(?:app|router)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
    js_route_re = re.compile(r"(?:app|router)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
    for fp in _iter_files(root, (".py", ".ts", ".js")):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        pat = py_route_re if fp.suffix.lower() == ".py" else js_route_re
        for m in pat.finditer(txt):
            routes.append(
                {
                    "method": m.group(1).upper(),
                    "path": m.group(2),
                    "source": str(fp.relative_to(root)),
                }
            )
    return routes


def extract_uc_anchors(root: Path) -> Dict[str, List[str]]:
    anchors: Dict[str, List[str]] = {}
    uc_re = re.compile(r"""(?:data-uc|ucId|uc-id)\s*(?:=|:)\s*(?:\{\s*)?["']+(UC-[A-Za-z0-9_-]+)["']+""")
    for fp in _iter_files(root, (".tsx", ".jsx", ".vue", ".ts", ".js", ".html")):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for uc in uc_re.findall(txt):
            anchors.setdefault(uc, []).append(str(fp.relative_to(root)))
    return {k: sorted(set(v)) for k, v in sorted(anchors.items())}


def extract_baseline(project_dir: Path) -> Dict[str, Any]:
    oa_entities, oa_routes = extract_openapi(project_dir)
    entities = list(oa_entities)
    existing_ids = {e["id"] for e in entities}
    for e in extract_sql_entities(project_dir) + extract_prisma_entities(project_dir) + extract_ts_interfaces(project_dir):
        if e["id"] not in existing_ids:
            entities.append(e)
            existing_ids.add(e["id"])

    routes = list(oa_routes)
    seen_routes = {(r["method"], r["path"]) for r in routes}
    for r in extract_api_routes(project_dir):
        if (r["method"], r["path"]) not in seen_routes:
            routes.append(r)
            seen_routes.add((r["method"], r["path"]))

    uc_anchors = extract_uc_anchors(project_dir)
    use_cases = [
        {
            "id": uc_id,
            "title": f"存量用例 {uc_id}",
            "priority": "P1",
            "ui_target": ", ".join(files),
        }
        for uc_id, files in uc_anchors.items()
    ]

    return {
        "meta": {
            "id": f"BASELINE-{project_dir.name.upper()}",
            "title": f"{project_dir.name} 存量系统基线",
            "version": "v0.0-baseline",
            "tier": "standard",
            "extracted_at": dt.datetime.now().isoformat(timespec="seconds"),
            "source_root": str(project_dir),
        },
        "entities": entities,
        "api_endpoints": routes,
        "state_machines": [],
        "events": [],
        "decision_matrices": [],
        "business_rules": [],
        "use_cases": use_cases,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="扫描存量代码库（含 OpenAPI/Swagger/SQL/Prisma/TS），提取结构化 baseline.spec.yaml")
    ap.add_argument("project_dir", help="待扫描的存量项目目录")
    ap.add_argument("-o", "--output", required=True, help="输出 baseline.spec.yaml 路径")
    args = ap.parse_args()

    proj = Path(args.project_dir).resolve()
    if not proj.exists() or not proj.is_dir():
        print(f"❌ 项目目录不存在: {proj}", file=sys.stderr)
        return 1

    baseline = extract_baseline(proj)
    out = Path(args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_yaml(baseline), encoding="utf-8")
    print(
        f"✅ 已提取存量基线: {out} "
        f"({len(baseline['entities'])} 实体 / {len(baseline['api_endpoints'])} 接口 / {len(baseline['use_cases'])} UC 锚点)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
