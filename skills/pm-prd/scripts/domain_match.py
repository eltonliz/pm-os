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
import sys
from pathlib import Path
from typing import Any, Dict, List

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from yaml_lite import loads_yaml

SKILL_DIR = Path(__file__).resolve().parent.parent
DOMAINS_DIR = SKILL_DIR / "references" / "domains"
_KW_BOUNDARY_CACHE: Dict[str, re.Pattern[str]] = {}
_ASCII_WORD_RE = re.compile(r"[a-z0-9_]+")


def _stem_en(w: str) -> str:
    w = w.lower()
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(?:s|x|z|ch|sh)es$", w):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("ed"):
        return w[:-2]
    return w


def _match_kw(kw: str, ql: str, query_stems: set[str] | None = None) -> bool:
    kl = kw.lower().strip()
    if not kl:
        return False
    if kl.isascii():
        pat = _KW_BOUNDARY_CACHE.get(kl)
        if pat is None:
            pat = re.compile(r"(?<![a-z0-9_])" + re.escape(kl) + r"(?![a-z0-9_])")
            _KW_BOUNDARY_CACHE[kl] = pat
        if pat.search(ql):
            return True
        target_stem = _stem_en(kl)
        if query_stems is not None:
            return target_stem in query_stems
        return any(_stem_en(word) == target_stem for word in _ASCII_WORD_RE.findall(ql))
    return kl in ql


def _flatten_subdomains(subs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sub in subs or []:
        if not isinstance(sub, dict):
            continue
        merged_rules = [str(x) for x in (sub.get("standard_rules") or [])] + [
            str(x) for x in (sub.get("key_rules") or [])
        ]
        out.append(
            {
                "id": str(sub.get("id", "")),
                "name": str(sub.get("name", sub.get("id", ""))),
                "status": str(sub.get("status", "active")),
                "keywords": [str(x) for x in (sub.get("keywords") or [])],
                "knowledge_file": str(sub.get("knowledge_file") or ""),
                "standard_flows": [str(x) for x in (sub.get("standard_flows") or [])],
                "standard_rules": merged_rules,
            }
        )
        for child_key in ("sub_domains", "sub_sub_domains"):
            if sub.get(child_key):
                out.extend(_flatten_subdomains(sub[child_key]))
    return out


def parse_registry() -> List[Dict[str, Any]]:
    reg_file = DOMAINS_DIR / "DOMAIN-REGISTRY.yml"
    if not reg_file.exists():
        return []
    data = loads_yaml(reg_file.read_text(encoding="utf-8", errors="ignore"))
    if not isinstance(data, dict):
        return []
    cats = (data.get("registry") or {}).get("categories") or []
    entries: List[Dict[str, Any]] = []
    for cat in cats:
        if not isinstance(cat, dict):
            continue
        cid = str(cat.get("id", ""))
        raw_path = str(cat.get("path") or cid).strip().lstrip("./").rstrip("/") or cid
        entries.append(
            {
                "category_id": cid,
                "category_name": str(cat.get("name", cid)),
                "sub_dir": raw_path,
                "status": str(cat.get("status", "active")),
                "depth": str(cat.get("depth", "seed")),
                "knowledge_file": str(cat.get("knowledge_file") or ""),
                "keywords": [str(x) for x in (cat.get("keywords") or [])],
                "sub_domains": _flatten_subdomains(cat.get("sub_domains") or []),
            }
        )
    return entries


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
        if base.exists():
            for hit in sorted(base.rglob(Path(rel).name)):
                files.append(str(hit.resolve()))
    return sorted(set(files))


def main() -> int:
    parser = argparse.ArgumentParser(description="检索内置 28 份实战行业领域知识库（覆盖 24 类活跃领域）")
    parser.add_argument("query", help="需求描述或业务关键词")
    parser.add_argument("--top", type=int, default=5, help="返回前 N 个匹配领域")
    parser.add_argument("--json", action="store_true", help="JSON 格式输出")
    args = parser.parse_args()

    q = args.query.strip()
    ql = q.lower()
    q_stems = {_stem_en(w) for w in _ASCII_WORD_RE.findall(ql)}
    top_n = max(0, args.top)
    scored: List[Dict[str, Any]] = []

    for cat in parse_registry():
        cat_status = cat.get("status", "active")
        cat_file = cat.get("knowledge_file", "")
        cat_hits = [kw for kw in cat["keywords"] if _match_kw(kw, ql, q_stems)]
        sub_matches = []
        score = len(cat_hits) * 2
        matched_files: List[str] = []

        for sub in cat["sub_domains"]:
            shits = [kw for kw in sub["keywords"] if _match_kw(kw, ql, q_stems)]
            if _match_kw(sub["name"], ql, q_stems):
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
        cat_direct_hit = bool(cat_hits) or _match_kw(cat["category_name"], ql, q_stems) or _match_kw(cat["category_id"], ql, q_stems)
        if _match_kw(cat["category_name"], ql, q_stems) or _match_kw(cat["category_id"], ql, q_stems):
            score += 3
        if score > 0:
            # planned 子域命中时仍保留回退活跃父域 knowledge_file 的能力，不能因待建子域而丢失已有知识。
            if not matched_files and cat_status != "planned" and cat_file and (cat_direct_hit or bool(sub_matches)):
                matched_files = resolve_files(cat["sub_dir"], "", cat_file, cat_status)
            scored.append(
                {
                    "category_id": cat["category_id"],
                    "category_name": cat["category_name"],
                    "status": cat_status,
                    "depth": cat.get("depth", "seed"),
                    "score": score,
                    "category_hits": sorted(set(cat_hits)),
                    "sub_domains": sub_matches,
                    "recommended_files": sorted(set(matched_files)),
                }
            )

    scored.sort(key=lambda x: (x["score"], len(x["recommended_files"]) > 0), reverse=True)
    top = scored[:top_n]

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
