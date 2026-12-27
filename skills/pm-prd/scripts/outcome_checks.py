"""Declarative business effects. No evaluation of user expressions or scripts."""
import re

ASSET = re.compile(r"资金|金额|支付|退款|提现|分账|佣金|余额|积分|权益|优惠券|核销|配额|红包|钱包|账单|收款|付款|转账|库存|出库|入库|移库|预占|调拨|冻结|扣减|refund|payment|balance|quota|inventory|stock|credit|coupon|commission", re.I)
WRITE = re.compile(r"提交|创建|新增|新建|更新|变更|保存|确认|审批|发放|领取|发货|退款|支付|提现|转账|回款|收款|付款|冲回|扣回|退回|退还|回写|分账|发券|发起|作废|入账|结算|核销|分配|预占|冻结|解冻|扣|调整|撤销|回滚|冲销|取消|释放|移库|调拨|上架|授权|停用|删除|增加|减少|写入|refund|pay\b|transfer|grant|issue|redeem|debit|allocate|reserve|deduct|update|delete|submit", re.I)
READ = re.compile(r"^(查询|查看|展示|浏览|导出|统计|搜索|筛选|list\b|view\b|search\b|export\b)", re.I)


def text(x):
    return isinstance(x, str) and x.strip().lower() not in {"", "-", "—", "todo", "tbd", "待填", "待测"}


def validate_contract(uc):
    if "effect_deltas" not in uc:
        return
    d = uc["effect_deltas"]
    if (not isinstance(d, dict) or not d or not all(text(k) and type(v) is int for k, v in d.items())
            or not any(d.values())):
        raise ValueError("effect_deltas 须为字段到整数变化量的映射，至少一项非零")


def policy(uc, case):
    kind = case["type"]
    if kind == "exception:concurrency" or case.get("race"):
        return {"mode": "race"}
    if kind == "browser":
        return None  # Browser steps supplement, never replace, the UC branches.
    title = str(uc.get("title", "")).strip()
    post = str(uc.get("postconditions", ""))
    content = title + post + str(uc.get("steps", ""))
    deltas = uc.get("effect_deltas")
    if not deltas and not uc.get("high_risk"):
        if READ.match(title) and not re.search(r"发放|扣减|写入|更新|变更|入账|冻结量增加|提交成功|冲回|撤销|扣回", post):
            return None
        if not WRITE.search(content) or not (case.get("risk_required") or ASSET.search(content)):
            return None
    if kind != "happy_path":
        return {"mode": "branch"}
    if deltas:
        validate_contract(uc)
        return {"mode": "write", "deltas": deltas}
    if ASSET.search(title + post):
        return {"mode": "write", "numeric": True}
    return {"mode": "write"}


def blank(rule):
    """Template fields are observations, never pre-populate actual measurements."""
    result = dict(level="", source_id="", source_scope="", target_id="", target_scope="",
                  control_id="", control_before=None, control_after=None,
                  pages=[], before={}, after={}, refresh={})
    if rule["mode"] == "branch":
        result.update(effect="", response="", trace_source="", trace_scope="")
    if rule["mode"] == "write":
        result.update(replay={}, trace_source="", trace_scope="", trace_count=None, replay_count=None)
    if rule["mode"] == "race":
        result.update(actors=[], results=[], conflict_message="")
    return result


def valid_state(s):
    return isinstance(s, dict) and bool(s) and all(
        text(k) and (type(v) is int or text(v)) for k, v in s.items())


def errors(rule, obs):
    if not isinstance(obs, dict) or obs.get("level") != "prototype":
        return ["缺少原型实测，模拟、待联调或失败不可代替"]
    issues = []
    for k in ("source_id", "source_scope", "target_id", "target_scope", "control_id"):
        if not text(obs.get(k)):
            issues.append("缺少 " + k)
    if obs.get("source_scope") != obs.get("target_scope"):
        issues.append("来源与目标归属不一致")
    if obs.get("target_id") == obs.get("control_id"):
        issues.append("对照对象与目标重复")
    control = obs.get("control_before")
    if not valid_state(control) or not valid_state(obs.get("control_after")) or obs["control_after"] != control:
        issues.append("对照对象缺失或被改动")
    pages = obs.get("pages")
    if not isinstance(pages, list) or not all(map(text, pages)) or len(set(pages)) < 2:
        issues.append("需从操作入口与关联视图交叉读回")
    before, after = obs.get("before"), obs.get("after")
    if not valid_state(before) or not valid_state(after) or before.keys() != after.keys():
        return issues + ["缺少可比的前后状态"]
    if not valid_state(obs.get("refresh")) or obs["refresh"] != after:
        issues.append("刷新后结果丢失或不一致")
    mode = rule["mode"]
    if mode == "race":
        actors = obs.get("actors")
        if not isinstance(actors, list) or len(actors) != 2 or not all(map(text, actors)) or actors[0] == actors[1]:
            issues.append("需要两个独立提交方")
        if obs.get("results") not in (["applied", "conflict"], ["applied", "deduplicated"]) or not text(obs.get("conflict_message")):
            issues.append("需记录首次生效与后续冲突或幂等结果")
        if before == after:
            issues.append("未观测到首次提交生效")
    elif mode == "branch":
        if not text(obs.get("response")) or obs.get("effect") not in ("blocked", "compensated"):
            issues.append("缺少拒绝或补偿实测结果")
        elif obs["effect"] == "compensated" and (obs.get("trace_source") != obs.get("source_id")
                                                  or obs.get("trace_scope") != obs.get("source_scope")):
            issues.append("缺少补偿记录或归属错误")
        elif obs["effect"] == "blocked" and before != after:
            issues.append("拒绝操作仍改变目标")
    elif mode == "write":
        if before == after:
            issues.append("目标没有变化")
        if rule.get("numeric") and not any(type(before[k]) is int and type(after[k]) is int for k in before):
            issues.append("缺少数量、金额或关联记录数值")
        for field, delta in rule.get("deltas", {}).items():
            if type(before.get(field)) is not int or type(after.get(field)) is not int or after[field]-before[field] != delta:
                issues.append(field + " 变化量与规格不符")
        if not valid_state(obs.get("replay")) or obs["replay"] != after:
            issues.append("缺少重试读回" if not valid_state(obs.get("replay")) else "重复操作后结果不一致")
        if not text(obs.get("trace_source")) or not text(obs.get("trace_scope")):
            issues.append("缺少关联记录来源或归属")
        elif obs["trace_source"] != obs.get("source_id") or obs["trace_scope"] != obs.get("source_scope"):
            issues.append("关联记录来源或归属不一致")
        count = obs.get("trace_count")
        if type(count) is not int or count < 1 or type(obs.get("replay_count")) is not int:
            issues.append("缺少关联记录或重试后的记录数")
        elif obs["replay_count"] != count:
            issues.append("重试后关联记录数发生变化")
    return issues


def reference_errors(records):
    """Each edge names a source and a target with their independently observed join keys."""
    if not isinstance(records, list) or not records:
        return ["缺少关联数据"]
    issues = []
    for i, edge in enumerate(records):
        if not isinstance(edge, dict) or not all(text(edge.get(k)) for k in ("source_id","target_id")):
            issues.append("关联行 %d 缺少对象编号" % i)
            continue
        label = edge["source_id"] + " → " + edge["target_id"]
        if not valid_state(edge.get("source")) or not valid_state(edge.get("target")) or edge["source"] != edge["target"]:
            issues.append(label + " 关联键不匹配")
        if "requires" in edge and (not text(edge["requires"]) or edge["requires"] != edge.get("actual")):
            issues.append(label + " 前置状态不满足")
    return issues


def layout_errors(samples):
    issues = []
    for width in (1280,1440):
        rows = [r for r in samples if isinstance(r, dict) and r.get("width") == width] if isinstance(samples,list) else []
        if not rows or any(not all(type(r.get(k)) in (int,float) for k in ("left","right","clip_left","clip_right"))
                           or not 0 <= r["clip_left"] <= r["left"] < r["right"] <= r["clip_right"] <= width
                           or r.get("unobstructed") is not True for r in rows):
            issues.append("%dpx 主操作缺测、被遮挡或超出可视区域" % width)
    return issues
