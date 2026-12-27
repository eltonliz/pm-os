"""核对按需求、版本和阶段保存的独立评审回传。宿主负责核实消息来源。"""
from __future__ import annotations

import json
import re
from pathlib import Path


def _is_safe_regular_file(base: Path, target: Path) -> bool:
    """校验 target 位于 base 内且从 base 到 target 每一级相对路径均非符号链接（兼容 macOS /tmp -> /private/tmp）。"""
    try:
        base_res = base.resolve()
        target_res = target.resolve()
        if not target_res.is_relative_to(base_res):
            return False
        rel = target.relative_to(base)
        cur = base
        for part in rel.parts:
            cur = cur / part
            if cur.is_symlink():
                return False
        return target.is_file()
    except (OSError, ValueError):
        return False


def required_members(spec, stage):
    if stage == "demo":
        return ["ux-reviewer"]
    members = ["redteam-breaker", "redteam-bypasser", "arch-reviewer"]
    meta = spec["meta"]
    entity_names = " ".join(str(e.get("name", "")) for e in (spec.get("entities") or []) if isinstance(e, dict))
    uc_titles = " ".join(str(u.get("title", "")) for u in (spec.get("use_cases") or []) if isinstance(u, dict))
    scope = " ".join(
        [str(meta.get(k, "")) for k in ("domains", "title", "objective")] + [entity_names, uc_titles]
    )
    if spec.get("ai_spec") or re.search(r"ai_product|\bai\b|人工智能|大模型|智能体|RAG|LLM", scope, re.I):
        members.append("ai-eval-reviewer")
    if meta.get("requires_compliance") or re.search(
            r"finance|banking|healthcare|medical|privacy|government|cross.border|tax|金融|医疗|政务|跨境|税票|隐私|放款|病历|处方", scope, re.I):
        members.append("compliance-reviewer")
    return members


def templates(spec, stage, record):
    result = {}
    for name in required_members(spec, stage):
        item = dict(reviewer=name, stage=stage, spec_id=record["spec_id"],
                    version=spec["meta"].get("version", ""), source_spec_sha256=record["source_spec_sha256"],
                    status="pending", message_id="", summary="", issues=[])
        if stage == "demo":
            item["prototype_sha256"] = record["prototype_sha256"]
        result[name] = item
    return result


def _filled(obj, keys):
    return all(isinstance(obj.get(k), str) and obj[k].strip() not in
               {"", "待定", "待确认", "TODO", "TBD", "pending"} for k in keys)


def issues_closed(issues):
    if not isinstance(issues, list):
        return False
    seen = set()
    for issue in issues:
        if not isinstance(issue, dict) or not _filled(issue, (
                "id", "owner", "summary", "decision", "fix", "residual", "recheck")):
            return False
        if issue["id"] in seen or issue.get("severity") not in ("P0", "P1", "P2"):
            return False
        seen.add(issue["id"])
        if issue.get("status") == "fixed" and issue["recheck"] == "passed":
            continue
        if (issue.get("status") == "accepted" and issue["severity"] != "P0"
                and issue["recheck"] == "accepted" and _filled(issue, ("approved_by",))
                and issue["residual"].strip() != "无"):
            continue
        return False
    return True


def check_members(folder: Path, expected, result):
    members = result.get("members")
    if not isinstance(members, dict):
        members = {}
    checks = [("独立评审成员齐全", set(members) == set(expected))]
    seen = set()
    for name, template in expected.items():
        item = members.get(name)
        path = folder / "receipts" / (name + ".json")
        receipt_ok = True
        # 单点记录优先：若存在 receipts/<name>.json 则核对一致，不强制把同一对象镜像复制两份。
        if path.exists() or path.is_symlink():
            raw = None
            if _is_safe_regular_file(folder, path):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                except (ValueError, OSError):
                    pass
            receipt_ok = (raw == item)
        mid = str(item.get("message_id") or "").strip() if isinstance(item, dict) else ""
        mid_ok = bool(mid) and (mid not in seen)
        ok = (isinstance(item, dict) and receipt_ok
              and all(item.get(k) == v for k, v in template.items() if k not in
                      ("summary", "message_id", "issues", "status"))
              and item.get("status") == "passed" and _filled(item, ("summary", "version", "message_id"))
              and mid_ok and issues_closed(item.get("issues")))
        if ok and mid:
            seen.add(mid)
        checks.append((f"{name} 当期独立回传及问题复审", ok))
    return checks
