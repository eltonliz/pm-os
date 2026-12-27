#!/usr/bin/env python3
"""
PM-OS 自动避坑指南引擎（Pitfall Guard Engine）
实现「错一次 → 结构化沉淀 → 事前注入 → 事后自动扫描拦截」闭环：
  - 全局避坑库：~/.pm-os/pitfalls.yml（可通过环境变量 PM_OS_HOME 重定向，跨所有项目生效）
  - 项目避坑库：<project_root>/docs/99-memory/PITFALLS.yml（仅当前项目生效）

零第三方依赖，复用 skills/pm-prd/scripts/yaml_lite.py。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
_YAML_DIRS = [
    Path(__file__).resolve().parent,
    PLUGIN_ROOT / "skills" / "pm-prd" / "scripts",
    PLUGIN_ROOT.parent / "pm-prd" / "scripts",
]
for _yd in _YAML_DIRS:
    if (_yd / "yaml_lite.py").is_file() and str(_yd) not in sys.path:
        sys.path.insert(0, str(_yd))
        break
from yaml_lite import dumps_yaml, loads_yaml

VALID_STAGES = ("all", "discover", "plan", "prd", "redteam", "ux", "prototype", "change", "handoff", "qa", "launch")

DEFAULT_BASELINE_PITFALLS: List[Dict[str, Any]] = [
    {
        "id": "PIT-BASE-01",
        "stage": "prototype",
        "severity": "P1",
        "status": "active",
        "scope": "builtin",
        "mistake": "原型页面、Toast 提示、配置中心、PRD 抽屉右上角或表头直接暴露 ERR_* 错误码、路由 slug 或数据库字段名",
        "root_cause": "研发契约字段未与前端业务展示分离，导致业务评审人看不懂",
        "rule": "面向用户与业务评审的原型界面、弹窗、Toast、配置项、筛选与 PRD 正文必须使用纯中文业务语言，严禁露出 ERR_*、external_userid、feature.* 或英文路由标识；错误码与配置键统一放在 PRD 附录。",
        "auto_check": {
            "type": "forbidden_regex",
            "pattern": r"""(?:>[^<]*|['"`][^'"`\n]{0,80})\b(?:ERR_[A-Z0-9_]{3,}|external_userid|feature\.\*)\b""",
            "target": "prototype_jsx",
        },
    },
    {
        "id": "PIT-BASE-02",
        "stage": "prototype",
        "severity": "P1",
        "status": "active",
        "scope": "builtin",
        "mistake": "数据表格列表页缺少查询按钮、重置按钮或底部分页栏，移动端端视图拉成桌面宽屏",
        "root_cause": "未复用标准组件套件且缺少列表控件硬门禁",
        "rule": "所有带表格的列表页必须复用 FilterBar（关键词+多维筛选+显式「查询」和「重置」按钮）与 PaginationBar（总条数/每页条数/上下页）；H5/小程序端必须使用 MobilePhoneFrame 392px 真机壳。",
        "auto_check": {
            "type": "none",
            "pattern": "",
            "target": "prototype_jsx",
        },
    },
    {
        "id": "PIT-BASE-03",
        "stage": "change",
        "severity": "P0",
        "status": "active",
        "scope": "builtin",
        "mistake": "修改 A 功能或增删字段时顺手改动/删除无关页面 B/C，或改完原型忘记同步主 PRD 与抽屉 PRD",
        "root_cause": "缺乏改动白名单锁定及 Spec→PRD/抽屉同源重编约束",
        "rule": "局部修改前必须通过 change_scope_guard.py snapshot 锁定允许修改的文件范围，改完执行 verify；增删字段或规则必须同步更新 Spec、主 PRD 与 PrdDrawer。",
        "auto_check": {
            "type": "none",
            "pattern": "",
            "target": "change",
        },
    },
    {
        "id": "PIT-BASE-04",
        "stage": "prd",
        "severity": "P1",
        "status": "active",
        "scope": "builtin",
        "mistake": "PRD 中放置指向 diagrams/*.html 的超链接且缺少核心时序图，在 AI 工具内点击打不开或显示乱码/源码",
        "root_cause": "AI 工具 Markdown 预览不支持跳转本地 HTML 图表及全屏原始 Mermaid",
        "rule": "必须生成 7 类纯中文独立 .svg（DIAG-00 ~ DIAG-06，含核心业务闭环流程图与核心交互时序图）并用 ![图名](./diagrams/xxx.svg) 直接内嵌进 PRD，严禁在 PRD Markdown 中使用 diagrams/*.html 链接。",
        "auto_check": {
            "type": "forbidden_regex",
            "pattern": r"\]\((?:\./)?diagrams/[^)]+\.html\)",
            "target": "prd_md",
        },
    },
]


def get_pm_os_home() -> Path:
    env_home = os.environ.get("PM_OS_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser()
    return Path.home() / ".pm-os"


def global_pitfalls_path() -> Path:
    return get_pm_os_home() / "pitfalls.yml"


def project_pitfalls_path(project_root: Path) -> Path:
    return project_root / "docs" / "99-memory" / "PITFALLS.yml"


def _read_yaml_pitfalls(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = loads_yaml(path.read_text(encoding="utf-8"), strict=True)
    except Exception as exc:
        raise ValueError(f"避坑库 YAML 解析失败，拒绝用空列表覆盖原文件：{path}：{exc}") from exc
    if isinstance(data, dict):
        items = data.get("pitfalls")
        return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def _read_disabled_builtins(path: Path) -> List[str]:
    if not path.is_file():
        return []
    try:
        data = loads_yaml(path.read_text(encoding="utf-8"), strict=True)
    except Exception as exc:
        raise ValueError(f"避坑库 YAML 解析失败：{path}：{exc}") from exc
    if isinstance(data, dict):
        vals = data.get("disabled_builtins")
        if isinstance(vals, list):
            return [str(x) for x in vals if str(x).strip()]
    return []


def _write_yaml_pitfalls(
    path: Path,
    items: List[Dict[str, Any]],
    doc_title: str,
    disabled_builtins: Optional[List[str]] = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if disabled_builtins is None:
        disabled_builtins = _read_disabled_builtins(path)
    payload = {
        "schema_version": 1,
        "title": doc_title,
        "updated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pitfalls": items,
    }
    if disabled_builtins:
        payload["disabled_builtins"] = sorted({str(x) for x in disabled_builtins if str(x).strip()})
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(dumps_yaml(payload), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def load_pitfalls(
    project_root: Optional[Path] = None,
    stage: Optional[str] = None,
    include_disabled: bool = False,
    include_builtin: bool = True,
) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    if include_builtin:
        for item in DEFAULT_BASELINE_PITFALLS:
            by_id[str(item["id"])] = dict(item)

    for item in _read_yaml_pitfalls(global_pitfalls_path()):
        pid = str(item.get("id") or "").strip()
        if pid:
            by_id[pid] = item

    if project_root:
        for item in _read_yaml_pitfalls(project_pitfalls_path(project_root)):
            pid = str(item.get("id") or "").strip()
            if pid:
                by_id[pid] = item

    # 项目级 disabled_builtins 只影响当前项目，不污染全局内置规则。
    disabled_builtins = set(_read_disabled_builtins(global_pitfalls_path()))
    if project_root:
        disabled_builtins |= set(_read_disabled_builtins(project_pitfalls_path(project_root)))
    for pid in disabled_builtins:
        if pid in by_id:
            by_id[pid] = dict(by_id[pid], status="disabled")

    out: List[Dict[str, Any]] = []
    for item in by_id.values():
        if not include_disabled and str(item.get("status", "active")).lower() != "active":
            continue
        st = str(item.get("stage") or "all").lower()
        if stage and stage != "all" and st not in ("all", stage.lower()):
            continue
        out.append(item)
    return out


def _next_id(existing: List[Dict[str, Any]], scope: str = "project") -> str:
    prefix = "GPIT" if str(scope).lower() == "global" else "PPIT"
    max_num = 0
    for it in existing:
        m = re.match(rf"^{prefix}-(\d+)$", str(it.get("id") or ""))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}-{max_num + 1:03d}"


def _norm_key(text: str) -> str:
    return re.sub(r"[\s，。、；：！？,.;:!?\-_`'\"]+", "", str(text or "").lower())


def add_pitfall(
    stage: str,
    mistake: str,
    rule: str,
    root_cause: str = "",
    severity: str = "P1",
    scope: str = "project",
    pattern: str = "",
    pattern_type: str = "none",
    target: str = "all",
    project_root: Optional[Path] = None,
    pid: str = "",
    confirm_global: bool = False,
    confirm_p0: bool = False,
) -> Dict[str, Any]:
    st = stage.lower().strip()
    if st not in VALID_STAGES:
        raise ValueError(f"无效 stage: {stage}，可选: {', '.join(VALID_STAGES)}")
    sev = severity.upper().strip()
    if sev not in ("P0", "P1"):
        sev = "P1"

    if scope == "global" and not confirm_global:
        raise PermissionError("写入全局避坑库会影响本机所有项目，必须先经用户明确确认并传入 confirm_global=True / --confirm-global。")
    if sev == "P0" and not confirm_p0:
        raise PermissionError("将避坑规则设为 P0 会直接阻断下游校验与编译，必须先经用户明确确认并传入 confirm_p0=True / --confirm-p0。")

    if pattern and pattern_type in ("", "none"):
        pattern_type = "forbidden_regex"
    if pattern and pattern_type in ("forbidden_regex", "required_regex"):
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"auto_check 正则表达式语法无效: {exc}") from exc

    if scope == "project":
        resolved_proj = project_root or Path.cwd()
        store_path = project_pitfalls_path(resolved_proj)
        doc_title = f"{resolved_proj.name} 项目专属避坑指南"
    else:
        store_path = global_pitfalls_path()
        doc_title = "PM-OS 全局自动避坑指南（跨项目持久生效）"

    existing = _read_yaml_pitfalls(store_path)
    norm_rule = _norm_key(rule)
    norm_mistake = _norm_key(mistake)

    # Deduplicate / update matching rule or explicit id
    for idx, it in enumerate(existing):
        same_id = bool(pid and str(it.get("id")) == pid)
        same_meaning = bool(
            (norm_rule and _norm_key(str(it.get("rule") or "")) == norm_rule)
            or (norm_mistake and _norm_key(str(it.get("mistake") or "")) == norm_mistake)
        )
        if same_id or same_meaning:
            it["stage"] = st
            it["severity"] = sev
            it["mistake"] = mistake.strip()
            it["root_cause"] = root_cause.strip() or it.get("root_cause", "")
            it["rule"] = rule.strip()
            it["status"] = "active"
            it["hits"] = int(it.get("hits") or 1) + 1
            if pattern:
                it["auto_check"] = {"type": pattern_type or "forbidden_regex", "pattern": pattern, "target": target}
            existing[idx] = it
            _write_yaml_pitfalls(store_path, existing, doc_title)
            return {"action": "updated", "item": it, "path": str(store_path)}

    new_id = pid.strip() or _next_id(existing, scope=scope)
    entry: Dict[str, Any] = {
        "id": new_id,
        "stage": st,
        "severity": sev,
        "status": "active",
        "scope": scope,
        "hits": 1,
        "created_at": dt.date.today().isoformat(),
        "mistake": mistake.strip(),
        "root_cause": root_cause.strip() or "需求边界或规则未固化为前置检查",
        "rule": rule.strip(),
        "auto_check": {
            "type": pattern_type if pattern else "none",
            "pattern": pattern,
            "target": target,
        },
    }
    existing.append(entry)
    _write_yaml_pitfalls(store_path, existing, doc_title)
    return {"action": "created", "item": entry, "path": str(store_path)}


def set_pitfall_status(
    pid: str,
    status: str,
    project_root: Optional[Path] = None,
    confirm_global: bool = False,
) -> bool:
    pid = str(pid).strip()
    is_builtin = any(str(bi.get("id")) == pid for bi in DEFAULT_BASELINE_PITFALLS)
    if is_builtin and status == "disabled":
        if confirm_global:
            gpath = global_pitfalls_path()
            dis = _read_disabled_builtins(gpath)
            if pid not in dis:
                dis.append(pid)
            _write_yaml_pitfalls(gpath, _read_yaml_pitfalls(gpath), "PM-OS 全局自动避坑指南（跨项目持久生效）", dis)
            return True
        if project_root is not None:
            ppath = project_pitfalls_path(project_root)
            dis = _read_disabled_builtins(ppath)
            if pid not in dis:
                dis.append(pid)
            _write_yaml_pitfalls(ppath, _read_yaml_pitfalls(ppath), f"{project_root.name} 项目专属避坑指南", dis)
            return True
        raise PermissionError(
            "禁用内置避坑规则默认不能写入全局库：请传入 --confirm-global 显式确认全局禁用，"
            "或使用 --project-root / 当前项目仅写入项目级 disabled_builtins。"
        )
    if is_builtin and status == "active":
        changed = False
        if project_root is not None:
            ppath = project_pitfalls_path(project_root)
            dis = _read_disabled_builtins(ppath)
            if pid in dis:
                new_dis = [x for x in dis if x != pid]
                _write_yaml_pitfalls(ppath, _read_yaml_pitfalls(ppath), f"{project_root.name} 项目专属避坑指南", new_dis)
                changed = True
        gpath = global_pitfalls_path()
        gdis = _read_disabled_builtins(gpath)
        if pid in gdis:
            if not confirm_global:
                raise PermissionError(
                    f"重新启用全局禁用的内置避坑规则 {pid} 需要显式传入 --confirm-global。"
                )
            new_gdis = [x for x in gdis if x != pid]
            _write_yaml_pitfalls(gpath, _read_yaml_pitfalls(gpath), "PM-OS 全局自动避坑指南（跨项目持久生效）", new_gdis)
            changed = True
        if changed:
            return True

    changed = False
    gpath = global_pitfalls_path()
    paths: List[Tuple[Path, bool]] = [(gpath, True)]
    if project_root:
        paths.append((project_pitfalls_path(project_root), False))

    for p, is_global_store in paths:
        items = _read_yaml_pitfalls(p)
        has_pid = any(str(it.get("id")) == pid for it in items)
        if not has_pid:
            continue
        if is_global_store and not confirm_global:
            raise PermissionError(
                f"修改全局避坑规则 {pid} 的状态必须显式传入 --confirm-global。"
            )
        for it in items:
            if str(it.get("id")) == pid:
                it["status"] = status
                changed = True
        _write_yaml_pitfalls(p, items, "PM-OS 全局自动避坑指南（跨项目持久生效）" if is_global_store else "PM-OS 避坑指南")

    return changed


def scan_text_against_pitfalls(
    text: str,
    stage: str,
    target_kind: str = "all",
    project_root: Optional[Path] = None,
) -> List[Dict[str, str]]:
    findings: List[Dict[str, str]] = []
    pitfalls = load_pitfalls(project_root=project_root, stage=stage, include_disabled=False, include_builtin=True)
    for it in pitfalls:
        ac = it.get("auto_check")
        if not isinstance(ac, dict):
            continue
        chk_type = str(ac.get("type") or "none").lower()
        pat = str(ac.get("pattern") or "")
        ac_target = str(ac.get("target") or "all").lower()
        if chk_type == "none" or not pat:
            continue
        if ac_target != "all" and target_kind != "all" and ac_target != target_kind.lower():
            continue

        pid = str(it.get("id") or "PIT-CUSTOM")
        sev = str(it.get("severity") or "P1")
        rule_txt = str(it.get("rule") or it.get("mistake") or "")

        if chk_type == "forbidden_regex":
            if len(pat) > 512:
                continue
            try:
                m = re.search(pat, text, flags=re.MULTILINE)
            except re.error:
                continue
            if m:
                snippet = re.sub(r"\s+", " ", m.group(0)).strip()[:60]
                findings.append(
                    {
                        "code": pid,
                        "severity": sev,
                        "message": f"命中避坑规则 {pid}（匹配: {snippet}）—— {rule_txt}",
                    }
                )
        elif chk_type == "required_regex":
            try:
                matched = bool(re.search(pat, text, flags=re.MULTILINE))
            except re.error:
                continue
            if not matched:
                findings.append(
                    {
                        "code": pid,
                        "severity": sev,
                        "message": f"未满足避坑必含要求 {pid} —— {rule_txt}",
                    }
                )
        elif chk_type == "required_text":
            if pat not in text:
                findings.append(
                    {
                        "code": pid,
                        "severity": sev,
                        "message": f"缺少避坑必含文案/元素「{pat}」（{pid}）—— {rule_txt}",
                    }
                )
    return findings


def format_brief(stage: str = "all", project_root: Optional[Path] = None, limit: int = 8) -> str:
    items = load_pitfalls(project_root=project_root, stage=stage, include_disabled=False, include_builtin=True)
    if not items:
        return ""
    lines = [f"【PM-OS 生效避坑红线（共 {len(items)} 条）】"]
    for it in items[:limit]:
        lines.append(f"- [{it.get('id')}][{it.get('severity', 'P1')}][{it.get('stage', 'all')}] {it.get('rule')}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS 自动避坑指南引擎 CLI")
    ap.add_argument("--project-root", default="", help="项目根目录（用于读写 docs/99-memory/PITFALLS.yml）")
    ap.add_argument("--stage", default="all", help="筛选阶段（all|discover|prd|ux|prototype|change|handoff|qa）")
    ap.add_argument("--list", action="store_true", help="列出生效中的避坑规则")
    ap.add_argument("--brief", action="store_true", help="输出供 Hook/Prompt 注入的精简摘要")
    ap.add_argument("--add", action="store_true", help="新增或去重更新一条避坑规则")
    ap.add_argument("--disable", default="", help="停用指定编号（如 PIT-001）")
    ap.add_argument("--enable", default="", help="重新启用指定编号")
    ap.add_argument("--mistake", default="", help="曾犯错误")
    ap.add_argument("--root-cause", default="", help="根因分析")
    ap.add_argument("--rule", default="", help="下次必做硬规则")
    ap.add_argument("--severity", default="P1", help="严重级别（默认 P1；设 P0 须配合 --confirm-p0）")
    ap.add_argument("--scope", default="project", choices=["project", "global"], help="生效范围（默认 project；写 global 须配合 --confirm-global）")
    ap.add_argument("--confirm-global", action="store_true", help="显式确认写入全局跨项目避坑库")
    ap.add_argument("--confirm-p0", action="store_true", help="显式确认将该避坑规则设为 P0 阻断级别")
    ap.add_argument("--pattern", default="", help="可选：自动校验正则或必含文本（未指定类型时默认 forbidden_regex）")
    ap.add_argument("--pattern-type", default="none", choices=["none", "forbidden_regex", "required_regex", "required_text"])
    ap.add_argument("--target", default="all", choices=["all", "prd_md", "spec_yaml", "prototype_jsx", "change"])
    args = ap.parse_args()

    proj = Path(args.project_root).resolve() if args.project_root else None

    if args.add:
        if not args.mistake.strip() or not args.rule.strip():
            print("❌ --add 模式必须提供 --mistake 与 --rule", file=sys.stderr)
            return 1
        try:
            res = add_pitfall(
                stage=args.stage,
                mistake=args.mistake,
                rule=args.rule,
                root_cause=args.root_cause,
                severity=args.severity,
                scope=args.scope,
                pattern=args.pattern,
                pattern_type=args.pattern_type if args.pattern else "none",
                target=args.target,
                project_root=proj,
                confirm_global=args.confirm_global,
                confirm_p0=args.confirm_p0,
            )
        except (PermissionError, ValueError) as exc:
            print(f"🛑 已拦截写入：{exc}", file=sys.stderr)
            return 1
        it = res["item"]
        verb = "新增" if res["action"] == "created" else "去重强化"
        print(f"✅ 已{verb}避坑规则 {it['id']}（{it['scope']} / {it['stage']}）→ {res['path']}")
        return 0

    if args.disable:
        disable_proj = proj
        if (args.disable.strip().startswith(("PIT-BASE-", "PPIT-"))) and not args.confirm_global and disable_proj is None:
            disable_proj = Path.cwd()
        try:
            ok = set_pitfall_status(
                args.disable.strip(), "disabled", project_root=disable_proj, confirm_global=args.confirm_global
            )
        except (PermissionError, ValueError) as exc:
            print(f"🛑 已拦截禁用：{exc}", file=sys.stderr)
            return 1
        print(f"{'✅ 已停用' if ok else '⚠️ 未找到'} {args.disable}")
        return 0 if ok else 1

    if args.enable:
        enable_proj = proj
        if (args.enable.strip().startswith(("PIT-BASE-", "PPIT-"))) and enable_proj is None:
            enable_proj = Path.cwd()
        try:
            ok = set_pitfall_status(
                args.enable.strip(), "active", project_root=enable_proj, confirm_global=args.confirm_global
            )
        except (PermissionError, ValueError) as exc:
            print(f"🛑 已拦截启用：{exc}", file=sys.stderr)
            return 1
        print(f"{'✅ 已启用' if ok else '⚠️ 未找到'} {args.enable}")
        return 0 if ok else 1

    try:
        if args.brief:
            print(format_brief(stage=args.stage, project_root=proj))
            return 0

        items = load_pitfalls(project_root=proj, stage=args.stage, include_disabled=False, include_builtin=True)
    except ValueError as exc:
        print(f"❌ 避坑库解析失败：{exc}", file=sys.stderr)
        return 1
    print(f"📘 PM-OS 生效避坑指南（阶段={args.stage}，共 {len(items)} 条）：")
    for it in items:
        ac = it.get("auto_check") or {}
        auto_str = f" [自动门禁:{ac.get('type')}]" if ac.get("type") not in (None, "none") else ""
        print(f"  - {it['id']} [{it.get('severity','P1')}][{it.get('stage')}][{it.get('scope','global')}]{auto_str}")
        print(f"    曾犯：{it.get('mistake')}")
        print(f"    规则：{it.get('rule')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
