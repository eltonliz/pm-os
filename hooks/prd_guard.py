#!/usr/bin/env python3
"""
PM-OS 2.1 无感 PRD 质量护栏（非阻塞提醒，绝不卡死工作流）
自动兼容：
  - Claude Code PostToolUse（检测刚写入/编辑的 PRD 文件）
  - Antigravity PreInvocation（带防抖状态，仅在 PRD 刚变更且存在隐患时温和提醒一次）

检查项（仅对 PRD Markdown 生效）：
  1. 占位符残留（TODO / TBD / FIXME / 待补充 / 待完善 / 详见独立产物）
  2. Mermaid 代码块围栏未闭合
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PLACEHOLDERS = ("TODO", "TBD", "FIXME", "待补充", "待完善", "详见独立产物", "详见单独文件")


def is_prd_file(path: Path) -> bool:
    if path.suffix.lower() != ".md":
        return False
    low = str(path).lower()
    return ("prd" in path.name.lower()) or ("docs/02-prd/" in low) or ("docs\\02-prd\\" in low)


def inspect_prd(path: Path) -> List[str]:
    if not path.exists() or not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="ignore")
    warnings: List[str] = []
    # Ignore placeholders quoted inside fenced code blocks (examples/templates)
    prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    found_ph = [ph for ph in PLACEHOLDERS if ph in prose]
    if found_ph:
        warnings.append(f"发现未清理占位符：{', '.join(found_ph)}")
    fences = len(re.findall(r"^```", text, flags=re.MULTILINE))
    if fences % 2 != 0:
        warnings.append("检测到未闭合的 Markdown/Mermaid 代码块围栏（``` 数量为奇数）")
    return warnings


def handle_claude_code(payload: Dict[str, Any]) -> Dict[str, Any]:
    tool_input = payload.get("tool_input") or {}
    raw_path = tool_input.get("file_path") or tool_input.get("path") or ""
    if not raw_path:
        return {}
    p = Path(raw_path)
    if not is_prd_file(p):
        return {}
    warns = inspect_prd(p)
    if not warns:
        return {}
    msg = f"[PM-OS 质量护栏温和提醒] 刚修改的 PRD ({p.name}) 存在可立即完善的小问题：" + "；".join(warns) + "。（本提示不阻塞操作，建议顺手补齐）"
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
    for root_md in cwd_path.glob("*.md"):
        if "prd" in root_md.name.lower():
            candidates.append(root_md)
    if not candidates:
        return {}
    mds = sorted(set(candidates), key=lambda x: x.stat().st_mtime, reverse=True)
    latest = mds[0]
    sig = f"{latest}:{latest.stat().st_mtime_ns}"

    # Debounce using artifact scratch state so the same file version is only noticed once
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

    warns = inspect_prd(latest)
    if state_file:
        try:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            state_file.write_text(json.dumps({"last_sig": sig}), encoding="utf-8")
        except Exception:
            pass

    if not warns:
        return {}

    msg = f"[PM-OS 质量护栏温和提醒] 检测到 {latest.name} 存在可顺手补齐的小问题：" + "；".join(warns) + "。（非阻塞提示）"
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
