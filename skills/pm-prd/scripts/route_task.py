"""先识别只读意图，再按实际改动和人日分流。"""
import argparse
import json
import re

from spec_lint import quick_risk, quick_display


def questions(known):
    """由宿主从对话及现有材料提取已确认信息。冲突项不要作为已知值。"""
    prompts = {
        "scenario": "谁在什么场景遇到了什么问题？",
        "scope": "这次必须完成哪一步，哪些功能先不做？",
        "boundary": "有哪些外部对接、权限或资金边界？",
        "mode": "希望做极简闭环、沿用行业底座，还是先看标杆？",
    }
    if not isinstance(known, dict) or set(known) - set(prompts):
        raise ValueError("已知项只支持 scenario、scope、boundary、mode")
    return {key: prompt for key, prompt in prompts.items()
            if not isinstance(known.get(key), str) or known[key].strip() in
            {"", "待确认", "待定", "未知", "冲突", "待补充", "TBD"}}


def route(task, days=None):
    task = task.strip()
    text = re.sub(r"\s+", "", task).lower()
    review = re.search(r"评审|审查|审一下|审核|体检|看看|看下|检查|挑刺|找出|有没有问题|有什么风险|有哪些问题", text)
    material = re.search(r"原型|prd|需求(?:文档|方案|说明|规格)|方案|spec\b", text)
    writing = re.search(r"生成|新增|改写|重写|创建|修改(?!建议)|回写|实现|设计并|并设计|"
                        r"直接改|并改|帮我改|改一下|改成|调整|修复(?!方案|建议|项)|并做|开发|交接包|落地|更新|补写|补齐", text)
    if review and material and not writing:
        return "Review", "直接评审现有材料，不生成交接包"
    if re.match(r"^(?:我想做|我要做|想做|做一个|帮我做|帮我从0到1设计|有个需求|我有个想法|想聊聊)", text):
        return "Discover", "先确认场景和范围，再按风险定档"
    if quick_risk(task):
        return "Standard", "涉及业务风险，至少进行规格与契约评审"
    if days is not None and 0 < days <= 3 and quick_display(task):
        return "Quick", "单点展示修改，核对页面、修改前后内容及验收结果"
    return "Standard", "范围或工作量未明确，先核对缺口"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--days", type=float, help="已知人日")
    parser.add_argument("--known", default="{}", help="本次访谈已确认的内容，JSON 对象")
    args = parser.parse_args()
    path, reason = route(args.task, args.days)
    result = {"route": path, "reason": reason}
    if path == "Discover":
        try:
            result["questions"] = questions(json.loads(args.known))
        except ValueError as exc:
            parser.error(str(exc))
        if not result["questions"]:
            result.update(route="Standard", reason="访谈要点已齐，直接确认范围与风险档位")
    print(json.dumps(result, ensure_ascii=False))
