#!/usr/bin/env python3
"""
PM-OS 零依赖 YAML 解析与序列化兼容层（仅使用 Python 标准库）
统一使用内置的 PM-OS YAML 子集，避免宿主是否安装 PyYAML 改变类型、缩进和契约内容。
不支持锚点、别名等完整 YAML 特性。交付规格应使用仓库模板支持的语法。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

_BLOCK_STYLES = ("|", "|-", "|+", ">", ">-", ">+")
_INT_RE = re.compile(r"^-?(?:0|[1-9]\d*)$")
_FLOAT_RE = re.compile(r"^-?(?:\d+\.\d+|\d+(?:\.\d+)?[eE][+-]?\d+)$")


def _unescape_yaml_dq(s: str) -> str:
    """解码双引号 YAML 字符串（支持 JSON 转义 + 合法 YAML 转义 \\' 与 \\/）。"""
    try:
        return str(json.loads(s))
    except Exception:
        pass
    inner = s[1:-1]
    out: List[str] = []
    i = 0
    mapping = {
        "n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "'": "'",
        "/": "/", "0": "\0", "a": "\a", "b": "\b", "f": "\f", "v": "\v",
    }
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" and i + 1 < len(inner):
            nxt = inner[i + 1]
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
                continue
            if nxt == "u" and i + 5 < len(inner):
                hex_part = inner[i + 2 : i + 6]
                try:
                    out.append(chr(int(hex_part, 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
        out.append(ch)
        i += 1
    return "".join(out)


def _is_escaped(s: str, idx: int) -> bool:
    """判断 s[idx] 前方是否存在奇数个连续反斜杠。"""
    bs = 0
    j = idx - 1
    while j >= 0 and s[j] == "\\":
        bs += 1
        j -= 1
    return (bs % 2) == 1


def _can_open_sq(s: str, idx: int) -> bool:
    if idx == 0:
        return True
    prev = s[idx - 1]
    return prev.isspace() or prev in (":", ",", "[", "{", "-")


def _strip_inline_comment(s: str) -> str:
    if "#" not in s:
        return s.rstrip()
    in_sq = False
    in_dq = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'" and not in_dq:
            if not in_sq:
                if _can_open_sq(s, i):
                    in_sq = True
            else:
                if i + 1 < len(s) and s[i + 1] == "'":
                    i += 2
                    continue
                in_sq = False
        elif ch == '"' and not in_sq and not _is_escaped(s, i):
            in_dq = not in_dq
        elif ch == "#" and not in_sq and not in_dq and (i == 0 or s[i - 1].isspace()):
            return s[:i].rstrip()
        i += 1
    return s.rstrip()


def _find_matching_quote(s: str) -> bool:
    """检查首尾引号是否真正包裹了整个标量，而非 `'a' or 'b'`。"""
    if len(s) < 2:
        return False
    quote = s[0]
    if quote not in ('"', "'") or s[-1] != quote:
        return False
    if quote == "'" and "''" not in s[1:-1]:
        return s.find("'", 1) == len(s) - 1
    if quote == '"' and "\\" not in s[1:-1]:
        return s.find('"', 1) == len(s) - 1
    i = 1
    while i < len(s):
        if s[i] == quote:
            if quote == "'" and i + 1 < len(s) and s[i + 1] == "'":
                i += 2
                continue
            if quote == '"' and _is_escaped(s, i):
                i += 1
                continue
            return i == len(s) - 1
        i += 1
    return False


def _is_single_flow_collection(s: str) -> bool:
    """仅当整个标量恰好是一个流式 []/{ } 时才为 True，避免误伤 `[1] + [2]`。"""
    s = s.strip()
    if len(s) < 2 or s[0] not in "[{":
        return False
    stack: List[str] = []
    pairs = {"[": "]", "{": "}"}
    in_sq = False
    in_dq = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'" and not in_dq:
            if not in_sq:
                if _can_open_sq(s, i):
                    in_sq = True
            else:
                if i + 1 < len(s) and s[i + 1] == "'":
                    i += 2
                    continue
                in_sq = False
        elif ch == '"' and not in_sq and not _is_escaped(s, i):
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch in "[{":
                stack.append(pairs[ch])
            elif ch in "]}":
                if not stack or stack[-1] != ch:
                    return False
                stack.pop()
                if not stack:
                    return i == len(s) - 1
        i += 1
    return False


def _parse_scalar(raw: str) -> Any:
    s = raw.strip()
    if not s or s in ("null", "Null", "NULL", "~"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if _find_matching_quote(s):
        if s.startswith('"'):
            return _unescape_yaml_dq(s)
        return s[1:-1].replace("''", "'")
    if s.startswith("[") and _is_single_flow_collection(s):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in _split_flow(inner)]
    if s.startswith("{") and _is_single_flow_collection(s):
        inner = s[1:-1].strip()
        if not inner:
            return {}
        obj: Dict[str, Any] = {}
        for part in _split_flow(inner):
            kv = _split_key_val(part, allow_compact_colon=True)
            if kv is not None:
                k, v = kv
                obj[k] = _parse_scalar(v)
        return obj
    if s[0] in "-0123456789":
        if _INT_RE.match(s):
            try:
                return int(s)
            except Exception:
                return s
        if _FLOAT_RE.match(s):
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
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'" and not in_dq:
            if not in_sq:
                if _can_open_sq(s, i):
                    in_sq = True
            else:
                if i + 1 < len(s) and s[i + 1] == "'":
                    buf.append("''")
                    i += 2
                    continue
                in_sq = False
        elif ch == '"' and not in_sq and not _is_escaped(s, i):
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth = max(0, depth - 1)
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _split_key_val(text: str, allow_compact_colon: bool = False) -> Optional[Tuple[str, str]]:
    colon = text.find(":")
    if colon < 0:
        return None
    if colon > 0 and not any(c in text[:colon] for c in "'\"[{"):
        if allow_compact_colon or colon + 1 == len(text) or text[colon + 1].isspace():
            return text[:colon].strip(), text[colon + 1 :].strip()
    in_sq = False
    in_dq = False
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'" and not in_dq:
            if not in_sq:
                if _can_open_sq(text, i):
                    in_sq = True
            else:
                if i + 1 < len(text) and text[i + 1] == "'":
                    i += 2
                    continue
                in_sq = False
        elif ch == '"' and not in_sq and not _is_escaped(text, i):
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth = max(0, depth - 1)
            elif ch == ":" and depth == 0:
                if allow_compact_colon or i + 1 == len(text) or text[i + 1].isspace():
                    k = text[:i].strip()
                    if _find_matching_quote(k):
                        if k.startswith('"'):
                            k = _unescape_yaml_dq(k)
                        else:
                            k = k[1:-1].replace("''", "'")
                    v = text[i + 1 :].strip()
                    return k, v
        i += 1
    return None


def _tokenize_lines(text: str) -> List[Tuple[int, str, str, int]]:
    text = text.lstrip("\ufeff")
    tokens: List[Tuple[int, str, str, int]] = []
    for line_no, raw in enumerate(text.splitlines()):
        cleaned = _strip_inline_comment(raw)
        stripped = cleaned.strip()
        if not stripped:
            continue
        if stripped in ("---", "..."):
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        tokens.append((indent, stripped, raw, line_no))
    return tokens


def _collect_flow_multiline(tokens: List[Tuple[int, str, str, int]], idx: int, initial_val: str) -> Tuple[str, int]:
    """合并未闭合的流式 [] / {} 多行集合，防止 strict=False 静默截断后续内容。"""
    def _balance(buf: str) -> int:
        depth = 0
        in_sq = False
        in_dq = False
        i = 0
        while i < len(buf):
            ch = buf[i]
            if ch == "'" and not in_dq:
                if not in_sq and _can_open_sq(buf, i):
                    in_sq = True
                elif in_sq:
                    if i + 1 < len(buf) and buf[i + 1] == "'":
                        i += 2
                        continue
                    in_sq = False
            elif ch == '"' and not in_sq and not _is_escaped(buf, i):
                in_dq = not in_dq
            elif not in_sq and not in_dq:
                if ch in "[{":
                    depth += 1
                elif ch in "]}":
                    depth -= 1
            i += 1
        return depth

    s = initial_val.strip()
    if not s or s[0] not in "[{":
        return initial_val, idx
    bal = _balance(s)
    if bal <= 0:
        return initial_val, idx
    parts = [s]
    cur = idx
    while cur < len(tokens) and bal > 0:
        chunk = tokens[cur][1].strip()
        parts.append(chunk)
        bal = _balance(" ".join(parts))
        cur += 1
    return " ".join(parts), cur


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
        # 后续行缩进小于首行时不能按 block_indent 截掉正文；仅吃掉公共缩进部分。
        cut = min(block_indent, ind)
        lines.append(raw[cut:].rstrip())
        cur += 1
    if not style.endswith("+"):
        while lines and lines[-1] == "":
            lines.pop()
    while idx < len(tokens) and tokens[idx][3] < cur:
        idx += 1
    if style.startswith("|"):
        out = "\n".join(lines)
    else:
        pieces: List[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if line == "":
                blanks = 0
                while i < len(lines) and lines[i] == "":
                    blanks += 1
                    i += 1
                if pieces:
                    pieces.append("\n" * blanks)
                continue
            if pieces and not pieces[-1].endswith("\n"):
                pieces.append(" ")
            pieces.append(line)
            i += 1
        out = "".join(pieces)
    if style.endswith("+") and lines:
        out += "\n"
    return out, idx


def _parse_node(tokens: List[Tuple[int, str, str, int]], idx: int, raw_lines: List[str], strict: bool = False) -> Tuple[Any, int]:
    if idx >= len(tokens):
        return None, idx
    ind, content, _, _ = tokens[idx]
    if content.startswith("- ") or content == "-":
        return _parse_list(tokens, idx, ind, raw_lines, strict=strict)
    return _parse_dict(tokens, idx, ind, raw_lines, strict=strict)


def _check_scalar_quotes_strict(raw_val: str, line_no: int) -> None:
    s = raw_val.strip()
    if not s:
        return
    if s[0] in ('"', "'") and not _find_matching_quote(s):
        raise ValueError(f"第 {line_no + 1} 行存在未闭合引号: {s}")
    if (s.startswith("[") and not s.endswith("]")) or (s.startswith("{") and not s.endswith("}")):
        raise ValueError(f"第 {line_no + 1} 行存在未闭合流式括号: {s}")


def _parse_list(
    tokens: List[Tuple[int, str, str, int]],
    idx: int,
    list_indent: int,
    raw_lines: List[str],
    strict: bool = False,
) -> Tuple[List[Any], int]:
    arr: List[Any] = []
    while idx < len(tokens):
        ind, content, raw, line_no = tokens[idx]
        if ind != list_indent:
            break
        if not (content.startswith("- ") or content == "-"):
            break
        rest = content[1:].strip() if content != "-" else ""
        if not rest:
            idx += 1
            if idx < len(tokens) and tokens[idx][0] > list_indent:
                val, idx = _parse_node(tokens, idx, raw_lines, strict=strict)
                arr.append(val)
            else:
                arr.append(None)
            continue

        if rest in _BLOCK_STYLES:
            idx += 1
            val, idx = _parse_block_scalar(tokens, idx, list_indent, rest, raw_lines)
            arr.append(val)
            continue

        if rest.startswith("- ") or rest == "-":
            dash_pos = len(raw) - len(raw.lstrip(" "))
            after_dash = raw[dash_pos + 1 :]
            nested_indent = dash_pos + 1 + (len(after_dash) - len(after_dash.lstrip(" ")))
            nested_tok = (nested_indent, rest, " " * nested_indent + rest, line_no)
            patched = tokens[:idx] + [nested_tok] + tokens[idx + 1 :]
            val, next_idx = _parse_list(patched, idx, nested_indent, raw_lines, strict=strict)
            arr.append(val)
            idx = next_idx
            continue

        if rest.startswith("[") or rest.startswith("{"):
            merged, merged_idx = _collect_flow_multiline(tokens, idx + 1, rest)
            if _is_single_flow_collection(merged):
                arr.append(_parse_scalar(merged))
                idx = merged_idx
                continue

        kv = _split_key_val(rest)
        if kv is not None:
            dash_pos = len(raw) - len(raw.lstrip(" "))
            after_dash = raw[dash_pos + 1 :]
            item_indent = dash_pos + 1 + (len(after_dash) - len(after_dash.lstrip(" ")))
            k, v = kv
            obj: Dict[str, Any] = {}
            idx += 1
            if v in _BLOCK_STYLES:
                obj[k], idx = _parse_block_scalar(tokens, idx, item_indent, v, raw_lines)
            elif v == "":
                if idx < len(tokens) and tokens[idx][0] >= item_indent:
                    if tokens[idx][0] > item_indent or tokens[idx][1].startswith("- ") or tokens[idx][1] == "-":
                        obj[k], idx = _parse_node(tokens, idx, raw_lines, strict=strict)
                    else:
                        obj[k] = None
                else:
                    obj[k] = None
            else:
                v, idx = _collect_flow_multiline(tokens, idx, v)
                if strict:
                    _check_scalar_quotes_strict(v, line_no)
                obj[k] = _parse_scalar(v)

            if idx < len(tokens) and tokens[idx][0] == item_indent:
                more, idx = _parse_dict(tokens, idx, tokens[idx][0], raw_lines, strict=strict)
                if strict:
                    for mk in more:
                        if mk in obj:
                            raise ValueError(f"第 {line_no + 1} 行列表对象存在重复键 '{mk}'")
                obj.update(more)
            elif strict and idx < len(tokens) and tokens[idx][0] > list_indent:
                raise ValueError(f"第 {tokens[idx][3] + 1} 行列表对象存在错误过缩进键 '{tokens[idx][1]}'")
            arr.append(obj)
        else:
            if strict:
                _check_scalar_quotes_strict(rest, line_no)
            arr.append(_parse_scalar(rest))
            idx += 1
    return arr, idx


def _parse_dict(
    tokens: List[Tuple[int, str, str, int]],
    idx: int,
    dict_indent: int,
    raw_lines: List[str],
    strict: bool = False,
) -> Tuple[Dict[str, Any], int]:
    obj: Dict[str, Any] = {}
    while idx < len(tokens):
        ind, content, _, line_no = tokens[idx]
        if ind != dict_indent:
            break
        if content.startswith("- ") or content == "-":
            break
        kv = _split_key_val(content)
        if kv is None:
            if strict:
                raise ValueError(f"第 {line_no + 1} 行语法错误，期望 'key: value' 格式: {content}")
            idx += 1
            continue
        k, v = kv
        if strict and k in obj:
            raise ValueError(f"第 {line_no + 1} 行存在重复键 '{k}'")
        idx += 1
        if v in _BLOCK_STYLES:
            obj[k], idx = _parse_block_scalar(tokens, idx, dict_indent, v, raw_lines)
        elif v == "":
            if idx < len(tokens) and (
                tokens[idx][0] > dict_indent
                or (tokens[idx][0] == dict_indent and (tokens[idx][1].startswith("- ") or tokens[idx][1] == "-"))
            ):
                obj[k], idx = _parse_node(tokens, idx, raw_lines, strict=strict)
            else:
                obj[k] = None
        else:
            v, idx = _collect_flow_multiline(tokens, idx, v)
            if not (v.startswith("[") or v.startswith("{")) and idx < len(tokens) and tokens[idx][0] > dict_indent:
                if not strict:
                    parts = [v]
                    while idx < len(tokens) and tokens[idx][0] > dict_indent and _split_key_val(tokens[idx][1]) is None and not tokens[idx][1].startswith("- "):
                        parts.append(tokens[idx][1].strip())
                        idx += 1
                    v = " ".join(parts)
            if strict:
                _check_scalar_quotes_strict(v, line_no)
            obj[k] = _parse_scalar(v)
    return obj, idx


def _validate_strict_tabs_and_dups(text: str) -> None:
    for line_no, raw in enumerate(text.splitlines()):
        stripped = raw.lstrip(" ")
        if stripped.startswith("\t"):
            raise ValueError(f"第 {line_no + 1} 行缩进包含 Tab，请使用空格")


def loads_yaml(text: str, strict: bool = False) -> Any:
    text = text.lstrip("\ufeff")
    if strict:
        _validate_strict_tabs_and_dups(text)

    raw_lines = text.splitlines()
    tokens = _tokenize_lines(text)
    if not tokens:
        return None
    val, next_idx = _parse_node(tokens, 0, raw_lines, strict=strict)
    if strict and next_idx < len(tokens):
        raise ValueError(f"第 {tokens[next_idx][3] + 1} 行存在意外的缩进或未消费内容: {tokens[next_idx][1]}")
    return val


def _dump_scalar(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    looks_numeric = bool(re.match(r"^-?\d+(?:\.\d+)?$", s))
    if (
        s == ""
        or looks_numeric
        or s.startswith("- ")
        or s == "-"
        or any(c in s for c in ":#{}[]&*!|>'\"%@`\n\r")
        or s.strip() != s
        or s.lower() in ("true", "false", "null", "~", "yes", "no", "on", "off")
        or bool(re.match(r"^\d{4}-\d{2}-\d{2}(?:[Tt ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?$", s))
    ):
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
    return "\n".join(_dump_lines(obj, 0)) + "\n"
