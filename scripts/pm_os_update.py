#!/usr/bin/env python3
"""
PM-OS 零依赖自更新与自动升级引擎（仅使用 Python 标准库）
支持安全解压（防路径穿越/链接攻击）、可选发布 Tag 与 SHA256 校验、覆盖前自动备份及 --rollback 一键回滚：
  1. Antigravity 原生插件目录 (~/.gemini/config/plugins/pm-os)
  2. Claude Code Marketplace 目录与缓存 (~/.claude/plugins/marketplaces/pm-os-marketplace & ~/.claude/plugins/installed_plugins.json)
  3. 跨平台 IDE 技能/命令/代理目录 (~/.agents/skills, ~/.claude/skills|commands|agents, ~/.cursor/skills, ~/.codex/skills, ~/.codeium/windsurf/skills, ~/.trae/skills, ~/.trae-cn/skills, ~/.codebuddy/skills, ~/.workbuddy/skills, ~/.qoder/skills)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = Path.home() / ".pm-os-update.json"
DEFAULT_REPO = os.environ.get("PM_OS_REPO", "eltonliz/pm-os")
DEFAULT_BRANCH = os.environ.get("PM_OS_BRANCH", "main")
VERSION_URL = os.environ.get("PM_OS_VERSION_URL") or f"https://raw.githubusercontent.com/{DEFAULT_REPO}/{DEFAULT_BRANCH}/VERSION"
TARBALL_URL = os.environ.get("PM_OS_TARBALL_URL") or f"https://github.com/{DEFAULT_REPO}/archive/refs/heads/{DEFAULT_BRANCH}.tar.gz"
CHECK_TTL_SEC = 86400  # 24h
PM_OS_AGENT_FILES = {
    "ai-eval-reviewer.md",
    "arch-reviewer.md",
    "compliance-reviewer.md",
    "redteam-breaker.md",
    "redteam-bypasser.md",
    "ux-reviewer.md",
}
PM_OS_SKILL_NAMES = {
    "pm-change",
    "pm-demo-qa",
    "pm-discover",
    "pm-domain-learn",
    "pm-handoff",
    "pm-launch",
    "pm-memory",
    "pm-pitfalls",
    "pm-plan",
    "pm-prd",
    "pm-prototype",
    "pm-redteam",
    "pm-upgrade",
    "pm-ux",
    "pm-workflow",
}
LEGACY_SKILL_NAMES = {
    "pm-run",
}
PM_OS_COMMAND_FILES = {
    "pm-brainstorm.md",
    "pm-change.md",
    "pm-handoff.md",
    "pm-launch.md",
    "pm-learn.md",
    "pm-pitfalls.md",
    "pm-prd.md",
    "pm-prototype.md",
    "pm-qa.md",
    "pm-redteam.md",
    "pm-run.md",
    "pm-save.md",
    "pm-upgrade.md",
}


def _ide_skill_dirs() -> List[Path]:
    home = Path.home()
    return [
        home / ".agents" / "skills",
        home / ".claude" / "skills",
        home / ".codex" / "skills",
        home / ".cursor" / "skills",
        home / ".codeium" / "windsurf" / "skills",
        home / ".trae" / "skills",
        home / ".trae-cn" / "skills",
        home / ".codebuddy" / "skills",
        home / ".workbuddy" / "skills",
        home / ".qoder" / "skills",
    ]


def _backup_root() -> Path:
    env_home = os.environ.get("PM_OS_HOME", "").strip()
    base = Path(env_home).expanduser() if env_home else (Path.home() / ".pm-os")
    return base / "backups"


def _read_version_from(root: Path) -> str:
    vf = root / "VERSION"
    if vf.is_file():
        return vf.read_text(encoding="utf-8").strip()
    pj = root / "plugin.json"
    if pj.is_file():
        try:
            return str(json.loads(pj.read_text(encoding="utf-8")).get("version") or "3.0.0").strip()
        except Exception:
            pass
    return ""


def read_local_version(root: Optional[Path] = None) -> str:
    """读取本地版本；脚本被单独装进 ~/.pm-os-updater 时优先读同目录 VERSION。"""
    if root is not None:
        return _read_version_from(root) or "3.0.0"
    script_dir = Path(__file__).resolve().parent
    for candidate in (script_dir, PLUGIN_ROOT):
        ver = _read_version_from(candidate)
        if ver:
            return ver
    return "3.0.0"


from contextlib import contextmanager


_MAX_TAR_BYTES = 50 * 1024 * 1024
_MAX_DOWNLOAD_BYTES = 30 * 1024 * 1024
_MAX_TAR_MEMBERS = 2500


@contextmanager
def _update_lock(timeout_sec: float = 120.0):
    """基于原子 mkdir 的跨平台更新锁，防止多窗口并发更新互相删除目录。"""
    lock_dir = _backup_root().parent / ".update.lock"
    lock_dir.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    try:
        try:
            lock_dir.mkdir(exist_ok=False)
            acquired = True
        except FileExistsError:
            try:
                age = time.time() - lock_dir.stat().st_mtime
            except OSError:
                age = 0
            if age > timeout_sec:
                shutil.rmtree(lock_dir, ignore_errors=True)
                lock_dir.mkdir(exist_ok=False)
                acquired = True
            else:
                raise RuntimeError("检测到另一个 PM-OS 更新进程正在运行，请稍后再试")
        yield
    finally:
        if acquired:
            shutil.rmtree(lock_dir, ignore_errors=True)


def parse_semver(ver: str) -> Tuple[int, int, int, int, str]:
    """正确比较 SemVer 与预发布版本（如 3.8.0-rc1 < 3.8.0）。"""
    cleaned = str(ver or "").strip().lstrip("vV")
    if "-" in cleaned:
        core, pre = cleaned.split("-", 1)
        is_release = 0
    else:
        core, pre = cleaned, ""
        is_release = 1
    nums = []
    for part in core.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2], is_release, pre)


def is_newer(remote_ver: str, local_ver: str) -> bool:
    return parse_semver(remote_ver) > parse_semver(local_ver)


def load_state() -> Dict[str, Any]:
    sf = Path.home() / ".pm-os-update.json"
    if sf.exists():
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"auto_update": False, "last_check_ts": 0, "latest_version": ""}


def save_state(state: Dict[str, Any]) -> None:
    try:
        sf = Path.home() / ".pm-os-update.json"
        sf.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def fetch_remote_version(timeout: float = 2.5) -> str:
    req = urllib.request.Request(VERSION_URL, headers={"User-Agent": "pm-os-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore").strip().splitlines()[0].strip()


def _safe_extract_tar(tf: tarfile.TarFile, dst: Path) -> None:
    """安全解压 tar 归档：拒绝绝对路径、.. 路径穿越、符号/硬链接、特殊设备及超大归档炸弹。"""
    dst_resolved = dst.resolve()
    members = tf.getmembers()
    if len(members) > _MAX_TAR_MEMBERS:
        raise RuntimeError(f"归档条目数超限（>{_MAX_TAR_MEMBERS}），已拒绝解压")
    total_size = 0
    for m in members:
        name = m.name or ""
        if name.startswith("/") or re_windows_drive(name):
            raise RuntimeError(f"归档包含不安全绝对路径：{name}")
        norm_parts = Path(name).parts
        if ".." in norm_parts:
            raise RuntimeError(f"归档包含路径穿越攻击条目：{name}")
        if m.issym() or m.islnk() or m.isfifo() or m.ischr() or m.isblk():
            raise RuntimeError(f"归档包含禁止的链接或特殊文件类型：{name}")
        total_size += max(0, int(getattr(m, "size", 0) or 0))
        if total_size > _MAX_TAR_BYTES:
            raise RuntimeError(f"归档解压总大小超限（>{_MAX_TAR_BYTES // (1024 * 1024)}MB），已拒绝解压")
        target_p = (dst / name).resolve()
        try:
            target_p.relative_to(dst_resolved)
        except ValueError as exc:
            raise RuntimeError(f"归档条目越界目标目录：{name}") from exc

    if hasattr(tarfile, "data_filter"):
        tf.extractall(dst, members=members, filter="data")
    else:
        for m in members:
            tf.extract(m, dst)


def re_windows_drive(name: str) -> bool:
    return len(name) >= 2 and name[1] == ":" and name[0].isalpha()


def _copy_tree_contents(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in src_dir.iterdir():
        if item.name in (".git", ".DS_Store", "__pycache__", ".pytest_cache"):
            continue
        target = dst_dir / item.name
        if item.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(item, target, ignore=shutil.ignore_patterns(".git", ".DS_Store", "__pycache__"))
        else:
            shutil.copy2(item, target)


def _validate_source_tree(src_root: Path) -> None:
    required = [
        src_root / "VERSION",
        src_root / "plugin.json",
        src_root / "skills" / "pm-prd" / "SKILL.md",
        src_root / "commands" / "pm-run.md",
    ]
    missing = [str(p.relative_to(src_root)) for p in required if not p.is_file()]
    if missing:
        raise RuntimeError(f"无效的 PM-OS 源码包，缺少必要文件：{', '.join(missing)}")


def _safe_install_path(raw_ip: Any) -> Optional[Path]:
    """校验已安装插件目录：非空、绝对路径、含 pm-os 且不是系统/用户根目录。"""
    raw = str(raw_ip or "").strip()
    if not raw:
        return None
    try:
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            return None
        resolved = candidate.resolve(strict=False)
    except Exception:
        return None
    forbidden = {Path("/").resolve(), Path.home().resolve(), Path.cwd().resolve()}
    if resolved in forbidden:
        return None
    if resolved in Path.cwd().resolve().parents or resolved in Path.home().resolve().parents:
        return None
    if "pm-os" not in resolved.name.lower() and "pm-os" not in str(resolved).lower():
        return None
    if (resolved / ".git").exists():
        # 拒绝直接覆盖包含 .git 的本地开发源码仓库
        return None
    return resolved


def _backup_managed_candidates(src_root: Path) -> List[Path]:
    """仅收集 PM-OS 自有目录及其在公共 IDE 目录中管理的子项。"""
    home = Path.home()
    agy_plugin = home / ".gemini" / "config" / "plugins" / "pm-os"
    claude_mkt = home / ".claude" / "plugins" / "marketplaces" / "pm-os-marketplace"
    inst_file = home / ".claude" / "plugins" / "installed_plugins.json"
    rules_dst = home / ".agents" / "pm-os-rules.md"
    updater_dir = home / ".pm-os-updater"

    targets: List[Path] = []
    seen = set()

    def add(p: Path) -> None:
        try:
            key = str(p.resolve(strict=False))
        except Exception:
            key = str(p)
        if key not in seen and p.exists():
            seen.add(key)
            targets.append(p)

    for p in (agy_plugin, claude_mkt, inst_file, rules_dst):
        add(p)
    for p in (updater_dir / "pm_os_update.py", updater_dir / "VERSION"):
        add(p)

    if inst_file.exists():
        try:
            inst_data = json.loads(inst_file.read_text(encoding="utf-8"))
            for k, entries in (inst_data.get("plugins") or {}).items():
                if "pm-os" in k and isinstance(entries, list):
                    for ent in entries:
                        if not isinstance(ent, dict):
                            continue
                        ip = _safe_install_path(ent.get("installPath"))
                        if ip is not None and ip.exists():
                            add(ip)
        except Exception:
            pass

    skill_names = set(PM_OS_SKILL_NAMES)
    skills_src = src_root / "skills"
    if skills_src.is_dir():
        skill_names.update(d.name for d in skills_src.iterdir() if d.is_dir() and (d / "SKILL.md").exists())
    for ide_dir in _ide_skill_dirs():
        if ide_dir.is_dir():
            for child in sorted(ide_dir.iterdir()):
                if child.name in skill_names:
                    add(child)

    cmd_names = set(PM_OS_COMMAND_FILES)
    cmds_src = src_root / "commands"
    if cmds_src.is_dir():
        cmd_names.update(p.name for p in cmds_src.glob("pm-*.md"))
    claude_cmds = home / ".claude" / "commands"
    if claude_cmds.is_dir():
        for child in sorted(claude_cmds.iterdir()):
            if child.name in cmd_names:
                add(child)

    agent_names = set(PM_OS_AGENT_FILES)
    agents_src = src_root / "agents"
    if agents_src.is_dir():
        agent_names.update(p.name for p in agents_src.glob("*.md"))
    claude_agents = home / ".claude" / "agents"
    if claude_agents.is_dir():
        for child in sorted(claude_agents.iterdir()):
            if child.name in agent_names:
                add(child)
    return targets


def _shared_container_kind(path: Path) -> str:
    """共享 IDE 容器目录的受管子项类型；空串表示不是共享容器。"""
    home = Path.home()
    try:
        resolved = path.resolve(strict=False)
    except Exception:
        return ""
    for ide_dir in _ide_skill_dirs():
        if resolved == ide_dir.resolve(strict=False):
            return "skills"
    if resolved == (home / ".claude" / "commands").resolve(strict=False):
        return "commands"
    if resolved == (home / ".claude" / "agents").resolve(strict=False):
        return "agents"
    return ""


def _is_managed_child(kind: str, name: str) -> bool:
    if kind == "skills":
        return name in PM_OS_SKILL_NAMES
    if kind == "commands":
        return name in PM_OS_COMMAND_FILES
    if kind == "agents":
        return name in PM_OS_AGENT_FILES
    return False


def _is_safe_restore_target(raw_orig: Any, kind: str) -> Optional[Path]:
    """校验备份清单中的恢复目标路径，阻断旧版空串、相对路径或系统/用户根目录被误删。"""
    raw = str(raw_orig or "").strip()
    if not raw:
        return None
    try:
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            return None
        resolved = candidate.resolve(strict=False)
    except Exception:
        return None
    forbidden = {Path("/").resolve(), Path.home().resolve(), Path.cwd().resolve()}
    if resolved in forbidden or resolved in Path.cwd().resolve().parents or resolved in Path.home().resolve().parents:
        return None
    if _shared_container_kind(candidate):
        return candidate
    if _safe_install_path(raw) is not None:
        return candidate
    home = Path.home().resolve()
    parent_kind = _shared_container_kind(candidate.parent)
    if parent_kind and _is_managed_child(parent_kind, candidate.name):
        return candidate
    allowed_exact = {
        (home / ".agents" / "pm-os-rules.md").resolve(strict=False),
        (home / ".claude" / "plugins" / "installed_plugins.json").resolve(strict=False),
        (home / ".pm-os-updater" / "pm_os_update.py").resolve(strict=False),
        (home / ".pm-os-updater" / "VERSION").resolve(strict=False),
    }
    if resolved in allowed_exact:
        return candidate
    if kind == "dir" and resolved == (home / ".pm-os-updater").resolve(strict=False):
        return candidate
    return None


def _restore_shared_container(orig: Path, bak: Path, kind: str) -> List[str]:
    """恢复共享目录时只替换 PM-OS 受管子项，绝不 rmtree 整个用户目录。"""
    restored: List[str] = []
    orig.mkdir(parents=True, exist_ok=True)
    for child in sorted(bak.iterdir()):
        if not _is_managed_child(kind, child.name):
            continue
        dst = orig / child.name
        if dst.is_dir():
            shutil.rmtree(dst)
        elif dst.exists() or dst.is_symlink():
            dst.unlink()
        if child.is_dir():
            shutil.copytree(child, dst)
        else:
            shutil.copy2(child, dst)
        restored.append(str(dst))
    return restored


def _create_backup(targets: List[Path], old_ver: str) -> Optional[Path]:
    # 即便调用方传入公共 IDE 容器目录，也只展开并备份 PM-OS 管理的子项。
    expanded: List[Path] = []
    for p in targets:
        shared_kind = _shared_container_kind(p)
        if p.is_dir() and shared_kind:
            for child in sorted(p.iterdir()):
                if _is_managed_child(shared_kind, child.name):
                    expanded.append(child)
        else:
            expanded.append(p)
    targets = expanded
    existing: List[Path] = []
    seen = set()
    for p in targets:
        try:
            key = str(p.resolve(strict=False))
        except Exception:
            key = str(p)
        if p.exists() and key not in seen:
            seen.add(key)
            existing.append(p)
    if not existing:
        return None
    broot = _backup_root()
    broot.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:18]
    bdir = broot / f"{ts}-v{old_ver}"
    bdir.mkdir(parents=True, exist_ok=True)
    manifest: List[Dict[str, str]] = []
    for idx, p in enumerate(existing):
        sub_name = f"item-{idx}-{p.name}"
        dst = bdir / sub_name
        if p.is_dir():
            shutil.copytree(p, dst, symlinks=False, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        else:
            shutil.copy2(p, dst)
        manifest.append({"original": str(p), "backup": sub_name, "kind": "dir" if p.is_dir() else "file"})
    (bdir / "manifest.json").write_text(
        json.dumps({"old_version": old_ver, "created_at": dt.datetime.now().isoformat(), "items": manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    # 仅保留最近 3 份备份避免占用过多磁盘
    all_backups = sorted(d for d in broot.iterdir() if d.is_dir() and (d / "manifest.json").is_file())
    for old_b in all_backups[:-3]:
        shutil.rmtree(old_b, ignore_errors=True)
    return bdir


def _restore_backup_dir(bdir: Path) -> List[str]:
    mf = bdir / "manifest.json"
    if not mf.is_file():
        raise RuntimeError(f"备份清单不存在：{mf}")
    data = json.loads(mf.read_text(encoding="utf-8"))
    restored: List[str] = []
    for ent in data.get("items") or []:
        if not isinstance(ent, dict):
            continue
        kind = str(ent.get("kind") or "dir")
        orig = _is_safe_restore_target(ent.get("original"), kind)
        if orig is None:
            raise RuntimeError(f"检测到不安全的回滚目标路径，已阻断恢复：{ent.get('original')!r}")
        raw_bak = str(ent.get("backup") or "").strip()
        if not raw_bak or Path(raw_bak).is_absolute() or ".." in Path(raw_bak).parts:
            raise RuntimeError(f"检测到不安全的备份条目路径，已阻断恢复：{raw_bak!r}")
        bak = bdir / raw_bak
        if not bak.resolve().is_relative_to(bdir.resolve()) or not bak.exists():
            continue
        shared_kind = _shared_container_kind(orig)
        if kind == "dir" and shared_kind:
            # 兼容旧版清单：旧版备份了整个公共目录，恢复时也只触碰 PM-OS 子项。
            restored.extend(_restore_shared_container(orig, bak, shared_kind))
            continue
        if kind == "file":
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bak, orig)
        else:
            if orig.is_symlink():
                orig.unlink()
            elif orig.exists():
                shutil.rmtree(orig)
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(bak, orig)
        restored.append(str(orig))
    return restored


def rollback_last_update() -> Tuple[str, List[str]]:
    broot = _backup_root()
    if not broot.is_dir():
        raise RuntimeError("暂无可用于回滚的备份记录")
    all_backups = sorted(d for d in broot.iterdir() if d.is_dir() and (d / "manifest.json").is_file())
    if not all_backups:
        raise RuntimeError("暂无可用于回滚的备份记录")
    latest = all_backups[-1]
    meta = json.loads((latest / "manifest.json").read_text(encoding="utf-8"))
    restored = _restore_backup_dir(latest)
    return str(meta.get("old_version") or "unknown"), restored


def apply_update_from_source(src_root: Path, force_agents: bool = False) -> List[str]:
    """将验证过的 src_root 同步到本机全部已检测的 PM-OS 安装位置（覆盖前自动备份，失败自动回滚）。"""
    _validate_source_tree(src_root)
    home = Path.home()

    agy_plugin = home / ".gemini" / "config" / "plugins" / "pm-os"
    claude_mkt = home / ".claude" / "plugins" / "marketplaces" / "pm-os-marketplace"
    inst_file = home / ".claude" / "plugins" / "installed_plugins.json"
    claude_dir = home / ".claude"
    rules_dst = home / ".agents" / "pm-os-rules.md"
    updater_dir = home / ".pm-os-updater"

    backup_candidates = _backup_managed_candidates(src_root)
    old_ver = read_local_version()
    backup_dir = _create_backup(backup_candidates, old_ver)
    updated: List[str] = []

    try:
        # 1. Antigravity 原生插件目录
        if agy_plugin.exists():
            _copy_tree_contents(src_root, agy_plugin)
            updated.append(f"Antigravity Plugin ({agy_plugin})")

        # 2. Claude Code Marketplace 目录与已安装插件缓存
        if claude_mkt.exists():
            _copy_tree_contents(src_root, claude_mkt)
            updated.append(f"Claude Marketplace ({claude_mkt})")

        if inst_file.exists():
            try:
                inst_data = json.loads(inst_file.read_text(encoding="utf-8"))
                plugins_map = inst_data.get("plugins") if isinstance(inst_data.get("plugins"), dict) else {}
                new_ver = read_local_version(src_root)
                changed_inst = False
                for k, entries in plugins_map.items():
                    if "pm-os" in k and isinstance(entries, list):
                        for ent in entries:
                            if not isinstance(ent, dict):
                                continue
                            ip = _safe_install_path(ent.get("installPath"))
                            if ip is not None and ip.exists():
                                _copy_tree_contents(src_root, ip)
                                ent["version"] = new_ver
                                changed_inst = True
                                updated.append(f"Claude Plugin Cache ({ip})")
                if changed_inst:
                    inst_file.write_text(json.dumps(inst_data, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        # 3. 跨端 IDE Skills + Commands + Agents + Rules
        src_skills = src_root / "skills"
        skill_dirs = [d for d in src_skills.iterdir() if d.is_dir() and (d / "SKILL.md").exists()]
        pitfall_src = src_root / "scripts" / "pitfall_engine.py"
        has_native_agy = (agy_plugin / "skills" / "pm-prd" / "SKILL.md").is_file()
        agents_skills_dir = home / ".agents" / "skills"
        for ide_dir in _ide_skill_dirs():
            if not force_agents and has_native_agy and ide_dir == agents_skills_dir:
                if ide_dir.exists():
                    for sd in skill_dirs:
                        dup = ide_dir / sd.name
                        if dup.exists():
                            shutil.rmtree(dup)
                    for legacy in LEGACY_SKILL_NAMES:
                        legacy_dst = ide_dir / legacy
                        if legacy_dst.exists():
                            shutil.rmtree(legacy_dst)
                continue
            if ide_dir.exists() or ide_dir.parent.exists() or any((ide_dir / sd.name).exists() for sd in skill_dirs):
                ide_dir.mkdir(parents=True, exist_ok=True)
                for legacy in LEGACY_SKILL_NAMES:
                    legacy_dst = ide_dir / legacy
                    if legacy_dst.exists():
                        shutil.rmtree(legacy_dst)
                for sd in skill_dirs:
                    dst = ide_dir / sd.name
                    if dst.exists():
                        shutil.rmtree(dst)
                    shutil.copytree(sd, dst, ignore=shutil.ignore_patterns(".DS_Store", "__pycache__"))
                if pitfall_src.is_file():
                    for target_skill in ("pm-prd", "pm-pitfalls"):
                        t_scripts = ide_dir / target_skill / "scripts"
                        if (ide_dir / target_skill).is_dir():
                            t_scripts.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(pitfall_src, t_scripts / "pitfall_engine.py")
                updated.append(f"IDE Skills ({ide_dir})")

        rules_src = src_root / "rules" / "AGENTS.md"
        if rules_src.exists() and rules_dst.parent.exists():
            shutil.copy2(rules_src, rules_dst)

        if claude_dir.exists():
            cmds_src = src_root / "commands"
            if cmds_src.is_dir():
                cmds_dst = claude_dir / "commands"
                cmds_dst.mkdir(parents=True, exist_ok=True)
                for cf in cmds_src.glob("pm-*.md"):
                    shutil.copy2(cf, cmds_dst / cf.name)
            ags_src = src_root / "agents"
            if ags_src.is_dir():
                ags_dst = claude_dir / "agents"
                ags_dst.mkdir(parents=True, exist_ok=True)
                for af in ags_src.glob("*.md"):
                    shutil.copy2(af, ags_dst / af.name)

        # 4. 同步 ~/.pm-os-updater（否则跨端安装的更新器会永远读到错误版本号）
        updater_dir.mkdir(parents=True, exist_ok=True)
        updater_src = src_root / "scripts" / "pm_os_update.py"
        if updater_src.is_file():
            updater_dst = updater_dir / "pm_os_update.py"
            if not updater_dst.exists() or updater_dst.resolve() != updater_src.resolve():
                shutil.copy2(updater_src, updater_dst)
        version_src = src_root / "VERSION"
        if version_src.is_file():
            shutil.copy2(version_src, updater_dir / "VERSION")
        updated.append(f"Updater ({updater_dir})")
    except Exception:
        if backup_dir is not None:
            _restore_backup_dir(backup_dir)
        raise

    return updated


def download_and_apply(
    timeout: float = 15.0,
    tag: str = "",
    expected_sha256: str = "",
) -> Tuple[str, List[str]]:
    resolved_tag = tag.strip()
    if not resolved_tag and "PM_OS_TARBALL_URL" not in os.environ:
        try:
            remote_ver = fetch_remote_version(timeout=min(timeout, 5.0)).lstrip("vV")
            if remote_ver:
                resolved_tag = f"v{remote_ver}"
        except Exception:
            resolved_tag = ""
    url = f"https://github.com/{DEFAULT_REPO}/archive/refs/tags/{resolved_tag}.tar.gz" if resolved_tag else TARBALL_URL
    want_sha = (expected_sha256 or os.environ.get("PM_OS_TARBALL_SHA256", "")).strip().lower()

    with _update_lock(), tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        tgz = tmp / "pm-os.tar.gz"
        req = urllib.request.Request(url, headers={"User-Agent": "pm-os-updater"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_bytes = resp.read(_MAX_DOWNLOAD_BYTES + 1)
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and not tag.strip() and "PM_OS_TARBALL_URL" not in os.environ and url != TARBALL_URL:
                print(f"⚠️ 未找到发布标签 {resolved_tag}，自动回退至主分支归档：{TARBALL_URL}", file=sys.stderr)
                fallback_req = urllib.request.Request(TARBALL_URL, headers={"User-Agent": "pm-os-updater"})
                with urllib.request.urlopen(fallback_req, timeout=timeout) as resp:
                    raw_bytes = resp.read(_MAX_DOWNLOAD_BYTES + 1)
            else:
                raise
        if len(raw_bytes) > _MAX_DOWNLOAD_BYTES:
            raise RuntimeError(f"升级包体积超过限制（>{_MAX_DOWNLOAD_BYTES // (1024 * 1024)}MB），已中止")
        actual_sha = hashlib.sha256(raw_bytes).hexdigest().lower()
        if want_sha and actual_sha != want_sha:
            raise RuntimeError(f"升级包 SHA256 校验失败：期望 {want_sha}，实际 {actual_sha}")
        tgz.write_bytes(raw_bytes)
        with tarfile.open(tgz, "r:gz") as tf:
            _safe_extract_tar(tf, tmp)
        candidates = [p.parent.parent.parent for p in tmp.rglob("skills/pm-prd/SKILL.md")]
        if not candidates:
            raise RuntimeError("下载归档中未找到有效的 PM-OS skills/ 目录")
        src_root = candidates[0]
        new_ver = read_local_version(src_root)
        updated = apply_update_from_source(src_root)
        st = load_state()
        st["last_check_ts"] = int(time.time())
        st["latest_version"] = new_ver
        st["last_updated_ts"] = int(time.time())
        st["last_sha256"] = actual_sha[:16]
        save_state(st)
        return new_ver, updated


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS 版本检查与跨端自升级工具")
    ap.add_argument("--check", action="store_true", help="检查是否有新版本")
    ap.add_argument("--apply", action="store_true", help="下载并覆盖更新本机所有已安装目录（自动备份）")
    ap.add_argument("--from-local", nargs="?", const=str(PLUGIN_ROOT), default="", help="直接从本地 PM-OS 源码目录同步更新本机全部插件与 IDE 技能目录（无需联网）")
    ap.add_argument("--rollback", action="store_true", help="回滚到升级前最近一次自动备份")
    ap.add_argument("--tag", default="", help="可选：锁定指定 GitHub 发布 Tag（如 v3.3.1）下载升级")
    ap.add_argument("--sha256", default="", help="可选：校验升级压缩包的预期 SHA256 摘要")
    ap.add_argument("--force", action="store_true", help="跳过版本号比对强制更新")
    ap.add_argument("--force-agents", action="store_true", help="即使检测到 Antigravity 原生插件，也强制双写 ~/.agents/skills")
    ap.add_argument("--enable-auto", action="store_true", help="开启 24h 自动后台升级")
    ap.add_argument("--disable-auto", action="store_true", help="关闭自动升级（仅保留新版本提示）")
    ap.add_argument("--quiet", action="store_true", help="静默模式（仅错误输出）")
    args = ap.parse_args()

    if args.rollback:
        try:
            ver, restored = rollback_last_update()
            if not args.quiet:
                print(f"⏪ 已成功回滚至升级前备份（v{ver}），共恢复 {len(restored)} 处路径。")
            return 0
        except Exception as exc:
            print(f"❌ 回滚失败：{exc}", file=sys.stderr)
            return 1

    if args.from_local:
        try:
            src_dir = Path(args.from_local).expanduser().resolve()
            targets = apply_update_from_source(src_dir, force_agents=args.force_agents)
            new_ver = read_local_version(src_dir)
            st = load_state()
            st["latest_version"] = new_ver
            st["last_updated_ts"] = int(time.time())
            save_state(st)
            if not args.quiet:
                print(f"🎉 已从本地源码同步 PM-OS v{new_ver}（共更新 {len(targets)} 处位置，可用 --rollback 回退）：")
                for t in targets:
                    print(f"   ✅ {t}")
            return 0
        except Exception as exc:
            print(f"❌ 本地同步失败：{exc}", file=sys.stderr)
            return 1

    st = load_state()
    if args.enable_auto:
        st["auto_update"] = True
        save_state(st)
        if not args.quiet:
            print("✅ 已开启 PM-OS 自动升级：每次有新版本发布且超过 24h 检测间隔时，将在后台自动校验并备份升级。")
        if not args.check and not args.apply:
            return 0
    if args.disable_auto:
        st["auto_update"] = False
        save_state(st)
        if not args.quiet:
            print("✅ 已关闭后台自动升级，后续仅在有新版本时提示你通过 /pm-upgrade 手动更新。")
        if not args.check and not args.apply:
            return 0

    local_ver = read_local_version()
    remote_ver = local_ver
    try:
        remote_ver = fetch_remote_version(timeout=3.0)
        st["last_check_ts"] = int(time.time())
        st["latest_version"] = remote_ver
        save_state(st)
    except Exception as exc:
        if not args.quiet:
            print(f"⚠️ 检查远程版本失败（可能离线）：{exc}；本地当前版本 v{local_ver}", file=sys.stderr)
        if not args.force and not args.tag:
            return 0

    has_new = is_newer(remote_ver, local_ver)
    if args.apply and (has_new or args.force or args.tag):
        try:
            new_ver, targets = download_and_apply(tag=args.tag, expected_sha256=args.sha256)
            if not args.quiet:
                print(f"🎉 PM-OS 已升级至 v{new_ver}（升级前已自动备份，可用 --rollback 回退）！已同步 {len(targets)} 处位置：")
                for t in targets:
                    print(f"   ✅ {t}")
                print("💡 请新开一个对话会话以加载最新版技能与规则。")
        except Exception as exc:
            print(f"❌ 自动升级失败：{exc}", file=sys.stderr)
            return 1
    elif args.check or not args.apply:
        if not args.quiet:
            auto_flag = "开启" if st.get("auto_update") else "关闭"
            if has_new:
                print(f"🆕 发现 PM-OS 新版本 v{remote_ver}（本地 v{local_ver}｜自动升级：{auto_flag}）。运行 --apply 或 /pm-upgrade 立即升级。")
            else:
                print(f"✅ PM-OS 已是最新版本 v{local_ver}（自动升级：{auto_flag}）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
