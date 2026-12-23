"""仅对边界明确的任务缩短流程，最终风险仍由规格或 Quick 卡校验。"""
import argparse
import json
import re

from spec_lint import quick_risk


def route(task, days=None):
    task = task.strip()
    if re.match(r"^(?:我想做|我要做|想做|做一个|帮我做)", task):
        return "Discover", "先确认场景和范围，再按风险定档"
    if re.fullmatch(r"(?:仅|只)(?:检查|评审|审查).{0,50}(?:原型|PRD|需求文档)[。]?", task):
        return "Review", "直接评审现有材料，不生成交接包"
    risk = quick_risk(task) or re.search(r"权限|授权|核销|优惠券|红包|删除|写入|接口|状态机|审批|数据迁移|批量|全部|所有|规则|逻辑|校验|金额|流程|跨页|新增|修改数据", task)
    if risk:
        return "Standard", "涉及业务风险，至少进行规格与契约评审"
    if days is not None and 0 < days <= 3 and re.fullmatch(
            r"(?:只|仅)?(?:修改|调整|改|更改|修正|改一下|改一个)[^，。；、和及并同时\n]{0,32}(?:按钮文案|提示文案|错别字|字号|间距|标题文案)(?:为「[^」]+」)?[。]?", task):
        return "Quick", "单点展示修改，核对页面、修改前后内容及验收结果"
    return "Standard", "范围或工作量未明确，先核对缺口"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--days", type=float, help="已知人日")
    args = parser.parse_args()
    path, reason = route(args.task, args.days)
    print(json.dumps({"route": path, "reason": reason}, ensure_ascii=False))
