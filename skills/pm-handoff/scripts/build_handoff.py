#!/usr/bin/env python3
"""
PM-OS Handoff Engine — 研发与测试交接包自动编译器
校验交付物齐套性，并从单一事实源 <feature>.spec.yaml 自动提取：
  1. 后端架构与数据库硬清单（实体/幂等键/金额精度/异步事件/越权表达式）
  2. 前端体验与异常四元组错误码映射表
  3. QA 回归清单与灰度 1 分钟回滚预案

用法：
  python3 scripts/build_handoff.py <feature.spec.yaml> -o docs/06-handoff/研发交接说明-v1.0.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

MONEY_FIELD_RE = re.compile(r"(amount|price|fee|balance|cost|money|fen|yuan|pay|refund|total)", re.IGNORECASE)


def _cell(val: Any) -> str:
    return str(val if val is not None else "-").replace("|", "\\|").replace("\r\n", "<br/>").replace("\n", "<br/>")

_SELF_DIR = Path(__file__).resolve().parent
_PRD_SCRIPTS = _SELF_DIR.parent.parent / "pm-prd" / "scripts"
if _PRD_SCRIPTS.exists() and str(_PRD_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_PRD_SCRIPTS))
from yaml_lite import loads_yaml


def build_handoff_markdown(spec: Dict[str, Any], spec_path: Path, project_root: Path) -> str:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    title = meta.get("title", "未命名需求")
    version = meta.get("version", "v1.0")
    today = dt.date.today().isoformat()

    proto_dir = project_root / "prototype"
    is_singlefile = (proto_dir / "index.html").exists() and not (proto_dir / "package.json").exists()
    has_guard = (proto_dir / "src" / "spec-generated.ts").exists()
    if is_singlefile and not has_guard:
        try:
            has_guard = "STATE_MACHINES" in (proto_dir / "index.html").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            has_guard = False

    stray_scripts = list((project_root / "scripts").glob("apply_*.py")) if (project_root / "scripts").is_dir() else []
    stray_doc_scripts = list((project_root / "docs").rglob("*.py")) if (project_root / "docs").is_dir() else []
    stray_doc_scripts = [p for p in stray_doc_scripts if "03-redteam" not in p.parts]
    stray_backend = (proto_dir / "backend").is_dir() and not (proto_dir / "backend" / "main.py").exists()

    # 若 docs/02-prd/diagrams/*.svg 存在且 06-handoff 下有 PRD*.md，自动同步 diagrams/*.svg 防止 06-handoff 断链
    handoff_dir = project_root / "docs" / "06-handoff"
    src_diag_dir = project_root / "docs" / "02-prd" / "diagrams"
    if handoff_dir.is_dir() and src_diag_dir.is_dir() and any(handoff_dir.glob("PRD*.md")):
        dst_diag_dir = handoff_dir / "diagrams"
        dst_diag_dir.mkdir(parents=True, exist_ok=True)
        for sf in src_diag_dir.glob("*.svg"):
            shutil.copy2(sf, dst_diag_dir / sf.name)

    broken_handoff_links = False
    if handoff_dir.is_dir():
        for hmd in handoff_dir.glob("PRD*.md"):
            htxt = hmd.read_text(encoding="utf-8", errors="ignore")
            for rel_link in re.findall(r"\]\((?:\./)?(diagrams/[^)]+)\)", htxt):
                if not (handoff_dir / rel_link).exists():
                    broken_handoff_links = True
                    break

    workspace_clean = (not stray_scripts) and (not stray_doc_scripts) and (not stray_backend) and (not broken_handoff_links)
    checks = [
        ("Spec-IR 规格", spec_path.exists()),
        ("HTML PRD", any((project_root / "docs" / "06-handoff").glob("*.html")) if (project_root / "docs" / "06-handoff").is_dir() else False),
        ("OpenAPI 契约", (project_root / "docs" / "06-handoff" / "openapi.yaml").exists()),
        ("状态机 Guard", has_guard),
        ("可运行原型", (proto_dir / "index.html").exists() if is_singlefile else proto_dir.is_dir()),
        ("目录洁净", workspace_clean),
    ]
    check_line = " ｜ ".join(f"{'✅' if ok else '⚠️ 需关注'} {name}" for name, ok in checks)

    if is_singlefile:
        launch_cmd = "`open prototype/index.html`（双击直开零构建单文件；或 `python3 -m http.server 5173 --directory prototype`）"
    else:
        launch_cmd = "`cd prototype && npm install && npm run dev`（或双击离线打包单文件 `prototype/dist/index.html`）" + (
            "（后端：`cd prototype/backend && python3 main.py`）" if (proto_dir / "backend" / "main.py").exists() else ""
        )

    lines: List[str] = [
        f"# {title} 研发与测试交接说明（{version}）",
        "",
        f"> 生成日期：`{today}` ｜ 单一事实源：`{spec_path.name}`（由 `build_handoff.py` 自动编译）",
        "",
        "## 1. 交付产物齐套性检查与本地启动",
        f"- **齐套性扫描**：{check_line}",
        f"- **原型启动**：{launch_cmd}",
        "",
        "## 2. 后端架构与数据库硬清单",
        "| 实体 ID | 幂等键 / 唯一约束 | 金额/精度字段 | 异步事件与补偿 |",
        "| :--- | :--- | :--- | :--- |",
    ]

    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    sm_entity_map = {
        str(sm.get("id")): str(sm.get("entity") or "")
        for sm in (spec.get("state_machines") or [])
        if isinstance(sm, dict) and sm.get("id")
    }

    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id", "-"))
        idem = _cell(ent.get("idempotency_key") or "-")
        uniques = [str(f.get("name")) for f in (ent.get("fields") or []) if isinstance(f, dict) and f.get("unique")]
        money_flds = [
            f"{f.get('name')}:{f.get('type')}({f.get('precision', '-')})"
            for f in (ent.get("fields") or [])
            if isinstance(f, dict) and (f.get("precision") or MONEY_FIELD_RE.search(str(f.get("name", ""))))
        ]
        rel_events = [
            e for e in events
            if sm_entity_map.get(str(e.get("state_machine") or "")) == eid
            or eid.lower() in str(e.get("name", "")).lower()
            or not e.get("state_machine")
        ]
        ev_summary = "；".join(
            f"`{_cell(e.get('id'))}`({_cell(e.get('delivery_mode', '-'))}/{_cell(e.get('idempotency_key', '-'))})"
            for e in rel_events
        ) or "-"
        lines.append(
            f"| `{_cell(eid)}` | 幂等键 `{idem}`；唯一 `{_cell(', '.join(uniques) or '-')}` | "
            f"`{_cell(', '.join(money_flds) or '-')}` | {ev_summary} |"
        )

    lines.extend(["", "### 越权校验与数据隔离表达式（RBAC）"])
    for r in spec.get("roles") or []:
        if not isinstance(r, dict):
            continue
        lines.append(f"- **`{r.get('id')}`（{r.get('name')}）**：`{r.get('data_scope', '-')}` ｜ 审批分离：{r.get('approval_separation', '-')}")

    lines.extend([
        "",
        "## 3. 前端体验与异常四元组速查表",
        "| 用例 | 类别 | 错误码 | 前端人话提示 | 后端处理与回滚 |",
        "| :--- | :---: | :--- | :--- | :--- |",
    ])
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict):
            continue
        uc_id = uc.get("id", "-")
        for ex in uc.get("exceptions") or []:
            if not isinstance(ex, dict):
                continue
            msg = _cell(ex.get("user_message", "-"))
            hdl = _cell(ex.get("handling", "-"))
            lines.append(
                f"| `{_cell(uc_id)}` | `{_cell(ex.get('category', '-'))}` | `{_cell(ex.get('error_code', '-'))}` | {msg} | {hdl} |"
            )

    rollout = meta.get("rollout") if isinstance(meta.get("rollout"), dict) else {}
    oos = meta.get("out_of_scope") or []
    qa_cmd_parts = []
    if is_singlefile:
        qa_cmd_parts.append("Playwright 真浏览器打开 `prototype/index.html` 全闭环验收 + `spec_lint.py --prototype-dir prototype/`")
    if (proto_dir / "tests" / "redteam.spec.ts").exists():
        qa_cmd_parts.append("`cd prototype && npx playwright test`")
    if (proto_dir / "backend" / "test_spec_attacks.py").exists():
        qa_cmd_parts.append("`pytest prototype/backend/test_spec_attacks.py`")
    qa_cmd = " + ".join(qa_cmd_parts) or "对照 `docs/03-redteam/test-cases.json` 执行回归测试"
    lines.extend([
        "",
        "## 4. QA 回归重点与灰度 1 分钟回滚",
        f"- **自动化回归**：{qa_cmd}",
        f"- **灰度开关（Feature Flag）**：`{rollout.get('feature_flag', '待配置')}`",
        f"- **存量兼容策略**：{rollout.get('legacy_migration', '-')}",
        f"- **1 分钟回滚预案**：{rollout.get('rollback_plan', '-')}",
        "",
        "### 本期明确不做（Out of Scope，严禁研发擅自扩 scope）",
    ])
    for item in oos:
        lines.append(f"- {item}")
    if not oos:
        lines.append("- 无")

    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="从 Spec IR 自动编译《研发与测试交接说明》")
    ap.add_argument("spec", help="输入 *.spec.yaml 路径")
    ap.add_argument("-o", "--output", required=True, help="输出 Markdown 路径")
    ap.add_argument("--project-root", help="项目根目录（用于齐套性扫描，默认自动从输出/当前目录推断）")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    if not spec_path.exists():
        print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
        return 1
    spec = loads_yaml(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        print("❌ Spec 根节点必须为映射对象", file=sys.stderr)
        return 1

    out = Path(args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.project_root:
        proj_root = Path(args.project_root).resolve()
    else:
        inferred = None
        for parent in [out.parent, *out.parents]:
            if (parent / "docs").is_dir() or (parent / "prototype").is_dir():
                inferred = parent
                break
        proj_root = inferred or Path.cwd()
    out.write_text(build_handoff_markdown(spec, spec_path, proj_root), encoding="utf-8")
    print(f"✅ 已编译研发与测试交接说明: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
