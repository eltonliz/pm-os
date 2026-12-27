"""Declarative business effects. No evaluation of user expressions or scripts."""
import re

ASSET = re.compile(r"资金|金额|支付|退款|提现|分账|佣金|余额|积分|权益|优惠券|核销|折扣|配额|红包|钱包|账单|收款|付款|转账|库存|出库|入库|移库|预占|调拨|冻结|扣减|refund|payment|balance|quota|inventory|stock|credit|coupon|commission", re.I)
WRITE = re.compile(r"提交|创建|新增|新建|更新|变更|保存|确认|审批|发放|领取|发货|退款|支付|提现|转账|回款|收款|付款|冲回|扣回|退回|退还|回写|分账|发券|发起|作废|入账|结算|核销|分配|预占|冻结|解冻|扣|调整|撤销|回滚|冲销|取消|释放|移库|调拨|上架|授权|停用|删除|增加|减少|写入|refund|pay\b|transfer|grant|issue|redeem|debit|allocate|reserve|deduct|update|delete|submit", re.I)
READ = re.compile(r"^(查询|查看|展示|浏览|导出|统计|搜索|筛选|list\b|view\b|search\b|export\b)", re.I)

OPERATIONS = {"read", "write", "quantity", "approval", "config", "agent"}
BRANCHES = {"blocked", "rollback", "compensated", "retry", "manual"}
STRATEGIES = {
    "exclusive": ["applied", "conflict"],
    "idempotent": ["applied", "deduplicated"],
    "reject_all": ["conflict", "conflict"],
    "parallel": ["applied", "applied"],
    "merge": ["applied", "applied"],
}
VALUE_FIELDS = ("problem", "reuse", "minimum", "excluded", "success", "decision")
MUTATION = re.compile(r"发起|提交|发放|领取|扣减|扣回|入账|写入|变更|执行|调整|核销|退款成功|授权|修改|保存|减少|增加|删除|redeem|deduct|create|update|issue", re.I)


def text(x):
    return isinstance(x, str) and x.strip().lower() not in {"", "-", "—", "todo", "tbd", "待填", "待测", "待确认"}


def valid_state(s):
    return isinstance(s, dict) and bool(s) and all(
        text(k) and (type(v) is int or text(v)) for k, v in s.items())


def value_errors(spec):
    meta = spec.get("meta") or {}
    if str(meta.get("tier", "standard")).lower() not in {"standard", "deep"}:
        return []
    review = meta.get("value_review")
    if not isinstance(review, dict):
        return ["缺少需求价值与范围审查 meta.value_review"]
    missing = [k for k in VALUE_FIELDS if not text(review.get(k))]
    if missing:
        return ["价值审查缺少 " + ", ".join(missing)]
    return [] if review["decision"] in ("proceed", "reuse") else ["需求暂缓或仍待决策"]


def validate_contract(uc):
    if uc.get("operation", "write") not in tuple(OPERATIONS):
        raise ValueError("operation 类型不支持")
    if "high_risk" in uc and type(uc["high_risk"]) is not bool:
        raise ValueError("high_risk 必须为布尔值")
    if uc.get("operation") == "read" and "effect_deltas" in uc:
        raise ValueError("只读操作不可声明写入变化量")
    if "balance_groups" in uc:
        groups = uc["balance_groups"]
        d = uc.get("effect_deltas", {})
        if not isinstance(groups, list) or not groups or not isinstance(d, dict):
            raise ValueError("balance_groups 须引用同单位的变化量字段")
        for group in groups:
            if (not isinstance(group,list) or len(group) < 2 or not all(text(k) for k in group)
                    or len(set(group)) != len(group) or not all(type(d.get(k)) is int for k in group)
                    or sum(d[k] for k in group) != 0):
                raise ValueError("同一守恒组内变化量应合计为零，字段须存在且不重复")
    if "impact_labels" in uc:
        fields = uc["impact_labels"]
        if not isinstance(fields, dict) or not all(text(k) and text(v) for k,v in fields.items()):
            raise ValueError("impact_labels 需提供字段和显示名称")
    if "cross_object" in uc and type(uc["cross_object"]) is not bool:
        raise ValueError("cross_object 必须是布尔值")
    races = [c["race"] for c in (uc.get("browser_checks") or [])
             if isinstance(c,dict) and isinstance(c.get("race"),dict)]
    for item in [uc] + races + [e for e in (uc.get("exceptions") or []) if isinstance(e, dict)]:
        if "effect_deltas" in item:
            d = item["effect_deltas"]
            if (not isinstance(d, dict) or not d or not all(text(k) and type(v) is int for k, v in d.items())
                    or not any(d.values())):
                raise ValueError("effect_deltas 须为字段到整数变化量的映射，至少一项非零")
        if "trace_count" in item and (type(item["trace_count"]) is not int or item["trace_count"] <= 0):
            raise ValueError("trace_count 必须是正整数")
        if "expected_state" in item and not valid_state(item["expected_state"]):
            raise ValueError("expected_state 需声明期望的字段及其值")
        if item.get("expected_effect", "blocked") not in tuple(BRANCHES):
            raise ValueError("异常处理方式无效")
        if item.get("race_strategy", "exclusive") not in tuple(STRATEGIES):
            raise ValueError("并发策略无效")
    for name in ("layout_states", "layout_actions"):
        if name in uc and (not isinstance(uc[name], list) or not all(text(v) for v in uc[name])):
            raise ValueError(name + " 必须为字符串列表")


def operation(uc, risk=False):
    """Structured intent takes priority. Legacy titles alone cannot suppress write steps."""
    op = uc.get("operation")
    if uc.get("effect_deltas") or op == "quantity":
        return "quantity"
    title = str(uc.get("title", "")).strip()
    body = str(uc.get("steps", "")) + str(uc.get("postconditions", ""))
    content = title + body
    if op and op != "read":
        return op
    if op == "read":
        if uc.get("high_risk"):
            return "protected_read"
        return op
    if READ.match(title) and not MUTATION.search(content) and not uc.get("high_risk"):
        return "read"
    if ASSET.search(content) and WRITE.search(content):
        return "quantity"
    if uc.get("high_risk") or (risk and WRITE.search(content)):
        return "write"
    return "read"


def policy(uc, case, branch=None):
    kind = case["type"]
    race = kind == "exception:concurrency" or bool(case.get("race"))
    if kind == "browser" and not race:
        return None
    op = operation(uc, case.get("risk_required"))
    if op == "read" and not race:
        return None
    branch = branch or {}
    linked = op == "quantity" or bool(uc.get("high_risk")) or bool(uc.get("cross_object"))
    rule = {"mode": "write", "operation": op, "linked": linked}
    if op == "protected_read" and kind == "happy_path":
        return {"mode": "read", "operation": op, "linked": False, "state": uc.get("expected_state", {})}
    target = uc
    if race:
        strategy = branch.get("race_strategy", uc.get("race_strategy", "exclusive"))
        if not branch.get("race_strategy") and not uc.get("race_strategy") and re.search(
                "终态保护|全部拒绝|均拒绝|全部拦截", str(case.get("expected", ""))):
            strategy = "reject_all"
        rule.update(mode="race", strategy=strategy)
        if strategy == "reject_all":
            return rule
        if strategy in ("parallel", "merge"):
            target = branch
            if not target.get("effect_deltas") and not target.get("expected_state"):
                rule["missing_final"] = True
    elif kind != "happy_path":
        target = branch
        effect = target.get("expected_effect", "blocked")
        rule.update(mode="branch", effect=effect)
        if case.get("user_message"):
            rule["response"] = case["user_message"]
        if effect in ("blocked", "rollback"):
            return rule
        if not target.get("effect_deltas") and not target.get("expected_state"):
            rule["missing_final"] = True
    if uc.get("balance_groups") and (rule["mode"] != "branch" or target.get("effect_deltas")):
        rule["balance_groups"] = uc["balance_groups"]
    if op in ("approval", "agent") and rule["mode"] == "write" and not target.get("expected_state"):
        rule["missing_final"] = True
    if target.get("expected_state"):
        rule["state"] = target["expected_state"]
    if target.get("effect_deltas"):
        rule["deltas"] = target["effect_deltas"]
    if op == "quantity" and (rule["mode"] != "branch" or rule["effect"] == "compensated"):
        rule["numeric"] = True
    if linked or "trace_count" in target or rule.get("effect") in ("compensated","manual","retry"):
        default = 2 if rule.get("strategy") == "parallel" else 1
        rule["traces"] = target.get("trace_count", default)
    return rule


def blank(rule):
    result = dict(level="", target_id="", pages=[], before={}, after={}, refresh={})
    if rule["linked"] or "traces" in rule:
        result.update(source_id="", source_scope="", target_scope="")
    if rule["linked"]:
        result.update(control_id="", control_before=None, control_after=None)
    if "traces" in rule:
        result.update(trace_source="", trace_scope="", trace_count=None)
    if rule["mode"] == "branch":
        result.update(effect="", response="")
        if rule["linked"] and rule["effect"] == "blocked":
            result["trace_count"] = None
    elif rule["mode"] == "write" and rule["linked"]:
        result.update(replay={}, replay_count=None)
    elif rule["mode"] == "race":
        result.update(actors=[], results=[], conflict_message="")
        if rule["strategy"] == "reject_all" and rule["linked"]:
            result["trace_count"] = None
    return result


def errors(rule, obs):
    if not isinstance(obs, dict) or obs.get("level") != "prototype":
        return ["缺少原型实测，模拟、待联调或失败不可代替"]
    issues = []
    linked = rule["linked"]
    keys = ["target_id"]
    if linked or "traces" in rule:
        keys.extend(("source_id","source_scope","target_scope"))
        if obs.get("source_scope") != obs.get("target_scope"):
            issues.append("来源与目标归属不一致")
    if linked:
        keys.append("control_id")
        if obs.get("target_id") == obs.get("control_id"):
            issues.append("对照对象与目标重复")
        control = obs.get("control_before")
        if not valid_state(control) or not valid_state(obs.get("control_after")) or obs["control_after"] != control:
            issues.append("对照对象缺失或被改动")
    for k in keys:
        if not text(obs.get(k)):
            issues.append("缺少 " + k)
    pages = obs.get("pages")
    if not isinstance(pages, list) or not all(map(text, pages)) or len(set(pages)) < (2 if linked else 1):
        issues.append("缺少操作入口或关联视图")
    before, after = obs.get("before"), obs.get("after")
    if not valid_state(before) or not valid_state(after) or before.keys() != after.keys():
        return issues + ["缺少可比的前后状态"]
    if not valid_state(obs.get("refresh")) or obs["refresh"] != after:
        issues.append("刷新后结果丢失或不一致")
    if rule.get("numeric") and not rule.get("deltas"):
        issues.append("量化操作缺少规格 effect_deltas，禁止以任意数值代替")
    if rule.get("missing_final"):
        issues.append("缺少分支预期终值或变化量")
    for field, delta in rule.get("deltas", {}).items():
        if type(before.get(field)) is not int or type(after.get(field)) is not int or after[field]-before[field] != delta:
            issues.append(field + " 变化量与规格不符")
    for group in rule.get("balance_groups", []):
        if (not all(type(before.get(k)) is int and type(after.get(k)) is int for k in group)
                or sum(after[k]-before[k] for k in group) != 0):
            issues.append("变化量不守恒 " + ", ".join(group))
    for field, expected in rule.get("state", {}).items():
        if after.get(field) != expected:
            issues.append(field + " 终值与规格不符")
    if "traces" in rule:
        if obs.get("trace_source") != obs.get("source_id") or obs.get("trace_scope") != obs.get("source_scope"):
            issues.append("关联记录来源或归属不一致")
        if type(obs.get("trace_count")) is not int or obs["trace_count"] != rule["traces"]:
            issues.append("关联记录数与规格不符")
    mode = rule["mode"]
    if mode == "read":
        if before != after:
            issues.append("只读操作产生写入")
    elif mode == "race":
        actors = obs.get("actors")
        if not isinstance(actors, list) or len(actors) != 2 or not all(map(text, actors)) or actors[0] == actors[1]:
            issues.append("需要两个独立提交方")
        strategy = rule["strategy"]
        if obs.get("results") != STRATEGIES[strategy] or (strategy not in ("parallel","merge") and not text(obs.get("conflict_message"))):
            issues.append("首次提交和后续冲突或幂等结果与策略不符")
        if strategy == "reject_all":
            if linked and (type(obs.get("trace_count")) is not int or obs["trace_count"] != 0):
                issues.append("拒绝后不应产生业务流水")
            if before != after:
                issues.append("全部拒绝仍改变目标")
        elif before == after:
            issues.append("未观测到首次提交生效")
    elif mode == "branch":
        if obs.get("effect") != rule["effect"]:
            issues.append("异常处理方式与规格不符")
        if not text(obs.get("response")) or ("response" in rule and obs["response"] != rule["response"]):
            issues.append("实际提示与异常预期不符")
        if rule["effect"] == "blocked" and linked and (type(obs.get("trace_count")) is not int or obs["trace_count"] != 0):
            issues.append("拒绝后不应产生业务流水")
        if rule["effect"] in ("blocked","rollback") and before != after:
            issues.append("拒绝或回滚后目标发生变化")
    else:
        if before == after:
            issues.append("目标没有变化")
        if linked:
            if not valid_state(obs.get("replay")) or obs["replay"] != after:
                issues.append("缺少重试读回或重复操作后结果不一致")
            if type(obs.get("replay_count")) is not int or obs["replay_count"] != rule["traces"]:
                issues.append("重试后关联记录数与规格不符")
    return issues


def reference_errors(records, required=()):
    if not isinstance(records, list) or not records:
        return ["缺少关联数据"]
    issues, seen = [], set()
    for i, edge in enumerate(records):
        if not isinstance(edge, dict) or not all(text(edge.get(k)) for k in ("uc_id","source_id","target_id")):
            issues.append("关联行 %d 缺少用例或对象编号" % i)
            continue
        seen.add(edge["uc_id"])
        label = edge["source_id"] + " → " + edge["target_id"]
        if not valid_state(edge.get("source")) or not valid_state(edge.get("target")) or edge["source"] != edge["target"]:
            issues.append(label + " 关联键不匹配")
        if "requires" in edge and (not text(edge["requires"]) or edge["requires"] != edge.get("actual")):
            issues.append(label + " 前置状态不满足")
    return issues + [uid + " 缺少关联样本" for uid in sorted(set(required)-seen)]


def layout_plan(spec, cases):
    """Derive coverage from the source, never from submitted samples."""
    ucs = {u["id"]:u for u in spec.get("use_cases", [])}
    targets = set()
    def add(page, action, uc, state):
        if not text(page) or not text(action):
            return
        terminal = str(uc.get("terminal",""))
        if terminal.upper() == "API":
            return
        mobile = re.search(r"H5|移动|小程序|PDA|mobile|android|ios|miniprogram", terminal, re.I)
        for width in ((375, 390) if mobile else (1280,1440)):
            targets.add((page, action, state, width))
    for c in cases:
        if c["type"] != "happy_path":
            continue
        uc = ucs[c["uc_id"]]
        page, _, action = str(uc.get("ui_target","")).partition("#")
        for btn in [action or "main"] + uc.get("layout_actions", []):
            for state in ["default"] + uc.get("layout_states", []):
                add(page, btn, uc, state)
    for group in spec.get("page_ledger") or []:
        for page in group.get("pages") or []:
            if page.get("priority") != "P0" and page.get("page_type") != "primary":
                continue
            uid = next(iter(page.get("uc_refs") or []), None)
            buttons = [b.get("id") or b.get("btn") for b in page.get("button_matrix") or [] if isinstance(b, dict)]
            if not buttons and not any(t[0] == page["id"] for t in targets):
                buttons = ["main"]
            for btn in buttons:
                add(page["id"], btn, ucs.get(uid, {}), "default")
            for modal in page.get("modals") or []:
                if isinstance(modal,dict) and modal.get("id"):
                    add(page["id"], modal.get("action_id") or modal["id"], ucs.get(uid, {}), "modal")
    return [dict(page=p,action=a,state=s,width=w) for p,a,s,w in sorted(targets)]


def layout_errors(samples, required=()):
    keys = ("page","action","state","width")
    def identity(r):
        return tuple(r[k] for k in keys)
    seen, issues = set(), []
    if not isinstance(samples,list) or not samples:
        return ["缺少页面操作测量"]
    for r in samples:
        if not isinstance(r,dict) or type(r.get("width")) is not int or not all(text(r.get(k)) for k in keys[:-1]):
            issues.append("布局缺少页面、按钮、状态或宽度")
            continue
        seen.add(identity(r))
        if (not all(type(r.get(k)) in (int,float) for k in ("left","right","clip_left","clip_right"))
                or not 0 <= r["clip_left"] <= r["left"] < r["right"] <= r["clip_right"] <= r["width"]
                or r.get("unobstructed") is not True):
            issues.append("%s/%s %s %dpx 操作被遮挡或裁切" % identity(r))
    return issues + ["%s/%s %s %dpx 缺测" % identity(r) for r in required if identity(r) not in seen]
