"""从规格解析用例的业务约束。只处理声明式数据，不执行规格中的代码。"""
import json
import re

HIGH_RISK = re.compile(
    r"佣金|分佣|返佣|冲回|冲销|红冲|开票|回款|核销|支付|扣款|退款|分账|调账|提现|"
    r"审批|授权|权限|数据范围|可见范围|库存|出库|入库|扣减|冻结|反审核|撤销|逆向|"
    r"\b(?:refund|payment|inventory|commission|approval|invoice|payout|permission|stock)\b", re.I)


def objects(items):
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def pages(spec):
    return {p["id"]: p for group in objects(spec.get("page_ledger"))
            for p in objects(group.get("pages")) if isinstance(p.get("id"), str)}


def references(spec, rule):
    """显式用例优先，兼容旧版权限矩阵及仅声明页码的规则。"""
    if isinstance(rule.get("uc_refs"), list) and rule["uc_refs"]:
        return {uid for uid in rule["uc_refs"] if isinstance(uid, str)}
    refs = rule.get("page_refs")
    ids = {x for x in refs if isinstance(x, str)} if isinstance(refs, list) else set()
    if isinstance(rule.get("page"), str):
        ids.add(rule["page"])
    refs = {uid for pid, page in pages(spec).items() if pid in ids if isinstance(page.get("uc_refs"), list)
            for uid in page["uc_refs"] if isinstance(uid, str)}
    for uc in objects(spec.get("use_cases")):
        if (uc.get("page_id") or str(uc.get("ui_target", "")).split("#")[0]) in ids:
            refs.add(uc.get("id"))
    return refs - {None}


def obligations(spec):
    """按用例汇总页面、权限、联动、业务规则和带数值的计算示例。"""
    ucs = {u["id"]: u for u in objects(spec.get("use_cases")) if isinstance(u.get("id"), str)}
    out = {uid: {} for uid in ucs}
    for key in ("action_permission_matrix", "cross_module_linkages", "algorithms", "business_rules"):
        for row in objects(spec.get(key)):
            refs = references(spec, row)
            if key == "business_rules":
                refs.update(uid for uid, uc in ucs.items() if row.get("id") in (uc.get("rules") or []))
            for uid in refs & ucs.keys():
                out[uid].setdefault(key, []).append(row)
    for pid, page in pages(spec).items():
        for uid in references(spec, {"page": pid}) & ucs.keys():
            details = {key: page[key] for key in ("fields", "tabs", "modals", "button_matrix", "test_cases",
                                                   "linkages", "rules", "acceptance_criteria") if page.get(key)}
            if details:
                out[uid].setdefault("pages", {})[pid] = details
    algorithms = {a.get("id"): a for a in objects(spec.get("algorithms")) if isinstance(a.get("id"), str)}
    for rules in out.values():
        for rule in rules.get("business_rules", []):
            algorithm = algorithms.get(str(rule.get("algorithm_ref", "")))
            if algorithm and algorithm not in rules.setdefault("algorithms", []):
                rules["algorithms"].append(algorithm)
    return out


def high_risk(uc, rules):
    return bool(uc.get("high_risk") or rules.get("action_permission_matrix")
                or HIGH_RISK.search(json.dumps([uc.get("title"), uc.get("steps"), rules.get("cross_module_linkages")],
                                               ensure_ascii=False)))


def cumulative_delta(total, basis, parts, rounding):
    """逐次按累计基数分摊，差额不超过原始权益。全部为最小单位的整数。"""
    if (not isinstance(parts, list) or not parts or rounding not in ("ceil", "floor")
            or any(type(n) is not int or n < 0 for n in [total, basis, *parts])):
        raise ValueError("分摊样例需非负整数 total、basis、非空 parts 及 ceil/floor 取整方式")
    assigned = consumed = 0
    result = []
    for part in parts:
        consumed += part
        offset = basis - 1 if rounding == "ceil" else 0
        target = min(total, (total * consumed + offset) // basis) if basis else 0
        result.append(target - assigned)
        assigned = target
    return result


def validate(spec, report):
    def reject(code, loc, msg):
        report.add(code, "P0", loc, msg)

    ucs = {u.get("id") for u in objects(spec.get("use_cases")) if isinstance(u.get("id"), str)}
    roles = {r.get("id") for r in objects(spec.get("roles")) if isinstance(r.get("id"), str)}
    page_map = pages(spec)
    meta = spec.get("meta")
    if isinstance(meta, dict) and meta.get("require_permission_matrix") and not objects(spec.get("action_permission_matrix")):
        reject("RULE-PERMISSION", "action_permission_matrix", "本项目明确要求动作权限矩阵，不能移除或留空")
    algorithms = {a.get("id") for a in objects(spec.get("algorithms")) if isinstance(a.get("id"), str)}
    for rule in objects(spec.get("business_rules")):
        if "algorithm_ref" in rule and str(rule["algorithm_ref"]) not in algorithms:
            reject("RULE-CALC", str(rule.get("id")), "引用的计算规则不存在，请核对 algorithm_ref")
    for key in ("action_permission_matrix", "cross_module_linkages"):
        if key in spec and (not isinstance(spec[key], list) or len(objects(spec[key])) != len(spec[key])):
            reject("RULE-REF", key, "必须为对象列表")
        for n, row in enumerate(objects(spec.get(key))):
            loc = f"{key}[{n}]"
            for field, ids in (("uc_refs", ucs), ("page_refs", page_map)):
                if field in row and (not isinstance(row[field], list) or not row[field]
                                     or any(not isinstance(x, str) or x not in ids for x in row[field])):
                    reject("RULE-REF", loc, f"{field} 必须关联有效的非空编号列表")
            if key == "action_permission_matrix":
                allowed, denied = row.get("allowed_roles"), row.get("denied_roles", [])
                if (not isinstance(allowed, list) or not isinstance(denied, list)
                        or any(not isinstance(r, str) or not r.strip() or (r.startswith("ROLE_") and r not in roles)
                               for r in allowed + denied) or set(allowed) & set(denied)):
                    reject("RULE-PERMISSION", loc, "允许和禁止角色必须有效且互斥，请核对权限矩阵")
                if not isinstance(row.get("page"), str) or row["page"] not in page_map:
                    reject("RULE-REF", loc, "权限动作必须绑定已登记页面")
            if (HIGH_RISK.search(str(row.get("action") or row.get("trigger") or "")) and
                    not (isinstance(row.get("uc_refs", []), list) and isinstance(row.get("page_refs", []), list)
                         and all(isinstance(x, str) for x in row.get("page_refs", []))
                         and isinstance(row.get("page", ""), str) and references(spec, row) & ucs)):
                reject("RULE-REF", loc, "高风险操作缺少关联用例，请声明 uc_refs 或绑定页面")
    rules = obligations(spec)
    for uc in objects(spec.get("use_cases")):
        uid = str(uc.get("id"))
        if not high_risk(uc, rules.get(uid, {})):
            continue
        if not uc.get("steps") or not uc.get("postconditions") or not any(
                ex.get("scenario") and ex.get("handling") for ex in objects(uc.get("exceptions"))):
            reject("RULE-COVERAGE", uid, "高风险用例需声明正向操作、可观察结果，以及拒绝或异常处理分支")
    # 旧规格中的同名显式算式不得分叉。自然语言描述仍需业务评审。
    expressions = {}
    for item in objects(spec.get("business_rules")) + objects(spec.get("algorithms")):
        text = str(item.get("formula_or_constraint") or item.get("formula") or "")
        for clause in re.split(r"[；;\n]", text):
            match = re.fullmatch(r"\s*([\w\u4e00-\u9fff]{2,})\s*=(?!=)\s*(.+)", clause)
            if not match or not re.search(r"ceil\(|floor\(|[×÷*/]", match[2]):
                continue
            name, expr = match[1], re.sub(r"\s+", "", match[2])
            if expressions.setdefault(name, expr) != expr:
                reject("RULE-CALC", str(item.get("id")), f"{name} 存在两种公式，请统一计算口径")
        if "allocation" not in item:
            continue
        config = item["allocation"]
        try:
            if not isinstance(config, dict) or not config.get("examples") or not isinstance(item.get("uc_refs"), list) or not item["uc_refs"] or any(
                    not isinstance(uid, str) or uid not in ucs for uid in item["uc_refs"]):
                raise ValueError("分摊规则需关联用例及至少一组输入与期望")
            rounding = config["rounding"]
            if re.findall(r"\b(ceil|floor)\s*\(", text) != [rounding]:
                raise ValueError("公式和分摊取整方式不一致")
            for ex in config["examples"]:
                actual = cumulative_delta(ex["total"], ex["basis"], ex["parts"], rounding)
                if actual != ex["expected"] or any(type(x) is not int for x in ex["expected"]):
                    raise ValueError(f"累计分摊结果 {actual} 与期望不一致")
        except (KeyError, ValueError, TypeError) as exc:
            reject("RULE-CALC", str(item.get("id")), str(exc))


def check_steps(steps, setup=False):
    if not isinstance(steps, list) or not steps:
        return False
    sizes = {"click":2, "reload":1, "expect":3, "exact":3, "count":3, "select":3, "csv":3, "press":3, "fill":3}
    for step in steps:
        if (not isinstance(step, list) or not step or not isinstance(step[0], str)
                or len(step) != sizes.get(step[0]) or
                (len(step)>1 and (not isinstance(step[1], str) or not step[1].strip()))):
            return False
        if step[0] == "count":
            if type(step[2]) is not int or step[2] < 0:
                return False
        elif len(step)==3 and (not isinstance(step[2], str) or (step[0] in ("expect","exact") and not step[2].strip())):
            return False
    return setup or steps[-1][0] in ("expect", "exact", "count")


def validate_browser_checks(spec, report):
    for uc in objects(spec.get("use_cases")):
        if "browser_checks" not in uc:
            continue
        checks = uc["browser_checks"]
        seen = set()
        if not isinstance(checks, list) or not checks or len(objects(checks)) != len(checks):
            report.add("WEB-CASE", "P0", str(uc.get("id")), "browser_checks 必须是非空对象列表")
        for case in objects(checks):
            key = case.get("id")
            race = case.get("race")
            steps = case.get("steps")
            if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", key) or key in seen
                    or not isinstance(case.get("name"), str) or not case["name"].strip()
                    or not check_steps(steps)
                    or (not race and not any(s[0] in ("click","press","csv","select","fill") for s in steps[:-1]))):
                report.add("WEB-CASE", "P0", str(uc.get("id")), "需唯一编号、场景名、有效动作及末尾结果断言")
                continue
            seen.add(key)
            if "race" in case and (not isinstance(race, dict)
                    or not all(check_steps(race.get(k), setup=True) for k in ("first", "second"))
                    or (race["first"] == race["second"] and not race.get("second_submit") and race.get("race_strategy") != "idempotent")
                    or not all(isinstance(race.get(k), str) and race[k].strip() for k in ("submit","success","conflict"))
                    or ("second_submit" in race and not (isinstance(race["second_submit"], str) and race["second_submit"].strip()))
                    or race["success"] == race["conflict"]):
                report.add("WEB-RACE", "P0", key, "双页竞争需两个不同操作方的准备步骤、同一提交入口、成功和冲突断言")
