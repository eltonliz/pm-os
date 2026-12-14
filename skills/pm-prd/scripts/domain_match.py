#!/usr/bin/env python3
"""
PM-OS 自包含领域知识库检索器（零第三方依赖）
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


def parse_registry() -> List[Dict[str, Any]]:
    reg_file = DOMAINS_DIR / "DOMAIN-REGISTRY.yml"
    if not reg_file.exists():
        return []
    lines = reg_file.read_text(encoding="utf-8", errors="ignore").splitlines()
    entries: List[Dict[str, Any]] = []
    cur_cat: Optional[Dict[str, Any]] = None
    cur_sub: Optional[Dict[str, Any]] = None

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
        if indent == 4 and s.startswith("- id:"):
            cid = s.split(":", 1)[1].strip().strip('"').strip("'")
            cur_cat = {
                "category_id": cid,
                "category_name": cid,
                "sub_dir": cid,
                "keywords": [],
                "sub_domains": [],
            }
            entries.append(cur_cat)
            cur_sub = None
            continue
        if cur_cat is None:
            continue
        if indent == 6:
            if s.startswith("name:"):
                cur_cat["category_name"] = s.split(":", 1)[1].strip().strip('"').strip("'")
            elif s.startswith("keywords:"):
                cur_cat["keywords"].extend(extract_list(s))
        elif indent in (8, 12) and s.startswith("- id:"):
            sid = s.split(":", 1)[1].strip().strip('"').strip("'")
            cur_sub = {
                "id": sid,
                "name": sid,
                "keywords": [],
                "knowledge_file": "",
                "standard_flows": [],
                "standard_rules": [],
            }
            cur_cat["sub_domains"].append(cur_sub)
        elif cur_sub is not None and indent >= 10:
            if s.startswith("name:"):
                cur_sub["name"] = s.split(":", 1)[1].strip().strip('"').strip("'")
            elif s.startswith("keywords:"):
                cur_sub["keywords"].extend(extract_list(s))
            elif s.startswith("knowledge_file:"):
                cur_sub["knowledge_file"] = s.split(":", 1)[1].strip().strip('"').strip("'")
            elif s.startswith("standard_flows:"):
                cur_sub["standard_flows"].extend(extract_list(s))
            elif s.startswith("standard_rules:"):
                cur_sub["standard_rules"].extend(extract_list(s))
    return entries


def resolve_files(sub_dir: str, explicit_file: str = "") -> List[str]:
    base = DOMAINS_DIR / sub_dir
    files: List[str] = []
    if explicit_file:
        p = (base / explicit_file).resolve()
        if p.exists():
            files.append(str(p))
        else:
            for hit in DOMAINS_DIR.rglob(Path(explicit_file).name):
                files.append(str(hit.resolve()))
    if base.exists() and not files:
        for p in sorted(base.rglob("*.yml")):
            files.append(str(p.resolve()))
    return sorted(set(files))


def main() -> int:
    parser = argparse.ArgumentParser(description="检索内置 16+ 行业领域知识库")
    parser.add_argument("query", help="需求描述或业务关键词")
    parser.add_argument("--top", type=int, default=5, help="返回前 N 个匹配领域")
    parser.add_argument("--json", action="store_true", help="JSON 格式输出")
    args = parser.parse_args()

    q = args.query.strip()
    ql = q.lower()
    scored: List[Dict[str, Any]] = []

    for cat in parse_registry():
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
                files = resolve_files(cat["sub_dir"], sub.get("knowledge_file", ""))
                matched_files.extend(files)
                sub_matches.append(
                    {
                        "id": sub["id"],
                        "name": sub["name"],
                        "hits": sorted(set(shits)),
                        "flows": sub.get("standard_flows", [])[:4],
                        "rules": sub.get("standard_rules", [])[:4],
                        "files": files,
                    }
                )
        if cat["category_name"].lower() in ql or cat["category_id"].lower() in ql:
            score += 3
        if score > 0:
            if not matched_files:
                matched_files = resolve_files(cat["sub_dir"])
            scored.append(
                {
                    "category_id": cat["category_id"],
                    "category_name": cat["category_name"],
                    "score": score,
                    "category_hits": sorted(set(cat_hits)),
                    "sub_domains": sub_matches,
                    "recommended_files": sorted(set(matched_files)),
                }
            )

    scored.sort(key=lambda x: x["score"], reverse=True)
    top = scored[: args.top]

    if args.json:
        print(json.dumps({"query": q, "domains_dir": str(DOMAINS_DIR), "matches": top}, ensure_ascii=False, indent=2))
        return 0

    if not top:
        print(f"🔎 未直接命中预设领域关键词（查询：{q}）。可查看 {DOMAINS_DIR / 'DOMAIN-REGISTRY.yml'}")
        return 0

    print(f"🎯 行业领域知识库命中结果（查询：{q}，共 {len(top)} 个领域）：")
    for idx, item in enumerate(top, 1):
        print(f"\n  [{idx}] {item['category_name']} ({item['category_id']}) — 匹配分: {item['score']}")
        for sub in item["sub_domains"]:
            print(f"      ↳ 子域 [{sub['name']}]: 命中 {', '.join(sub['hits'])}")
            if sub["flows"]:
                print(f"        标准流程: {' | '.join(sub['flows'])}")
            if sub["rules"]:
                print(f"        关键规则: {' | '.join(sub['rules'])}")
        if item["recommended_files"]:
            print("      📄 建议按需读取:")
            for fp in item["recommended_files"]:
                print(f"         - {fp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
