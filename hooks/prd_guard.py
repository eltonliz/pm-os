#!/usr/bin/env python3
"""
PM-OS 3.8 无感 PRD & Spec-IR 质量护栏（非阻塞提醒，绝不卡死工作流）
自动兼容：
  - Claude Code PostToolUse（检测刚写入/编辑的 PRD Markdown 或 *.spec.yaml）
  - Antigravity PreInvocation（带防抖状态，仅在 PRD / Spec 刚变更且存在隐患时温和提醒一次）

检查项：
  1. PRD Markdown（*.md）：
     - 占位符残留（自动忽略代码块、行内代码及“严禁/禁止占位符”等元规则描述）
     - Markdown / Mermaid 代码块围栏未闭合（支持缩进围栏）
  2. Spec IR（*.spec.yaml / *.spec.yml）：
     - 自动调用内置 spec_lint.py 执行图论死锁/孤岛检测、引用完整性与行业红线断言，
       将所有 P0 阻断项即时反馈给 AI 上下文。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

EN_PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME)\b", re.IGNORECASE)
ZH_PLACEHOLDERS = ("待补充", "待完善", "详见独立产物", "详见单独文件", "待定", "待确认", "暂定")
META_NEGATION_RE = re.compile(
    r"(?:严禁|禁止|不得|避免|不允许|清理|移除|不含|剔除|不要保留|请勿保留)[^。\n]{0,30}(?:TODO|TBD|FIXME|待补充|待完善|待定|待确认|暂定|占位符)",
    re.IGNORECASE,
)
IGNORE_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".next", ".venv", "venv", "diagrams", "99-memory"}

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SPEC_LINT_PATH = PLUGIN_ROOT / "skills" / "pm-prd" / "scripts" / "spec_lint.py"
PITFALL_ENGINE_PATH = PLUGIN_ROOT / "scripts" / "pitfall_engine.py"


def _load_pitfall_mod():
    if not PITFALL_ENGINE_PATH.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("pm_os_pitfall_engine", PITFALL_ENGINE_PATH)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def _guess_project_root(file_path: Path) -> Optional[Path]:
    cur = file_path.parent
    for _ in range(5):
        if (cur / "docs").is_dir() or (cur / "prototype").is_dir():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def is_spec_file(path: Path) -> bool:
    low = path.name.lower()
    return low.endswith(".spec.yaml") or low.endswith(".spec.yml")


def is_prd_file(path: Path) -> bool:
    if path.suffix.lower() != ".md":
        return False
    low = "/" + str(path).replace("\\", "/").lower().lstrip("/")
    return (
        ("prd" in path.name.lower())
        or ("/docs/02-prd/" in low)
        or ("/docs/00-discover/" in low)
        or ("/docs/99-changes/" in low)
    )


def _fence_marker(line: str) -> Optional[tuple]:
    m = re.match(r"^\s*(`{3,}|~{3,})", line)
    if not m:
        return None
    marker = m.group(1)
    return marker[0], len(marker)


def strip_code_for_placeholder_scan(text: str) -> str:
    """移除围栏代码块（``` 与 ~~~）与行内代码，避免示例代码注释触发占位符误报。"""
    lines = text.splitlines()
    out_lines: List[str] = []
    fence_char = ""
    fence_len = 0
    for line in lines:
        fm = _fence_marker(line)
        if fm:
            ch, ticks = fm
            if fence_len == 0:
                fence_char, fence_len = ch, ticks
                continue
            elif ch == fence_char and ticks >= fence_len and not line.strip()[ticks:].strip():
                fence_len = 0
                continue
        if fence_len > 0:
            continue
        cleaned = re.sub(r"`[^`]*`", "", line)
        cleaned = META_NEGATION_RE.sub("", cleaned)
        out_lines.append(cleaned)
    return "\n".join(out_lines)


def inspect_prd(path: Path) -> List[str]:
    if not path.exists() or not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="ignore")
    warnings: List[str] = []

    scan_text = strip_code_for_placeholder_scan(text)
    found_ph: List[str] = []
    for m in EN_PLACEHOLDER_RE.finditer(scan_text):
        token = m.group(1)
        if token not in found_ph:
            found_ph.append(token)
    for ph in ZH_PLACEHOLDERS:
        if ph in scan_text and ph not in found_ph:
            found_ph.append(ph)
    if found_ph:
        warnings.append(f"发现未清理占位符：{', '.join(found_ph)}")

    fence_char = ""
    open_fence = 0
    for line in text.splitlines():
        fm = _fence_marker(line)
        if fm:
            ch, ticks = fm
            if open_fence == 0:
                fence_char, open_fence = ch, ticks
            elif ch == fence_char and ticks >= open_fence and not line.strip()[ticks:].strip():
                open_fence = 0
    if open_fence != 0:
        warnings.append("检测到未闭合的 Markdown/Mermaid 代码块围栏")

    pm = _load_pitfall_mod()
    if pm is not None:
        proj = _guess_project_root(path)
        try:
            for pf in pm.scan_text_against_pitfalls(scan_text, stage="prd", target_kind="prd_md", project_root=proj):
                warnings.append(pf["message"])
        except Exception as exc:
            warnings.append(f"避坑库解析异常（已跳过避坑扫描，不影响常规检查）：{exc}")
    return warnings


def inspect_spec(path: Path) -> List[str]:
    if not path.exists() or not path.is_file() or not SPEC_LINT_PATH.exists():
        return []
    warnings: List[str] = []
    try:
        spec = importlib.util.spec_from_file_location("pm_os_spec_lint", SPEC_LINT_PATH)
        if spec is None or spec.loader is None:
            return []
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        report = mod.lint_spec(path)
        if report.findings:
            p0s = [f for f in report.findings if f["severity"] == "P0"]
            top = (p0s or report.findings)[:5]
            summary = [f"[{f['code']}][{f['severity']}] {f['location']}: {f['message']}" for f in top]
            extra = f"（共 {report.p0_count} 个 P0 / {report.p1_count} 个 P1）"
            if report.p0_count > 0:
                warnings.append(f"Spec 静态校验未通过 {extra}：" + " | ".join(summary))
            else:
                warnings.append(f"Spec 存在 P1 优化建议 {extra}：" + " | ".join(summary))
    except Exception as exc:
        warnings.append(f"Spec YAML 解析或校验异常：{exc}")

    return warnings


def inspect_target(path: Path) -> List[str]:
    if is_spec_file(path):
        return inspect_spec(path)
    if is_prd_file(path):
        return inspect_prd(path)
    return []


def handle_claude_code(payload: Dict[str, Any]) -> Dict[str, Any]:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return {}
    raw_path = tool_input.get("file_path") or tool_input.get("path") or ""
    if not raw_path or not isinstance(raw_path, str):
        return {}
    p = Path(raw_path)
    if not p.is_absolute():
        cwd = payload.get("cwd") or ""
        if cwd:
            p = Path(cwd) / p
    warns = inspect_target(p)
    if not warns:
        return {}
    msg = (
        f"[PM-OS 质量护栏自动检测] 刚修改的 {p.name} 存在待修复项："
        + "；".join(warns)
        + "。（非阻塞提示，建议立即修正后再继续下游步骤）"
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": msg,
        }
    }


def _get_state_file(payload: Dict[str, Any], cwd_path: Path) -> Path:
    art_dir = payload.get("artifactDirectoryPath")
    if art_dir:
        return Path(art_dir) / "scratch" / ".pm_os_prd_guard.json"
    digest = hashlib.sha256(str(cwd_path.resolve()).encode("utf-8")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"pm_os_prd_guard_{digest}.json"


def handle_antigravity(payload: Dict[str, Any]) -> Dict[str, Any]:
    # Antigravity PreInvocation 会在单轮内每次模型调用前触发；仅在轮首（invocationNum == 0 或未传）执行，避免单轮内反复阻塞刷屏。
    inv_num = payload.get("invocationNum")
    if isinstance(inv_num, int) and inv_num > 0:
        return {}
    cwd = payload.get("cwd") or ""
    if not cwd:
        return {}
    cwd_path = Path(cwd)
    if not cwd_path.exists() or not cwd_path.is_dir():
        return {}

    candidates: List[Path] = []
    prd_dir = cwd_path / "docs" / "02-prd"
    if prd_dir.is_dir():
        for f in prd_dir.rglob("*"):
            if f.is_file():
                try:
                    rel_parts = f.relative_to(prd_dir).parts
                except ValueError:
                    continue
                if any(part in IGNORE_DIRS for part in rel_parts):
                    continue
                if is_prd_file(f) or is_spec_file(f):
                    candidates.append(f)
    for extra_dir in (cwd_path / "docs" / "99-changes",):
        if not extra_dir.is_dir():
            continue
        for f in extra_dir.rglob("*"):
            if not f.is_file():
                continue
            try:
                rel_parts = f.relative_to(extra_dir).parts
            except ValueError:
                continue
            if any(part in IGNORE_DIRS for part in rel_parts):
                continue
            if f.suffix.lower() == ".md" or is_spec_file(f):
                candidates.append(f)
    docs_dir = cwd_path / "docs"
    if docs_dir.is_dir():
        for df in docs_dir.iterdir():
            if df.is_file() and (is_prd_file(df) or is_spec_file(df)):
                candidates.append(df)
    for root_file in cwd_path.iterdir():
        if root_file.is_file() and (is_prd_file(root_file) or is_spec_file(root_file)):
            candidates.append(root_file)
    if not candidates:
        return {}

    valid_files: List[tuple] = []
    for cand in set(candidates):
        try:
            st = cand.stat()
            valid_files.append((st.st_mtime_ns, cand))
        except OSError:
            continue
    if not valid_files:
        return {}

    valid_files.sort(key=lambda item: item[0], reverse=True)
    # 全部 .spec.yaml 均参与校验，配合最近更新的 10 份正式 PRD 文档，避免批量生成截断掩盖 Spec P0
    spec_targets = [it for it in valid_files if is_spec_file(it[1])]
    md_targets = [it for it in valid_files if not is_spec_file(it[1])][:10]
    targets = spec_targets + md_targets
    sig = "|".join(f"{f}:{mtime}" for mtime, f in targets)

    state_file = _get_state_file(payload, cwd_path)
    prev: Dict[str, Any] = {}
    if state_file.exists():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    # 只有上一轮没有 P0 时才允许按签名防抖；未修复的 P0 必须每轮持续提醒。
    if prev.get("last_sig") == sig and not prev.get("had_p0"):
        return {}

    prev_file_cache = prev.get("file_cache") if isinstance(prev.get("file_cache"), dict) else {}
    new_file_cache: Dict[str, Any] = {}
    all_warns: List[str] = []
    for mtime_ns, target in targets:
        f_key = str(target)
        cached = prev_file_cache.get(f_key)
        if isinstance(cached, dict) and cached.get("mtime_ns") == mtime_ns and isinstance(cached.get("warns"), list):
            warns = cached["warns"]
        else:
            warns = inspect_target(target)
        new_file_cache[f_key] = {"mtime_ns": mtime_ns, "warns": warns}
        if warns:
            all_warns.append(f"{target.name}: " + "；".join(warns))

    had_p0 = any(
        "[P0]" in w or bool(re.search(r"共\s*[1-9]\d*\s*个\s*P0", w)) for w in all_warns
    )
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_st = state_file.with_name(f".{state_file.name}.tmp.{os.getpid()}")
        tmp_st.write_text(
            json.dumps({"last_sig": sig, "had_p0": had_p0, "file_cache": new_file_cache}, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(tmp_st, state_file)
    except Exception:
        pass

    if not all_warns:
        return {}

    msg = "[PM-OS 质量护栏自动检测] 存在待修复项：" + " || ".join(all_warns) + "。（非阻塞提示）"
    pm = _load_pitfall_mod()
    if pm is not None:
        try:
            brief = pm.format_brief(stage="prd", project_root=cwd_path, limit=5)
            if brief:
                msg += "\n" + brief
        except Exception:
            pass
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": msg,
                }
            }
        ],
        "terminationBehavior": "",
    }


def main() -> int:
    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
    except Exception:
        print("{}")
        return 0

    out: Dict[str, Any] = {}
    try:
        if isinstance(payload, dict):
            if "tool_input" in payload or "hook_event_name" in payload:
                out = handle_claude_code(payload)
            elif "hookEventName" in payload:
                out = handle_antigravity(payload)
    except Exception:
        out = {}

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
