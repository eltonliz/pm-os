#!/usr/bin/env python3
"""
PM-OS 零依赖自更新与自动升级引擎（仅使用 Python 标准库）
支持同步升级：
  1. Antigravity 原生插件目录 (~/.gemini/config/plugins/pm-os)
  2. Claude Code Marketplace 目录与缓存 (~/.claude/plugins/marketplaces/pm-os-marketplace & ~/.claude/plugins/installed_plugins.json)
  3. 跨平台 IDE 技能/命令/代理目录 (~/.agents/skills, ~/.claude/skills|commands|agents, ~/.cursor/skills, ~/.codex/skills, ~/.codeium/windsurf/skills, ~/.trae/skills, ~/.codebuddy/skills, ~/.qoder/skills)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = Path.home() / ".pm-os-update.json"
DEFAULT_REPO = os.environ.get("PM_OS_REPO", "eltonliz/pm-os")
DEFAULT_BRANCH = os.environ.get("PM_OS_BRANCH", "main")
VERSION_URL = os.environ.get("PM_OS_VERSION_URL") or f"https://raw.githubusercontent.com/{DEFAULT_REPO}/{DEFAULT_BRANCH}/VERSION"
TARBALL_URL = os.environ.get("PM_OS_TARBALL_URL") or f"https://github.com/{DEFAULT_REPO}/archive/refs/heads/{DEFAULT_BRANCH}.tar.gz"
CHECK_TTL_SEC = 86400  # 24h

IDE_SKILL_DIRS = [
    Path.home() / ".agents" / "skills",
    Path.home() / ".claude" / "skills",
    Path.home() / ".codex" / "skills",
    Path.home() / ".cursor" / "skills",
    Path.home() / ".codeium" / "windsurf" / "skills",
    Path.home() / ".trae" / "skills",
    Path.home() / ".codebuddy" / "skills",
    Path.home() / ".qoder" / "skills",
]


def read_local_version(root: Path = PLUGIN_ROOT) -> str:
    vf = root / "VERSION"
    if vf.exists():
        return vf.read_text(encoding="utf-8").strip()
    pj = root / "plugin.json"
    if pj.exists():
        try:
            return str(json.loads(pj.read_text(encoding="utf-8")).get("version") or "3.0.0").strip()
        except Exception:
            pass
    return "3.0.0"


def parse_semver(ver: str) -> Tuple[int, ...]:
    nums = []
    for part in ver.lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    return tuple(nums or [0])


def is_newer(remote_ver: str, local_ver: str) -> bool:
    return parse_semver(remote_ver) > parse_semver(local_ver)


def load_state() -> Dict[str, Any]:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"auto_update": False, "last_check_ts": 0, "latest_version": ""}


def save_state(state: Dict[str, Any]) -> None:
    try:
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def fetch_remote_version(timeout: float = 2.5) -> str:
    req = urllib.request.Request(VERSION_URL, headers={"User-Agent": "pm-os-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore").strip().splitlines()[0].strip()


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


def apply_update_from_source(src_root: Path) -> List[str]:
    """将验证过的 src_root 同步到本机全部已检测的 PM-OS 安装位置。"""
    if not (src_root / "skills" / "pm-prd" / "SKILL.md").exists():
        raise RuntimeError(f"无效的 PM-OS 源码目录：{src_root}")

    updated: List[str] = []

    # 1. Antigravity 原生插件目录
    agy_plugin = Path.home() / ".gemini" / "config" / "plugins" / "pm-os"
    if agy_plugin.exists():
        _copy_tree_contents(src_root, agy_plugin)
        updated.append(f"Antigravity Plugin ({agy_plugin})")

    # 2. Claude Code Marketplace 目录与已安装插件缓存
    claude_mkt = Path.home() / ".claude" / "plugins" / "marketplaces" / "pm-os-marketplace"
    if claude_mkt.exists():
        _copy_tree_contents(src_root, claude_mkt)
        updated.append(f"Claude Marketplace ({claude_mkt})")

    inst_file = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
    if inst_file.exists():
        try:
            inst_data = json.loads(inst_file.read_text(encoding="utf-8"))
            plugins_map = inst_data.get("plugins") if isinstance(inst_data.get("plugins"), dict) else {}
            new_ver = read_local_version(src_root)
            changed_inst = False
            for k, entries in plugins_map.items():
                if "pm-os" in k and isinstance(entries, list):
                    for ent in entries:
                        ip = Path(str(ent.get("installPath") or ""))
                        if ip.exists():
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
    for ide_dir in IDE_SKILL_DIRS:
        if ide_dir.exists() or any((ide_dir / sd.name).exists() for sd in skill_dirs):
            ide_dir.mkdir(parents=True, exist_ok=True)
            for sd in skill_dirs:
                dst = ide_dir / sd.name
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(sd, dst, ignore=shutil.ignore_patterns(".DS_Store", "__pycache__"))
            updated.append(f"IDE Skills ({ide_dir})")

    rules_src = src_root / "rules" / "AGENTS.md"
    rules_dst = Path.home() / ".agents" / "pm-os-rules.md"
    if rules_src.exists() and rules_dst.parent.exists():
        shutil.copy2(rules_src, rules_dst)

    claude_dir = Path.home() / ".claude"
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

    return updated


def download_and_apply(timeout: float = 15.0) -> Tuple[str, List[str]]:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        tgz = tmp / "pm-os.tar.gz"
        req = urllib.request.Request(TARBALL_URL, headers={"User-Agent": "pm-os-updater"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            tgz.write_bytes(resp.read())
        with tarfile.open(tgz, "r:gz") as tf:
            tf.extractall(tmp)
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
        save_state(st)
        return new_ver, updated


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS 版本检查与跨端自升级工具")
    ap.add_argument("--check", action="store_true", help="检查是否有新版本")
    ap.add_argument("--apply", action="store_true", help="下载并覆盖更新本机所有已安装目录")
    ap.add_argument("--force", action="store_true", help="跳过版本号比对强制更新")
    ap.add_argument("--enable-auto", action="store_true", help="开启 24h 自动后台升级")
    ap.add_argument("--disable-auto", action="store_true", help="关闭自动升级（仅保留新版本提示）")
    ap.add_argument("--quiet", action="store_true", help="静默模式（仅错误输出）")
    args = ap.parse_args()

    st = load_state()
    if args.enable_auto:
        st["auto_update"] = True
        save_state(st)
        if not args.quiet:
            print("✅ 已开启 PM-OS 自动升级：每次有新版本发布且超过 24h 检测间隔时，将在后台自动同步最新技能与规则。")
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
            print(f"⚠️ 检查远程版本失败（可能离线）：{exc}；本地当前版本 v{local_ver}")
        if not args.force:
            return 0

    has_new = is_newer(remote_ver, local_ver)
    if args.apply and (has_new or args.force):
        try:
            new_ver, targets = download_and_apply()
            if not args.quiet:
                print(f"🎉 PM-OS 已升级至 v{new_ver}！已同步更新 {len(targets)} 处位置：")
                for t in targets:
                    print(f"   ✅ {t}")
                print("💡 请新开一个对话会话以加载最新版技能与规则。")
        except Exception as exc:
            print(f"❌ 自动升级失败：{exc}")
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
