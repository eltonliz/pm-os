#!/usr/bin/env python3
"""
PM-OS 3.2 无感 PRD & Spec-IR 质量护栏（非阻塞提醒，绝不卡死工作流）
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

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

EN_PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME)\b")
ZH_PLACEHOLDERS = ("待补充", "待完善", "详见独立产物", "详见单独文件")
META_NEGATION_RE = re.compile(
    r"(?:严禁|禁止|不得|避免|不允许|无|零|清理|移除|不含|剔除).{0,20}(?:TODO|TBD|FIXME|待补充|待完善|占位符)"
)

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SPEC_LINT_PATH = PLUGIN_ROOT / "skills" / "pm-prd" / "scripts" / "spec_lint.py"


def is_spec_file(path: Path) -> bool:
    low = path.name.lower()
    return low.endswith(".spec.yaml") or low.endswith(".spec.yml")


def is_prd_file(path: Path) -> bool:
    if path.suffix.lower() != ".md":
        return False
    low = str(path).lower()
    return ("prd" in path.name.lower()) or ("docs/02-prd/" in low) or ("docs\\02-prd\\" in low)


def strip_code_for_placeholder_scan(text: str) -> str:
    """移除围栏代码块与行内代码，避免示例代码注释触发占位符误报。"""
    lines = text.splitlines()
    out_lines: List[str] = []
    in_fence = False
    for line in lines:
        if re.match(r"^\s*```", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if META_NEGATION_RE.search(line):
            continue
        cleaned = re.sub(r"`[^`]*`", "", line)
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

    fences = len(re.findall(r"^\s*```", text, flags=re.MULTILINE))
    if fences % 2 != 0:
        warnings.append("检测到未闭合的 Markdown/Mermaid 代码块围栏（``` 数量为奇数）")
    return warnings


def inspect_spec(path: Path) -> List[str]:
    if not path.exists() or not path.is_file() or not SPEC_LINT_PATH.exists():
        return []
    try:
        spec = importlib.util.spec_from_file_location("pm_os_spec_lint", SPEC_LINT_PATH)
        if spec is None or spec.loader is None:
            return []
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        report = mod.lint_spec(path)
        if not report.findings:
            return []
        p0s = [f for f in report.findings if f["severity"] == "P0"]
        top = (p0s or report.findings)[:5]
        summary = [f"[{f['code']}][{f['severity']}] {f['location']}: {f['message']}" for f in top]
        extra = f"（共 {report.p0_count} 个 P0 / {report.p1_count} 个 P1）"
        return [f"Spec 静态校验未通过 {extra}：" + " | ".join(summary)]
    except Exception as exc:
        return [f"Spec YAML 解析或校验异常：{exc}"]


def inspect_target(path: Path) -> List[str]:
    if is_spec_file(path):
        return inspect_spec(path)
    if is_prd_file(path):
        return inspect_prd(path)
    return []


def handle_claude_code(payload: Dict[str, Any]) -> Dict[str, Any]:
    tool_input = payload.get("tool_input") or {}
    raw_path = tool_input.get("file_path") or tool_input.get("path") or ""
    if not raw_path:
        return {}
    p = Path(raw_path)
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


def handle_antigravity(payload: Dict[str, Any]) -> Dict[str, Any]:
    cwd = payload.get("cwd") or ""
    if not cwd:
        return {}
    cwd_path = Path(cwd)
    candidates: List[Path] = []
    prd_dir = cwd_path / "docs" / "02-prd"
    if prd_dir.exists():
        candidates.extend(prd_dir.glob("*.md"))
        candidates.extend(prd_dir.glob("*.spec.yaml"))
        candidates.extend(prd_dir.glob("*.spec.yml"))
    for root_file in cwd_path.iterdir():
        if root_file.is_file() and (is_prd_file(root_file) or is_spec_file(root_file)):
            candidates.append(root_file)
    if not candidates:
        return {}
    ordered = sorted(set(candidates), key=lambda x: x.stat().st_mtime, reverse=True)
    latest = ordered[0]
    sig = f"{latest}:{latest.stat().st_mtime_ns}"

    art_dir = payload.get("artifactDirectoryPath")
    state_file: Optional[Path] = None
    if art_dir:
        state_file = Path(art_dir) / "scratch" / ".pm_os_prd_guard.json"
        if state_file.exists():
            try:
                prev = json.loads(state_file.read_text(encoding="utf-8"))
                if prev.get("last_sig") == sig:
                    return {}
            except Exception:
                pass

    warns = inspect_target(latest)
    if state_file:
        try:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            state_file.write_text(json.dumps({"last_sig": sig}), encoding="utf-8")
        except Exception:
            pass

    if not warns:
        return {}

    msg = (
        f"[PM-OS 质量护栏自动检测] 检测到 {latest.name} 存在待修复项："
        + "；".join(warns)
        + "。（非阻塞提示）"
    )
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

    if "hookEventName" in payload:
        out = handle_antigravity(payload)
    elif "tool_input" in payload or "hook_event_name" in payload:
        out = handle_claude_code(payload)
    else:
        out = {}

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
