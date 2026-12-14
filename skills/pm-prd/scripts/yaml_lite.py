#!/usr/bin/env python3
"""
PM-OS 零依赖 YAML 解析与序列化兼容层（仅使用 Python 标准库）
当运行环境已安装 PyYAML 时自动优先使用 yaml.safe_load / safe_dump；
当环境为纯净系统 Python（如 macOS 默认 python3 无 PyYAML）时，自动回退至纯标准库解析器，
保证 pm-os 全套脚本 100% 零第三方依赖运行。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple


def _strip_inline_comment(s: str) -> str:
    in_sq = False
    in_dq = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq and (i == 0 or s[i - 1] != "\\"):
            in_dq = not in_dq
        elif ch == "#" and not in_sq and not in_dq and (i == 0 or s[i - 1].isspace()):
            return s[:i].rstrip()
        i += 1
    return s.rstrip()


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if not s or s in ("null", "Null", "NULL", "~"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        if s.startswith('"'):
            try:
                return json.loads(s)
            except Exception:
                return s[1:-1]
        return s[1:-1].replace("''", "'")
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in _split_flow(inner)]
    if s.startswith("{") and s.endswith("}"):
        inner = s[1:-1].strip()
        if not inner:
            return {}
        obj: Dict[str, Any] = {}
        for part in _split_flow(inner):
            if ":" in part:
                k, v = part.split(":", 1)
                obj[str(_parse_scalar(k))] = _parse_scalar(v)
        return obj
    if re.match(r"^-?\d+$", s):
        try:
            return int(s)
        except Exception:
            return s
    if re.match(r"^-?\d+\.\d+$", s):
        try:
            return float(s)
        except Exception:
            return s
    return s


def _split_flow(s: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    in_sq = False
    in_dq = False
    depth = 0
    for i, ch in enumerate(s):
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq and (i == 0 or s[i - 1] != "\\"):
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
                continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _split_key_val(text: str) -> Optional[Tuple[str, str]]:
    in_sq = False
    in_dq = False
    depth = 0
    for i, ch in enumerate(text):
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq and (i == 0 or text[i - 1] != "\\"):
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth = max(0, depth - 1)
            elif ch == ":" and depth == 0:
                if i + 1 == len(text) or text[i + 1].isspace():
                    k = text[:i].strip()
                    if (k.startswith('"') and k.endswith('"')) or (k.startswith("'") and k.endswith("'")):
                        k = k[1:-1]
                    v = text[i + 1 :].strip()
                    return k, v
    return None


def _tokenize_lines(text: str) -> List[Tuple[int, str, str, int]]:
    tokens: List[Tuple[int, str, str, int]] = []
    for line_no, raw in enumerate(text.splitlines()):
        cleaned = _strip_inline_comment(raw)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        tokens.append((indent, cleaned.strip(), raw, line_no))
    return tokens


def _parse_block_scalar(
    tokens: List[Tuple[int, str, str, int]],
    idx: int,
    base_indent: int,
    style: str,
    raw_lines: List[str],
) -> Tuple[str, int]:
    start_line = (tokens[idx - 1][3] + 1) if idx > 0 else 0
    lines: List[str] = []
    block_indent: Optional[int] = None
    cur = start_line
    while cur < len(raw_lines):
        raw = raw_lines[cur]
        if not raw.strip():
            if block_indent is not None:
                lines.append("")
            cur += 1
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        if ind <= base_indent:
            break
        if block_indent is None:
            block_indent = ind
        lines.append(raw[block_indent:].rstrip())
        cur += 1
    while lines and lines[-1] == "":
        lines.pop()
    while idx < len(tokens) and tokens[idx][3] < cur:
        idx += 1
    sep = "\n" if style.startswith("|") else " "
    return sep.join(lines), idx


def _parse_node(tokens: List[Tuple[int, str, str, int]], idx: int, expected_indent: int, raw_lines: List[str]) -> Tuple[Any, int]:
    if idx >= len(tokens):
        return None, idx
    ind, content, _, _ = tokens[idx]
    if content.startswith("- ") or content == "-":
        return _parse_list(tokens, idx, ind, raw_lines)
    return _parse_dict(tokens, idx, ind, raw_lines)


def _parse_list(tokens: List[Tuple[int, str, str, int]], idx: int, list_indent: int, raw_lines: List[str]) -> Tuple[List[Any], int]:
    arr: List[Any] = []
    while idx < len(tokens):
        ind, content, _, _ = tokens[idx]
        if ind < list_indent:
            break
        if ind > list_indent:
            break
        if not (content.startswith("- ") or content == "-"):
            break
        rest = content[1:].strip() if content != "-" else ""
        if not rest:
            idx += 1
            if idx < len(tokens) and tokens[idx][0] > list_indent:
                val, idx = _parse_node(tokens, idx, tokens[idx][0], raw_lines)
                arr.append(val)
            else:
                arr.append(None)
            continue

        if (rest.startswith("{") and rest.endswith("}")) or (rest.startswith("[") and rest.endswith("]")):
            arr.append(_parse_scalar(rest))
            idx += 1
            continue

        kv = _split_key_val(rest)
        if kv is not None:
            item_indent = list_indent + 2
            k, v = kv
            obj: Dict[str, Any] = {}
            idx += 1
            if v in ("|", "|-", ">", ">-"):
                obj[k], idx = _parse_block_scalar(tokens, idx, list_indent, v, raw_lines)
            elif v == "":
                if idx < len(tokens) and tokens[idx][0] >= item_indent and not (
                    tokens[idx][0] == list_indent and tokens[idx][1].startswith("-")
                ):
                    if tokens[idx][0] > item_indent or tokens[idx][1].startswith("- "):
                        obj[k], idx = _parse_node(tokens, idx, tokens[idx][0], raw_lines)
                    else:
                        obj[k] = None
                else:
                    obj[k] = None
            else:
                obj[k] = _parse_scalar(v)

            if idx < len(tokens) and tokens[idx][0] > list_indent and not (
                tokens[idx][0] == list_indent and tokens[idx][1].startswith("-")
            ):
                more, idx = _parse_dict(tokens, idx, tokens[idx][0], raw_lines)
                obj.update(more)
            arr.append(obj)
        else:
            arr.append(_parse_scalar(rest))
            idx += 1
    return arr, idx


def _parse_dict(tokens: List[Tuple[int, str, str, int]], idx: int, dict_indent: int, raw_lines: List[str]) -> Tuple[Dict[str, Any], int]:
    obj: Dict[str, Any] = {}
    while idx < len(tokens):
        ind, content, _, _ = tokens[idx]
        if ind < dict_indent:
            break
        if ind > dict_indent:
            break
        if content.startswith("- ") or content == "-":
            break
        kv = _split_key_val(content)
        if kv is None:
            idx += 1
            continue
        k, v = kv
        idx += 1
        if v in ("|", "|-", ">", ">-"):
            obj[k], idx = _parse_block_scalar(tokens, idx, dict_indent, v, raw_lines)
        elif v == "":
            if idx < len(tokens) and (
                tokens[idx][0] > dict_indent
                or (tokens[idx][0] == dict_indent and (tokens[idx][1].startswith("- ") or tokens[idx][1] == "-"))
            ):
                obj[k], idx = _parse_node(tokens, idx, tokens[idx][0], raw_lines)
            else:
                obj[k] = None
        else:
            obj[k] = _parse_scalar(v)
    return obj, idx


def loads_yaml(text: str) -> Any:
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text)
    except Exception:
        pass
    raw_lines = text.splitlines()
    tokens = _tokenize_lines(text)
    if not tokens:
        return None
    val, _ = _parse_node(tokens, 0, tokens[0][0], raw_lines)
    return val


def _dump_scalar(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    if s == "" or any(c in s for c in ":#{}[]&*!|>'\"%@`\n") or s.strip() != s or s.lower() in ("true", "false", "null", "~"):
        return json.dumps(s, ensure_ascii=False)
    return s


def _dump_lines(obj: Any, indent: int = 0) -> List[str]:
    pad = " " * indent
    if isinstance(obj, dict):
        if not obj:
            return [f"{pad}{{}}"]
        lines: List[str] = []
        for k, v in obj.items():
            key_s = _dump_scalar(str(k))
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{key_s}:")
                lines.extend(_dump_lines(v, indent + 2))
            elif isinstance(v, list):
                lines.append(f"{pad}{key_s}: []")
            elif isinstance(v, dict):
                lines.append(f"{pad}{key_s}: {{}}")
            else:
                lines.append(f"{pad}{key_s}: {_dump_scalar(v)}")
        return lines
    if isinstance(obj, list):
        if not obj:
            return [f"{pad}[]"]
        lines = []
        for item in obj:
            if isinstance(item, dict) and item:
                sub = _dump_lines(item, indent + 2)
                first = sub[0].lstrip(" ")
                lines.append(f"{pad}- {first}")
                lines.extend(sub[1:])
            elif isinstance(item, list) and item:
                lines.append(f"{pad}-")
                lines.extend(_dump_lines(item, indent + 2))
            else:
                lines.append(f"{pad}- {_dump_scalar(item)}")
        return lines
    return [f"{pad}{_dump_scalar(obj)}"]


def dumps_yaml(obj: Any) -> str:
    try:
        import yaml  # type: ignore
        return yaml.safe_dump(obj, allow_unicode=True, sort_keys=False)
    except Exception:
        return "\n".join(_dump_lines(obj, 0)) + "\n"
