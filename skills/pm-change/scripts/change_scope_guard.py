#!/usr/bin/env python3
"""
PM-OS 外科手术范围锁与版本快照引擎（Change Scope Guard & Rollback）
解决痛点：
  1. 改 A 时禁止误伤/删除 B、C 或无关页面路由/用例锚点；
  2. 支持改前一键快照、改后白名单校验（只读）与指定文件恢复；
  3. 校验 Spec-IR 与主 PRD / 原型 TS 契约的时间戳同源同步。

用法：
  python3 change_scope_guard.py snapshot --project-root . --label "新增客户微信字段"
  python3 change_scope_guard.py verify   --project-root . --snapshot <snapshot_id> --allow "docs/02-prd/*,prototype/src/pages/Customers*"
  python3 change_scope_guard.py list     --project-root .
  python3 change_scope_guard.py rollback --project-root . --snapshot <snapshot_id> --restore <relative_path>
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

IGNORE_DIRS = {".git", "node_modules", "dist", "build", ".next", "__pycache__", ".pytest_cache", ".pm-os-snapshots", ".venv", "venv", "target", "vendor", "coverage", "out"}
ALWAYS_ALLOWED_PREFIXES = ("docs/99-memory/", "docs/99-changes/")
SENSITIVE_FILE_PATTERNS = (".env", ".env.*", "*.pem", "*.key", "id_rsa*", "*secret*", "*credential*")
NAV_ANCHOR_RE = re.compile(
    r"""data-nav-id=\{?['"]([A-Za-z0-9_-]+)['"]|pageId\s*:\s*['"]([A-Za-z0-9_-]+)['"]"""
)
NAV_BLOCK_ID_RE = re.compile(r"""(?<![A-Za-z0-9_])id\s*:\s*['"]([A-Za-z0-9_-]+)['"]""")
UC_ANCHOR_RE = re.compile(r"""data-uc(?:-action)?=\{?['"]([A-Za-z0-9_-]+)['"]""")


def _snap_root(project_root: Path) -> Path:
    path = project_root / ".pm-os-snapshots"
    if path.is_symlink():
        raise ValueError("快照目录不能使用符号链接")
    return path


def _is_sensitive_file(name: str) -> bool:
    low = str(name).replace("\\", "/").lower()
    parts = [p for p in low.split("/") if p]
    if not parts:
        return False
    dirnames = parts[:-1]
    if any(d in {"secrets", "secret", ".ssh", ".aws", ".gnupg"} for d in dirnames):
        return True
    base = parts[-1]
    return any(fnmatch.fnmatch(base, pat) for pat in SENSITIVE_FILE_PATTERNS)


def _iter_project_files(project_root: Path) -> List[Path]:
    out: List[Path] = []
    for p in sorted(project_root.rglob("*")):
        if p.is_symlink() or not p.is_file():
            continue
        rel = p.relative_to(project_root)
        if any(part in IGNORE_DIRS for part in rel.parts):
            continue
        if p.name in (".DS_Store",) or _is_sensitive_file(rel.as_posix()):
            continue
        out.append(p)
    return out


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _find_matching_bracket(text: str, start: int) -> str:
    quote = ""
    depth = 0
    i = start
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = ""
        else:
            if ch in ("'", '"', "`"):
                quote = ch
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        i += 1
    return ""


def _nav_block_texts(txt: str) -> List[str]:
    """只读取 NAV_ITEMS / MENU_TREE / FUNCTION_TREE 声明块内的 id，避免把测试数据 id 当导航锚点。"""
    blocks: List[str] = []
    for m in re.finditer(r"\b(?:NAV_ITEMS|MENU_TREE|FUNCTION_TREE)\b[^=\n]*=\s*\[", txt):
        start = txt.find("[", m.start())
        block = _find_matching_bracket(txt, start) if start >= 0 else ""
        if block:
            blocks.append(block)
    return blocks


def _extract_anchors(project_root: Path, rel_paths: List[str]) -> Dict[str, List[str]]:
    navs: Set[str] = set()
    ucs: Set[str] = set()
    for rel in rel_paths:
        if not rel.endswith((".tsx", ".jsx", ".vue", ".html", ".ts")):
            continue
        fp = project_root / rel
        if not fp.is_file():
            continue
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for m in NAV_ANCHOR_RE.finditer(txt):
            val = m.group(1) or m.group(2)
            if val:
                navs.add(val)
        for block in _nav_block_texts(txt):
            for bm in NAV_BLOCK_ID_RE.finditer(block):
                navs.add(bm.group(1))
        for m in UC_ANCHOR_RE.finditer(txt):
            ucs.add(m.group(1))
    return {"nav_anchors": sorted(navs), "uc_anchors": sorted(ucs)}


def create_snapshot(project_root: Path, label: str = "manual") -> Dict[str, Any]:
    sroot = _snap_root(project_root)
    sroot.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    slug = re.sub(r"[^A-Za-z0-9\u4e00-\u9fa5_-]+", "-", label).strip("-")[:28] or "snap"
    snap_id = f"{ts}-{slug}"
    snap_dir = sroot / snap_id
    files_dir = snap_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=False)

    file_hashes: Dict[str, str] = {}
    file_mtimes: Dict[str, float] = {}
    for fp in _iter_project_files(project_root):
        rel = fp.relative_to(project_root).as_posix()
        file_hashes[rel] = _sha256(fp)
        file_mtimes[rel] = fp.stat().st_mtime
        dst = files_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fp, dst)

    anchors = _extract_anchors(project_root, list(file_hashes.keys()))
    meta_sha256 = hashlib.sha256(
        json.dumps(file_hashes, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    meta = {
        "id": snap_id,
        "label": label,
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "file_count": len(file_hashes),
        "hashes": file_hashes,
        "meta_sha256": meta_sha256,
        "mtimes": file_mtimes,
        "anchors": anchors,
    }
    (snap_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def _resolve_snapshot_dir(project_root: Path, snap_id: str) -> Path:
    sroot = _snap_root(project_root)
    if not sroot.is_dir():
        raise FileNotFoundError("未找到任何版本快照目录 .pm-os-snapshots/")
    snaps = sorted([d for d in sroot.iterdir() if not d.is_symlink() and d.is_dir() and (d / "meta.json").is_file()])
    if not snaps:
        raise FileNotFoundError("未找到可用版本快照")
    if snap_id == "latest":
        if len(snaps) > 1:
            raise ValueError("存在多份快照，请用 --snapshot 指定本次任务的快照 ID")
        return snaps[-1]
    target = sroot / snap_id
    if target not in snaps or target.is_symlink():
        raise FileNotFoundError(f"找不到快照：{snap_id}")
    return target


def _glob_to_regex(pat: str) -> re.Pattern[str]:
    """将通配符转为正则：单 * 仅匹配单级目录名（不跨 /），** 跨任意层级。"""
    out: List[str] = ["^"]
    i = 0
    while i < len(pat):
        if pat[i : i + 2] == "**":
            out.append(".*")
            i += 2
        elif pat[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pat[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pat[i]))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def _matches_allow(rel_posix: str, allow_patterns: List[str]) -> bool:
    if any(rel_posix.startswith(pref) for pref in ALWAYS_ALLOWED_PREFIXES):
        return True
    for pat in allow_patterns:
        p = pat.strip().removeprefix("./")
        if not p:
            continue
        if p.endswith("/") and rel_posix.startswith(p):
            return True
        if rel_posix == p or _glob_to_regex(p).match(rel_posix):
            return True
    return False


def verify_scope(
    project_root: Path,
    snap_id: str,
    allow_patterns: List[str],
    auto_restore_stray: bool = False,
) -> Dict[str, Any]:
    snap_dir = _resolve_snapshot_dir(project_root, snap_id)
    meta = json.loads((snap_dir / "meta.json").read_text(encoding="utf-8"))
    old_hashes: Dict[str, str] = meta.get("hashes") or {}
    expected_meta_sha = str(meta.get("meta_sha256") or "").strip()
    if expected_meta_sha:
        actual_meta_sha = hashlib.sha256(
            json.dumps(old_hashes, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        if actual_meta_sha != expected_meta_sha:
            raise ValueError(f"快照元数据 meta.json 完整性校验失败（疑似被篡改）：{snap_dir.name}")

    cur_files = {fp.relative_to(project_root).as_posix(): fp for fp in _iter_project_files(project_root)}
    modified: List[str] = []
    added: List[str] = []
    deleted: List[str] = []

    for rel, old_h in old_hashes.items():
        if rel not in cur_files:
            deleted.append(rel)
        elif _sha256(cur_files[rel]) != old_h:
            modified.append(rel)
    for rel in cur_files:
        if rel not in old_hashes:
            added.append(rel)

    stray_modified = [r for r in modified if not _matches_allow(r, allow_patterns)]
    stray_added = [r for r in added if not _matches_allow(r, allow_patterns)]
    stray_deleted = [r for r in deleted if not _matches_allow(r, allow_patterns)]

    # 旧调用方可能仍传 auto_restore_stray。无法判定并行修改的归属，校验始终只读。
    # Check Spec -> PRD / TS / prototype HTML / OpenAPI / handoff HTML compile sync
    sync_warnings: List[str] = []
    changed_all = set(modified + added)
    spec_changed = [r for r in changed_all if r.endswith((".spec.yaml", ".spec.yml"))]
    if spec_changed:
        for spec_rel in spec_changed:
            sp = project_root / spec_rel
            if not sp.is_file():
                continue
            spec_m = sp.stat().st_mtime
            spec_sha = _sha256(sp)[:12]
            spec_sha_lower = spec_sha.lower()
            parts = Path(spec_rel).parts
            if len(parts) >= 3 and parts[0] == "pm-os-features":
                scope_root = project_root / parts[0] / parts[1] / parts[2]
                prefix_label = f"{parts[0]}/{parts[1]}/{parts[2]}/"
            else:
                scope_root = project_root
                prefix_label = ""
            targets: List[tuple] = []
            prd_dir = scope_root / "docs" / "02-prd"
            if prd_dir.is_dir():
                targets.extend((prefix_label + p.relative_to(scope_root).as_posix(), p) for p in sorted(prd_dir.glob("PRD*.md")))
            for rel in (
                "prototype/src/spec-generated.ts",
                "prototype/spec-bundle.js",
                "prototype/index.html",
                "docs/06-handoff/openapi.yaml",
                "openapi.yaml",
            ):
                p = scope_root / rel
                if p.is_file():
                    targets.append((prefix_label + rel, p))
            handoff_dir = scope_root / "docs" / "06-handoff"
            if handoff_dir.is_dir():
                targets.extend(
                    (prefix_label + p.relative_to(scope_root).as_posix(), p) for p in sorted(handoff_dir.glob("*.html"))
                )
            seen_paths: Set[Path] = set()
            fp_patterns = (
                r"SOURCE_SPEC_SHA256\s*=\s*['\"]([0-9a-fA-F]{6,}|starter-template)['\"]",
                r"源规格指纹[：:]\s*(?:<code[^>]*>|`)?([0-9a-fA-F]{6,})",
                r"x-source-spec-sha256\s*[:=]\s*['\"]?([0-9a-fA-F]{6,})",
                r"['\"]sourceSha256['\"]\s*:\s*['\"]([0-9a-fA-F]{6,})['\"]",
                r"sourceSha256\s*[:=]\s*['\"]([0-9a-fA-F]{6,})['\"]",
            )
            for label, p in targets:
                if p in seen_paths:
                    continue
                seen_paths.add(p)
                if p.stat().st_mtime + 0.01 < spec_m:
                    sync_warnings.append(
                        f"Spec YAML 已修改，但 {label} 尚未重新编译同步（SYNC-DRIFT）"
                    )
                try:
                    target_txt = p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                fp = ""
                for pat in fp_patterns:
                    m = re.search(pat, target_txt)
                    if m:
                        fp = m.group(1)
                        break
                fpl = fp.lower()
                if fpl and not (fpl.startswith(spec_sha_lower) or spec_sha_lower.startswith(fpl)):
                    sync_warnings.append(
                        f"{label} 的源规格指纹 {fp} 与当前 Spec [{spec_sha}] 不一致（SYNC-FINGERPRINT）"
                    )

    # Check if nav anchors or UC anchors in untouched/allowed files disappeared unintentionally
    cur_anchors = _extract_anchors(project_root, list(cur_files.keys()))
    old_navs = set((meta.get("anchors") or {}).get("nav_anchors") or [])
    cur_navs = set(cur_anchors["nav_anchors"])
    lost_navs = sorted(old_navs - cur_navs)

    old_ucs = set((meta.get("anchors") or {}).get("uc_anchors") or [])
    cur_ucs = set(cur_anchors["uc_anchors"])
    lost_ucs = sorted(old_ucs - cur_ucs)

    had_stray = bool(stray_modified or stray_added or stray_deleted)
    ok = (not had_stray) and (not sync_warnings) and (not lost_navs) and (not lost_ucs)
    return {
        "ok": ok,
        "had_stray": had_stray,
        "snapshot_id": meta["id"],
        "allowed_modified": [r for r in modified if r not in stray_modified],
        "stray_modified": stray_modified,
        "stray_added": stray_added,
        "stray_deleted": stray_deleted,
        "restored": [],
        "sync_warnings": sync_warnings,
        "lost_nav_anchors": lost_navs,
        "lost_uc_anchors": lost_ucs,
    }


def rollback_snapshot(
    project_root: Path,
    snap_id: str,
    dry_run: bool = True,
    include_docs: bool = False,
    restore: List[str] | None = None,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    if not dry_run and (snap_id == "latest" or not restore):
        raise ValueError("恢复需指定快照 ID 与 --restore 相对路径，新增文件始终保留")
    snap_dir = _resolve_snapshot_dir(project_root, snap_id)
    meta = json.loads((snap_dir / "meta.json").read_text(encoding="utf-8"))
    files = snap_dir / "files"
    hashes = meta["hashes"]
    selected = list(dict.fromkeys(restore)) if restore else list(hashes)
    changed: List[str] = []
    for rel in selected:
        if not include_docs and rel.startswith("docs/99-memory/"):
            if restore:
                raise ValueError("恢复项目记忆还需 --include-docs")
            continue
        src, dst = files / rel, project_root / rel
        if (rel not in hashes or _is_sensitive_file(rel) or Path(rel).is_absolute()
                or ".." in Path(rel).parts or any(part in IGNORE_DIRS for part in Path(rel).parts)
                or src.resolve() != src.absolute() or dst.resolve() != dst.absolute()
                or not src.is_file() or _sha256(src) != hashes[rel] or (dst.exists() and not dst.is_file())):
            raise ValueError(f"无法安全恢复该路径或快照已变动：{rel}")
        if not dst.exists() or _sha256(dst) != hashes[rel]:
            changed.append(rel)
    backup = ""
    if changed and not dry_run:
        backup = create_snapshot(project_root, "before-restore")["id"]
        for rel in changed:
            dst = project_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(files / rel, dst)
    return {"snapshot_id": meta["id"], "dry_run": dry_run, "backup": backup,
            "restored": len(changed), "would_restore": changed, "removed": 0, "would_remove": []}


def prune_snapshots(project_root: Path, keep: int = 5) -> Dict[str, Any]:
    sroot = _snap_root(project_root)
    if not sroot.is_dir():
        return {"kept": 0, "pruned": 0}
    snaps = sorted(d for d in sroot.iterdir() if not d.is_symlink() and d.is_dir() and (d / "meta.json").is_file())
    keep_n = max(1, keep)
    to_remove = snaps[:-keep_n] if len(snaps) > keep_n else []
    for d in to_remove:
        shutil.rmtree(d, ignore_errors=True)
    return {"kept": min(len(snaps), keep_n), "pruned": len(to_remove)}


def list_snapshots(project_root: Path) -> List[Dict[str, Any]]:
    sroot = _snap_root(project_root)
    if not sroot.is_dir():
        return []
    out: List[Dict[str, Any]] = []
    for d in sorted(sroot.iterdir()):
        mf = d / "meta.json"
        if d.is_dir() and mf.is_file():
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
                out.append({"id": m["id"], "label": m.get("label", ""), "created_at": m.get("created_at", ""), "file_count": m.get("file_count", 0)})
            except Exception:
                continue
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS 外科手术变更范围锁与快照回滚工具")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot", help="修改前保存项目快照")
    p_snap.add_argument("--project-root", default=".")
    p_snap.add_argument("--label", default="change-backup")

    p_ver = sub.add_parser("verify", help="修改后校验白名单防误伤 B/C 及三端同源")
    p_ver.add_argument("--project-root", default=".")
    p_ver.add_argument("--snapshot", default="latest")
    p_ver.add_argument("--allow", required=True, help="逗号分隔的允许修改相对路径或通配符")
    p_ver.add_argument("--auto-restore-stray", action="store_true", help="兼容旧命令，仅报告差异，不再写文件")
    p_ver.add_argument("--json", action="store_true")

    p_ls = sub.add_parser("list", help="查看所有历史快照")
    p_ls.add_argument("--project-root", default=".")

    p_rb = sub.add_parser("rollback", help="预览或按文件恢复指定快照")
    p_rb.add_argument("--project-root", default=".")
    p_rb.add_argument("--snapshot", required=True)
    p_rb.add_argument("--restore", action="append", help="确认恢复的相对路径，可重复指定")
    p_rb.add_argument("--dry-run", action="store_true", help="预览变更，不修改磁盘")
    p_rb.add_argument("--include-docs", action="store_true", help="允许恢复指定的项目记忆文件")

    p_pr = sub.add_parser("prune", help="清理多余历史快照防止仓库膨胀")
    p_pr.add_argument("--project-root", default=".")
    p_pr.add_argument("--keep", type=int, default=5, help="保留最近 N 份快照（默认 5）")

    args = ap.parse_args()
    proj = Path(args.project_root).resolve()

    if args.cmd == "snapshot":
        meta = create_snapshot(proj, label=args.label)
        print(f"✅ 已保存修改前快照：{meta['id']}（{meta['file_count']} 个文件）")
        return 0

    if args.cmd == "list":
        snaps = list_snapshots(proj)
        if not snaps:
            print("暂无历史快照")
            return 0
        for s in snaps:
            print(f"  - {s['id']} | {s['created_at']} | {s['file_count']} 文件 | {s['label']}")
        return 0

    if args.cmd == "prune":
        res = prune_snapshots(proj, keep=args.keep)
        print(f"🧹 快照清理完成：清理 {res['pruned']} 份旧快照，保留最近 {res['kept']} 份")
        return 0

    if args.cmd == "rollback":
        try:
            res = rollback_snapshot(proj, args.snapshot, dry_run=args.dry_run,
                                    include_docs=args.include_docs, restore=args.restore)
        except (OSError, ValueError, KeyError) as exc:
            print(f"恢复失败：{exc}", file=sys.stderr)
            return 1
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.cmd == "verify":
        allow = [x.strip() for x in args.allow.split(",") if x.strip()]
        res = verify_scope(proj, args.snapshot, allow_patterns=allow, auto_restore_stray=args.auto_restore_stray)
        if args.auto_restore_stray:
            print("--auto-restore-stray 已停用，仅报告差异", file=sys.stderr)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            if res["ok"]:
                print(f"✅ 变更范围锁通过：改动严格限定在白名单内（允许改动 {len(res['allowed_modified'])} 个文件）")
            else:
                print(
                    f"⚠️ 检测到范围越界/锚点丢失/同步缺失：误改={res['stray_modified']} 误增={res['stray_added']} "
                    f"误删={res['stray_deleted']} 丢失菜单={res['lost_nav_anchors']} 丢失UC={res['lost_uc_anchors']} 同源告警={res['sync_warnings']}"
                )
        if res["ok"]:
            return 0
        return 1

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as exc:
        print(f"快照操作失败：{exc}", file=sys.stderr)
        raise SystemExit(1)
