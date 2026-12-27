#!/usr/bin/env python3
"""
PM-OS 3.8 零依赖项目长久记忆自动快照同步器（非阻塞，仅使用 Python 标准库）
自动兼容：
  - Claude Code Stop / SessionEnd Hook（会话暂停或退出时自动扫描变动文件并写入当日日志）
  - Antigravity PostInvocation Hook（每轮执行完毕无感检测文件变更并增量记录）
  - 手动 CLI 调用：python3 hooks/memory_sync.py --cwd <项目目录>

安全边界：
  - 仅在检测到明确 PM-OS 工作区标志（docs/00-discover|01-plan|02-prd|03-redteam|04-ux|05-demo|06-handoff|99-memory、.pm-os 或 *.spec.yaml）时才自动落盘，
    绝不污染无关空目录或仅含普通 docs/ 的软件工程仓库。
  - 基于 mtime 指纹去重：无新文件变动时零写入、零刷屏。
  - 始终退出码 0，绝不阻断任何 IDE 流程。
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = PLUGIN_ROOT / "skills" / "pm-workflow" / "assets" / "memory-template.md"

TRACKED_EXTS = {
    ".md", ".yaml", ".yml", ".json", ".ts", ".tsx", ".jsx", ".js", ".mjs", ".vue", ".py", ".html",
    ".svg", ".css", ".sql", ".prisma",
}
IGNORE_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".next", ".venv", "venv", "99-memory"}


PM_DOC_SUBDIRS = (
    "00-discover",
    "01-plan",
    "02-prd",
    "03-redteam",
    "04-ux",
    "05-demo",
    "06-handoff",
    "07-launch",
    "99-changes",
    "99-memory",
    "domain-knowledge",
)


def is_pm_workspace(cwd: Path) -> bool:
    if (cwd / ".pm-os").exists():
        return True
    docs_dir = cwd / "docs"
    if docs_dir.is_dir():
        for sub in PM_DOC_SUBDIRS:
            if (docs_dir / sub).is_dir():
                return True
        for p in docs_dir.iterdir():
            if p.is_file() and p.name.lower().endswith((".spec.yaml", ".spec.yml")):
                return True
    for p in cwd.iterdir():
        if p.is_file() and p.name.lower().endswith((".spec.yaml", ".spec.yml")):
            return True
    return False


_SENSITIVE_NAMES = (".env", "secret", "credential", "password", "id_rsa", ".pem", ".key")


def _is_sensitive_rel(rel_posix: str) -> bool:
    low = rel_posix.lower()
    return any(tok in low for tok in _SENSITIVE_NAMES)


def scan_workspace_files(cwd: Path) -> Dict[str, int]:
    """扫描 docs/、prototype/ 及根目录 spec 文件的相对路径与 mtime_ns（自动跳过敏感文件）。"""
    snapshot: Dict[str, int] = {}
    targets: List[Path] = []
    for sub in ("docs", "prototype"):
        d = cwd / sub
        if d.is_dir():
            targets.append(d)

    for p in cwd.iterdir():
        if (
            p.is_file()
            and p.suffix.lower() in TRACKED_EXTS
            and (p.name.lower().endswith((".spec.yaml", ".spec.yml")) or "prd" in p.name.lower())
            and not _is_sensitive_rel(p.name)
        ):
            try:
                snapshot[p.name] = p.stat().st_mtime_ns
            except OSError:
                pass

    for root_dir in targets:
        for p in root_dir.rglob("*"):
            if not p.is_file():
                continue
            try:
                rel_path = p.relative_to(cwd)
            except ValueError:
                continue
            if any(part in IGNORE_DIRS for part in rel_path.parts):
                continue
            if p.suffix.lower() not in TRACKED_EXTS:
                continue
            rel_posix = rel_path.as_posix()
            if _is_sensitive_rel(rel_posix):
                continue
            try:
                snapshot[rel_posix] = p.stat().st_mtime_ns
            except OSError:
                pass
    return snapshot


def ensure_memory_home(cwd: Path, today: str) -> Tuple[Path, Path, Path]:
    mem_dir = cwd / "docs" / "99-memory"
    daily_dir = mem_dir / "daily"
    daily_dir.mkdir(parents=True, exist_ok=True)

    main_mem = mem_dir / "MEMORY.md"
    if not main_mem.exists():
        if TEMPLATE_PATH.exists():
            tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
            tpl = tpl.replace("<项目名称>", cwd.name).replace("<YYYY-MM-DD>", today)
        else:
            tpl = (
                f"# {cwd.name} — 项目长久记忆（MEMORY）\n\n"
                f"> 最后更新：{today} | 铁律：控制在 200 行以内，新会话开场优先读取本文件。\n\n"
                "## 1. 项目画像与当前进度\n- 当前阶段：待补充\n\n"
                "## 2. 已拍板的核心决策\n- 暂无\n\n"
                "## 3. 业务术语与硬约束红线\n- 暂无\n\n"
                "## 4. 未决事项与下次开干（Next Action）\n- 暂无\n\n"
                "## 5. 关键产物索引\n- 暂无\n"
            )
        main_mem.write_text(tpl, encoding="utf-8")

    daily_file = daily_dir / f"{today}.md"
    state_file = mem_dir / ".sync_state.json"
    return main_mem, daily_file, state_file


def _is_pm_artifact_path(rel_posix: str) -> bool:
    if rel_posix.startswith(("prototype/", "docs/00-discover/", "docs/01-plan/", "docs/02-prd/", "docs/03-redteam/", "docs/04-ux/", "docs/05-demo/", "docs/06-handoff/", "docs/07-launch/", "docs/99-changes/")):
        return True
    lower = rel_posix.lower()
    return lower.endswith((".spec.yaml", ".spec.yml")) or ("/" not in lower and "prd" in lower)


@contextmanager
def _sync_file_lock(state_file: Path):
    """Stop/SessionEnd 并发时串行化 daily 追加与 sync_state 写入（兼容 Unix fcntl 与 Windows msvcrt）。"""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    lock_file = state_file.with_suffix(".lock")
    fh = lock_file.open("a+", encoding="utf-8")
    mode = ""
    try:
        try:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            mode = "fcntl"
        except Exception:
            try:
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                mode = "msvcrt"
            except Exception:
                mode = ""
        yield
    finally:
        if mode == "fcntl":
            try:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
        elif mode == "msvcrt":
            try:
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            except Exception:
                pass
        fh.close()


def _write_sync_state(state_file: Path, current: Dict[str, int], now: datetime.datetime) -> None:
    try:
        tmp = state_file.with_name(f".{state_file.name}.tmp.{os.getpid()}")
        tmp.write_text(
            json.dumps({"updated_at": now.isoformat(timespec="seconds"), "files": current}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, state_file)
    except OSError:
        pass


def sync_memory(cwd: Path, trigger: str = "auto") -> Dict[str, Any]:
    if not cwd.exists() or not cwd.is_dir() or not is_pm_workspace(cwd):
        return {"changed": False, "reason": "not_pm_workspace"}

    mem_dir = cwd / "docs" / "99-memory"
    state_file = mem_dir / ".sync_state.json"
    # 延迟建目录：先扫描确认存在受追踪文件后才创建 99-memory/ 与锁文件，避免污染工作区
    pre_scan = scan_workspace_files(cwd)
    if not pre_scan and not state_file.exists():
        return {"changed": False, "reason": "no_tracked_files"}

    now = datetime.datetime.now()
    today = now.strftime("%Y-%m-%d")
    ts = now.strftime("%H:%M:%S")

    with _sync_file_lock(state_file):
        current = scan_workspace_files(cwd)
        if not current and not state_file.exists():
            return {"changed": False, "reason": "no_tracked_files"}
        prev: Dict[str, int] = {}
        if state_file.exists():
            try:
                prev = json.loads(state_file.read_text(encoding="utf-8")).get("files", {})
            except Exception:
                prev = {}

        if not current and not prev:
            return {"changed": False, "reason": "no_tracked_files"}

        added = sorted(k for k in current if k not in prev)
        modified = sorted(k for k in current if k in prev and current[k] != prev[k])
        removed = sorted(k for k in prev if k not in current)

        if not added and not modified and not removed:
            return {"changed": False, "reason": "no_diff"}

        if not any(_is_pm_artifact_path(p) for p in (*added, *modified, *removed)):
            # 即使只含噪声改动也推进 state 指纹，避免旧指纹反复触发/冻结。
            _write_sync_state(state_file, current, now)
            return {"changed": False, "reason": "no_pm_artifact_diff"}

        _, daily_file, state_file = ensure_memory_home(cwd, today)

        if daily_file.exists():
            existing_txt = daily_file.read_text(encoding="utf-8", errors="ignore")
            if existing_txt.count("\n## ") >= 30:
                # 触达每日上限仍刷新指纹，防止后续每日都被同一批旧变动阻塞。
                _write_sync_state(state_file, current, now)
                return {"changed": False, "reason": "daily_snapshot_cap_reached"}

        if not daily_file.exists():
            header = (
                f"# {today} 项目工作日志（PM-OS Daily Memory）\n\n"
                f"> 本文件按日期自动追加记录当日关键决策与产物变更快照，不覆盖历史记录。\n\n"
            )
            daily_file.write_text(header, encoding="utf-8")

        lines = [f"## {ts} 自动变更快照（触发源：`{trigger}`）\n"]
        if added:
            lines.append("- **新增产物**：" + "、".join(f"`{f}`" for f in added[:15]))
            if len(added) > 15:
                lines.append(f"  - *（其余 {len(added) - 15} 个新增文件已折叠）*")
        if modified:
            lines.append("- **更新产物**：" + "、".join(f"`{f}`" for f in modified[:15]))
            if len(modified) > 15:
                lines.append(f"  - *（其余 {len(modified) - 15} 个更新文件已折叠）*")
        if removed:
            lines.append("- **移除产物**：" + "、".join(f"`{f}`" for f in removed[:10]))
            if len(removed) > 10:
                lines.append(f"  - *（其余 {len(removed) - 10} 个移除文件已折叠）*")
        lines.append("")

        with daily_file.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

        _write_sync_state(state_file, current, now)

    return {
        "changed": True,
        "daily_file": str(daily_file),
        "added": len(added),
        "modified": len(modified),
        "removed": len(removed),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="PM-OS 3.8 项目长久记忆自动快照同步器")
    parser.add_argument("--cwd", help="手动指定待同步的项目目录（不传则从 Hook stdin JSON 读取）")
    parser.add_argument("--trigger", default="cli", help="触发源标识")
    args = parser.parse_args()

    if args.cwd:
        res = sync_memory(Path(args.cwd).resolve(), trigger=args.trigger)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
    except Exception:
        print("{}")
        return 0

    cwd_str = payload.get("cwd") or ""
    trigger = payload.get("hook_event_name") or payload.get("hookEventName") or "hook"
    if cwd_str:
        try:
            sync_memory(Path(cwd_str).resolve(), trigger=str(trigger))
        except Exception:
            pass

    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
