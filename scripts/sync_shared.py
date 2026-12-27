#!/usr/bin/env python3
"""
PM-OS 共享镜像文件单一事实源同步与本地一致性预检工具（零第三方依赖）
用途：
  1. 自动将主源（如 pm-prd/scripts/yaml_lite.py、react-kit/*.tsx、mcp_config.json 等 14 组共享文件）
     同步至各独立自包含 Skill 目录，消灭手工改 4 份漏 1 份导致的 CI 漂移报错。
  2. `--check` 模式：0.1 秒内完成全仓 14 组镜像 SHA256 对齐 + VERSION / plugin.json / Marketplace /
     核心文档版本号一致性预检，供本地提交前或测试套件直接复用。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent

# (主源文件, 镜像目标文件) — 与 .github/workflows/validate.yml 保持 100% 同源
SHARED_MIRROR_PAIRS: List[Tuple[str, str]] = [
    ("mcp_config.json", ".mcp.json"),
    ("skills/pm-prd/references/domains/_TEMPLATE.yml", "skills/pm-domain-learn/references/domain-template.yml"),
    ("skills/pm-discover/references/value-assessment-standards.yml", "skills/pm-plan/references/value-assessment-standards.yml"),
    ("skills/pm-prd/scripts/yaml_lite.py", "skills/pm-change/scripts/yaml_lite.py"),
    ("skills/pm-prd/scripts/yaml_lite.py", "skills/pm-redteam/scripts/yaml_lite.py"),
    ("skills/pm-prd/scripts/yaml_lite.py", "skills/pm-handoff/scripts/yaml_lite.py"),
    ("skills/pm-prd/scripts/yaml_lite.py", "skills/pm-domain-learn/scripts/yaml_lite.py"),
    ("scripts/pitfall_engine.py", "skills/pm-pitfalls/scripts/pitfall_engine.py"),
    ("skills/pm-workflow/assets/memory-template.md", "skills/pm-memory/assets/memory-template.md"),
    ("skills/pm-prototype/assets/react-kit/UseCaseBadge.tsx", "skills/pm-prototype/assets/react-starter/src/components/UseCaseBadge.tsx"),
    ("skills/pm-prototype/assets/react-kit/ErrorBoundary.tsx", "skills/pm-prototype/assets/react-starter/src/components/ErrorBoundary.tsx"),
    ("skills/pm-prototype/assets/react-kit/PrdDrawer.tsx", "skills/pm-prototype/assets/react-starter/src/components/PrdDrawer.tsx"),
    ("skills/pm-prototype/assets/react-kit/FilterBar.tsx", "skills/pm-prototype/assets/react-starter/src/components/FilterBar.tsx"),
    ("skills/pm-prototype/assets/react-kit/PaginationBar.tsx", "skills/pm-prototype/assets/react-starter/src/components/PaginationBar.tsx"),
    ("skills/pm-prototype/assets/react-kit/BlueprintGalleryPage.tsx", "skills/pm-prototype/assets/react-starter/src/components/BlueprintGalleryPage.tsx"),
    ("skills/pm-prototype/assets/react-kit/MobilePhoneFrame.tsx", "skills/pm-prototype/assets/react-starter/src/components/MobilePhoneFrame.tsx"),
]


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sync_all(root: Path = ROOT, check_only: bool = False) -> List[str]:
    drifted: List[str] = []
    updated: List[str] = []
    for src_rel, dst_rel in SHARED_MIRROR_PAIRS:
        src = root / src_rel
        dst = root / dst_rel
        if not src.is_file():
            drifted.append(f"缺失主源文件: {src_rel}")
            continue
        if not dst.is_file() or _sha256(src) != _sha256(dst):
            if check_only:
                drifted.append(f"镜像内容漂移: {src_rel} != {dst_rel}")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                updated.append(dst_rel)
    if check_only:
        return drifted
    return updated


def check_version_parity(root: Path = ROOT) -> List[str]:
    errors: List[str] = []
    ver = (root / "VERSION").read_text(encoding="utf-8").strip()
    major_minor = ".".join(ver.split(".")[:2])

    p_root = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
    p_claude = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    p_mkt = json.loads((root / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    if not (ver == p_root.get("version") == p_claude.get("version") == p_mkt["plugins"][0].get("version")):
        errors.append(f"Manifest 版本号不一致: VERSION={ver}, root={p_root.get('version')}, claude={p_claude.get('version')}")

    disp = str(p_root.get("displayName") or "")
    if disp and f"PM-OS {major_minor}" not in disp and f"PM-OS {ver}" not in disp:
        errors.append(f"plugin.json displayName ({disp!r}) 与当前主次版本 PM-OS {major_minor} 不一致")

    for guide in ("README.md", "docs/ARCHITECTURE.md", "docs/USER-GUIDE.md"):
        first_line = (root / guide).read_text(encoding="utf-8").splitlines()[0]
        if f"PM-OS {ver}" not in first_line:
            errors.append(f"{guide} 首行标题未同步版本号 PM-OS {ver}: {first_line}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS 共享镜像文件同步与版本一致性检查工具")
    ap.add_argument("--check", action="store_true", help="只读校验模式：存在漂移或版本不一致时返回退出码 1")
    args = ap.parse_args()

    if args.check:
        issues = sync_all(ROOT, check_only=True) + check_version_parity(ROOT)
        if issues:
            for item in issues:
                print(f"❌ {item}", file=sys.stderr)
            return 1
        print(f"✅ 全部 {len(SHARED_MIRROR_PAIRS)} 组共享文件与版本元数据一致性校验通过！")
        return 0

    updated = sync_all(ROOT, check_only=False)
    if updated:
        print(f"✅ 已自动同步 {len(updated)} 个镜像文件: {', '.join(updated)}")
    else:
        print(f"✅ 全部 {len(SHARED_MIRROR_PAIRS)} 组镜像文件已是最新，无需更新。")
    issues = check_version_parity(ROOT)
    if issues:
        for item in issues:
            print(f"⚠️ {item}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
