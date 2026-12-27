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

IGNORE_DIRS = {"pm-os-features", ".pm-os-snapshots", "node_modules", ".git", "dist", "build", "__pycache__", "venv", ".venv", ".next"}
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


def _resolve_openapi_schema(
    schema: Any,
    schemas: Dict[str, Any],
    seen: Set[str] | None = None,
) -> Dict[str, Any]:
    """解析本地 $ref 并合并 allOf/oneOf/anyOf 的 properties 与 required（带循环引用防护）。"""
    if not isinstance(schema, dict):
        return {}
    seen = set(seen or set())
    if schema.get("$ref"):
        ref = str(schema.get("$ref"))
        key = ref.rsplit("/", 1)[-1]
        if key in seen:
            return {}
        target = schemas.get(key) if isinstance(schemas, dict) else None
        resolved = _resolve_openapi_schema(target, schemas, seen | {key})
        # 同层兄弟字段也参与合并
        extras = {k: v for k, v in schema.items() if k != "$ref"}
        if extras:
            resolved = _merge_openapi_schema(resolved, _resolve_openapi_schema(extras, schemas, seen | {key}))
        return resolved

    out: Dict[str, Any] = {k: v for k, v in schema.items() if k not in ("allOf", "oneOf", "anyOf")}
    props = dict(out.get("properties") or {}) if isinstance(out.get("properties"), dict) else {}
    req = list(out.get("required") or [])
    merged = {"properties": props, "required": req}
    for comp in ("allOf", "oneOf", "anyOf"):
        for sub in schema.get(comp) or []:
            sub_resolved = _resolve_openapi_schema(sub, schemas, seen)
            merged = _merge_openapi_schema(merged, sub_resolved)
    out["properties"] = merged.get("properties") or {}
    out["required"] = merged.get("required") or []
    for k in ("title", "description", "x-idempotency-key"):
        if not out.get(k) and merged.get(k):
            out[k] = merged[k]
    return out


def _merge_openapi_schema(left: Dict[str, Any], right: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(left or {})
    lprops = dict(merged.get("properties") or {}) if isinstance(merged.get("properties"), dict) else {}
    rprops = dict(right.get("properties") or {}) if isinstance(right.get("properties"), dict) else {}
    lprops.update(rprops)
    req = list(merged.get("required") or [])
    for x in right.get("required") or []:
        if x not in req:
            req.append(x)
    merged["properties"] = lprops
    merged["required"] = req
    for k in ("title", "description", "x-idempotency-key"):
        if not merged.get(k) and right.get(k):
            merged[k] = right[k]
    return merged


def _openapi_field_type(fdef: Dict[str, Any], schemas: Dict[str, Any] | None = None) -> str:
    if schemas and any(k in fdef for k in ("$ref", "allOf", "oneOf", "anyOf")):
        fdef = _resolve_openapi_schema(fdef, schemas) or fdef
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
                resolved_sdef = _resolve_openapi_schema(sdef, schemas)
                props = resolved_sdef.get("properties") or {}
                if not isinstance(props, dict) or not props:
                    continue
                eid = sname if sname.startswith("ENT_") else _pascal_to_ent_id(sname)
                if eid in seen_ents:
                    continue
                seen_ents.add(eid)
                req_set = set(resolved_sdef.get("required") or [])
                fields: List[Dict[str, Any]] = []
                for fname, fdef in props.items():
                    if not isinstance(fdef, dict):
                        continue
                    ftype = _openapi_field_type(fdef, schemas)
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
                    "name": str(resolved_sdef.get("title") or sdef.get("title") or sname),
                    "source": rel_src,
                    "fields": fields,
                }
                if resolved_sdef.get("x-idempotency-key"):
                    ent_obj["idempotency_key"] = str(resolved_sdef["x-idempotency-key"])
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


def _strip_sql_comments(txt: str) -> str:
    """仅剥离 SQL 字符串字面量之外的 -- 行注释与 /* ... */ 块注释，避免注释里的引号或括号截断建表语句。"""
    out: List[str] = []
    in_sq = in_dq = in_bt = False
    i = 0
    n = len(txt)
    while i < n:
        ch = txt[i]
        if in_sq:
            out.append(ch)
            if ch == "'" and i + 1 < n and txt[i + 1] == "'":
                out.append(txt[i + 1])
                i += 2
                continue
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if in_dq:
            out.append(ch)
            if ch == '"' and i + 1 < n and txt[i + 1] == '"':
                out.append(txt[i + 1])
                i += 2
                continue
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if in_bt:
            out.append(ch)
            if ch == "`":
                in_bt = False
            i += 1
            continue
        if ch == "'":
            in_sq = True
            out.append(ch)
            i += 1
            continue
        if ch == '"':
            in_dq = True
            out.append(ch)
            i += 1
            continue
        if ch == "`":
            in_bt = True
            out.append(ch)
            i += 1
            continue
        if ch == "-" and i + 1 < n and txt[i + 1] == "-":
            while i < n and txt[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and txt[i + 1] == "*":
            i += 2
            while i + 1 < n and not (txt[i] == "*" and txt[i + 1] == "/"):
                if txt[i] == "\n":
                    out.append("\n")
                i += 1
            i = min(n, i + 2)
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def extract_sql_entities(root: Path) -> List[Dict[str, Any]]:
    entities: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    header_re = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[`\"']?[A-Za-z0-9_]+[`\"']?\.)?[`\"']?([A-Za-z0-9_]+)[`\"']?\s*\(",
        re.IGNORECASE,
    )
    for fp in _iter_files(root, (".sql", ".py")):
        txt = _strip_sql_comments(fp.read_text(encoding="utf-8", errors="ignore"))
        for tname, body in _extract_balanced_blocks(txt, header_re, "(", ")"):
            eid = f"ENT_{tname.upper()}"
            if eid in seen:
                continue
            seen.add(eid)
            fields: List[Dict[str, Any]] = []
            for raw_item in _split_top_level_commas(body):
                line = " ".join(x.strip() for x in raw_item.splitlines()).strip()
                if not line or line.upper().startswith(("PRIMARY", "FOREIGN", "UNIQUE", "KEY", "INDEX", "CONSTRAINT", "CHECK")):
                    continue
                fm = re.match(r"^[`\"']?([A-Za-z0-9_]+)[`\"']?\s+(.*)$", line)
                if fm:
                    fname, tail = fm.group(1), fm.group(2)
                    constraint_m = re.search(
                        r"\b(?:NOT\s+NULL|NULL|DEFAULT|PRIMARY\s+KEY|UNIQUE|REFERENCES|CHECK|CONSTRAINT|GENERATED|COLLATE|COMMENT|AUTO_INCREMENT|AUTOINCREMENT|ON\s+UPDATE)\b",
                        tail,
                        flags=re.IGNORECASE,
                    )
                    if constraint_m:
                        type_raw = tail[:constraint_m.start()].strip()
                        rest = tail[constraint_m.start():].upper()
                    else:
                        type_raw = tail.strip()
                        rest = ""
                    ftype = re.sub(r"\s+", " ", type_raw.lower()).strip()
                    ftype = re.sub(r"\s*\(\s*", "(", ftype).replace(" )", ")")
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
    # 合并 ALTER TABLE ADD [COLUMN] 增量 migration 字段，避免基线停留在最早 CREATE TABLE
    ent_map = {e["id"]: e for e in entities}
    alter_re = re.compile(
        r"ALTER\s+TABLE\s+(?:[`\"']?[A-Za-z0-9_]+[`\"']?\.)?[`\"']?([A-Za-z0-9_]+)[`\"']?\s+ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?[`\"']?([A-Za-z0-9_]+)[`\"']?\s+([A-Za-z0-9_(),\s]+?)(?=[;,\n]|$)",
        re.IGNORECASE,
    )
    for fp in _iter_files(root, (".sql",)):
        txt = _strip_sql_comments(fp.read_text(encoding="utf-8", errors="ignore"))
        for m in alter_re.finditer(txt):
            tname, col_name, tail = m.group(1), m.group(2), m.group(3)
            if col_name.upper() in ("CONSTRAINT", "INDEX", "KEY", "UNIQUE", "FOREIGN", "PRIMARY", "CHECK"):
                continue
            eid = f"ENT_{tname.upper()}"
            target = ent_map.get(eid)
            if target is None:
                target = {"id": eid, "name": tname, "source": str(fp.relative_to(root)), "fields": []}
                entities.append(target)
                ent_map[eid] = target
            if any(f["name"] == col_name for f in target["fields"]):
                continue
            cm = re.search(r"\b(?:NOT\s+NULL|NULL|DEFAULT|PRIMARY\s+KEY|UNIQUE|REFERENCES|COMMENT)\b", tail, re.I)
            raw_t = (tail[: cm.start()] if cm else tail).strip().lower()
            raw_t = re.sub(r"\s*\(\s*", "(", re.sub(r"\s+", " ", raw_t)).replace(" )", ")")
            target["fields"].append({
                "name": col_name,
                "type": raw_t or "string",
                "required": "NOT NULL" in tail.upper(),
                "unique": "UNIQUE" in tail.upper(),
                "description": f"altered in {fp.relative_to(root)}",
            })
    return entities


def extract_prisma_entities(root: Path) -> List[Dict[str, Any]]:
    entities: List[Dict[str, Any]] = []
    model_re = re.compile(r"model\s+([A-Za-z0-9_]+)\s*\{")
    for fp in _iter_files(root, (".prisma",)):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        clean_txt = "\n".join(_strip_ts_line_comment(ln) for ln in txt.splitlines())
        clean_txt = re.sub(r"/\*[\s\S]*?\*/", "", clean_txt)
        for mname, model_body in _extract_balanced_blocks(clean_txt, model_re, "{", "}"):
            fields: List[Dict[str, Any]] = []
            for raw in model_body.splitlines():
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


def _strip_ts_line_comment(line: str) -> str:
    """仅剥离字符串字面量外的 // 行注释，避免把 https:// 或字面量 URL 截断。"""
    in_sq = in_dq = in_bt = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and (in_sq or in_dq or in_bt):
            i += 2
            continue
        if ch == "'" and not in_dq and not in_bt:
            in_sq = not in_sq
        elif ch == '"' and not in_sq and not in_bt:
            in_dq = not in_dq
        elif ch == "`" and not in_sq and not in_dq:
            in_bt = not in_bt
        elif ch == "/" and i + 1 < len(line) and line[i + 1] == "/" and not (in_sq or in_dq or in_bt):
            return line[:i]
        i += 1
    return line


def _strip_ts_block_comments(txt: str) -> str:
    """剥离字符串外 /* ... */ 块注释，避免 JSDoc 中的引号或花括号破坏接口提取。"""
    out: List[str] = []
    in_sq = in_dq = in_bt = False
    i = 0
    n = len(txt)
    while i < n:
        ch = txt[i]
        if ch == "\\" and (in_sq or in_dq or in_bt) and i + 1 < n:
            out.append(ch)
            out.append(txt[i + 1])
            i += 2
            continue
        if ch == "'" and not in_dq and not in_bt:
            in_sq = not in_sq
        elif ch == '"' and not in_sq and not in_bt:
            in_dq = not in_dq
        elif ch == "`" and not in_sq and not in_dq:
            in_bt = not in_bt
        elif ch == "/" and i + 1 < n and txt[i + 1] == "*" and not (in_sq or in_dq or in_bt):
            i += 2
            while i + 1 < n and not (txt[i] == "*" and txt[i + 1] == "/"):
                if txt[i] == "\n":
                    out.append("\n")
                i += 1
            i = min(n, i + 2)
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_ts_interface_fields(body: str, source: str) -> List[Dict[str, Any]]:
    """解析 TS interface 字段；嵌套对象与 Array<{...}> 按 `parent.child` 扁平化，单行嵌套对象同步展开。"""
    fields: List[Dict[str, Any]] = []
    stack: List[Tuple[str, int]] = []
    depth = 0
    for raw in body.splitlines():
        line = _strip_ts_line_comment(raw).strip()
        if not line or line.startswith(("/*", "*", "*/")):
            continue
        # 支持 `field: {` 以及 `items: Array<{` / `items: { ... }[]`
        nm = re.match(r"^(?:readonly\s+)?([A-Za-z0-9_]+)(\?)?\s*:\s*(?:Array<\s*)?\{(.*)$", line)
        if nm:
            parent_name = nm.group(1)
            parent_req = nm.group(2) != "?"
            rest = nm.group(3)
            open_cnt = line.count("{")
            close_cnt = line.count("}")
            if open_cnt == close_cnt and "}" in rest:
                # 单行嵌套对象：address: { city: string; zip: string };
                inner = rest.rsplit("}", 1)[0]
                prefix = ".".join([*(x[0] for x in stack), parent_name])
                sub_parts = [p.strip() for p in re.split(r"[;,]", inner) if p.strip()]
                matched_sub = False
                for sp in sub_parts:
                    sm = re.match(r"^(?:readonly\s+)?([A-Za-z0-9_]+)(\?)?\s*:\s*(.+)$", sp)
                    if sm:
                        matched_sub = True
                        fields.append(
                            {
                                "name": f"{prefix}.{sm.group(1)}",
                                "type": sm.group(3).strip(),
                                "required": parent_req and (sm.group(2) != "?"),
                                "description": source,
                            }
                        )
                if not matched_sub:
                    fields.append(
                        {
                            "name": prefix,
                            "type": "object",
                            "required": parent_req,
                            "description": source,
                        }
                    )
                continue
            stack.append((parent_name, depth))
            depth += open_cnt - close_cnt
            while stack and depth <= stack[-1][1]:
                stack.pop()
            continue
        fm = re.match(r"^(?:readonly\s+)?([A-Za-z0-9_]+)(\?)?\s*:\s*(.+)$", line)
        if fm and not line.startswith("}"):
            type_str = fm.group(3).strip().rstrip(";,").strip()
            prefix = ".".join(x[0] for x in stack)
            fname = f"{prefix}.{fm.group(1)}" if prefix else fm.group(1)
            fields.append(
                {
                    "name": fname,
                    "type": type_str,
                    "required": fm.group(2) != "?",
                    "description": source,
                }
            )
        depth += line.count("{") - line.count("}")
        while stack and depth <= stack[-1][1]:
            stack.pop()
    return fields


def extract_ts_interfaces(root: Path) -> List[Dict[str, Any]]:
    entities: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    iface_re = re.compile(r"export\s+interface\s+([A-Za-z0-9_]+)(?:\s+extends\s+[A-Za-z0-9_,\s<>]+)?\s*\{")
    for fp in _iter_files(root, (".ts", ".tsx")):
        txt = _strip_ts_block_comments(fp.read_text(encoding="utf-8", errors="ignore"))
        clean_txt = "\n".join(_strip_ts_line_comment(ln) for ln in txt.splitlines())
        for iname, body in _extract_balanced_blocks(clean_txt, iface_re, "{", "}"):
            if iname.endswith("Props") or iname in ("State",):
                continue
            eid = _pascal_to_ent_id(iname)
            if eid in seen:
                continue
            seen.add(eid)
            fields = _parse_ts_interface_fields(body, f"extracted from {fp.relative_to(root)}")
            if fields:
                entities.append({"id": eid, "name": iname, "source": str(fp.relative_to(root)), "fields": fields})
    return entities


def extract_api_routes(root: Path) -> List[Dict[str, Any]]:
    routes: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, str]] = set()

    def _add(method: str, path: str, src: str) -> None:
        key = (method.upper(), path)
        if key not in seen:
            seen.add(key)
            routes.append({"method": method.upper(), "path": path, "source": src})

    py_route_re = re.compile(r"@(?:app|router)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
    django_re = re.compile(r"""\b(?:re_)?path\(\s*["']([^"']+)["']""")
    js_route_re = re.compile(r"(?:app|router)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
    nest_re = re.compile(r"""@(Get|Post|Put|Delete|Patch)\(\s*(?:["']([^"']*)["'])?\s*\)""")
    spring_re = re.compile(r"""@(Get|Post|Put|Delete|Patch|Request)Mapping\(\s*(?:value\s*=\s*|path\s*=\s*)?["']([^"']+)["']""")
    go_re = re.compile(r"""\.(GET|POST|PUT|DELETE|PATCH)\(\s*["']([^"']+)["']""")
    next_export_re = re.compile(r"""export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\b""")

    for fp in _iter_files(root, (".py", ".ts", ".js", ".java", ".kt", ".go")):
        rel = str(fp.relative_to(root)).replace("\\", "/")
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        sfx = fp.suffix.lower()
        if sfx == ".py":
            for m in py_route_re.finditer(txt):
                _add(m.group(1), m.group(2), rel)
            if "urls" in fp.name.lower() or "urlpatterns" in txt:
                for m in django_re.finditer(txt):
                    _add("ANY", "/" + m.group(1).lstrip("/"), rel)
        elif sfx in (".ts", ".js"):
            for m in js_route_re.finditer(txt):
                _add(m.group(1), m.group(2), rel)
            if sfx == ".ts":
                for m in nest_re.finditer(txt):
                    _add(m.group(1), "/" + (m.group(2) or "").lstrip("/"), rel)
            if re.search(r"(?:^|/)app/api/.+/route\.(?:ts|js)$", rel):
                api_path = re.sub(r"^.*?/app(/api/.+)/route\.(?:ts|js)$", r"\1", "/" + rel)
                for m in next_export_re.finditer(txt):
                    _add(m.group(1), api_path, rel)
        elif sfx in (".java", ".kt"):
            for m in spring_re.finditer(txt):
                verb = "ANY" if m.group(1).lower() == "request" else m.group(1)
                _add(verb, m.group(2), rel)
        elif sfx == ".go":
            for m in go_re.finditer(txt):
                _add(m.group(1), m.group(2), rel)
    return routes


def extract_uc_anchors(root: Path) -> Dict[str, List[str]]:
    anchors: Dict[str, List[str]] = {}
    uc_re = re.compile(r"""(?:data-uc|ucId|uc-id)\s*(?:=|:)\s*(?:\{\s*)?["']+(UC-[A-Za-z0-9_-]+)["']+""")
    for fp in _iter_files(root, (".tsx", ".jsx", ".vue", ".ts", ".js", ".html")):
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for uc in uc_re.findall(txt):
            anchors.setdefault(uc, []).append(str(fp.relative_to(root)))
    return {k: sorted(set(v)) for k, v in sorted(anchors.items())}


def _load_existing_spec(project_dir: Path) -> Dict[str, Any]:
    docs = project_dir / "docs" / "02-prd"
    if not docs.is_dir():
        return {}
    candidates = [p for p in docs.glob("*.spec.y*ml") if p.suffix in (".yaml", ".yml")
                  and p.name not in ("baseline.spec.yaml", "baseline.spec.yml")]
    if len(candidates) > 1:
        raise ValueError("存在多份规格，请指定单一需求版本目录后提取基线")
    for fp in candidates:
        try:
            doc = loads_yaml(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(doc, dict):
            return doc
    return {}


def _extract_bundle_spec(project_dir: Path) -> Dict[str, Any]:
    js = project_dir / "prototype" / "spec-bundle.js"
    if not js.is_file():
        return {}
    raw = js.read_text(encoding="utf-8", errors="ignore")
    marker = raw.find("__PM_OS_SPEC__")
    start = raw.find("{", marker if marker >= 0 else 0)
    if start < 0:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw[start:])
        if isinstance(obj, dict):
            return {
                "state_machines": obj.get("stateMachines") or [],
                "page_ledger": [],
                "business_rules": [
                    {"id": f"BR-TS-{i:03d}", "rule": rule, "title": str(rule)[:60]}
                    for i, rule in enumerate(
                        dict.fromkeys(
                            str(r)
                            for spec_page in (obj.get("pageSpecs") or {}).values()
                            if isinstance(spec_page, dict)
                            for r in (spec_page.get("bizRules") or [])
                        ),
                        1,
                    )
                ],
            }
    except Exception:
        return {}


def _extract_ts_generated(project_dir: Path) -> Dict[str, Any]:
    fp = project_dir / "prototype" / "src" / "spec-generated.ts"
    if not fp.is_file():
        return {}
    txt = fp.read_text(encoding="utf-8", errors="ignore")
    page_specs: Dict[str, Any] = {}
    marker = "GENERATED_PAGE_SPECS"
    midx = txt.find(marker)
    if midx >= 0:
        start = txt.find("{", midx)
        if start >= 0:
            try:
                obj, _ = json.JSONDecoder().raw_decode(txt[start:])
                if isinstance(obj, dict):
                    page_specs = obj
            except Exception:
                page_specs = {}
    rules: List[Dict[str, Any]] = []
    for spec_page in page_specs.values():
        if not isinstance(spec_page, dict):
            continue
        for r in spec_page.get("bizRules") or []:
            if str(r).strip():
                rules.append({"rule": str(r), "title": str(r)[:60]})
    dedup_rules: List[Dict[str, Any]] = []
    seen_rules: Set[str] = set()
    for r in rules:
        key = r["rule"]
        if key in seen_rules:
            continue
        seen_rules.add(key)
        dedup_rules.append({"id": f"BR-TS-{len(dedup_rules) + 1:03d}", **r})

    sms: List[Dict[str, Any]] = []
    sm_id_by_name = {
        m.group(2): m.group(1).strip()
        for m in re.finditer(
            r"//\s*PM-OS state-machine id:\s*(.+?)\n\s*export\s+type\s+([A-Za-z0-9_]+)State\b",
            txt,
        )
    }
    for tm in re.finditer(r"export\s+type\s+([A-Za-z0-9_]+)State\s*=\s*([^;]+);", txt):
        name = tm.group(1)
        states = [a or b for a, b in re.findall(r'"([^"]+)"|\'([^\']+)\'', tm.group(2))]
        if not states:
            continue
        trans_block = re.search(
            rf"export\s+const\s+{re.escape(name)}Transitions[^=]*=\s*\{{([\s\S]*?)\}};",
            txt,
        )
        transitions: List[Dict[str, str]] = []
        if trans_block:
            for row in trans_block.group(1).splitlines():
                rm = re.match(r'\s*"([^"]+)"\s*:\s*\[(.*?)\]', row)
                if not rm:
                    continue
                src = rm.group(1)
                for dst in re.findall(r'"([^"]+)"', rm.group(2)):
                    transitions.append({"from": src, "to": dst})
        outgoing = {tr["from"] for tr in transitions}
        incoming = {tr["to"] for tr in transitions}
        terminals = [s for s in states if s not in outgoing]
        initials = [s for s in states if s not in incoming]
        sm_id = sm_id_by_name.get(name) or re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).upper()
        sms.append(
            {
                "id": sm_id,
                "name": name,
                "initial": initials[0] if initials else states[0],
                "terminals": terminals,
                "states": [
                    {
                        "id": s,
                        "label": s,
                        "type": "terminal" if s in terminals else ("initial" if s == (initials[0] if initials else states[0]) else "normal"),
                    }
                    for s in states
                ],
                "transitions": transitions,
            }
        )
    return {"state_machines": sms, "business_rules": dedup_rules}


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
    existing_spec = _load_existing_spec(project_dir)
    bundle_spec = _extract_bundle_spec(project_dir)
    ts_spec = _extract_ts_generated(project_dir)
    restored_sources = [existing_spec, bundle_spec, ts_spec]

    def restored(key: str) -> Any:
        for src in restored_sources:
            value = src.get(key) if isinstance(src, dict) else None
            if value:
                return value
        return []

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
        "roles": restored("roles"),
        "state_machines": restored("state_machines"),
        "events": restored("events"),
        "decision_matrices": restored("decision_matrices"),
        "business_rules": restored("business_rules"),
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

    if (proj / "pm-os-features").is_dir():
        print("请指定 pm-os-features/<规格ID>/<版本> 目录提取基线", file=sys.stderr)
        return 1
    try:
        baseline = extract_baseline(proj)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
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
