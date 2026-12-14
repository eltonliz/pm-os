#!/usr/bin/env python3
"""PM-OS 本地校验：清单、frontmatter、引用、领域匹配与渲染冒烟（零第三方依赖）。"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("OK  " if cond else "FAIL") + " " + msg)
    if not cond:
        errors.append(msg)


for jf in ["plugin.json", "hooks.json", "mcp_config.json", ".mcp.json",
           "hooks/hooks.json", ".claude-plugin/plugin.json",
           ".claude-plugin/marketplace.json", "ecosystem/mcp.example.json"]:
    try:
        json.loads((ROOT / jf).read_text(encoding="utf-8"))
        check(True, f"JSON {jf}")
    except Exception as e:  # noqa: BLE001
        check(False, f"JSON {jf}: {e}")

cmds = sorted((ROOT / "commands").glob("pm-*.md"))
skills = sorted((ROOT / "skills").glob("pm-*/SKILL.md"))
agents = sorted((ROOT / "agents").glob("*.md"))
agents_claude = sorted((ROOT / "agents-claude").glob("*.md"))
check(len(cmds) == 9, f"commands = {len(cmds)} (expect 9)")
check(len(skills) == 13, f"skills = {len(skills)} (expect 13)")
check(len(agents) == 4 and len(agents_claude) == 4,
      f"agents antigravity={len(agents)} claude={len(agents_claude)} (expect 4/4)")

for sm in skills:
    txt = sm.read_text(encoding="utf-8")
    check(bool(re.match(r"^---\nname: pm-[a-z-]+\ndescription: .+\n---", txt)),
          f"frontmatter {sm.parent.name}")
    for ref in re.findall(r"`((?:references|scripts|assets)/[^`]+)`", txt):
        check((sm.parent / ref.rstrip("/")).exists(), f"ref {sm.parent.name}/{ref}")

for ag in agents_claude:
    txt = ag.read_text(encoding="utf-8")
    check("tools: Read, Grep, Glob" in txt, f"claude agent tools {ag.name}")

# MCP 版本必须锁定，禁止 @latest 漂移
for jf in [".mcp.json", "mcp_config.json", "ecosystem/mcp.example.json"]:
    check("@latest" not in (ROOT / jf).read_text(encoding="utf-8"), f"mcp pinned {jf}")

# 领域匹配回归（含 2.1 新增 AI 客服，防误判为 ERP 制造工单）
cases = {
    "会员降级 积分 退款 逆分账 直播秒杀": {"ecommerce", "payment"},
    "AI客服 工单 知识库 转人工": {"ai_customer_service"},
    "ERP 库存 采购 调拨": {"erp"},
}
for query, expect in cases.items():
    out = subprocess.run(
        [sys.executable, str(ROOT / "skills/pm-prd/scripts/domain_match.py"), query, "--json"],
        capture_output=True, text=True, check=True)
    got = {m["category_id"] for m in json.loads(out.stdout)["matches"]}
    check(bool(expect & got), f"domain_match {query!r} -> {sorted(got)}")

with tempfile.TemporaryDirectory() as td:
    html = Path(td) / "prd.html"
    subprocess.run([sys.executable, str(ROOT / "skills/pm-handoff/scripts/render_prd.py"),
                    str(ROOT / "skills/pm-prd/assets/prd-deep-template.md"),
                    "-o", str(html)], capture_output=True, text=True, check=True)
    check(html.exists() and html.stat().st_size > 0, "render_prd smoke")

print(f"\n{'ALL OK' if not errors else f'{len(errors)} FAILURES'}")
raise SystemExit(1 if errors else 0)
