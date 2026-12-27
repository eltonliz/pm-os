"""先识别只读意图，再按实际改动和人日分流。"""
import argparse
import json
import re
import sys
from pathlib import Path

_SELF_DIR = str(Path(__file__).resolve().parent)
if _SELF_DIR not in sys.path:
    sys.path.insert(0, _SELF_DIR)

from spec_lint import quick_risk, quick_display, lite_risk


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
    raw_low = task.lower()
    review = re.search(r"评审|审查|审一下|审核|体检|看看|看下|检查|挑刺|找出|有没有问题|有什么风险|有哪些问题", text)
    material = re.search(r"工作流|插件|原型|prd|需求(?:文档|方案|说明|规格)|方案|(?<![a-z0-9_])spec(?![a-z0-9_])", raw_low)
    writing = re.search(r"生成|新增|改写|重写|创建|修改(?!建议)|回写|实现|设计并|并设计|"
                        r"直接改|并改|帮我改|改一下|改成|调整|修复(?!方案|建议|项)|并做|开发|交接包|落地|更新|补写|补齐", text)
    # 评审意图位于素材之前（如“审一下这份 PRD，看看新增退款和修改密码有没有漏洞”）时，不把被审内容误判为写作动作。
    review_only = bool(
        review and material and (
            not writing
            or re.search(r"(?:看看|看下|检查|评审|审查|审一下|挑刺).*(?:有没有|是否|有无|漏洞|风险|问题)", text)
        )
    )
    if review_only and not re.search(r"帮我(?:改|写|生成|实现|补|修)|直接(?:改|修复|更新)|输出交接包|生成交接包|(?:并|然后|再)(?:修复|修改|重写|补齐|生成|更新)", text):
        return "Review", "直接评审现有材料，不生成交接包"
    if review and material and re.search(r"(?:并|然后|再|直接)(?:修复|修改|重写|补齐|生成|更新)", text):
        return "Standard", "评审包含后续修改，需核对变更范围和回归结果"
    if re.match(r"^(?:我想做|我要做|想做|做一个|帮我做|帮我从0到1设计|有个需求|我有个想法|想聊聊)", text):
        return "Discover", "先确认场景和范围，再按风险定档"
    if re.search(r"(权益|折扣|配额|额度|积分|余额|佣金|库存|退款)", text) and re.search(
            r"发放|扣减|翻倍|双倍|退回|计算规则|自动|扣回|销毁", text):
        return "Standard", "涉及资产或规则变化，先核对业务预期"
    # 纯单点展示文案修改（如“只修改页面上的支付按钮文案为「立即付款」”）不被按钮文案里的业务词误杀。
    is_label_only = (text.startswith(("只改", "只修改", "只调整")) and quick_display(text)
                     and not re.search(r"跳过|绕过|放开|免审|免签|取消|扩大|开放|放行", text))
    if days is not None and 0 < days <= 3:
        if (quick_display(task) and not quick_risk(task)) or is_label_only:
            return "Quick", "单点展示修改，核对页面、修改前后内容及验收结果"
        if not lite_risk(task) and not re.search(r"状态机|核销提示", text):
            return "Lite", "轻敏捷迭代，走轻量 Spec + 核心闭环图 + 单 Pass 原型与轻量自检"
    if quick_risk(task) and not is_label_only:
        return "Standard", "涉及业务风险，至少进行规格与契约评审"
    return "Standard", "范围或工作量未明确，先核对缺口"


def recommend_stack(page_count: int) -> tuple[str, str]:
    """按页面规模给出原型技术栈建议，防止超大型系统硬塞单文件 HTML。"""
    if page_count > 5:
        return "react", "页面规模 > 5 页，优先使用 --stack react 按页拆文件并通过 inline-dist.mjs 离线单文件打包"
    return "html-singlefile", "页面规模 ≤ 5 页，适用零构建单文件 HTML"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--days", type=float, help="已知人日")
    parser.add_argument("--pages", type=int, default=None, help="预估或已确认页面数量")
    parser.add_argument("--known", default="{}", help="本次访谈已确认的内容，JSON 对象")
    args = parser.parse_args()
    path, reason = route(args.task, args.days)
    result = {"route": path, "reason": reason}
    if args.pages is not None and args.pages >= 0:
        stack, stack_reason = recommend_stack(args.pages)
        result["prototype_stack"] = stack
        result["stack_reason"] = stack_reason
    if path == "Discover":
        try:
            result["questions"] = questions(json.loads(args.known))
        except ValueError as exc:
            parser.error(str(exc))
        if not result["questions"]:
            result.update(route="Standard", reason="访谈要点已齐，直接确认范围与风险档位")
    print(json.dumps(result, ensure_ascii=False))
