#!/usr/bin/env python3
"""
PM-OS Spec Engine — 确定性 Spec IR 静态校验器（图论 + 引用完整性 + 行业红线断言 + 原型 UC 覆盖率）

用法：
  python3 scripts/spec_lint.py <feature.spec.yaml> [--prototype-dir prototype/] [--json]

退出码：
  0 = 无 P0 阻断错误（可能含 P1 警告）
  1 = 存在 P0 阻断错误或 Spec 解析失败
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from yaml_lite import loads_yaml
import business_checks

SKILL_DIR = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = SKILL_DIR.parent.parent
PITFALL_ENGINE_PATH = PLUGIN_ROOT / "scripts" / "pitfall_engine.py"
ASSERTIONS_FILE = SKILL_DIR / "references" / "domain-assertions.yml"
_ASSERTIONS_CACHE: Tuple[str, int, Dict[str, Any]] | None = None
_ASCII_KW_RE_CACHE: Dict[str, re.Pattern[str]] = {}


def _load_assertions_cached() -> Dict[str, Any]:
    global _ASSERTIONS_CACHE
    key_path = str(ASSERTIONS_FILE)
    mtime_ns = ASSERTIONS_FILE.stat().st_mtime_ns
    if _ASSERTIONS_CACHE is not None and _ASSERTIONS_CACHE[0] == key_path and _ASSERTIONS_CACHE[1] == mtime_ns:
        return _ASSERTIONS_CACHE[2]
    cfg = loads_yaml(ASSERTIONS_FILE.read_text(encoding="utf-8")) or {}
    _ASSERTIONS_CACHE = (key_path, mtime_ns, cfg)
    return cfg


def _pitfall_engine_candidates() -> List[Path]:
    """源码/完整插件优先，其次跨端安装时复制到 skill 目录内的副本。"""
    return [
        PITFALL_ENGINE_PATH,
        SKILL_DIR / "scripts" / "pitfall_engine.py",
        SKILL_DIR.parent / "pm-pitfalls" / "scripts" / "pitfall_engine.py",
    ]


def _scan_user_pitfalls(text: str, stage: str, target_kind: str, spec_path: Path, report: "LintReport") -> None:
    try:
        import importlib.util
        engine_path = next((p for p in _pitfall_engine_candidates() if p.is_file()), None)
        if engine_path is None:
            return
        mod_name = "_pm_os_pitfall_engine_installed" if engine_path != PITFALL_ENGINE_PATH else "pm_os_pitfall_engine"
        sp = importlib.util.spec_from_file_location(mod_name, engine_path)
        if sp is None or sp.loader is None:
            return
        pm = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(pm)
        proj_root = spec_path.parent
        for _ in range(4):
            if (proj_root / "docs").is_dir() or (proj_root / "prototype").is_dir():
                break
            if proj_root.parent == proj_root:
                break
            proj_root = proj_root.parent
        for pf in pm.scan_text_against_pitfalls(text, stage=stage, target_kind=target_kind, project_root=proj_root):
            # PIT-BASE-01 / 04 already covered with richer messages by PROTO-LANG-01 / PROTO-DIAGRAM-01
            if str(pf.get("code", "")).startswith("PIT-BASE-"):
                continue
            report.add(pf["code"], pf["severity"], f"{stage}:{target_kind}", pf["message"], "参照全局/项目避坑指南修复。")
    except Exception:
        pass

PLACEHOLDER_RE = re.compile(r"(?<![A-Za-z0-9_-])(?:TODO|TBD|FIXME)(?![A-Za-z0-9_-])|待补充|待完善|详见独立产物|详见单独文件")
MONEY_FIELD_RE = re.compile(r"(?:amount|price|fee|balance|cost|money|yuan|fen|金额|余额|费用|单价|实付|退款额)", re.IGNORECASE)
FLOAT_TYPE_RE = re.compile(r"^(?:float|double|number|float32|float64)(?:\s*\(.*\))?$", re.IGNORECASE)
IGNORE_PROTO_DIRS = {"node_modules", "tests", "test-results", "playwright-report", ".pm-os-snapshots", "dist", "build", ".git", ".next", "__pycache__"}


def walk_strings(obj: Any, path: str = "") -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if isinstance(obj, str):
        out.append((path, obj))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            out.extend(walk_strings(item, f"{path}[{idx}]"))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{path}.{k}" if path else str(k)
            out.extend(walk_strings(v, sub))
    return out


class LintReport:
    def __init__(self) -> None:
        self.findings: List[Dict[str, str]] = []
        self.stats: Dict[str, Any] = {
            "spec_id": "",
            "tier": "standard",
            "product_type": "standard",
            "entities": 0,
            "state_machines": 0,
            "events": 0,
            "decision_matrices": 0,
            "use_cases": 0,
            "triggered_domain_assertions": [],
            "triggered_assertion_reasons": {},
            "waived_assertions": [],
            "p0_errors": 0,
            "p1_warnings": 0,
        }

    def add(self, code: str, severity: str, location: str, message: str, fix_hint: str = "") -> None:
        self.findings.append(
            {
                "code": code,
                "severity": severity,
                "location": location,
                "message": message,
                "fix_hint": fix_hint,
            }
        )

    @property
    def p0_count(self) -> int:
        return sum(1 for f in self.findings if f["severity"] == "P0")

    @property
    def p1_count(self) -> int:
        return sum(1 for f in self.findings if f["severity"] == "P1")


WRITE_ACCESS = {"write", "write_high_risk", "mutate", "delete", "execute", "read_write"}
RISK_TERM = re.compile(
    r"权益|折扣|配额|额度|entitlement|discount|quota|"
    r"推广费|佣金|分佣|返佣|冲回|冲销|红冲|开票|发票|回款|退货|撤回|反审核|出库|入库|冻结|解冻|"
    r"可见|可查看|可访问|数据范围|全公司|全员|跨部门|导出|手机号|脱敏|绕过|跳过审核|"
    r"commission|reversal|invoice|visibility|data[_ -]?scope|warehouse|write[_ -]?access|"
    r"转[账帐]|钱包|转款|划[账帐拨]|汇款|打款|收款|到账|入账|充值|扣减|扣除|代付|余额|"
    r"转给|将钱|扣钱|提取现金|收银|放款|还款|销账|调账|银行卡|资金|"
    r"(?<![a-z])(?:transfer|remittance|wallet|withdrawal|deposit|balance|chargeback)s?(?![a-z])|"
    r"权限|授权|核销|优惠券|红包|删除|写入|接口|状态机|审批|数据迁移|批量|规则|逻辑|校验|金额|流程|跨页|修改数据|"
    r"(?<![a-z])(?:permissions?|authorization|approval|coupon|redemption|state[_ -]?machines?|rbac)(?![a-z])|"
    r"退款|退费|支付|分账|清结算|结算|资金|提现|扣款|余额变动|积分|库存|出入库|多租户|跨租户|租户权限|"
    r"(?:AI|智能体|Agent).{0,12}(?:写入|写操作|执行|代办|外发|删除)|高危写|"
    r"(?<![a-z])(?:refund|payment|payout|settlement|inventory|stock|points|multi[_ -]?tenant|tenant_id|write_high_risk)(?![a-z])",
    re.I,
)


LITE_RISK_TERM = re.compile(
    r"权益|折扣|配额|额度|entitlement|discount|quota|"
    r"推广费|佣金|分佣|返佣|冲回|冲销|红冲|开票|发票|回款|退货|反审核|出库|入库|冻结|解冻|"
    r"数据范围|可见范围|全公司|全员|跨部门|手机号|脱敏|绕过|跳过审核|跳过审批|批量删除|批量修改|批量导入|"
    r"commission|reversal|invoice|data[_ -]?scope|warehouse|write[_ -]?access|"
    r"转[账帐]|钱包|转款|划[账帐拨]|汇款|打款|收款|到账|入账|充值|扣减|扣除|代付|余额|"
    r"转给|将钱|扣钱|提取现金|收银|放款|还款|销账|调账|银行卡|资金|"
    r"(?<![a-z])(?:transfer|remittance|wallet|withdrawal|deposit|balance|chargeback)s?(?![a-z])|"
    r"权限|授权|核销|优惠券|红包|审批|数据迁移|金额|"
    r"(?<![a-z])(?:permissions?|authorization|approval|coupon|redemption|rbac)(?![a-z])|"
    r"退款|退费|支付|分账|清结算|结算|提现|扣款|余额变动|积分|库存|出入库|多租户|跨租户|租户权限|"
    r"(?:AI|智能体|Agent).{0,12}(?:写入|写操作|执行|代办|外发|删除)|高危写|"
    r"(?<![a-z])(?:refund|payment|payout|settlement|inventory|stock|points|multi[_ -]?tenant|tenant_id|write_high_risk)(?![a-z])",
    re.I,
)
_CLAUSE_SPLIT_RE = re.compile(
    r"[，。；！？\n]|(?:但是|但|不过|同时|另外|而|且允许|仅允许|并(?:允许|新增|增加|支持|修改|调整|开启|开放|放开|跳过|绕过))"
)
_CLAUSE_NEG_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:明确|本项目|本期|本次|该改动|仅改文案)?(?:不改|不做|不涉及|不调整|不修改|不含|不包含|排除|无需|不需要|无)(?:任何|一切|有关|相关|新增|原有|以下)?[：: ]*"
)


def _hit_negated(text: str, pos: int) -> bool:
    before = text[:pos]
    if re.search(r"(?:不改|不做|不涉及|不调整|不修改|不含|排除|明确不做)[：: ]*$", before):
        return True
    last_split = 0
    for m in _CLAUSE_SPLIT_RE.finditer(before):
        last_split = m.end()
    clause = before[last_split:]
    return bool(_CLAUSE_NEG_RE.match(clause))


def quick_display(text: str) -> bool:
    """只有单个已知展示属性可以走快速路径，未知操作一律回到标准流程。"""
    cleaned = text.strip()
    if re.search(r"全部|所有|新增|增加|同时|批量|支持|允许|开启|关闭|启用|禁用|自动", cleaned):
        return False
    if re.fullmatch(
        r"(?:帮我|请)?(?:只|仅)?(?:修改|调整|改|更改|修正|改一下|改一个)"
        r"[^，。；、和及并同\n]{0,32}(?:按钮文案|提示文案|错别字|字号|间距|标题文案|列名|标签文案|按钮颜色|文案|颜色)"
        r"(?:为「[^」]+」|为[^\s，。；]{1,20})?[。]?",
        cleaned,
    ):
        return True
    return bool(
        re.fullmatch(
            r"(?:帮我|请)?(?:只|仅)?(?:把|将)[^，。；、和及并同\n]{1,28}"
            r"(?:从[^\s，。；]{1,12})?(?:改成|改为|调整为|替换为|换为)[^\s，。；]{1,24}[。]?",
            cleaned,
        )
        and re.search(r"按钮|文案|标题|提示|字号|间距|颜色|色|图标|标签|列名|配色", cleaned)
    )


def quick_risk(text: str) -> str:
    # 消除同一否定分句内的风险词（如“不涉及任何权限、金额或接口变更”），保留转折或后续分句中的真实风险操作。
    for hit in RISK_TERM.finditer(text):
        if not _hit_negated(text, hit.start()):
            return hit.group()
    return ""


def lite_risk(text: str) -> str:
    """Lite 档仅拦截真实高风险（资金/权限/库存/多租户/审批/AI写操作），不误杀常规 CRUD 的校验/规则/删除词。"""
    for hit in LITE_RISK_TERM.finditer(text):
        if not _hit_negated(text, hit.start()):
            return hit.group()
    return ""


def _write_tools(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    ai = spec.get("ai_spec")
    tools = ai.get("agent_tools") if isinstance(ai, dict) else None
    return [t for t in (tools if isinstance(tools, list) else []) if isinstance(t, dict)
            and str(t.get("access") or "").strip().lower() in WRITE_ACCESS]


def check_schema_structure(spec: Dict[str, Any], report: LintReport) -> None:
    """校验 Spec IR 必填结构、字段类型与分档最低完整性门禁。"""
    meta = spec.get("meta")
    if not isinstance(meta, dict):
        report.add("SPEC-SCHEMA-01", "P0", "meta", "缺少或非法 meta 对象（必须为映射结构）", "补全 meta: {id, title, tier}。")
        meta = {}
    else:
        if not isinstance(meta.get("id"), str) or not str(meta.get("id") or "").strip():
            report.add("SPEC-SCHEMA-02", "P0", "meta.id", "meta.id 必须为非空字符串")
        if not isinstance(meta.get("title"), str) or not str(meta.get("title") or "").strip():
            report.add("SPEC-SCHEMA-02", "P0", "meta.title", "meta.title 必须为非空字符串")

    list_sections = (
        "roles",
        "entities",
        "state_machines",
        "events",
        "decision_matrices",
        "business_rules",
        "use_cases",
        "business_flows",
        "action_permission_matrix",
        "cross_module_linkages",
        "configs",
        "metrics_catalog",
        "page_ledger",
        "master_data",
        "algorithms",
        "accounting_rules",
        "notifications",
        "tracking_events",
    )
    for sec in list_sections:
        val = spec.get(sec)
        if val is None:
            continue
        if not isinstance(val, list):
            report.add("SPEC-SCHEMA-03", "P0", sec, f"'{sec}' 必须为列表，当前为 {type(val).__name__}")
            continue
        for idx, item in enumerate(val):
            if not isinstance(item, dict):
                report.add("SPEC-SCHEMA-04", "P0", f"{sec}[{idx}]", f"'{sec}[{idx}]' 必须为对象，不可为 {type(item).__name__}")

    for idx, ent in enumerate(spec.get("entities") or []):
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id") or f"#{idx}")
        if not isinstance(ent.get("id"), str) or not str(ent.get("id") or "").strip():
            report.add("SPEC-SCHEMA-05", "P0", f"entities[{idx}].id", "实体缺少非空字符串 id")
        if not isinstance(ent.get("name"), str) or not str(ent.get("name") or "").strip():
            report.add("SPEC-SCHEMA-05", "P0", f"entities.{eid}.name", f"实体 '{eid}' 缺少非空字符串 name")
        flds = ent.get("fields")
        if flds is not None:
            if not isinstance(flds, list):
                report.add("SPEC-SCHEMA-06", "P0", f"entities.{eid}.fields", f"实体 '{eid}' 的 fields 必须为列表")
            else:
                _valid_field_types = {
                    "string", "str", "varchar", "char", "text", "int", "integer", "int32", "int64",
                    "bigint", "smallint", "tinyint", "decimal", "numeric", "float", "double", "number",
                    "bool", "boolean", "date", "datetime", "timestamp", "time", "enum", "json", "jsonb",
                    "object", "array", "list", "map", "uuid", "bytes", "binary", "file", "url", "email", "phone",
                }
                for fidx, fld in enumerate(flds):
                    if not isinstance(fld, dict) or not isinstance(fld.get("name"), str) or not str(fld.get("name") or "").strip():
                        report.add("SPEC-SCHEMA-06", "P0", f"entities.{eid}.fields[{fidx}]", f"实体 '{eid}' 的字段项必须为含 name 的对象")
                    else:
                        raw_ftype = str(fld.get("type") or "").strip()
                        if raw_ftype:
                            base_ft = re.split(r"[\s(\[<]", raw_ftype, maxsplit=1)[0].strip().lower()
                            if base_ft and base_ft not in _valid_field_types:
                                report.add("SPEC-ENUM-01", "P0", f"entities.{eid}.fields.{fld['name']}.type", f"非法字段类型 '{raw_ftype}'（基础类型 '{base_ft}' 不在白名单内）")

    for idx, sm in enumerate(spec.get("state_machines") or []):
        if not isinstance(sm, dict):
            continue
        sid = str(sm.get("id") or f"#{idx}")
        if not isinstance(sm.get("id"), str) or not str(sm.get("id") or "").strip():
            report.add("SPEC-SCHEMA-07", "P0", f"state_machines[{idx}].id", "状态机缺少非空字符串 id")
        for sub_key in ("states", "transitions"):
            sub_val = sm.get(sub_key)
            if sub_val is not None and (not isinstance(sub_val, list) or any(not isinstance(x, dict) for x in sub_val)):
                report.add("SPEC-SCHEMA-07", "P0", f"state_machines.{sid}.{sub_key}", f"状态机 '{sid}' 的 {sub_key} 必须为对象列表")

    for idx, ev in enumerate(spec.get("events") or []):
        if not isinstance(ev, dict):
            continue
        if not isinstance(ev.get("id"), str) or not str(ev.get("id") or "").strip():
            report.add("SPEC-SCHEMA-08", "P0", f"events[{idx}].id", "事件缺少非空字符串 id")
        edir = str(ev.get("direction") or "").strip()
        if edir and edir not in ("forward", "reverse"):
            report.add("SPEC-ENUM-05", "P0", f"events.{ev.get('id') or idx}.direction", f"非法事件方向 '{edir}'，仅允许 forward / reverse")
        erules = ev.get("rules")
        if erules is not None and (not isinstance(erules, list) or any(not isinstance(x, str) for x in erules)):
            report.add("SPEC-SCHEMA-08", "P0", f"events[{idx}].rules", "事件 rules 必须为规则 ID 字符串列表")

    for idx, br in enumerate(spec.get("business_rules") or []):
        if not isinstance(br, dict):
            continue
        if not isinstance(br.get("id"), str) or not str(br.get("id") or "").strip():
            report.add("SPEC-SCHEMA-09", "P0", f"business_rules[{idx}].id", "业务规则缺少非空字符串 id")
        rule_txt = next(
            (br[k] for k in ("rule", "formula_or_constraint", "description", "summary", "title") if br.get(k) is not None),
            None,
        )
        if not isinstance(rule_txt, str) or not rule_txt.strip():
            report.add("SPEC-SCHEMA-09", "P0", f"business_rules[{idx}].rule", "业务规则 rule/formula_or_constraint/title 必须为非空字符串")

    for idx, alg in enumerate(spec.get("algorithms") or []):
        if not isinstance(alg, dict):
            continue
        if alg.get("formula") is not None and (not isinstance(alg.get("formula"), str) or not str(alg.get("formula") or "").strip()):
            report.add("SPEC-SCHEMA-10", "P0", f"algorithms[{idx}].formula", "算法 formula 必须为非空字符串")

    for idx, uc in enumerate(spec.get("use_cases") or []):
        if not isinstance(uc, dict):
            continue
        uid = str(uc.get("id") or f"#{idx}")
        if not isinstance(uc.get("id"), str) or not str(uc.get("id") or "").strip():
            report.add("SPEC-SCHEMA-11", "P0", f"use_cases[{idx}].id", "用例缺少非空字符串 id")
        prio = str(uc.get("priority") or "").strip()
        if prio and prio not in ("P0", "P1", "P2", "P3"):
            report.add("SPEC-ENUM-03", "P0", f"use_cases.{uid}.priority", f"非法优先级 '{prio}'，仅允许 P0/P1/P2/P3")
        _valid_exc_cats = {"permission", "concurrency", "boundary", "data", "network", "state", "timeout", "security", "compliance", "business", "system"}
        for eidx, ex in enumerate(uc.get("exceptions") or []):
            if isinstance(ex, dict):
                ecat = str(ex.get("category") or "").strip().lower()
                if ecat and ecat not in _valid_exc_cats:
                    report.add("SPEC-ENUM-04", "P0", f"use_cases.{uid}.exceptions[{eidx}].category", f"非法异常分类 '{ecat}'，请使用标准枚举")
        rrefs = uc.get("role_refs")
        if rrefs is not None and not isinstance(rrefs, list):
            report.add("SPEC-SCHEMA-11", "P0", f"use_cases[{idx}].role_refs", "用例 role_refs 必须为角色 ID 列表")

    tier = str(meta.get("tier") or "standard").strip().lower()
    if tier in ("quick", "lite"):
        active = {k: v for k, v in spec.items() if k != "meta" and v}
        active["meta"] = {k: meta.get(k) for k in ("title", "domains", "objective", "user_custom_features", "requirements")}
        # 仅扫描业务值文本，不扫 YAML 字段键名（防止 roles[].data_scope 等标准 Schema 键名误杀 Lite 档）
        value_text = "\n".join(v for _, v in walk_strings(active))
        if _write_tools(spec):
            risk = "AI 写操作"
        elif tier == "quick":
            risk = "状态机" if active.get("state_machines") else quick_risk(value_text)
        else:
            risk = lite_risk(value_text)
        days = meta.get("estimated_days")
        if days is not None and (type(days) not in (int, float) or not 0 < days <= 3):
            report.add("TIER-DAYS-01", "P0", "meta.estimated_days", "Quick / Lite 需要大于 0 且不超过 3 人日")
        if tier == "quick" and (days is None or not quick_display(str(meta.get("title", "")))):
            report.add("TIER-SCOPE-01", "P1", "meta", "人日或单点展示改动未确认，不能据此直接快速交接")
        if risk:
            report.add("TIER-RISK-01", "P0", "meta.tier", f"涉及{risk}，至少按 Standard 建模和复审")
    if tier in ("lite", "standard", "deep"):
        missing_core = [
            sec for sec in ("entities", "use_cases", "business_rules")
            if not isinstance(spec.get(sec), list) or len(spec.get(sec) or []) == 0
        ]
        if missing_core:
            report.add(
                "SPEC-COMP-01",
                "P0",
                "spec",
                f"{tier.title()} 档 Spec 完整性不足，缺少非空核心区块: {', '.join(missing_core)}（禁止极简空壳 Spec 通过门禁）",
                "至少补齐 1 个实体、1 条用例与 1 条业务规则；若确为单点小工具请将 meta.tier 设为 Quick。",
            )
    if tier == "deep":
        is_ai = str(meta.get("product_type") or "").lower() == "ai" or bool(spec.get("ai_spec"))
        required_deep = ["state_machines"] if is_ai else ["state_machines", "decision_matrices"]
        missing_deep = [
            sec for sec in required_deep
            if not isinstance(spec.get(sec), list) or len(spec.get(sec) or []) == 0
        ]
        if is_ai and not isinstance(spec.get("ai_spec"), dict):
            missing_deep.append("ai_spec")
        if missing_deep:
            report.add(
                "SPEC-COMP-02",
                "P0",
                "spec",
                f"Deep 档 Spec 缺少高阶建模区块: {', '.join(missing_deep)}",
                "Deep 档必须包含至少 1 个状态机与 1 个二维逆向决策矩阵（AI 产品需包含 ai_spec）。",
            )


def check_placeholders_and_ids(spec: Dict[str, Any], report: LintReport) -> None:
    for p, val in walk_strings(spec):
        if PLACEHOLDER_RE.search(val):
            report.add(
                "SPEC-PH-01",
                "P0",
                p,
                f"字段包含未清理占位符：{val[:60]}",
                "补齐完整业务定义，禁止在 Spec IR 中残留占位符。",
            )

    for section, prefix in [
        ("roles", "ROLE_"),
        ("entities", "ENT_"),
        ("state_machines", "SM_"),
        ("events", "EVT-"),
        ("business_rules", "BR-"),
        ("use_cases", "UC-"),
        ("decision_matrices", "DM-"),
    ]:
        seen: Set[str] = set()
        for item in spec.get(section) or []:
            if not isinstance(item, dict):
                continue
            iid = str(item.get("id") or "").strip()
            if not iid:
                report.add("SPEC-ID-01", "P0", section, f"{section} 中存在缺少 id 的条目")
                continue
            if iid in seen:
                report.add("SPEC-ID-02", "P0", f"{section}.{iid}", f"重复的 ID：{iid}")
            elif not iid.startswith(prefix):
                report.add(
                    "SPEC-ID-03",
                    "P1",
                    f"{section}.{iid}",
                    f"ID '{iid}' 建议使用标准前缀 '{prefix}'",
                    f"将 {iid} 规范化为 {prefix}... 以确保编译与跨脚本追踪一致。",
                )
            seen.add(iid)


def check_state_machines(spec: Dict[str, Any], report: LintReport) -> None:
    entity_ids = {str(e.get("id")) for e in (spec.get("entities") or []) if isinstance(e, dict) and e.get("id")}
    tier = str((spec.get("meta") or {}).get("tier") or "standard").strip().lower()
    _valid_state_types = {"initial", "normal", "intermediate", "warning", "terminal"}
    for sm in spec.get("state_machines") or []:
        if not isinstance(sm, dict):
            continue
        sm_id = str(sm.get("id") or "SM_UNKNOWN")
        loc = f"state_machines.{sm_id}"
        ent = str(sm.get("entity") or "").strip()
        if not ent and tier in ("standard", "deep"):
            report.add("SM-ENTITY-01", "P0", loc, f"状态机 '{sm_id}' 缺少必填关联实体 entity", "显式绑定 entities 中已定义的实体 ID。")
        elif ent and ent not in entity_ids:
            report.add("SM-REF-01", "P0", loc, f"状态机关联了未定义的实体：{ent}")

        states = sm.get("states") or []
        state_map: Dict[str, Dict[str, Any]] = {}
        for st in states:
            if not isinstance(st, dict) or not st.get("id"):
                continue
            sid = str(st["id"])
            if sid in state_map:
                report.add("SM-DUP-01", "P0", f"{loc}.states.{sid}", f"状态机内存在重复的状态 ID：{sid}")
                continue
            stype = str(st.get("type") or "").strip()
            if stype and stype not in _valid_state_types:
                report.add("SPEC-ENUM-02", "P0", f"{loc}.states.{sid}.type", f"非法状态类型 '{stype}'，仅允许 initial/normal/intermediate/warning/terminal")
            state_map[sid] = st

        initial = str(sm.get("initial") or "")
        terminals = {str(t) for t in (sm.get("terminals") or []) if t}
        for sid, st in state_map.items():
            if st.get("type") == "terminal":
                terminals.add(sid)

        if not initial or initial not in state_map:
            report.add("SM-INIT-01", "P0", loc, f"状态机初始态 initial='{initial}' 未在 states 中声明")
            continue

        for t in sorted(terminals):
            if t not in state_map:
                report.add("SM-TERM-01", "P0", loc, f"终态 '{t}' 未在 states 中声明")

        adj: Dict[str, List[Dict[str, Any]]] = {sid: [] for sid in state_map}
        rev_adj: Dict[str, Set[str]] = {sid: set() for sid in state_map}
        transitions = sm.get("transitions") or []
        destinations = {}
        for idx, tr in enumerate(transitions):
            if not isinstance(tr, dict):
                continue
            src = str(tr.get("from") or "")
            dst = str(tr.get("to") or "")
            if src not in state_map:
                report.add("SM-EDGE-01", "P0", f"{loc}.transitions[{idx}]", f"转换起点 '{src}' 未在 states 中声明")
                continue
            if dst not in state_map:
                report.add("SM-EDGE-02", "P0", f"{loc}.transitions[{idx}]", f"转换终点 '{dst}' 未在 states 中声明")
                continue
            if not str(tr.get("guard") or "").strip():
                report.add("SM-GUARD-01", "P1", f"{loc}.transitions[{idx}]", f"转换 {src}→{dst} 缺少前置条件 guard")
            trigger = str(tr.get("trigger") or "").strip()
            guard = " ".join(str(tr.get("guard") or "").split())
            if trigger and destinations.setdefault((src, trigger, guard), dst) != dst:
                report.add("SM-CONFLICT", "P0", f"{loc}.transitions[{idx}]", f"{src} 相同触发和条件指向不同状态")
            adj[src].append(tr)
            rev_adj[dst].add(src)

        # 1. 正向 BFS 可达性检测（孤岛状态）
        visited: Set[str] = {initial}
        q: deque[str] = deque([initial])
        while q:
            cur = q.popleft()
            for tr in adj.get(cur, []):
                nxt = str(tr["to"])
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        for isl in sorted(set(state_map.keys()) - visited):
            report.add(
                "SM-ISLAND-01",
                "P0",
                f"{loc}.states.{isl}",
                f"发现孤岛状态 '{isl}'（从初始态 '{initial}' 不可达）",
                "补充到达该状态的合法转换边，或删除冗余状态。",
            )

        # 2. 死锁与终态出边检测
        for sid, st in state_map.items():
            out_edges = adj.get(sid, [])
            if sid in terminals:
                if out_edges:
                    report.add(
                        "SM-TERM-02",
                        "P0",
                        f"{loc}.states.{sid}",
                        f"终态 '{sid}' 不应配置出边（当前存在 {len(out_edges)} 条出边）",
                        "移除终态出边，或将其 type 改为 normal/intermediate 并移出 terminals。",
                    )
                continue

            if not out_edges:
                report.add(
                    "SM-DEADLOCK-01",
                    "P0",
                    f"{loc}.states.{sid}",
                    f"发现死锁状态 '{sid}'（非终态但没有任何出边）",
                    "为该状态补充推进/取消/超时兜底边，或明确将其标记为 terminal。",
                )
            if st.get("type") == "intermediate":
                has_timeout = bool(str(st.get("timeout_rule") or "").strip())
                has_escape = any(tr.get("is_reverse") or "失败" in str(tr.get("trigger") or "") for tr in out_edges)
                if not has_timeout:
                    report.add(
                        "SM-TIMEOUT-01",
                        "P0",
                        f"{loc}.states.{sid}",
                        f"中间态 '{sid}' 缺少超时兜底规则（timeout_rule），存在永久卡死风险",
                        "在 states 中为该中间态补充 timeout_rule（如超时自动取消或主动查单补偿）。",
                    )
                elif not has_escape and len(out_edges) < 2:
                    report.add(
                        "SM-ESCAPE-01",
                        "P1",
                        f"{loc}.states.{sid}",
                        f"中间态 '{sid}' 仅有单一推进边，缺少失败/取消逃生路径",
                        "补充异常失败或超时取消的出边。",
                    )

        # 3. 反向可达性检测（非终态陷阱环路 / 活锁：有出边但永远到不了任何终态）
        valid_terminals = [t for t in terminals if t in state_map]
        if not valid_terminals and state_map:
            report.add(
                "SM-TERM-01",
                "P0",
                f"{loc}.terminals",
                f"状态机 '{sm_id}' 未声明任何有效终态（terminals 为空），所有状态均无法收敛结束",
                "在 terminals 中明确至少一个终态（如 COMPLETED/CANCELLED/FAILED）。",
            )
        elif valid_terminals:
            can_finish: Set[str] = set(valid_terminals)
            rq: deque[str] = deque(valid_terminals)
            while rq:
                cur = rq.popleft()
                for prev in rev_adj.get(cur, set()):
                    if prev not in can_finish:
                        can_finish.add(prev)
                        rq.append(prev)
            for sid in sorted(visited - can_finish):
                if sid not in terminals and adj.get(sid):
                    report.add(
                        "SM-LIVELOCK-01",
                        "P0",
                        f"{loc}.states.{sid}",
                        f"发现活锁/陷阱状态 '{sid}'（存在出边但无法到达任何终态 {valid_terminals}）",
                        "补充通往正常完成/取消/失败终态的出口边。",
                    )


def _check_scope(spec: Dict[str, Any], pages: Set[str], report: LintReport) -> None:
    meta = spec["meta"]
    for key in ("requirements", "user_custom_features", "excluded_standard_modules"):
        val = meta.get(key)
        if key in meta and val is not None and not isinstance(val, list):
            report.add("REQ-FORMAT", "P0", f"meta.{key}", "必须使用列表")
            continue
    ucs = {u["id"]: u for u in spec.get("use_cases") or [] if isinstance(u, dict) and isinstance(u.get("id"), str)}
    for algo in spec.get("algorithms") or []:
        if isinstance(algo, dict) and "uc_refs" in algo:
            refs = algo["uc_refs"]
            if not isinstance(refs, list) or not refs or any(not isinstance(r, str) or r not in ucs for r in refs):
                report.add("REQ-REF", "P0", str(algo.get("id")), "算法 uc_refs 必须引用有效用例")
    active = pages.copy()
    for u in ucs.values():
        active.update((str(u.get("page_id") or ""), str(u.get("ui_target") or "").split("#")[0]))
    for flow in spec.get("business_flows") or []:
        if isinstance(flow, dict):
            active.update(str(s.get("page") or "") for s in flow.get("steps") or [] if isinstance(s, dict))
    for pid in (meta.get("excluded_standard_modules") or []):
        if str(pid).strip() and str(pid).strip() in active:
            report.add("SCOPE-CONFLICT", "P0", "meta.excluded_standard_modules", f"已排除页面 {pid} 仍在页面总账、用例或流程中，请确认范围")
    seen, titles = set(), set()
    for i, req in enumerate(meta.get("requirements") or []):
        loc = f"meta.requirements[{i}]"
        if not isinstance(req, dict) or not all(isinstance(req.get(k), str) and req[k].strip()
                                                for k in ("id", "title", "source", "confirmed_by")):
            report.add("REQ-FORMAT", "P0", loc, "必做需求缺少编号、标题、来源或确认人")
            continue
        rid = req["id"].strip()
        if rid in seen or not re.fullmatch(r"REQ-[A-Za-z0-9_-]+", rid):
            report.add("REQ-ID", "P0", loc, f"需求编号重复或格式错误 {rid}")
        seen.add(rid)
        titles.add(req["title"].strip())
        refs = req.get("uc_refs")
        if not isinstance(refs, list) or not refs or not all(isinstance(r, str) for r in refs) or len(set(refs)) != len(refs):
            report.add("REQ-REF", "P0", loc, f"{rid} 需要不重复的用例编号列表")
            continue
        for uid in refs:
            uc = ucs.get(uid, {})
            target = str(uc.get("ui_target") or "")
            if not re.fullmatch(r"[^#\s]+#[^#\s]+", target) or target.split("#")[0] not in pages:
                report.add("REQ-REF", "P0", loc, f"{rid} 引用的 {uid} 不存在或缺少已登记的页面锚点")
    for title in meta.get("user_custom_features", []):
        if str(title).strip() not in titles:
            report.add("REQ-MISSING", "P0", "meta.user_custom_features", f"定制需求「{title}」尚未关联同名 requirements 与验收用例")


def _check_paths(steps: List[dict], fid: str, report: LintReport) -> None:
    nodes = {str(s.get("id") or "").strip(): s for s in steps}
    starts = {k for k, s in nodes.items() if s.get("kind") == "start"}
    if not starts or "" in nodes or len(nodes) != len(steps):
        report.add("FLOW-NODES", "P0", fid, "流程须有 start 入口，步骤编号须非空且唯一")
        return
    edges = {k: set() for k in nodes}
    reverse = {k: set() for k in nodes}
    exits = set()
    for key, step in nodes.items():
        if not all(isinstance(step.get(field, []), list) for field in ("next", "branches")):
            report.add("FLOW-NODES", "P0", f"{fid}.{key}", "next 和 branches 必须是列表")
            continue
        branches = step.get("branches", [])
        if step.get("kind") == "decision":
            conditions = [b.get("condition") if isinstance(b, dict) else None for b in branches]
            labels = [" ".join(c.split()) if isinstance(c, str) else "" for c in conditions]
            if len(labels) < 2 or "" in labels or step.get("next"):
                report.add("FLOW-CONDITION", "P0", f"{fid}.{key}", "判断节点需至少两个有条件的分支，不能另设无条件 next")
            if len(set(labels)) != len(labels):
                report.add("FLOW-CONFLICT", "P0", f"{fid}.{key}", "同一判断节点的分支条件重复")
        targets = list(step.get("next") or [])
        targets.extend(b.get("to") if isinstance(b, dict) else None for b in step.get("branches") or [])
        for dest in targets:
            dst = str(dest or "").strip()
            if dst in nodes:
                edges[key].add(dst)
                reverse[dst].add(key)
            elif not dst:
                report.add("FLOW-NODES", "P0", f"{fid}.{key}", "连线缺少目标")
        if not targets and (step.get("kind") in ("end", "exception") or
                            (step.get("kind") == "handoff" and str(step.get("owner") or "").strip())):
            exits.add(key)

    def reachable(seeds, graph):
        visited, stack = set(seeds), list(seeds)
        while stack:
            for nxt in graph[stack.pop()] - visited:
                visited.add(nxt)
                stack.append(nxt)
        return visited

    reached = reachable(starts, edges)
    for key in sorted(nodes.keys() - reached):
        report.add("FLOW-UNREACHABLE", "P0", f"{fid}.{key}", "从入口无法到达该步骤")
    for key in sorted(reached - reachable(exits, reverse)):
        report.add("FLOW-NO-EXIT", "P0", f"{fid}.{key}", "无法结束，请补充终点、异常出口或有 owner 的人工接管")


def check_referential_integrity(spec: Dict[str, Any], report: LintReport) -> None:
    raw_tier = str((spec.get("meta") or {}).get("tier") or "Standard")
    tier = raw_tier.lower()
    if tier not in ("quick", "lite", "standard", "deep"):
        report.add(
            "META-TIER-01",
            "P0",
            "meta.tier",
            f"meta.tier 值 '{raw_tier}' 不在合法枚举 Quick / Lite / Standard / Deep 内",
            "请设置为 Quick、Lite、Standard 或 Deep。",
        )
    role_ids = {str(r.get("id")) for r in (spec.get("roles") or []) if isinstance(r, dict) and r.get("id")}
    br_ids = {str(b.get("id")) for b in (spec.get("business_rules") or []) if isinstance(b, dict) and b.get("id")}
    evt_map = {str(e.get("id")): e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("id")}
    sm_ids = {str(s.get("id")) for s in (spec.get("state_machines") or []) if isinstance(s, dict) and s.get("id")}
    ledger_page_ids = {
        str(pg.get("id")).strip()
        for grp in (spec.get("page_ledger") or [])
        if isinstance(grp, dict)
        for pg in (grp.get("pages") or [])
        if isinstance(pg, dict) and pg.get("id")
    }

    _check_scope(spec, ledger_page_ids, report)

    # 0. 实体幂等键与字段一致性和父子关系校验
    ent_ids = {str(e.get("id")) for e in (spec.get("entities") or []) if isinstance(e, dict) and e.get("id")}
    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict) or not ent.get("id"):
            continue
        eid = str(ent["id"])
        fnames = {str(f.get("name")) for f in (ent.get("fields") or []) if isinstance(f, dict) and f.get("name")}
        idem = str(ent.get("idempotency_key") or "").strip()
        if idem and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", idem) and idem not in fnames:
            report.add(
                "ENT-KEY-FIELD-01",
                "P1",
                f"entities.{eid}.idempotency_key",
                f"实体 '{eid}' 声明的幂等键字段 '{idem}' 未在 fields 中定义，前后端建表易脱节",
                f"在 entities.{eid}.fields 中补全 '{idem}' 字段定义。",
            )
        parent_ref = str(ent.get("parent_entity") or "").strip()
        if parent_ref and parent_ref not in ent_ids:
            report.add("ENT-PARENT-01", "P0", f"entities.{eid}.parent_entity", f"子表引用了未定义的父实体：{parent_ref}")

    # 1. 事件正逆配对与引用检查
    for eid, ev in evt_map.items():
        sm_ref = ev.get("state_machine")
        if sm_ref and sm_ref not in sm_ids:
            report.add("EVT-REF-01", "P0", f"events.{eid}", f"事件引用了不存在的状态机：{sm_ref}")
        for br in ev.get("rules") or []:
            if br not in br_ids:
                report.add("EVT-REF-02", "P0", f"events.{eid}", f"事件引用了未定义的业务规则：{br}")
        paired = str(ev.get("paired_event") or "").strip()
        if paired:
            if paired not in evt_map:
                report.add("EVT-PAIR-01", "P0", f"events.{eid}", f"配对事件 '{paired}' 未定义")
            elif ev.get("direction") == evt_map[paired].get("direction"):
                report.add("EVT-PAIR-02", "P0", f"events.{eid}", f"事件 '{eid}' 与 '{paired}' 方向相同，未构成正逆配对")
        elif tier == "deep" and ev.get("direction") == "forward":
            report.add(
                "EVT-PAIR-03",
                "P0",
                f"events.{eid}",
                f"Deep 档正向事件 '{eid}' 缺少逆向配对事件（paired_event）",
                "为每个正向资产/状态事件成对定义逆向事件（退款/取消/回滚）。",
            )

    # 2. 二维决策矩阵笛卡尔积完整性检查
    for dm in spec.get("decision_matrices") or []:
        if not isinstance(dm, dict):
            continue
        dm_id = str(dm.get("id") or "DM_UNKNOWN")
        xs = [str(x) for x in (dm.get("x_values") or [])]
        ys = [str(y) for y in (dm.get("y_values") or [])]
        if not xs or not ys:
            report.add(
                "DM-AXIS-01",
                "P0",
                f"decision_matrices.{dm_id}",
                f"二维决策矩阵 '{dm_id}' 缺少 x_values 或 y_values 维度枚举",
                "请为二维矩阵同时提供非空的 x_values 与 y_values。",
            )
            continue
        cells = dm.get("cells") or {}
        for y in ys:
            for x in xs:
                key = f"{y}|{x}"
                val = str(cells.get(key) or "").strip() if isinstance(cells, dict) else ""
                if not val:
                    report.add(
                        "DM-CELL-01",
                        "P0",
                        f"decision_matrices.{dm_id}",
                        f"二维决策矩阵缺少格子定义：'{key}'",
                        f"在 cells 中补齐 '{key}' 对应的明确动作。",
                    )

    # 3. 用例引用、异常分支与 UI 锚点检查
    for uc in spec.get("use_cases") or []:
        if not isinstance(uc, dict):
            continue
        uc_id = str(uc.get("id") or "UC_UNKNOWN")
        loc = f"use_cases.{uc_id}"
        prio = str(uc.get("priority") or "P1").upper()

        role_ref = uc.get("role")
        if role_ref and str(role_ref) not in role_ids:
            report.add("UC-REF-01", "P0", loc, f"用例引用了未定义角色：{role_ref}")
        for rr in uc.get("role_refs") or []:
            if rr and str(rr) not in role_ids:
                report.add("UC-REF-01", "P0", loc, f"用例 role_refs 引用了未定义角色：{rr}")
        for br in uc.get("rules") or []:
            if br not in br_ids:
                report.add("UC-REF-02", "P0", loc, f"用例引用了未定义业务规则：{br}")
        for ev in uc.get("events") or []:
            if ev not in evt_map:
                report.add("UC-REF-03", "P0", loc, f"用例引用了未定义事件：{ev}")

        if prio == "P0":
            excs = uc["exceptions"] if isinstance(uc.get("exceptions"), list) else []
            cats = {str(e.get("category") or "").lower() for e in excs if isinstance(e, dict) and e.get("category")}
            if tier != "quick":
                if not isinstance(role_ref, str) or not role_ref.strip():
                    report.add("UC-CONTENT", "P0", loc, "缺少执行角色 role")
                for field in ("steps", "postconditions"):
                    values = uc.get(field)
                    if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
                        report.add("UC-CONTENT", "P0", loc, f"{field} 须提供非空的操作或结果列表")
                for i, ex in enumerate(excs):
                    missing = [k for k in ("category", "scenario", "handling", "error_code", "user_message")
                               if not isinstance(ex, dict) or not isinstance(ex.get(k), str) or not ex[k].strip()]
                    if missing:
                        report.add("UC-EXC-02", "P0", f"{loc}.exceptions[{i}]", f"异常缺少 {', '.join(missing)}")
            min_cats = 1 if tier in ("quick", "lite") else 3
            if len(cats) < min_cats:
                report.add(
                    "UC-EXC-01",
                    "P0",
                    loc,
                    f"P0 用例 '{uc_id}' 异常分支仅覆盖 {len(cats)} 类（{sorted(cats)}），{raw_tier} 档要求至少覆盖 {min_cats} 类（data/concurrency/permission/boundary）",
                    "在 exceptions 中补齐数据异常、并发幂等、越权或极值边界分支。",
                )
            if not str(uc.get("ui_target") or "").strip():
                report.add(
                    "UC-UI-01",
                    "P1",
                    loc,
                    f"P0 用例 '{uc_id}' 缺少 ui_target 页面元素锚点，无法自动对齐原型用例锚点",
                    "补充 ui_target（例如 OrderDetailPage#btn-refund）。",
                )
        uc_page_id = str(uc.get("page_id") or str(uc.get("ui_target") or "").split("#", 1)[0]).strip()
        if uc.get("page_id") and "#" in str(uc.get("ui_target")) and str(uc["ui_target"]).split("#")[0] != uc_page_id:
            report.add("UC-PAGE-01", "P0", loc, "page_id 与 ui_target 指向不同页面")
        if ledger_page_ids and uc_page_id and uc_page_id not in ledger_page_ids:
            report.add(
                "UC-PAGE-01",
                "P0",
                loc,
                f"用例 '{uc_id}' 的页面主键 '{uc_page_id}' 不在 page_ledger 已注册页面中（ui_target 应按 <page_id>#<element_id> 约定填写）",
                "将 ui_target 的 # 前缀或 page_id 改为 page_ledger[].pages[].id 中已存在的页面主键。",
            )


def _match_keyword(kw: str, text: str) -> bool:
    """对纯 ASCII 英文短词使用词边界匹配（避免 storage_mb 命中 rag、access_token 命中 token），中文保留子串匹配。"""
    kl = kw.lower().strip()
    if not kl:
        return False
    if kl.isascii():
        pat = _ASCII_KW_RE_CACHE.get(kl)
        if pat is None:
            pat = re.compile(r"(?<![a-z0-9_])" + re.escape(kl) + r"(?![a-z0-9_])")
            _ASCII_KW_RE_CACHE[kl] = pat
        return bool(pat.search(text))
    return kl in text


def _build_domain_signal_text(spec: Dict[str, Any]) -> str:
    """提取用于行业领域判定的有效需求文本，排除 out_of_scope、被否决方案与 rollout/dependencies 技术降级描述。"""
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    kept_decisions = [
        d for d in (meta.get("decision_options") or [])
        if isinstance(d, dict) and str(d.get("decision", "")).strip() not in ("放弃", "否决", "rejected")
    ]
    cleaned_meta = {
        "id": meta.get("id"),
        "title": meta.get("title"),
        "domains": meta.get("domains"),
        "product_type": meta.get("product_type"),
        "background": meta.get("background"),
        "objective": meta.get("objective"),
        "glossary": meta.get("glossary"),
        "decision_options": kept_decisions,
        "metrics": meta.get("metrics"),
    }
    # 实体字段不引入技术字段名(name)避免干扰，只保留实体名称与字段中文说明
    cleaned_entities = []
    for ent in spec.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        cleaned_entities.append(
            {
                "id": ent.get("id"),
                "name": ent.get("name"),
                "fields": [
                    {"description": f.get("description")}
                    for f in (ent.get("fields") or [])
                    if isinstance(f, dict)
                ],
            }
        )
    signal_obj = {
        "meta": cleaned_meta,
        "ai_spec": spec.get("ai_spec"),
        "roles": spec.get("roles"),
        "entities": cleaned_entities,
        "state_machines": spec.get("state_machines"),
        "events": spec.get("events"),
        "decision_matrices": spec.get("decision_matrices"),
        "business_rules": spec.get("business_rules"),
        "use_cases": spec.get("use_cases"),
    }
    return json.dumps(signal_obj, ensure_ascii=False).lower()


MONEY_ENTITY_RE = re.compile(
    r"(?:pay|order|refund|tx|loan|repay|settle|account|ledger|wallet|invoice|withdraw|deposit|支付|订单|退款|放款|还款|结算|流水|账|发票|充值|提现)",
    re.IGNORECASE,
)


def _find_money_entities(entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    matched: List[Dict[str, Any]] = []
    for ent in entities:
        eid = str(ent.get("id") or "")
        ename = str(ent.get("name") or "")
        has_money_field = any(
            isinstance(f, dict) and MONEY_FIELD_RE.search(str(f.get("name") or ""))
            for f in (ent.get("fields") or [])
        )
        if MONEY_ENTITY_RE.search(eid) or MONEY_ENTITY_RE.search(ename) or has_money_field:
            matched.append(ent)
    return matched


def check_domain_assertions(spec: Dict[str, Any], report: LintReport) -> Tuple[List[str], Dict[str, str], List[str]]:
    if not ASSERTIONS_FILE.exists():
        report.add("DOM-MISSING", "P0", "references", "找不到行业断言库，无法校验")
        return [], {}, []
    cfg = _load_assertions_cached()
    assertions = cfg.get("assertions") or []

    signal_text = _build_domain_signal_text(spec)
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    declared_domains = {str(d).lower() for d in (meta.get("domains") or [])}
    product_type = str(meta.get("product_type") or "standard").lower()
    is_ai_product = product_type == "ai" or bool(spec.get("ai_spec")) or "ai_product" in declared_domains
    waived_map = _waiver_map(spec)
    requested = meta.get("waived_assertions") or []
    if not isinstance(requested, list) or len(waived_map) != len(requested):
        report.add("WAIVER-01", "P0", "meta.waived_assertions", "豁免列表格式错误、内容缺失、编号重复或已过期")
    known = {str(a["id"]) for a in assertions if isinstance(a, dict) and a.get("id")}
    for rid in waived_map:
        if rid not in known and not re.fullmatch(r"CLOSURE-0[1-6]|FLOW-CLOSURE-0[12]", rid):
            report.add("WAIVER-01", "P0", "meta.waived_assertions", f"无法识别豁免编号 {rid}")

    triggered: List[str] = []
    triggered_reasons: Dict[str, str] = {}
    waived_used: List[str] = []

    for rule in assertions:
        if not isinstance(rule, dict) or not rule.get("id"):
            continue
        rid = str(rule["id"])
        sev = str(rule.get("severity") or "P0")
        if rid in waived_map and sev == "P0":
            report.add("WAIVER-02", "P0", "meta.waived_assertions", f"{rid} 为不可豁免的行业 P0 红线")
        kws = [str(k) for k in (rule.get("trigger_keywords") or [])]
        sec_kws = [str(k) for k in (rule.get("secondary_keywords") or [])]
        rule_domain = str(rule.get("domain", "")).lower()

        # 若 Spec 显式声明了 domains，跳过无关跨领域规则（保留 AI 显式上下文及高危资金/多租户约束）
        if declared_domains and rule_domain and rule_domain not in declared_domains:
            if not ((rule_domain == "ai_product" and is_ai_product) or rule_domain in ("payment", "saas")):
                continue

        # AI 专属断言（如 DOM-AI-03/04）仅在 AI 产品或显式 AI 上下文下触发，避免“引用/自动执行/知识库”误杀传统业务 PRD
        if rule_domain == "ai_product" and not is_ai_product:
            ai_explicit = any(_match_keyword(k, signal_text) for k in ("llm", "大模型", "rag", "agent", "prompt", "aigc", "mcp", "function calling", "向量检索"))
            if not ai_explicit:
                continue

        matched_primary = [k for k in kws if _match_keyword(k, signal_text)]
        primary_hit = bool(matched_primary)
        reason_parts: List[str] = []
        if matched_primary:
            reason_parts.append(f"命中词:{matched_primary[0]}")
        elif is_ai_product and (rid in ("DOM-AI-01", "DOM-AI-02", "DOM-AI-05") or (rid == "DOM-AI-04" and _write_tools(spec))):
            primary_hit = True
            reason_parts.append("AI产品上下文")

        matched_sec = [k for k in sec_kws if _match_keyword(k, signal_text)] if sec_kws else []
        secondary_hit = (not sec_kws) or bool(matched_sec)
        if matched_sec:
            reason_parts.append(f"二级词:{matched_sec[0]}")
        if not (primary_hit and secondary_hit):
            continue

        if rid in waived_map and sev != "P0":
            waived_used.append(f"{rid}({waived_map[rid]})")
            continue

        triggered.append(rid)
        triggered_reasons[rid] = ", ".join(reason_parts) if reason_parts else "内容命中"

        ctype = rule.get("check_type")
        if ctype == "no_float_money":
            for ent in spec.get("entities") or []:
                if not isinstance(ent, dict):
                    continue
                for fld in (ent.get("fields") or []):
                    if not isinstance(fld, dict):
                        continue
                    fname = str(fld.get("name") or "")
                    ftype = str(fld.get("type") or "")
                    if MONEY_FIELD_RE.search(fname) and FLOAT_TYPE_RE.match(ftype):
                        report.add(rid, sev, f"entities.{ent.get('id')}.{fname}", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_idempotency_key":
            entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
            money_ents = _find_money_entities(entities)
            if money_ents:
                missing_idem = [str(e.get("id") or "?") for e in money_ents if not str(e.get("idempotency_key") or "").strip()]
                if missing_idem:
                    report.add(
                        rid,
                        sev,
                        f"entities({','.join(missing_idem)})",
                        f"{rule['description']}（缺失实体：{', '.join(missing_idem)}）",
                        rule.get("fix_hint", ""),
                    )
            else:
                has_idem = any(str(e.get("idempotency_key") or "").strip() for e in entities)
                if not has_idem:
                    report.add(rid, sev, "entities", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_2d_matrix":
            if not (spec.get("decision_matrices") or []):
                report.add(rid, sev, "decision_matrices", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_reverse_compensation_and_negative_handling":
            rev_events = [e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("direction") == "reverse"]
            has_neg_policy = any(k in signal_text for k in ("负分", "负数", "冻结", "扣为0", "允许记负", "余额不足时"))
            if not rev_events or not has_neg_policy:
                report.add(rid, sev, "events", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_warning_before_revocation":
            has_warn_state = any(
                st.get("type") == "warning" or "预警" in str(st.get("label") or "")
                for sm in (spec.get("state_machines") or [])
                if isinstance(sm, dict)
                for st in (sm.get("states") or [])
                if isinstance(st, dict)
            )
            has_warn_notice = any("预警" in str(e.get("notification") or "") for e in (spec.get("events") or []) if isinstance(e, dict))
            if not (has_warn_state or has_warn_notice):
                report.add(rid, sev, "state_machines", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_intermediate_timeout":
            inter_states = [
                (sm.get("id"), st)
                for sm in (spec.get("state_machines") or [])
                if isinstance(sm, dict)
                for st in (sm.get("states") or [])
                if isinstance(st, dict) and st.get("type") == "intermediate"
            ]
            if inter_states:
                missing_timeout = [
                    f"{sm_id}.{st.get('id')}"
                    for sm_id, st in inter_states
                    if not str(st.get("timeout_rule") or "").strip()
                ]
                if missing_timeout:
                    report.add(
                        rid,
                        sev,
                        f"state_machines({','.join(missing_timeout)})",
                        f"{rule['description']}（未配置 timeout_rule 的中间态：{', '.join(missing_timeout)}）",
                        rule.get("fix_hint", ""),
                    )
            else:
                has_kw_timeout = any(k in signal_text for k in ("超时自动取消", "超时释放", "自动关单", "ttl"))
                if not has_kw_timeout:
                    report.add(rid, sev, "state_machines", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_reverse_event_for_erp":
            rev_events = [e for e in (spec.get("events") or []) if isinstance(e, dict) and e.get("direction") == "reverse"]
            if not rev_events:
                report.add(rid, sev, "events", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_concurrency_exception":
            p0_ucs = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict) and str(u.get("priority", "")).upper() == "P0"]
            missing_conc_ucs = [
                str(u.get("id"))
                for u in p0_ucs
                if not any(
                    str(ex.get("category", "")).lower() == "concurrency"
                    for ex in (u.get("exceptions") or [])
                    if isinstance(ex, dict)
                )
            ]
            if p0_ucs and missing_conc_ucs:
                report.add(rid, sev, f"use_cases({','.join(missing_conc_ucs)})", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_tenant_isolation":
            ents = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
            missing_tenant_ents = [
                str(e.get("id"))
                for e in ents
                if not any("tenant" in str(f.get("name") or "").lower() for f in (e.get("fields") or []) if isinstance(f, dict))
            ]
            has_tenant_scope = any("租户" in str(r.get("data_scope") or "") for r in (spec.get("roles") or []) if isinstance(r, dict))
            if not ents or missing_tenant_ents or not has_tenant_scope:
                loc = f"entities({','.join(missing_tenant_ents)})" if missing_tenant_ents else "roles/entities"
                report.add(rid, sev, loc, rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_spec_block":
            ai_spec = spec.get("ai_spec")
            if not isinstance(ai_spec, dict) or not ai_spec.get("interaction_paradigm") or not ai_spec.get("model_routing"):
                report.add(rid, sev, "ai_spec", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_eval_gate":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            eg = ai_spec.get("eval_gates") if isinstance(ai_spec.get("eval_gates"), dict) else {}
            if not eg or not eg.get("golden_dataset_size") or not eg.get("pass_thresholds") or not eg.get("release_blocker"):
                report.add(rid, sev, "ai_spec.eval_gates", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_rag_acl_and_citation":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            rc = ai_spec.get("rag_config") if isinstance(ai_spec.get("rag_config"), dict) else {}
            if not rc or not str(rc.get("acl_filter") or "").strip() or rc.get("citation_required") is not True or not rc.get("min_score_threshold"):
                report.add(rid, sev, "ai_spec.rag_config", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_tool_human_confirm":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            tools = ai_spec.get("agent_tools") or []
            write_tools = _write_tools(spec)
            if not tools:
                report.add(rid, sev, "ai_spec.agent_tools", rule["description"], rule.get("fix_hint", ""))
            elif write_tools:
                missing_confirm = any(t.get("require_human_confirm") is not True for t in write_tools)
                missing_steps = any(type(t.get("max_steps")) is not int or t["max_steps"] <= 0 for t in write_tools)
                if missing_confirm or missing_steps:
                    report.add(rid, sev, "ai_spec.agent_tools", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_ai_fallback_and_budget":
            ai_spec = spec.get("ai_spec") if isinstance(spec.get("ai_spec"), dict) else {}
            mr = ai_spec.get("model_routing") if isinstance(ai_spec.get("model_routing"), dict) else {}
            cs = ai_spec.get("cost_sla") if isinstance(ai_spec.get("cost_sla"), dict) else {}
            if not mr.get("fallback_model") or not cs.get("max_tokens_per_run"):
                report.add(rid, sev, "ai_spec.model_routing/cost_sla", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_fintech_idempotency_and_repay_order":
            entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
            money_ents = _find_money_entities(entities)
            if money_ents:
                missing_idem = [str(e.get("id") or "?") for e in money_ents if not str(e.get("idempotency_key") or "").strip()]
                has_idem = not missing_idem
            else:
                has_idem = any(str(e.get("idempotency_key") or "").strip() for e in entities)
            rules_text = json.dumps(spec.get("business_rules") or [], ensure_ascii=False).lower()
            has_repay = any(k in rules_text for k in ("冲账顺序", "先息后本", "先罚息", "罚息", "银行家", "decimal", "精度", "整数分"))
            if not has_idem or not has_repay:
                report.add(rid, sev, "entities/business_rules", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_dual_role_review":
            roles = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
            has_sep = any(str(r.get("approval_separation") or "").strip() not in ("", "无", "-") for r in roles)
            if len(roles) < 2 or not has_sep:
                report.add(rid, sev, "roles", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_gov_sla_pause_rule":
            sm_rules_text = json.dumps(
                {"state_machines": spec.get("state_machines") or [], "business_rules": spec.get("business_rules") or []},
                ensure_ascii=False,
            ).lower()
            has_pause = any(k in sm_rules_text for k in ("暂停", "中止", "扣除时限", "不计入", "挂起计时"))
            roles = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
            has_sep = len(roles) >= 3 or any(str(r.get("approval_separation") or "").strip() not in ("", "无", "-") for r in roles)
            if not has_pause or not has_sep:
                report.add(rid, sev, "state_machines/business_rules/roles", rule["description"], rule.get("fix_hint", ""))

        elif ctype == "require_guardrail_terms":
            required_any = [str(k) for k in (rule.get("required_any") or []) if str(k).strip()]
            def _hit_positive(kw: str) -> bool:
                if not _match_keyword(kw, signal_text):
                    return False
                neg_pat = r"(?:不支持|不做|无需|暂不|不提供|禁止开启).{0,6}" + re.escape(kw.lower())
                if re.search(neg_pat, signal_text.lower()):
                    # 若仅在否定语境中出现，不算满足护栏口径
                    pos_hits = len(re.findall(re.escape(kw.lower()), signal_text.lower()))
                    neg_hits = len(re.findall(neg_pat, signal_text.lower()))
                    return pos_hits > neg_hits
                return True
            if required_any and not any(_hit_positive(k) for k in required_any):
                report.add(
                    rid,
                    sev,
                    "business_rules/use_cases",
                    f"{rule['description']}（未找到护栏口径：{' / '.join(required_any[:4])}）",
                    rule.get("fix_hint", ""),
                )

    return triggered, triggered_reasons, waived_used


_DRAWER_TECH_LEAK_RE = re.compile(
    r"\bWHERE\b|\b(?:ENT|SM)_[A-Z][A-Z0-9_]{2,}\b|Append-Only|"
    r"\b(?:qty|created|updated|approved|received|picked|counted|tenant|warehouse|owner|in_transit|shipped|req|external|open)_[a-z_]+\b"
)
_OFFLINE_TW_CLASS_RE = re.compile(
    r"^(?:(?:sm|md|lg|xl|hover|focus|disabled):)?"
    r"(?:bg|text|border|ring|grid-cols|col-span|gap|p|px|py|pt|pb|pl|pr|m|mx|my|mt|mb|ml|mr|"
    r"w|h|min-w|max-w|max-h|rounded|shadow|space-y|space-x|flex|items|justify|font|leading|overflow|z)-[a-z0-9_/\[\].-]+$"
)
_DRAWER_SKIP_KEYS = {"id", "ucId", "parentPage", "entryFrom", "name", "type", "key", "errorCodes", "contextType"}


def _iter_drawer_strings(obj: Any, key_name: str = "") -> List[str]:
    out: List[str] = []
    if key_name in _DRAWER_SKIP_KEYS:
        return out
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for it in obj:
            out.extend(_iter_drawer_strings(it, key_name))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_iter_drawer_strings(v, str(k)))
    return out


def _scan_drawer_tech_leaks(html_source: str) -> List[str]:
    """仅扫描抽屉规格块（window.__PM_OS_SPEC__.pageSpecs 与 PRD_PAGE_SPECS），避免误伤正常 JS 变量名。"""
    hits: List[str] = []
    seen: Set[str] = set()
    # 1. JSON 形式的 window.__PM_OS_SPEC__
    m_spec = re.search(
        r"window\.__PM_OS_SPEC__\s*=\s*(\{[\s\S]*?\});\s*(?:\n[ \t]*//\s*PM_OS_SPEC_BUNDLE_END|</script>)",
        html_source,
    )
    if m_spec:
        try:
            payload = json.loads(m_spec.group(1))
            ps = payload.get("pageSpecs") if isinstance(payload, dict) else None
            if isinstance(ps, dict):
                for txt in _iter_drawer_strings(ps):
                    for tok in _DRAWER_TECH_LEAK_RE.findall(txt):
                        if tok not in seen:
                            seen.add(tok)
                            hits.append(tok)
        except Exception:
            pass
    # 2. JS 对象字面量形式的 const PRD_PAGE_SPECS = { ... };（仅扫描字符串字面量，跳过 errorCodes/键名）
    m_prd = re.search(r"\b(?:const|let|var)\s+PRD_PAGE_SPECS\s*=\s*\{", html_source)
    if m_prd:
        pos = m_prd.end() - 1
        depth = 0
        in_str: str | None = None
        escaped = False
        end_pos = len(html_source)
        for i in range(pos, len(html_source)):
            ch = html_source[i]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == in_str:
                    in_str = None
                continue
            if ch in ("'", '"', "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end_pos = i + 1
                    break
        prd_block = html_source[pos:end_pos]
        prd_block = re.sub(r"errorCodes\s*:\s*\[[\s\S]*?\]", " ", prd_block)
        for sm in re.finditer(r"(['\"`])((?:\\.|(?!\1)[^\\]){2,500})\1", prd_block):
            lit = sm.group(2)
            for tok in _DRAWER_TECH_LEAK_RE.findall(lit):
                if tok not in seen:
                    seen.add(tok)
                    hits.append(tok)
    return hits


def _scan_missing_offline_css_classes(html_source: str) -> List[str]:
    """检测离线单文件 HTML（无外部 CSS/Tailwind CDN）中引用但未在 <style> 定义的工具类。"""
    if re.search(r"<script[^>]+src=[\"']https?://[^\"']*tailwind", html_source, flags=re.I):
        return []
    if re.search(r"<link[^>]+rel=[\"']stylesheet[\"'][^>]+href=[\"']https?://", html_source, flags=re.I):
        return []
    styles = "\n".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", html_source, flags=re.I))
    if not styles.strip():
        return []
    defined: Set[str] = {
        re.sub(r"\\(.)", r"\1", m.group(1))
        for m in re.finditer(r"\.((?:\\.|[a-zA-Z0-9_-])+)", styles)
    }
    stripped = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", html_source, flags=re.I)
    stripped = re.sub(r"data:image/svg\+xml;base64,[A-Za-z0-9+/=]+", "", stripped)
    used: Set[str] = set()
    for m in re.finditer(r'class="([^"]+)"', stripped):
        raw_cls = m.group(1)
        # 静态 token
        for tok in raw_cls.split():
            if "${" in tok or "?" in tok or ":" in tok and not re.match(r"^(?:sm|md|lg|xl|hover|focus|disabled):", tok):
                continue
            if _OFFLINE_TW_CLASS_RE.match(tok):
                used.add(tok)
        # 三元表达式内的引号字面量 token
        for expr in re.findall(r"\$\{([^}]+)\}", raw_cls):
            for lit in re.findall(r"['\"]([^'\"]+)['\"]", expr):
                for tok in lit.split():
                    if _OFFLINE_TW_CLASS_RE.match(tok):
                        used.add(tok)
    return sorted(c for c in used if c not in defined)


def check_prototype_coverage(spec: Dict[str, Any], proto_dir: Path, report: LintReport, spec_path: Path | None = None) -> Dict[str, Any]:
    p0_ucs = [str(u.get("id")) for u in (spec.get("use_cases") or []) if isinstance(u, dict) and str(u.get("priority", "")).upper() == "P0"]
    found_ucs: Set[str] = set()
    if not proto_dir.exists() or not proto_dir.is_dir():
        report.add(
            "PROTO-DIR-01",
            "P0",
            str(proto_dir),
            f"指定的原型目录不存在：{proto_dir}",
            "确认 --prototype-dir 路径是否正确。",
        )
        return {"p0_total": len(p0_ucs), "covered": 0, "missing": p0_ucs, "coverage_pct": 0.0, "dir_exists": False}

    uc_pattern = re.compile(
        r"""(?:data-uc|ucId|uc-id)\s*(?:=|:)\s*(?:\{\s*)?["']+(UC-[A-Za-z0-9_-]+)["']+"""
    )
    proto_texts: List[str] = []
    for ext in ("*.tsx", "*.jsx", "*.vue", "*.ts", "*.js", "*.html"):
        for fp in proto_dir.rglob(ext):
            try:
                rel_parts = fp.relative_to(proto_dir).parts
            except ValueError:
                continue
            if any(part in IGNORE_PROTO_DIRS for part in rel_parts):
                continue
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            proto_texts.append(txt)
            for m in uc_pattern.findall(txt):
                found_ucs.add(m)

    # 反假原型与模板残留检查（针对非空原型代码）
    joined_proto = "\n".join(proto_texts)
    if "__PROJECT_TITLE__" in joined_proto or "<title>PM-OS 3.0 交互原型</title>" in joined_proto:
        report.add(
            "PROTO-TPL-01",
            "P1",
            str(proto_dir),
            "原型中仍残留未替换的模板占位符（__PROJECT_TITLE__ 或默认模板标题）",
            "替换为真实业务项目名称。",
        )
    if "P0 用例验收快捷导航" in joined_proto:
        report.add(
            "PROTO-SHELL-01",
            "P1",
            str(proto_dir),
            "原型左侧栏检测到“P0 用例验收快捷导航”测试展板壳子，违背纯净企业级 UI 规范",
            "改用右侧停靠式联动 PRD 抽屉，业务主区只保留真实业务菜单。",
        )
    meta_obj = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    systems_decl = [s for s in (meta_obj.get("systems") or []) if isinstance(s, dict)]
    terminals = {str(s.get("terminal") or "").upper() for s in systems_decl if s.get("terminal")}
    is_mobile_only = bool(terminals) and terminals.issubset({
        "MINIPROGRAM", "MINI_PROGRAM", "H5", "H5_MOBILE", "MOBILE_H5", "APP", "MOBILE", "IOS", "ANDROID",
    })

    if (proto_dir / "index.html").exists() and not (proto_dir / "package.json").exists():
        excluded_for_stack = {str(x).strip() for x in (meta_obj.get("excluded_standard_modules") or []) if str(x).strip()}
        biz_page_count = sum(
            1
            for grp in (spec.get("page_ledger") or [])
            if isinstance(grp, dict)
            for pg in (grp.get("pages") or [])
            if isinstance(pg, dict)
            and pg.get("id")
            and str(pg["id"]).strip() not in excluded_for_stack
            and str(pg["id"]).strip() != "blueprint"
        )
        if not is_mobile_only and biz_page_count > 5:
            allow_large = bool(meta_obj.get("allow_singlefile_large"))
            if biz_page_count > 15 and not allow_large:
                report.add(
                    "PROTO-STACK-01",
                    "P0",
                    str(proto_dir / "index.html"),
                    f"当前 Spec 含 {biz_page_count} 个业务页面（> 15 页），禁止硬塞进单文件 HTML",
                    "请改用 --stack react（按页拆文件 + inline-dist.mjs 离线单文件打包）；确需单文件演示时在 meta.allow_singlefile_large 设为 true。",
                )
            else:
                report.add(
                    "PROTO-STACK-01",
                    "P1",
                    str(proto_dir / "index.html"),
                    f"当前 Spec 含 {biz_page_count} 个业务页面（> 5 页），中大型 B 端原型建议优先选用 React 工程栈",
                    "使用 --stack react（按页拆文件 + inline-dist.mjs 离线单文件打包）以防单文件膨胀并让文件级范围锁生效。",
                )
        has_flow_entry = any(
            tok in joined_proto
            for tok in ("id: 'blueprint'", 'id: "blueprint"', "openFlowViewer", "blueprint-modal", "flow-modal", "流程图")
        )
        if not has_flow_entry:
            report.add(
                "PROTO-FLOW-01",
                "P1",
                str(proto_dir / "index.html"),
                "单文件原型缺失顶栏/壳外「流程图」大画布视图入口",
                "在顶栏演示工具条增加「流程图」按钮并在壳外全宽弹层/画布中展示，严禁塞进手机屏内部业务菜单。",
            )
        if is_mobile_only and not any(tok in joined_proto for tok in ("function-tree", "page-tree", "功能树", "页面地图")):
            report.add(
                "PROTO-TREE-01",
                "P1",
                str(proto_dir / "index.html"),
                "C 端/移动端原型缺少壳外「功能树 / 页面地图」导航面板，研发难以一眼盘清全量页面并直达",
                "参照 html-starter/mobile-shell.html 在手机壳外左侧提供可折叠「功能树」面板，点击节点直达页面。",
            )
        if "PRD_PAGE_SPECS" not in joined_proto or (
            "actions:" not in joined_proto and "pageRules:" not in joined_proto
        ):
            report.add(
                "PROTO-PRD-01",
                "P1",
                str(proto_dir / "index.html"),
                "原型内嵌 PRD_PAGE_SPECS 缺少结构化操作流转或字段清单",
                "参照 html-starter/prototype-shell.html 或 mobile-shell.html 补全产品人话版「需求注释」。",
            )
        index_html_path = proto_dir / "index.html"
        html_source = index_html_path.read_text(encoding="utf-8", errors="ignore")
        visible_html = re.sub(r"<(script|style)\b[^>]*>[\s\S]*?</\1>", " ", html_source, flags=re.I)
        visible_html = re.sub(r"<[^>]+>", "\n", visible_html)
        process_leaks_html = [x for x in ("拍板点 ①", "拍板点 ②", "拍板点 ③", "盲区扫描") if x in joined_proto]
        err_leaks_html = re.findall(r"\bERR_[A-Z0-9_]{3,}\b", visible_html)
        # 单文件原型的 Toast/弹窗/PRD_PAGE_SPECS 提示文案均在 <script> 字符串字面量内，需一并扫描（排除 errorCodes 附录映射表）
        script_blocks = re.findall(r"<script(?![^>]*src=)[^>]*>([\s\S]*?)</script>", html_source, flags=re.I)
        for sb in script_blocks:
            sb_clean = re.sub(r"errorCodes\s*:\s*\[[\s\S]*?\]", " ", sb)
            for sm in re.finditer(r"(['\"`])((?:\\.|(?!\1)[^\\]){3,400})\1", sb_clean):
                lit = sm.group(2)
                for em in re.findall(r"\bERR_[A-Z0-9_]{3,}\b", lit):
                    if em not in err_leaks_html:
                        err_leaks_html.append(em)
        drawer_tech_leaks = _scan_drawer_tech_leaks(html_source)
        if process_leaks_html or err_leaks_html or drawer_tech_leaks:
            leak_sample = (process_leaks_html + err_leaks_html + drawer_tech_leaks)[:5]
            report.add(
                "PROTO-LANG-01",
                "P1",
                str(proto_dir / "index.html"),
                f"原型界面或需求注释中泄露了工作流内部过程术语、英文错误码或技术字段（如 {leak_sample}）",
                "将内部过程话术改为客观的产品范围与边界说明；面向用户的提示与需求注释改为纯中文人话，SQL/表名/字段名仅留 PRD 附录/OpenAPI。",
            )
        missing_css = _scan_missing_offline_css_classes(html_source)
        if missing_css:
            report.add(
                "PROTO-CSS-01",
                "P1",
                str(proto_dir / "index.html"),
                f"离线单文件 HTML 使用了 {len(missing_css)} 个未在 <style> 定义的样式类：{', '.join(missing_css[:10])}",
                "在内联 <style> 中补齐缺失的工具类定义，或改用已存在的 Design Token 样式类。",
            )
        from html.parser import HTMLParser
        # 使用支持 JS 字符串跳过与忽略内联脚本的解析器，防止字符串里的 "</script>" 误截断触发假 P0
        class _TagGuard(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = []
                self.errors = []
            def handle_starttag(self, tag, attrs):
                if tag in ("div", "main", "aside", "header", "nav", "section"):
                    self.stack.append((tag, self.getpos()[0]))
            def handle_endtag(self, tag):
                if tag in ("div", "main", "aside", "header", "nav", "section"):
                    if not self.stack or self.stack[-1][0] != tag:
                        top = self.stack[-1] if self.stack else ("EMPTY", 0)
                        self.errors.append(f"line {self.getpos()[0]} </{tag}> mismatches <{top[0]}>@{top[1]}")
                    else:
                        self.stack.pop()
        tg = _TagGuard()
        tg.feed(html_source)
        if tg.errors or tg.stack:
            report.add(
                "PROTO-DOM-01",
                "P0",
                str(proto_dir / "index.html"),
                f"单文件原型 HTML 骨架存在未闭合或错位布局标签：{(tg.errors or tg.stack)[:2]}",
                "修复 <main>/<aside>/<div> 闭合嵌套，防止抽屉或侧栏塌陷到视口下方。",
            )
        if spec_path is not None:
            _scan_user_pitfalls(html_source, stage="prototype", target_kind="prototype_single_file", spec_path=spec_path, report=report)
    elif (proto_dir / "package.json").exists():
        # React/Vue 工程栈：同步强制检查工程级 PRD 抽屉、多端显式切换与离线 dist 单文件可开性
        if "PrdDrawer" not in joined_proto or (
            "导出文档" not in joined_proto and "导出 MD" not in joined_proto and "导出完整 MD" not in joined_proto
        ) or ("PRD_PAGE_SPECS" not in joined_proto and "pageSpecs" not in joined_proto):
            report.add(
                "PROTO-PRD-01",
                "P1",
                str(proto_dir),
                "React/Vue 工程原型缺少全量产品语言「需求注释」PrdDrawer（含前后置条件、异常方案、导出文档与权限矩阵）",
                "复用 skills/pm-prototype/assets/react-kit/PrdDrawer.tsx 并补全每页 PAGE_SPECS。",
            )
        dist_html = proto_dir / "dist" / "index.html"
        if dist_html.exists():
            dist_txt = dist_html.read_text(encoding="utf-8", errors="ignore")
            if re.search(r'<script[^>]+src=["\']\.?/assets/', dist_txt) or re.search(r'<link[^>]+href=["\']\.?/assets/', dist_txt):
                report.add(
                    "PROTO-FILE-01",
                    "P0",
                    str(dist_html),
                    "React 打包产物 dist/index.html 仍外链 ./assets/ JS/CSS，双击 file:// 会因 CORS 白屏",
                    "在 package.json build 中接入 react-starter/inline-dist.mjs 内联打包产物为单文件。",
                )

        # PROTO-LANG-01: 业务界面纯中文纯净度扫描（禁向终端用户暴露错误码/配置键/技术黑话）
        ui_files = [
            f for f in proto_dir.rglob("*")
            if f.is_file()
            and f.suffix in (".tsx", ".jsx", ".vue")
            and "node_modules" not in f.parts
            and "dist" not in f.parts
            and "tests" not in f.parts
        ]
        if ui_files:
            ui_text = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in ui_files)
            jsx_leaks = re.findall(
                r">[^<\n]*\b(?:ERR_[A-Z0-9_]{3,}|external_userid|feature\.\*|Normal\s+正常态|Loading\s+加载态|Empty\s+空态|Error\s+异常态)\b[^<\n]*<",
                ui_text,
            )
            process_leaks = [x for x in ("拍板点 ①", "拍板点 ②", "拍板点 ③", "盲区扫描") if x in ui_text]
            if jsx_leaks or process_leaks:
                leak_sample = (jsx_leaks[:1] + process_leaks[:2])
                report.add(
                    "PROTO-LANG-01",
                    "P1",
                    str(proto_dir),
                    f"原型界面文案泄露英文错误码、技术黑话或工作流内部过程术语（如 {leak_sample}）",
                    "将面向用户的提示、状态标签与配置名称全部改为纯中文业务语言，内部过程话术收敛至范围与边界说明，技术错误码仅保留在后端/PRD附录。",
                )
            # PROTO-FILTER-01: 逐个表格页面文件检查筛选查询/重置/分页控件（纯移动端项目豁免 PC 分页条）
            table_files = [] if is_mobile_only else [
                f for f in ui_files
                if f.name != "PrdDrawer.tsx" and "<table" in f.read_text(encoding="utf-8", errors="ignore")
            ]
            for tf in table_files:
                ftxt = tf.read_text(encoding="utf-8", errors="ignore")
                missing_ctrl = []
                uses_fb = "FilterBar" in ftxt
                if not uses_fb and "查询" not in ftxt:
                    missing_ctrl.append("查询按钮")
                if not uses_fb and "重置" not in ftxt:
                    missing_ctrl.append("重置按钮")
                if "PaginationBar" not in ftxt and "上一页" not in ftxt and "下一页" not in ftxt:
                    missing_ctrl.append("分页栏")
                if missing_ctrl:
                    report.add(
                        "PROTO-FILTER-01",
                        "P1",
                        str(tf),
                        f"数据列表页 {tf.name} 缺少标准企业级控件：{', '.join(missing_ctrl)}",
                        "复用 react-kit/FilterBar.tsx 与 PaginationBar.tsx 补齐查询、重置与分页。",
                    )
            if spec_path is not None:
                _scan_user_pitfalls(ui_text, stage="prototype", target_kind="prototype_jsx", spec_path=spec_path, report=report)

    meta_obj = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    systems_decl = [s for s in (meta_obj.get("systems") or []) if isinstance(s, dict)]
    if len(systems_decl) >= 2:
        if "hdr-system-select" not in joined_proto and "currentSystem" not in joined_proto:
            report.add(
                "PROTO-SYS-01",
                "P1",
                str(proto_dir),
                f"Spec 声明了 {len(systems_decl)} 个系统/端，但原型顶栏未检测到显式系统切换器（hdr-system-select / currentSystem）",
                "在顶栏增加系统/端切换下拉，让评审人 1 键切换运营后台与工作台/H5。",
            )

    # 反向一致性校验：Spec page_ledger <-> 原型 MENU_TREE / 路由页面 ID
    meta_obj = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    excluded_mods = {str(x).strip() for x in (meta_obj.get("excluded_standard_modules") or []) if str(x).strip()}
    ledger_page_ids: List[str] = []
    for grp in spec.get("page_ledger") or []:
        if not isinstance(grp, dict):
            continue
        for pg in grp.get("pages") or []:
            if isinstance(pg, dict) and pg.get("id"):
                pid = str(pg["id"]).strip()
                if pid and pid not in excluded_mods:
                    ledger_page_ids.append(pid)
    if ledger_page_ids:
        missing_pages = []
        for pid in ledger_page_ids:
            pat = re.compile(
                rf"""(?:id\s*:\s*['"]{re.escape(pid)}['"]|['"]{re.escape(pid)}['"]\s*:\s*\(|path\s*:\s*['"][^'"]*{re.escape(pid)}['"]|\b{re.escape(pid)}\s*:\s*\()"""
            )
            if not pat.search(joined_proto):
                missing_pages.append(pid)
        if missing_pages:
            report.add(
                "PROTO-LEDGER-01",
                "P1",
                str(proto_dir),
                f"反向一致性告警：Spec page_ledger 声明的 {len(missing_pages)} 个页面未在原型菜单或路由中实现：{', '.join(missing_pages[:10])}",
                "在原型 MENU_TREE 与页面路由中补齐缺失页面，或将明确不做的页面移入 meta.excluded_standard_modules。",
            )

    # PROTO-ROLE-01: 原型 ROLES 与 Spec roles 双向一致性校验（排除虚拟/外部系统角色）
    m_roles = re.search(r"\b(?:const|let|var)\s+ROLES\s*=\s*\[([\s\S]*?)\];", joined_proto)
    if m_roles and isinstance(spec.get("roles"), list):
        proto_roles = set(re.findall(r"""id\s*:\s*['"](ROLE_[A-Za-z0-9_]+)['"]""", m_roles.group(1)))
        spec_ui_roles = {
            str(r.get("id")).strip()
            for r in (spec.get("roles") or [])
            if isinstance(r, dict) and r.get("id") and not _is_virtual_role(r)
        }
        spec_all_roles = {
            str(r.get("id")).strip()
            for r in (spec.get("roles") or [])
            if isinstance(r, dict) and r.get("id")
        }
        extra_in_proto = sorted(proto_roles - spec_all_roles)
        missing_in_proto = sorted(spec_ui_roles - proto_roles)
        if proto_roles and (extra_in_proto or missing_in_proto):
            parts = []
            if extra_in_proto:
                parts.append(f"原型新增未回写 Spec：{', '.join(extra_in_proto)}")
            if missing_in_proto:
                parts.append(f"Spec 声明未在原型实现：{', '.join(missing_in_proto)}")
            report.add(
                "PROTO-ROLE-01",
                "P1",
                str(proto_dir),
                f"角色定义双向不一致（{'；'.join(parts)}）",
                "请保持 prototype ROLES 与 spec.roles 同源一致，新增或删除角色后同步回写 Spec。",
            )

    missing = [u for u in p0_ucs if u not in found_ucs]
    for m_uc in missing:
        report.add(
            "PROTO-COV-01",
            "P0",
            f"prototype/{m_uc}",
            f"原型代码中未检测到 P0 用例 '{m_uc}' 的 data-uc / ucId 锚点",
            f"在对应页面操作按钮上绑定 data-uc=\"{m_uc}\"（单文件 HTML 抽屉会自动高亮联动）。",
        )
    cov = (len(p0_ucs) - len(missing)) / len(p0_ucs) * 100.0 if p0_ucs else 100.0
    return {"p0_total": len(p0_ucs), "covered": len(p0_ucs) - len(missing), "missing": missing, "coverage_pct": round(cov, 1), "dir_exists": True}


def _waiver_map(spec: Dict[str, Any]) -> Dict[str, str]:
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    waived: Dict[str, str] = {}
    requests = meta.get("waived_assertions") or []
    if not isinstance(requests, list):
        return waived
    for w in requests:
        if not isinstance(w, dict) or not all(
            isinstance(w.get(k), str) and w[k].strip()
            for k in ("id", "reason", "scope", "owner", "compensation", "approval")
        ):
            continue
        try:
            if dt.date.fromisoformat(str(w.get("expires_on"))) < dt.date.today():
                continue
        except ValueError:
            continue
        waived[w["id"].strip()] = w["reason"].strip()
    return waived


def _is_virtual_role(role: Dict[str, Any]) -> bool:
    for key in ("is_external", "external", "is_readonly", "readonly", "read_only", "is_listener", "listener", "is_virtual", "virtual"):
        if role.get(key) is True:
            return True
    marker = " ".join(
        str(role.get(k) or "")
        for k in ("id", "name", "type", "role_type", "kind", "category", "role_category", "description")
    ).lower()
    marker += " " + " ".join(str(x) for x in (role.get("permissions") or []))
    return any(
        tok in marker
        for tok in (
            "external", "readonly", "read_only", "listener", "external_system",
            "外部系统", "外部只读", "外部监听", "只读监听", "监听角色", "系统回调", "webhook listener",
        )
    )


def _closure_trigger_supported(trigger: str, haystack: str, timeout_text: str = "") -> bool:
    """判断状态机转换 trigger 是否在 use_cases/events/timeout_rule 中有对应说明。"""
    trig = re.sub(r"\s+", "", str(trigger or "")).lower()
    hay = re.sub(r"\s+", "", str(haystack or "")).lower()
    if len(trig) < 2 or not hay:
        return False
    if trig in hay:
        return True
    # 若起点状态已声明 timeout_rule 且该转换明确为超时/自动取消/过期类触发，判定为已承接
    tt = re.sub(r"\s+", "", str(timeout_text or "")).lower()
    if tt and any(k in trig for k in ("超时", "过期", "失效", "自动取消", "timeout", "expire")):
        if any(k in tt for k in ("超时", "分钟", "小时", "天", "秒", "自动取消", "取消", "释放", "降级", "中止", "ttl", "timeout")):
            return True
    # 拆分为子句（含中文“或/且/并”），防止单靠“/提交订单”之类弱短词绕过，同时允许真实“超时或取消”等双条件触发
    raw_clauses = [
        re.sub(r"\s+", "", p).lower()
        for p in re.split(r"[，,。.;；、/（）()\s]+", str(trigger or ""))
        if len(re.sub(r"\s+", "", p)) >= 2
    ]
    if len(raw_clauses) == 1:
        sub_clauses = [
            re.sub(r"\s+", "", p).lower()
            for p in re.split(r"(?:或者|并且|以及|或|且)", raw_clauses[0])
            if len(re.sub(r"\s+", "", p)) >= 3
        ]
        if len(sub_clauses) >= 2 and all(sc in hay for sc in sub_clauses):
            return True
    elif len(raw_clauses) >= 2:
        matched_clauses = sum(1 for c in raw_clauses if len(c) >= 3 and c in hay)
        if matched_clauses >= max(1, (len(raw_clauses) + 1) // 2) and all(
            (c in hay or len(c) < 4) for c in raw_clauses
        ):
            return True
    grams = {trig[i:i + 2] for i in range(len(trig) - 1) if trig[i:i + 2].strip()}
    if grams:
        hit = sum(1 for g in grams if g in hay)
        if hit / len(grams) >= 0.6:
            return True
    return False


_ENTITY_CORE_SUFFIX_RE = re.compile(r"(?:单据|订单|预约单|申请单|工单|合同|账单|发票|记录|任务|单|表|卡|券|客户|线索|商机|商品)$")


def _closure_entity_mentioned(text: str, ent: Dict[str, Any], uc: Dict[str, Any] | None = None) -> bool:
    eid = str(ent.get("id") or "").strip()
    name = str(ent.get("name") or "").strip()
    if uc and eid:
        refs = uc.get("entity_refs")
        if isinstance(refs, list) and eid in {str(x).strip() for x in refs}:
            return True
    if eid and re.search(r"(?<![A-Za-z0-9_])" + re.escape(eid) + r"(?![A-Za-z0-9_])", text):
        return True
    if name and len(name) >= 2 and name in text:
        return True
    # 兼容中文复合实体名在自然语言用例中的常见简称（如「会议室预约单」→ 用例同时出现「会议室」与「预约单」）
    if name and len(name) >= 4:
        m = _ENTITY_CORE_SUFFIX_RE.search(name)
        if m:
            suffix = m.group(0)
            prefix = name[: m.start()].strip()
            if len(suffix) >= 2 and len(prefix) >= 2 and suffix in text and prefix in text:
                return True
    return False


def check_business_closure(
    spec: Dict[str, Any],
    report: LintReport,
    triggered_domains: Set[str] | None = None,
) -> None:
    """
    上下游业务闭环校验（L1 入口承接 / L2 跨角色协同 / L3 逆向分支 / L4 主数据归档删除的下游承接）：
    1. FLOW-CLOSURE-01：若声明 business_flows，校验步骤连线目标存在、至少含条件分支或异常回退、引用的页面在 page_ledger 中存在；
    2. FLOW-CLOSURE-02：若存在含归档/删除标记且被其他实体外键引用的主数据实体，检查业务规则是否显式说明下游引用承接策略。
    """
    ledger_ids: set[str] = set()
    page_entries: Dict[str, List[str]] = {}
    for grp in spec.get("page_ledger") or []:
        if not isinstance(grp, dict):
            continue
        for pg in grp.get("pages") or []:
            if isinstance(pg, dict) and pg.get("id"):
                pid = str(pg["id"]).strip()
                ledger_ids.add(pid)
                page_entries[pid] = [str(x).strip() for x in (pg.get("entry_from") or []) if str(x).strip()]

    flows = [f for f in (spec.get("business_flows") or []) if isinstance(f, dict)]
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}
    tier = str(meta.get("tier") or "standard").strip().lower()
    waived_map = _waiver_map(spec)
    waived_used_here = report.stats.setdefault("waived_assertions", [])

    def add_closure(code: str, severity: str, location: str, message: str, hint: str = "") -> None:
        if code in waived_map:
            if severity == "P0" and code in ("FLOW-CLOSURE-01", "CLOSURE-03"):
                report.add("WAIVER-02", "P0", location, f"结构性 P0 闭环规则 {code} 不可通过 waived_assertions 豁免", "请直接修复流程断链或实体冷启动闭环问题。")
            else:
                entry = f"{code}({waived_map[code]})"
                if entry not in waived_used_here:
                    waived_used_here.append(entry)
                return
        report.add(code, severity, location, message, hint)

    # Lite 档定位：无高风险轻敏捷迭代，business_flows 为可选（若显式声明则仍严格校验结构性闭环）
    if tier in ("standard", "deep") and not flows:
        if tier == "deep" or ("CLOSURE-05" not in waived_map and "FLOW-CLOSURE-01" not in waived_map):
            report.add(
                "FLOW-CLOSURE-01",
                "P0" if tier == "deep" else "P1",
                "business_flows",
                f"{tier.capitalize()} 档 Spec 未声明 business_flows，核心业务上下游链路与异常回退无法被机检（不得省略）",
                "补齐 business_flows（含起点、判断分支、异常回退与下游落点），或对 Quick 档裁剪核心流程。",
            )
    for idx, fl in enumerate(flows):
        fid = str(fl.get("id") or f"FLOW-{idx + 1:03d}")
        steps = [s for s in (fl.get("steps") or []) if isinstance(s, dict)]
        _check_paths(steps, fid, report)
        if len(steps) < 2:
            report.add(
                "FLOW-CLOSURE-01",
                "P1",
                f"business_flows[{idx}]",
                f"核心业务流程 {fid} 节点不足 2 个，无法表达上下游承接闭环",
                "至少补齐「起点动作 → 校验/分支判断 → 下游落点/异常回退」闭环节点。",
            )
            continue
        step_ids = {str(s.get("id") or "").strip() for s in steps if str(s.get("id") or "").strip()}
        has_branch_or_exc = False
        _valid_step_kinds = {"start", "action", "decision", "handoff", "exception", "end"}
        for s in steps:
            sid = str(s.get("id") or "?")
            skind = str(s.get("kind") or "").strip()
            if skind and skind not in _valid_step_kinds:
                report.add("SPEC-ENUM-06", "P0", f"business_flows/{fid}/{sid}.kind", f"非法流程节点类型 '{skind}'，仅允许 start/action/decision/handoff/exception/end")
            if skind in ("decision", "exception"):
                has_branch_or_exc = True
            ret_to = str(s.get("return_to") or "").strip()
            if ret_to and ret_to not in step_ids:
                report.add("FLOW-CLOSURE-01", "P0", f"business_flows/{fid}/{sid}.return_to", f"流程节点 {sid} 的回退目标 '{ret_to}' 不存在")
            spage = str(s.get("page") or "").strip()
            if ledger_ids and spage and spage not in ledger_ids:
                report.add(
                    "FLOW-CLOSURE-01",
                    "P1",
                    f"business_flows/{fid}/{sid}",
                    f"流程节点 {sid} 引用的页面 '{spage}' 不在 page_ledger 页面总账中，存在页面断链风险",
                    "将该页面补入 page_ledger 或修正 step.page 引用。",
                )
            for nxt in (s["next"] if isinstance(s.get("next"), list) else []):
                if str(nxt).strip() not in step_ids:
                    report.add(
                        "FLOW-CLOSURE-01",
                        "P0",
                        f"business_flows/{fid}/{sid}",
                        f"流程节点 {sid} 的下游目标 '{nxt}' 不存在，导致业务流程断链",
                        f"在 {fid}.steps 中补齐节点 '{nxt}' 或修正连线目标。",
                    )
            for br in (s["branches"] if isinstance(s.get("branches"), list) else []):
                if isinstance(br, dict):
                    has_branch_or_exc = True
                    bto = str(br.get("to") or "").strip()
                    if bto and bto not in step_ids:
                        report.add(
                            "FLOW-CLOSURE-01",
                            "P0",
                            f"business_flows/{fid}/{sid}",
                            f"流程分支条件 '{br.get('condition', '')}' 指向不存在的节点 '{bto}'",
                            f"在 {fid}.steps 中补齐节点 '{bto}' 或修正 branches[].to。",
                        )
        if not has_branch_or_exc:
            report.add(
                "FLOW-CLOSURE-01",
                "P1",
                f"business_flows/{fid}",
                f"核心业务流程 {fid} 仅有直线步骤，缺少条件判断分支或异常回退落点",
                "补充关键校验/审批判断节点（kind: decision）与异常回退分支（kind: exception）。",
            )

    # 校验孤岛页：若页面声明了 entry_from，检查上游入口页 ID 是否有效
    if ledger_ids and any(page_entries.values()):
        for pid, entries in page_entries.items():
            for ep in entries:
                if ep not in ledger_ids:
                    report.add(
                        "FLOW-CLOSURE-01",
                        "P1",
                        f"page_ledger/{pid}",
                        f"页面 '{pid}' 声明的上游入口 '{ep}' 不在 page_ledger 中，可能导致入口断链",
                        "核对 entry_from 中的上游页面 ID，确保上下游页面真实承接。",
                    )

    # L4 主数据归档/停用对下游引用的承接检查（覆盖 master_data 声明，不仅限于 is_archived 字段）
    entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict)]
    rules_blob = json.dumps(spec.get("business_rules") or [], ensure_ascii=False)
    master_items = [x for x in (spec.get("master_data") or []) if isinstance(x, dict)]
    master_refs = {str(x.get("entity_ref") or "").strip() for x in master_items if x.get("entity_ref")}
    master_blob = json.dumps(master_items, ensure_ascii=False)
    archive_cascade_keywords = ("归档", "停用", "删除", "失效", "作废", "下线", "archive", "disable")
    downstream_cascade_keywords = ("在途", "历史快照", "快照", "下游", "承接", "级联", "保留", "引用", "历史", "snapshot")

    for ent in entities:
        eid = str(ent.get("id") or "")
        efields = [str(f.get("name") or "") for f in (ent.get("fields") or []) if isinstance(f, dict)]
        has_archive_flag = any(fn in ("is_archived", "is_deleted", "archived_at") for fn in efields)
        ent_type = str(ent.get("type") or ent.get("entity_type") or ent.get("kind") or "").strip().lower()
        ent_marker = f"{eid} {ent.get('name', '')} {ent_type} {ent.get('description', '')}".lower()
        master_name_terms = ("主数据", "master")
        is_master = (
            eid in master_refs
            or has_archive_flag
            or ent_type in ("master", "master_data", "reference", "reference_data")
            or bool(ent.get("is_master_data"))
            or any(term in ent_marker for term in master_name_terms)
        )
        if not is_master:
            continue
        pk_candidates = [fn for fn in efields if fn.endswith("_id") and fn not in ("tenant_id", "user_id", "parent_id")]
        if not pk_candidates and "id" in efields:
            pk_candidates = ["id"]
        derived_key = eid.lower()
        if derived_key.startswith("ent_"):
            derived_key = derived_key[4:]
        if derived_key and f"{derived_key}_id" not in pk_candidates:
            pk_candidates.append(f"{derived_key}_id")
        referenced_elsewhere = False
        for other in entities:
            if other is ent:
                continue
            ofields = {str(f.get("name") or "") for f in (other.get("fields") or []) if isinstance(f, dict)}
            if any(pk in ofields for pk in pk_candidates):
                referenced_elsewhere = True
                break
        if not referenced_elsewhere:
            continue
        remark = (rules_blob + "\n" + master_blob).lower()
        has_archive_concept = any(k in remark for k in archive_cascade_keywords)
        has_downstream_concept = any(k in remark for k in downstream_cascade_keywords)
        if not (has_archive_concept and has_downstream_concept):
            report.add(
                "FLOW-CLOSURE-02",
                "P1",
                f"entities/{eid or '?'}",
                f"主数据实体 '{ent.get('name') or eid}' 被下游实体外键引用，但未说明归档/停用对下游在途单据与历史快照的处理规则",
                "在 business_rules 或 master_data.archive_policy 中明确归档/停用后对下游在途单据、规则与历史快照的承接策略（禁止静默报错）。",
            )
            if tier in ("standard", "deep"):
                add_closure(
                    "CLOSURE-03",
                    "P1",
                    f"entities/{eid or '?'}",
                    f"主数据 '{ent.get('name') or eid}' 的归档/停用未闭环：缺少下游在途单据与历史快照兜底规则",
                    "补齐归档/停用承接业务规则，或在 meta.waived_assertions 中说明人工兜底 SOP。",
                )

    # ---------------- CLOSURE-01 ~ CLOSURE-06：业务闭环硬门禁 ----------------
    use_cases = [u for u in (spec.get("use_cases") or []) if isinstance(u, dict)]
    roles = [r for r in (spec.get("roles") or []) if isinstance(r, dict)]
    events = [e for e in (spec.get("events") or []) if isinstance(e, dict)]
    sms = [s for s in (spec.get("state_machines") or []) if isinstance(s, dict)]
    uc_texts = [(u, " ".join(v for _, v in walk_strings(u))) for u in use_cases]
    ev_text = "\n".join(" ".join(v for _, v in walk_strings(e)) for e in events)
    uc_blob = "\n".join(txt for _, txt in uc_texts)

    # CLOSURE-01 角色-用例闭环（Standard/Deep P0）
    if tier in ("standard", "deep"):
        referenced_roles: Set[str] = set()
        for u in use_cases:
            if u.get("role"):
                referenced_roles.add(str(u["role"]).strip())
            for rr in u.get("role_refs") or []:
                if str(rr).strip():
                    referenced_roles.add(str(rr).strip())
        for role in roles:
            rid = str(role.get("id") or "").strip()
            if not rid or _is_virtual_role(role):
                continue
            if rid not in referenced_roles:
                add_closure(
                    "CLOSURE-01",
                    "P0",
                    f"roles.{rid}",
                    f"角色 '{role.get('name') or rid}' 在 roles 中定义但没有任何 use_case 的 role / role_refs 引用，存在无人承接的业务角色",
                    "为该角色补一条端到端用例，或在角色上显式标注外部/只读监听虚拟角色；若确属人工兜底可填 meta.waived_assertions。",
                )

    # CLOSURE-02 状态机触发源与中间态多前驱出口对称（Deep P0 / Standard P1）
    if tier in ("standard", "deep"):
        sev02 = "P0" if tier == "deep" else "P1"
        for sm in sms:
            smid = str(sm.get("id") or "SM_UNKNOWN")
            states = [st for st in (sm.get("states") or []) if isinstance(st, dict) and st.get("id")]
            smap = {str(st["id"]): st for st in states}
            transitions = [tr for tr in (sm.get("transitions") or []) if isinstance(tr, dict)]
            terminals = {str(t) for t in (sm.get("terminals") or []) if t}
            terminals |= {sid for sid, st in smap.items() if st.get("type") == "terminal"}
            for idx, tr in enumerate(transitions):
                trig = str(tr.get("trigger") or "").strip()
                from_state = smap.get(str(tr.get("from") or ""), {})
                timeout_text = str(from_state.get("timeout_rule") or "")
                trigger_hay = uc_blob + "\n" + ev_text + "\n" + timeout_text
                if not trig or not _closure_trigger_supported(trig, trigger_hay, timeout_text=timeout_text):
                    add_closure(
                        "CLOSURE-02",
                        sev02,
                        f"state_machines.{smid}.transitions[{idx}]",
                        f"状态机 {smid} 转换 {tr.get('from')}→{tr.get('to')} 的触发「{trig or '空'}」未在 use_cases / events / timeout_rule 中找到对应触发说明",
                        "在用例步骤/事件 trigger/中间态 timeout_rule 中说明该转换由谁、什么条件触发；无真实触发源的转换应删除。",
                    )
            preds: Dict[str, Set[str]] = {}
            for tr in transitions:
                fr, to = str(tr.get("from") or ""), str(tr.get("to") or "")
                if fr and to and fr != to:
                    preds.setdefault(to, set()).add(fr)
            failure_words = ("失败", "取消", "驳回", "回退", "退回", "撤销", "撤回", "超时", "异常", "中止", "终止", "fail", "cancel", "reject", "timeout", "abort", "rollback")
            manual_words = ("manual", "人工", "客服", "运维", "复核", "补偿", "调账", "异常处理", "intervention")
            for sid, st in smap.items():
                if st.get("type") != "intermediate":
                    continue
                ps = preds.get(sid, set())
                if len(ps) < 2:
                    continue
                outs = [tr for tr in transitions if str(tr.get("from") or "") == sid]
                exits = [
                    tr for tr in outs
                    if tr.get("is_reverse") is True
                    or any(w in str(tr.get("trigger") or "").lower() for w in failure_words)
                ]
                if not exits:
                    add_closure(
                        "CLOSURE-02",
                        sev02,
                        f"state_machines.{smid}.states.{sid}",
                        f"中间态 {sid} 存在多个前驱 {sorted(ps)}，但没有任何失败/取消/超时回退出口，部分前驱场景会永久卡死",
                        "补全失败/取消/超时回退边，或统一收敛到显式人工介入/终态。",
                    )
                    continue
                exit_dests = {str(tr.get("to") or "") for tr in exits}

                def _is_manual_or_terminal(tid: str) -> bool:
                    if tid in terminals:
                        return True
                    tstate = smap.get(tid, {})
                    text = f"{tid} {tstate.get('label', '')} {tstate.get('name', '')} {tstate.get('timeout_rule', '')}".lower()
                    return any(w in text for w in manual_words)

                if any(_is_manual_or_terminal(t) for t in exit_dests):
                    continue
                missing_preds = sorted(ps - exit_dests)
                if missing_preds:
                    add_closure(
                        "CLOSURE-02",
                        sev02,
                        f"state_machines.{smid}.states.{sid}",
                        f"中间态 {sid} 有多个前驱 {sorted(ps)}，但失败/取消回退出口未覆盖前驱 {missing_preds}（可能造成状态死锁）",
                        "为每个前驱补失败回退边（如 partial_refunded→refunding 后失败要回到 partial_refunded），或收敛到显式人工介入/终态。",
                    )

    # CLOSURE-03 实体生产-消费与冷启动闭环（Standard/Deep P1；核心实体缺产生方式 P0）
    if tier in ("standard", "deep"):
        sm_entity_map = {str(sm.get("id") or ""): str(sm.get("entity") or "") for sm in sms}
        create_words = ("创建", "新建", "新增", "导入", "发起", "提交", "下单", "生成", "录入", "创建申请", "建单", "创建订单")
        consume_words = ("查询", "查看", "列表", "详情", "检索", "筛选", "审批", "审核", "处理", "流转", "更新", "编辑", "导出", "对账", "核销", "跟踪", "确认", "读取", "展示")
        excluded_terms = ("审计日志", "操作日志", "外部同步", "同步日志", "audit_log", "audit log", "error_log", "webhook_log", "notification_log", "事件日志", "历史快照表")
        for ent in entities:
            eid = str(ent.get("id") or "")
            marker = f"{eid} {ent.get('name', '')} {ent.get('type', '')} {ent.get('kind', '')}".lower()
            if ent.get("is_audit_log") is True or ent.get("is_external") is True or any(t in marker for t in excluded_terms):
                continue
            produced = False
            consumed = False
            for _u, txt in uc_texts:
                if not _closure_entity_mentioned(txt, ent, uc=_u):
                    continue
                if any(k in txt for k in create_words):
                    produced = True
                if any(k in txt for k in consume_words):
                    consumed = True
            for ev in events:
                if str(ev.get("direction") or "").lower() != "forward":
                    continue
                evtxt = " ".join(v for _, v in walk_strings(ev))
                if _closure_entity_mentioned(evtxt, ent) or (sm_entity_map.get(str(ev.get("state_machine") or "")) == eid):
                    produced = True
            if not produced:
                add_closure(
                    "CLOSURE-03",
                    "P0",
                    f"entities/{eid or '?'}",
                    f"核心实体 '{ent.get('name') or eid}' 未在任一创建/导入类用例或正向事件中出现，缺少合法产生方式（冷启动缺口）",
                    "补一条创建/导入类用例或正向事件，或标注为外部同步/审计日志类非核心实体。",
                )
            if not consumed:
                add_closure(
                    "CLOSURE-03",
                    "P1",
                    f"entities/{eid or '?'}",
                    f"核心实体 '{ent.get('name') or eid}' 未在任一查询/流转类用例中出现，缺少消费闭环",
                    "补一条查询/详情/流转用例引用该实体，或显式说明人工兜底 SOP。",
                )

    # CLOSURE-04 后台配置与异常运维台闭环（Deep P0 / Standard P1）
    if tier in ("standard", "deep"):
        sev04 = "P0" if tier == "deep" else "P1"
        async_ops: List[Dict[str, Any]] = []
        for ev in events:
            evtxt = json.dumps(ev, ensure_ascii=False)
            if str(ev.get("delivery_mode") or "").lower() == "async_mq" or any(
                w in evtxt for w in ("死信", "人工补偿", "人工干预", "调账", "补偿重试")
            ):
                async_ops.append(ev)
        if async_ops:
            has_ops_uc = False
            for uc in use_cases:
                utxt = json.dumps(uc, ensure_ascii=False)
                role_ids = {str(uc.get("role") or "").strip()} | {str(x).strip() for x in (uc.get("role_refs") or [])}
                role_ok = False
                for role in roles:
                    if str(role.get("id") or "").strip() in role_ids:
                        rtxt = f"{role.get('id', '')} {role.get('name', '')} {' '.join(str(x) for x in (role.get('permissions') or []))}"
                        if any(w in rtxt for w in ("运维", "财务", "客服", "运营", "复核", "对账")):
                            role_ok = True
                            break
                if not role_ok:
                    role_ok = any(w in utxt for w in ("运维", "财务", "客服"))
                action_ok = any(w in utxt for w in ("异常", "补偿", "重试", "人工", "干预", "调账", "对账", "差错"))
                if role_ok and action_ok:
                    has_ops_uc = True
                    break
            if not has_ops_uc:
                add_closure(
                    "CLOSURE-04",
                    sev04,
                    "events",
                    "存在异步 MQ/人工补偿/调账事件，但缺少面向运维/财务/客服的异常补偿/重试/人工干预用例",
                    "补一条运维/财务/客服的异常补偿、重试或人工干预台账用例，覆盖死信、补偿失败与人工接管。",
                )
        if not (spec.get("configs") or []):
            sm_rule_text = json.dumps(
                {"business_rules": spec.get("business_rules") or [], "state_machines": spec.get("state_machines") or []},
                ensure_ascii=False,
            )
            numeric_threshold_re = re.compile(
                r"(?:\d+(?:\.\d+)?\s*(?:元|万元|万|分|分钟|小时|天|秒|毫秒|ms|次|条|笔|token|%))"
                r"|(?:(?:>=|<=|>|<|≥|≤|超过|不低于|不超过|达到|上限|阈值|最多|至少)[^\n]{0,12}\d)"
                r"|(?:\d[^\n]{0,12}(?:分钟|小时|天|秒|次))"
            )
            if numeric_threshold_re.search(sm_rule_text):
                add_closure(
                    "CLOSURE-04",
                    "P1",
                    "configs",
                    "business_rules / state_machines 中存在硬编码金额阈值、审批金额或超时时间，但 configs 集中业务配置为空",
                    "将阈值/审批门槛/超时时间抽入 configs（含 key、default_value、scope、effect），严禁研发硬编码。",
                )

    # CLOSURE-05 业务流/页面总账强制、P0 主键命中与资金/库存风险矩阵不降级
    if tier in ("standard", "deep"):
        if not flows:
            add_closure(
                "CLOSURE-05",
                "P0",
                "business_flows",
                f"{tier.capitalize()} 档 Spec 必须声明 business_flows，禁止用极简空壳绕过业务闭环门禁",
                "补齐 business_flows 或使用 Quick 档；人工兜底可在 meta.waived_assertions 写明 SOP 理由。",
            )
        if not ledger_ids:
            add_closure(
                "CLOSURE-05",
                "P0",
                "page_ledger",
                f"{tier.capitalize()} 档 Spec 必须冻结 page_ledger 页面总账，当前为空",
                "补齐 L1/L2/页面 ID 总账，确保 P0 用例 ui_target 的 page_id 可全部命中。",
            )
        for uc in use_cases:
            if str(uc.get("priority") or "").upper() != "P0":
                continue
            ucid = str(uc.get("id") or "?")
            pid = str(uc.get("page_id") or str(uc.get("ui_target") or "").split("#", 1)[0]).strip()
            if not pid or pid not in ledger_ids:
                add_closure(
                    "CLOSURE-05",
                    "P0",
                    f"use_cases.{ucid}",
                    f"P0 用例 {ucid} 的 ui_target/page_id（{pid or '空'}）未命中 page_ledger 已注册页面 ID",
                    "将 ui_target 写成 <page_id>#<element_id>，并把 page_id 注册进 page_ledger；或显式 waiver 说明人工 SOP。",
                )
    if triggered_domains is None:
        try:
            _tmp_report = LintReport()
            _detected, _, _ = check_domain_assertions(spec, _tmp_report)
            triggered_domains = set(_detected)
        except Exception:
            triggered_domains = set()
    risk_hit = any(
        str(rid).startswith("DOM-PAY-") or str(rid) in ("DOM-OMS-01", "DOM-ERP-01")
        for rid in triggered_domains
    )
    if tier in ("standard", "deep") and risk_hit and not spec.get("decision_matrices"):
        add_closure(
            "CLOSURE-05",
            "P0",
            "decision_matrices",
            "命中资金/分账/库存高风险领域断言（DOM-PAY-* / DOM-OMS-01 / DOM-ERP-01），但未声明二维逆向决策矩阵，不得因 tier=standard 降级绕过",
            "补齐 decision_matrices 覆盖多态叠加的逆向处置，或在 meta.waived_assertions 明确无多态叠加的人工兜底 SOP 原因。",
        )

    # CLOSURE-06 跨角色触达与指标埋点闭环（Standard/Deep P1）
    if tier in ("standard", "deep"):
        has_handoff = any(
            str(st.get("kind") or "") == "handoff"
            for fl in flows for st in (fl.get("steps") or []) if isinstance(st, dict)
        )
        async_events = [
            ev for ev in events
            if str(ev.get("delivery_mode") or "").lower() in ("async", "async_mq", "mq")
            or ev.get("async_terminal") is True
            or ev.get("is_async_terminal") is True
        ]
        if has_handoff or async_events:
            raw_notif = spec.get("notifications")
            notif_entries: List[Any] = []
            if isinstance(raw_notif, list):
                notif_entries = raw_notif
            elif isinstance(raw_notif, dict):
                notif_entries = list(raw_notif.values()) if any(isinstance(v, dict) for v in raw_notif.values()) else [raw_notif]
            channel_words = ("站内信", "短信", "邮件", "企业微信", "企微", "钉钉", "飞书", "推送", "webhook", "Webhook", "消息", "电话", "app")
            notif_ok = False
            for n in notif_entries:
                if not isinstance(n, dict):
                    continue
                channel = n.get("channel") or n.get("channels") or n.get("channel_type") or n.get("channel_name") or ""
                if isinstance(channel, list):
                    channel_text = " ".join(str(x) for x in channel)
                else:
                    channel_text = str(channel)
                fallback = n.get("fallback") or n.get("failure_fallback") or n.get("failure_handling") or n.get("degradation") or n.get("failure_degradation") or n.get("fallback_strategy") or ""
                if channel_text.strip() and str(fallback).strip():
                    notif_ok = True
                    break
            if not notif_ok:
                for ev in events:
                    ntext = str(ev.get("notification") or "")
                    fallback_text = " ".join(
                        str(ev.get(k) or "")
                        for k in ("compensation", "retry_policy", "failure_degradation", "fallback")
                    )
                    if any(w in ntext for w in channel_words) and fallback_text.strip():
                        notif_ok = True
                        break
            if not notif_ok:
                add_closure(
                    "CLOSURE-06",
                    "P1",
                    "notifications",
                    "存在跨角色 handoff 或异步状态终结事件，但未声明通知渠道与失败降级（notifications 区块或 events[].notification + 失败兜底）",
                    "补全 notifications（状态/事件→目标角色→渠道→文案→跳转深链→频控→失败兜底），或事件 notification 含渠道且补偿/重试策略完备。",
                )
        metrics = list(meta.get("metrics") or []) + list(spec.get("metrics_catalog") or [])
        behavior_re = re.compile(
            r"转化率|留存率|点击率|转化|留存|点击|打开率|复购率|活跃率|唤醒率|conversion|retention|click.?through",
            re.IGNORECASE,
        )
        if any(behavior_re.search(json.dumps(m, ensure_ascii=False)) for m in metrics) and not (spec.get("tracking_events") or []):
            add_closure(
                "CLOSURE-06",
                "P1",
                "tracking_events",
                "存在转化率/留存率/点击类行为指标，但未声明 tracking_events 埋点事件字典",
                "补齐 tracking_events（事件名、触发时机、属性、责任人），确保行为指标可被真实采集。",
            )


def lint_spec(spec_path: Path, proto_dir: Path | None = None) -> LintReport:
    report = LintReport()
    report.parsed_spec = None  # type: ignore[attr-defined]
    try:
        raw_text = spec_path.read_text(encoding="utf-8")
        spec = loads_yaml(raw_text, strict=True)
    except Exception as exc:
        report.add("SPEC-PARSE-01", "P0", str(spec_path), f"Spec YAML 解析失败：{exc}")
        report.stats["p0_errors"] = report.p0_count
        report.stats["p1_warnings"] = report.p1_count
        return report

    if not isinstance(spec, dict):
        report.add("SPEC-PARSE-01", "P0", str(spec_path), "Spec YAML 根节点必须为对象")
        report.stats["p0_errors"] = report.p0_count
        report.stats["p1_warnings"] = report.p1_count
        return report
    report.parsed_spec = spec  # type: ignore[attr-defined]

    check_schema_structure(spec, report)
    if not isinstance(spec.get("meta"), dict):
        report.stats["p0_errors"] = report.p0_count
        return report
    check_placeholders_and_ids(spec, report)
    check_state_machines(spec, report)
    check_referential_integrity(spec, report)
    business_checks.validate(spec, report)
    business_checks.validate_browser_checks(spec, report)
    from outcome_checks import validate_contract, value_errors, operation
    for problem in value_errors(spec):
        report.add("VALUE-01", "P1", "meta.value_review", problem + "，定稿前补齐")
    for uc in business_checks.objects(spec.get("use_cases")):
        try:
            validate_contract(uc)
            if operation(uc) == "quantity" and not uc.get("effect_deltas"):
                report.add("EFFECT-02", "P1", str(uc.get("id")), "量化操作缺少确认样例 effect_deltas，不能正式交接")
        except ValueError as exc:
            report.add("EFFECT-01", "P0", str(uc.get("id")), str(exc))
    triggered, triggered_reasons, waived_used = check_domain_assertions(spec, report)
    check_business_closure(spec, report, triggered_domains=set(triggered))
    closure_waived_used = list(report.stats.get("waived_assertions") or [])

    # WEB-RACE-01: Deep 档高危并发场景必须至少包含 1 条双页竞态 race 实测
    meta_tier = str((spec.get("meta") or {}).get("tier") or "").strip().lower()
    all_bcs = [
        bc
        for uc in (spec.get("use_cases") or [])
        if isinstance(uc, dict)
        for bc in (uc.get("browser_checks") or [])
        if isinstance(bc, dict)
    ]
    has_high_risk_conc = any(
        str(uc.get("priority") or "").upper() == "P0"
        and str(ex.get("category") or "").lower() == "concurrency"
        and any(k in f"{uc.get('title','')} {ex.get('scenario','')} {ex.get('handling','')}" for k in ("库存", "资金", "余额", "预占", "扣减", "超卖", "退款", "分账", "积分"))
        for uc in (spec.get("use_cases") or [])
        if isinstance(uc, dict)
        for ex in (uc.get("exceptions") or [])
        if isinstance(ex, dict)
    )
    if meta_tier == "deep" and len(all_bcs) >= 2 and has_high_risk_conc and not any(bc.get("race") for bc in all_bcs):
        report.add(
            "WEB-RACE-01",
            "P1",
            "use_cases[].browser_checks",
            "Deep 档包含资金/库存高危并发异常，但全部自动化浏览器检查均未配置双页竞态（race）实测",
            "至少为 1 条核心防超卖/防重扣/防重退用例补充 race 双页并发提交断言。",
        )

    # SPEC-LANG-01: 拦截 meta.out_of_scope 与 business_rules 中残留的工作流过程词
    jargon_re = re.compile(r"拍板点\s*[①②③]|盲区扫描")
    meta_oos = (spec.get("meta") or {}).get("out_of_scope") or []
    for idx, oos_item in enumerate(meta_oos):
        if jargon_re.search(str(oos_item or "")):
            report.add(
                "SPEC-LANG-01",
                "P1",
                f"meta.out_of_scope[{idx}]",
                f"Out of Scope 条目包含工作流内部过程术语：{str(oos_item)[:40]}",
                "改为客观的产品范围说明（如「需求评审显式排除」），不要向研发/客户暴露「拍板点 ①」。",
            )
            break
    for idx, br_item in enumerate(spec.get("business_rules") or []):
        if isinstance(br_item, dict):
            br_txt = " ".join(str(br_item.get(k) or "") for k in ("rule", "formula_or_constraint", "description", "summary"))
            if jargon_re.search(br_txt):
                report.add(
                    "SPEC-LANG-01",
                    "P1",
                    f"business_rules[{idx}]",
                    f"业务规则包含工作流内部过程术语（id={br_item.get('id', '-')}）",
                    "改为客观的产品规则描述，去除「拍板点 ①/盲区扫描」等过程词。",
                )
                break

    # 校验集中配置表（configs）与全站统计指标口径表（metrics_catalog）
    for idx, cfg in enumerate(spec.get("configs") or []):
        if isinstance(cfg, dict):
            if not str(cfg.get("key") or "").strip() or cfg.get("default_value") in (None, ""):
                report.add(
                    "CFG-01",
                    "P1",
                    f"configs[{idx}]",
                    f"集中业务配置项缺少 key 或 default_value（name={cfg.get('name', '-')}）",
                    "补全配置项的唯一 key、默认值与生效范围，避免研发硬编码。",
                )
    for idx, met in enumerate(spec.get("metrics_catalog") or []):
        if isinstance(met, dict):
            if not str(met.get("name") or "").strip() or not str(met.get("formula") or "").strip():
                report.add(
                    "MET-01",
                    "P1",
                    f"metrics_catalog[{idx}]",
                    f"统计指标口径项缺少 name 或精确 formula（id={met.get('id', '-')}）",
                    "明确每个看板/报表指标的分子分母计算公式与统计粒度，防止口径争议。",
                )

    # v3.8 业务闭环与四级交互门禁（仅在声明对应结构或满足条件时触发，兼容旧 Spec）
    role_ids = {str(r.get("id")) for r in (spec.get("roles") or []) if isinstance(r, dict) and r.get("id")}
    page_ids = {
        str(pg.get("id"))
        for grp in (spec.get("page_ledger") or []) if isinstance(grp, dict)
        for pg in (grp.get("pages") or []) if isinstance(pg, dict) and pg.get("id")
    }
    linkages = [lk for lk in (spec.get("cross_module_linkages") or []) if isinstance(lk, dict)]
    for idx, lk in enumerate(linkages):
        if not str(lk.get("trigger") or "").strip() or not (lk.get("page_reactions") or []):
            report.add(
                "SPEC-LINKAGE-01",
                "P1",
                f"cross_module_linkages[{idx}]",
                f"跨模块联动条目缺少 trigger 或 page_reactions（id={lk.get('id', '-')}）",
                "补齐触发动作、本页与跨页状态反应、下游解锁或反向阻断说明。",
            )
        elif not str(lk.get("downstream_unlock") or "").strip() and not str(lk.get("reverse_block") or "").strip():
            report.add(
                "SPEC-LINKAGE-01",
                "P1",
                f"cross_module_linkages[{idx}]",
                f"跨模块联动条目缺少下游解锁或反向阻断说明（id={lk.get('id', '-')}）",
                "明确「改 A 后解锁什么下游操作，或阻断什么逆向操作」，形成完整流程闭环。",
            )

    for grp in (spec.get("page_ledger") or []):
        if not isinstance(grp, dict):
            continue
        for pg in (grp.get("pages") or []):
            if not isinstance(pg, dict):
                continue
            for md in (pg.get("modals") or []):
                if isinstance(md, dict) and not (md.get("fields") or []) and not (md.get("submit_linkage") or "").strip():
                    report.add(
                        "SPEC-MODAL-01",
                        "P1",
                        f"page_ledger.{pg.get('id')}.modals.{md.get('id', '?')}",
                        f"弹窗「{md.get('name') or md.get('id')}」缺少表单字段校验(fields)与提交联动(submit_linkage)",
                        "补全弹窗 fields（含必填与校验规则）和 submit_linkage，确保研发可直接开发。",
                    )

    meta_tier = str((spec.get("meta") or {}).get("tier") or "standard").lower()
    if meta_tier == "deep" and linkages:
        for sm in (spec.get("state_machines") or []):
            if not isinstance(sm, dict) or sm.get("allow_terminal_reject"):
                continue
            sm_id = str(sm.get("id") or "")
            if not any(k in sm_id.upper() for k in ("ORDER", "CONTRACT", "APPROVAL")):
                continue
            terms = {str(t) for t in (sm.get("terminals") or [])}
            if terms & {"rejected", "returned"}:
                has_resubmit = any(
                    isinstance(tr, dict) and str(tr.get("from")) in {"rejected", "returned"}
                    for tr in (sm.get("transitions") or [])
                )
                if not has_resubmit:
                    report.add(
                        "SPEC-TERMINAL-01",
                        "P1",
                        f"state_machines.{sm_id}",
                        f"状态机 {sm_id} 将驳回/退回态设为终态且无修改重提边，易导致单据死锁",
                        "取消 rejected/returned 终态并补充「修改后重新提交审批」回流边（确需终态请设 allow_terminal_reject: true）。",
                    )

    for idx, row in enumerate(spec.get("action_permission_matrix") or []):
        if not isinstance(row, dict):
            continue
        pg_ref = str(row.get("page") or "")
        if pg_ref and page_ids and pg_ref not in page_ids:
            report.add(
                "SPEC-RULE-DEAD-01",
                "P1",
                f"action_permission_matrix[{idx}]",
                f"权限矩阵引用的页面 {pg_ref} 未在 page_ledger 中声明",
                "核对页面 ID 与 page_ledger 保持一致。",
            )
        for rid in (row.get("allowed_roles") or []):
            if str(rid) in role_ids or not role_ids:
                continue
            # 支持写中文角色名或 ROLE_ID，仅对明显是 ROLE_* 格式却不存在的报错
            if str(rid).startswith("ROLE_"):
                report.add(
                    "SPEC-RULE-DEAD-01",
                    "P1",
                    f"action_permission_matrix[{idx}]",
                    f"权限矩阵引用的角色 {rid} 未在 roles 中声明",
                    "核对角色 ID 与 roles 定义保持一致。",
                )

    # PROTO-DIAGRAM-01: 检查同目录 PRD 文档与 diagrams/*.svg 直显合规性
    diag_dir = spec_path.parent / "diagrams"
    if diag_dir.is_dir():
        svg_files = sorted(diag_dir.glob("*.svg"))
        expected_diag_ids = [f"DIAG-{i:02d}" for i in range(7)]
        missing_diag_ids = [
            did for did in expected_diag_ids
            if not any(did in p.name.upper() for p in svg_files)
        ]
        if len(svg_files) < 7 or missing_diag_ids:
            report.add(
                "PROTO-DIAGRAM-01",
                "P1",
                str(diag_dir),
                f"diagrams/ 目录下仅检测到 {len(svg_files)} 个独立 .svg 矢量图，需包含 DIAG-00 ~ DIAG-06 共七类（缺少：{', '.join(missing_diag_ids) or '数量不足'}），且 00-DIAG-00 为核心业务闭环流程图",
                "重新运行 spec_to_prd.py 自动重生成 7 类独立 .svg 矢量图（DIAG-00 核心业务闭环流程图排第一）并内嵌至 Markdown PRD。",
            )
        for prd_md in sorted(spec_path.parent.glob("PRD*.md")):
            ptxt = prd_md.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\]\(diagrams/[^)]+\.html\)", ptxt):
                report.add(
                    "PROTO-DIAGRAM-01",
                    "P1",
                    str(prd_md),
                    "PRD Markdown 仍包含指向 diagrams/*.html 的超链接，在 AI 工具预览中点击会打不开或乱码",
                    "使用 spec_to_prd.py 重新编译，改为 ![图名](./diagrams/xxx.svg) 直接内嵌纯矢量图。",
                )

    _scan_user_pitfalls(raw_text, stage="prd", target_kind="spec_yaml", spec_path=spec_path, report=report)
    proto_cov = check_prototype_coverage(spec, proto_dir, report, spec_path=spec_path) if proto_dir is not None else None
    meta = spec.get("meta") if isinstance(spec.get("meta"), dict) else {}

    report.stats = {
        "spec_id": meta.get("id", ""),
        "tier": meta.get("tier", "standard"),
        "product_type": meta.get("product_type", "standard"),
        "entities": len(spec.get("entities") or []) if isinstance(spec.get("entities"), list) else 0,
        "state_machines": len(spec.get("state_machines") or []) if isinstance(spec.get("state_machines"), list) else 0,
        "events": len(spec.get("events") or []) if isinstance(spec.get("events"), list) else 0,
        "decision_matrices": len(spec.get("decision_matrices") or []) if isinstance(spec.get("decision_matrices"), list) else 0,
        "use_cases": len(spec.get("use_cases") or []) if isinstance(spec.get("use_cases"), list) else 0,
        "triggered_domain_assertions": triggered,
        "triggered_assertion_reasons": triggered_reasons,
        "waived_assertions": waived_used + [x for x in closure_waived_used if x not in waived_used],
        "p0_errors": report.p0_count,
        "p1_warnings": report.p1_count,
    }
    if proto_cov is not None:
        report.stats["prototype_coverage"] = proto_cov
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS Spec IR 确定性静态校验器（图论+引用+行业红线）")
    ap.add_argument("spec", help="输入 *.spec.yaml 文件路径")
    ap.add_argument("--prototype-dir", default="", help="可选：原型目录路径，校验 P0 UC data-uc 覆盖率")
    ap.add_argument("--strict", action="store_true", help="严格模式：存在任一 P0 或 P1 告警即返回退出码 1")
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    args = ap.parse_args()

    spec_path = Path(args.spec).resolve()
    if not spec_path.exists():
        print(f"❌ 找不到 Spec 文件: {spec_path}", file=sys.stderr)
        return 1

    proto = Path(args.prototype_dir).resolve() if args.prototype_dir else None
    report = lint_spec(spec_path, proto)

    if args.json:
        print(json.dumps({"stats": report.stats, "findings": report.findings}, ensure_ascii=False, indent=2))
    else:
        st = report.stats
        print(f"🔍 PM-OS Spec Lint 报告：{spec_path.name} ({st.get('spec_id')} | {st.get('tier')} 档)")
        print(
            f"   规模：{st['entities']} 实体 / {st['state_machines']} 状态机 / {st['events']} 事件 / "
            f"{st['decision_matrices']} 二维矩阵 / {st['use_cases']} 用例"
        )
        reason_str = ", ".join(
            f"{rid}({st.get('triggered_assertion_reasons', {}).get(rid, '')})"
            for rid in st["triggered_domain_assertions"]
        )
        print(f"   命中行业红线断言：{reason_str or '无'}")
        if st.get("waived_assertions"):
            print(f"   已显式豁免断言：{', '.join(st['waived_assertions'])}")
        if "prototype_coverage" in st:
            pc = st["prototype_coverage"]
            print(f"   原型静态预检（P0 UC 锚点存在性）：{pc['covered']}/{pc['p0_total']} ({pc['coverage_pct']}%)")
        if not report.findings:
            print("✅ 校验通过：0 P0 阻断错误，0 P1 警告！")
        else:
            print(f"⚠️ 发现 {report.p0_count} 个 P0 阻断项，{report.p1_count} 个 P1 警告：")
            for f in report.findings:
                icon = "🛑" if f["severity"] == "P0" else "🟡"
                print(f"  {icon} [{f['code']}][{f['severity']}] {f['location']} — {f['message']}")
                if f["fix_hint"]:
                    print(f"       ↳ 修复建议：{f['fix_hint']}")
    if args.strict:
        return 1 if (report.p0_count > 0 or report.p1_count > 0) else 0
    return 1 if report.p0_count > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
