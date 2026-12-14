#!/usr/bin/env python3
"""
PM-OS 自包含领域知识库检索器（零第三方依赖，若环境含 PyYAML 则自动优先使用）
自动定位本 Skill 同级的 references/domains/，支持跨项目全局安装后直接调用。

用法：
  python3 <skill_dir>/scripts/domain_match.py "<业务需求描述或关键词>" [--top 5] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

SKILL_DIR = Path(__file__).resolve().parent.parent
DOMAINS_DIR = SKILL_DIR / "references" / "domains"


def _flatten_subdomains(subs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sub in subs or []:
        if not isinstance(sub, dict):
            continue
        out.append(
            {
                "id": str(sub.get("id", "")),
                "name": str(sub.get("name", sub.get("id", ""))),
                "status": str(sub.get("status", "active")),
                "keywords": [str(x) for x in (sub.get("keywords") or [])],
                "knowledge_file": str(sub.get("knowledge_file") or ""),
                "standard_flows": [str(x) for x in (sub.get("standard_flows") or [])],
                "standard_rules": [str(x) for x in (sub.get("standard_rules") or [])],
            }
        )
        for child_key in ("sub_domains", "sub_sub_domains"):
            if sub.get(child_key):
                out.extend(_flatten_subdomains(sub[child_key]))
    return out


def _parse_registry_with_pyyaml(reg_file: Path) -> Optional[List[Dict[str, Any]]]:
    try:
        import yaml  # type: ignore
    except Exception:
        return None
    data = yaml.safe_load(reg_file.read_text(encoding="utf-8", errors="ignore"))
    if not isinstance(data, dict):
        return []
    cats = (data.get("registry") or {}).get("categories") or []
    entries: List[Dict[str, Any]] = []
    for cat in cats:
        if not isinstance(cat, dict):
            continue
        cid = str(cat.get("id", ""))
        entries.append(
            {
                "category_id": cid,
                "category_name": str(cat.get("name", cid)),
                "sub_dir": cid,
                "status": str(cat.get("status", "active")),
                "knowledge_file": str(cat.get("knowledge_file") or ""),
                "keywords": [str(x) for x in (cat.get("keywords") or [])],
                "sub_domains": _flatten_subdomains(cat.get("sub_domains") or []),
            }
        )
    return entries


def _parse_registry_fallback(reg_file: Path) -> List[Dict[str, Any]]:
    """无 PyYAML 时的标准库回退解析器，支持任意缩进嵌套的 sub_domains / sub_sub_domains。"""
    lines = reg_file.read_text(encoding="utf-8", errors="ignore").splitlines()
    entries: List[Dict[str, Any]] = []
    cur_cat: Optional[Dict[str, Any]] = None
    cur_sub: Optional[Dict[str, Any]] = None
    cat_indent: Optional[int] = None

    def extract_list(raw: str) -> List[str]:
        m = re.search(r"\[(.*)\]", raw)
        if not m:
            return []
        return [x.strip().strip('"').strip("'") for x in m.group(1).split(",") if x.strip()]

    for line in lines:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if s.startswith("- id:"):
            val = s.split(":", 1)[1].strip().strip('"').strip("'")
            if cat_indent is None or indent <= cat_indent:
                cat_indent = indent
                cur_cat = {
                    "category_id": val,
                    "category_name": val,
                    "sub_dir": val,
                    "status": "active",
                    "knowledge_file": "",
                    "keywords": [],
                    "sub_domains": [],
                }
                entries.append(cur_cat)
                cur_sub = None
            elif cur_cat is not None:
                cur_sub = {
                    "id": val,
                    "name": val,
                    "status": "active",
                    "keywords": [],
                    "knowledge_file": "",
                    "standard_flows": [],
                    "standard_rules": [],
                }
                cur_cat["sub_domains"].append(cur_sub)
            continue

        if cur_cat is None:
            continue
        target = cur_sub if (cur_sub is not None and indent > (cat_indent or 0) + 2) else cur_cat
        if s.startswith("name:"):
            val = s.split(":", 1)[1].strip().strip('"').strip("'")
            if target is cur_cat:
                cur_cat["category_name"] = val
            else:
                target["name"] = val
        elif s.startswith("status:"):
            target["status"] = s.split(":", 1)[1].strip().strip('"').strip("'")
        elif s.startswith("keywords:"):
            target["keywords"].extend(extract_list(s))
        elif s.startswith("knowledge_file:"):
            target["knowledge_file"] = s.split(":", 1)[1].strip().strip('"').strip("'")
        elif s.startswith("standard_flows:") and target is cur_sub:
            cur_sub["standard_flows"].extend(extract_list(s))
        elif s.startswith("standard_rules:") and target is cur_sub:
            cur_sub["standard_rules"].extend(extract_list(s))
    return entries


def parse_registry() -> List[Dict[str, Any]]:
    reg_file = DOMAINS_DIR / "DOMAIN-REGISTRY.yml"
    if not reg_file.exists():
        return []
    parsed = _parse_registry_with_pyyaml(reg_file)
    if parsed is not None:
        return parsed
    return _parse_registry_fallback(reg_file)


def resolve_files(sub_dir: str, explicit_file: str = "", category_file: str = "", status: str = "active") -> List[str]:
    """仅解析显式声明的知识库文件；对 planned 状态绝不做宽泛 rglob，避免跨子域误推荐。"""
    if status == "planned":
        return []
    base = DOMAINS_DIR / sub_dir
    files: List[str] = []
    candidates = [explicit_file] if explicit_file else ([category_file] if category_file else [])
    for rel in candidates:
        if not rel:
            continue
        p = (base / rel).resolve()
        if p.exists() and p.is_file():
            files.append(str(p))
            continue
        # 支持直接按文件名在对应分类目录下查找
        if base.exists():
            for hit in sorted(base.rglob(Path(rel).name)):
                files.append(str(hit.resolve()))
    return sorted(set(files))


def main() -> int:
    parser = argparse.ArgumentParser(description="检索内置 27 份实战行业领域知识库（覆盖 22 大核心领域）")
    parser.add_argument("query", help="需求描述或业务关键词")
    parser.add_argument("--top", type=int, default=5, help="返回前 N 个匹配领域")
    parser.add_argument("--json", action="store_true", help="JSON 格式输出")
    args = parser.parse_args()

    q = args.query.strip()
    ql = q.lower()
    scored: List[Dict[str, Any]] = []

    for cat in parse_registry():
        cat_status = cat.get("status", "active")
        cat_file = cat.get("knowledge_file", "")
        cat_hits = [kw for kw in cat["keywords"] if kw.lower() in ql]
        sub_matches = []
        score = len(cat_hits) * 2
        matched_files: List[str] = []

        for sub in cat["sub_domains"]:
            shits = [kw for kw in sub["keywords"] if kw.lower() in ql]
            if sub["name"].lower() in ql:
                shits.append(sub["name"])
            if shits:
                score += len(set(shits)) * 3
                sub_status = "planned" if (cat_status == "planned" or sub.get("status") == "planned") else "active"
                files = resolve_files(cat["sub_dir"], sub.get("knowledge_file", ""), cat_file, sub_status)
                matched_files.extend(files)
                sub_matches.append(
                    {
                        "id": sub["id"],
                        "name": sub["name"],
                        "status": sub_status,
                        "hits": sorted(set(shits)),
                        "flows": sub.get("standard_flows", [])[:4],
                        "rules": sub.get("standard_rules", [])[:4],
                        "files": files,
                    }
                )
        if cat["category_name"].lower() in ql or cat["category_id"].lower() in ql:
            score += 3
        if score > 0:
            if not matched_files and cat_status != "planned" and cat_file:
                matched_files = resolve_files(cat["sub_dir"], "", cat_file, cat_status)
            scored.append(
                {
                    "category_id": cat["category_id"],
                    "category_name": cat["category_name"],
                    "status": cat_status,
                    "score": score,
                    "category_hits": sorted(set(cat_hits)),
                    "sub_domains": sub_matches,
                    "recommended_files": sorted(set(matched_files)),
                }
            )

    scored.sort(key=lambda x: (len(x["recommended_files"]) > 0, x["score"]), reverse=True)
    top = scored[: args.top]

    if args.json:
        print(json.dumps({"query": q, "domains_dir": str(DOMAINS_DIR), "matches": top}, ensure_ascii=False, indent=2))
        return 0

    if not top:
        print(f"🔎 未直接命中预设领域关键词（查询：{q}）。可查看 {DOMAINS_DIR / 'DOMAIN-REGISTRY.yml'}")
        return 0

    print(f"🎯 行业领域知识库命中结果（查询：{q}，共 {len(top)} 个领域）：")
    for idx, item in enumerate(top, 1):
        status_tag = " [规划中/暂无本地YAML]" if item["status"] == "planned" else ""
        print(f"\n  [{idx}] {item['category_name']} ({item['category_id']}){status_tag} — 匹配分: {item['score']}")
        for sub in item["sub_domains"]:
            sub_tag = " [规划中]" if sub["status"] == "planned" else ""
            print(f"      ↳ 子域 [{sub['name']}]{sub_tag}: 命中 {', '.join(sub['hits'])}")
            if sub["flows"]:
                print(f"        标准流程: {' | '.join(sub['flows'])}")
            if sub["rules"]:
                print(f"        关键规则: {' | '.join(sub['rules'])}")
        if item["recommended_files"]:
            print("      📄 建议按需读取:")
            for fp in item["recommended_files"]:
                print(f"         - {fp}")
        else:
            print("      ℹ️ 该领域/子域暂无已沉淀的本地知识 YAML，可用 pm-domain-learn 沉淀补充。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
