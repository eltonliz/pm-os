"""3.7.1 交接边界。用临时文件模拟证据，不代表真实浏览器验收。"""
import json
import unittest

import test_release_343 as base
import test_release_370 as prior
from route_task import route


class Release(unittest.TestCase):
    setUp = base.Workflow.setUp
    cli = base.Workflow.cli
    build = prior.Workflow.build
    prepare = prior.Workflow.prepare
    versions = prior.Workflow.versions

    def test_offline(self):
        for name in ("prototype-shell.html", "mobile-shell.html"):
            text = (base.SKILLS / "pm-prototype/assets/html-starter" / name).read_text()
            self.assertNotRegex(text, r"<(?:script|link)\b[^>]*(?:src|href)=.https?://")
        desktop = (base.SKILLS / "pm-prototype/assets/html-starter/prototype-shell.html").read_text()
        self.assertIn('id="offline-utilities"', desktop)
        self.assertNotIn(".hidden { display: none !important; }", desktop)

    def test_mobile_bundle(self):
        root = self.build(base.ORDER)
        page = root / "prototype/index.html"
        page.write_bytes((base.SKILLS / "pm-prototype/assets/html-starter/mobile-shell.html").read_bytes())
        self.build(base.ORDER)
        content = page.read_bytes()
        self.assertGreaterEqual(content.count(b"data:image/svg+xml;base64,PHN2Zy"), 7)
        self.build(base.ORDER)
        self.assertEqual(content, page.read_bytes())

    def test_review(self):
        for text in ("帮我评审这份PRD", "拉起红队破坏者、绕过者和架构官，深度审查我当前目录的 PRD 并输出修复方案。",
                     "审一下已有原型", "仅审查退款需求文档", "请帮我检查这个 prd"):
            self.assertEqual(route(text)[0], "Review", text)
        for text in ("评审PRD并修改权限", "评审PRD并生成原型", "新增审批流程后评审PRD", "设计并评审PRD"):
            self.assertEqual(route(text)[0], "Standard", text)

    def test_quick(self):
        card = self.prd / "PRD-test.md"
        args = [base.HANDOFF, "--quick-prd", card, "-o", self.out, "--strict"]
        for text in ("新增审批权限并修改审批状态机", "增加优惠券核销接口", "调整库存扣减",
                     "不改权限，但允许批量删除", "修改授权规则", "调整审批状态机", "调整核销提示文案"):
            self.assertEqual(route(text, 1)[0], "Standard")
            card.write_text(f"# 改按钮文案\n风险范围：低风险\n预计人日：1\n- [ ] {text}")
            self.cli(*args, code=1)
            self.spec.write_text(f"meta:\n  id: Q1\n  tier: Quick\n  title: {text}\n")
            self.assertIn("TIER-RISK-01", {f["code"] for f in base.lint_spec(self.spec).findings})
        self.assertFalse(self.out.exists())
        card.write_text("# 改一个按钮文案\n风险范围：低风险\n预计人日：1\n明确不改权限。\n- [ ] 显示保存")
        self.cli(*args)
        self.assertEqual(route("改一个按钮文案", 1)[0], "Quick")
        self.spec.write_text("meta:\n  id: Q1\n  tier: Quick\n  title: 调整按钮\nstate_machines:\n  - id: SM1\n")
        self.assertIn("TIER-RISK-01", {f["code"] for f in base.lint_spec(self.spec).findings})

    def test_empty_state_section(self):
        self.spec.write_text("meta:\n  id: Q1\n  tier: Quick\n  title: 调整按钮\nstate_machines: []\n")
        self.assertNotIn("TIER-RISK-01", {f["code"] for f in base.lint_spec(self.spec).findings})

    def test_old_evidence(self):
        old, _, args, _, qa = self.versions()
        folder = old / "docs/05-demo"
        proof = folder / qa["cases"][0]["evidence"]
        reuse = args[:-1] + ["--template", "demo", "--reuse-from", "v1.0"]
        self.assertEqual(json.loads(self.cli(*reuse))["cases"][0]["status"], "reused")
        initial = proof.read_bytes()
        proof.write_text("意外被其他日志覆盖")
        self.cli(*reuse, code=1)
        self.cli(base.HANDOFF, base.ORDER, "--workspace", self.root, "--strict", code=1)
        proof.unlink()
        self.cli(*reuse, code=1)
        proof.write_bytes(initial)
        self.cli(*reuse)
        lock = folder / "evidence.lock.json"
        lock.unlink()
        self.cli(*reuse, code=1)
        record = folder / "acceptance.json"
        legacy = json.loads(record.read_text())
        legacy.pop("evidence_policy")
        record.write_text(json.dumps(legacy))
        self.cli(base.HANDOFF, base.ORDER, "--workspace", self.root, "--strict", code=1)
        self.assertFalse(lock.exists())

    def test_lock_after_pass(self):
        work, args, record, qa = self.prepare(base.ORDER)
        lock = record.with_name("evidence.lock.json")
        record.write_text(json.dumps(dict(qa, status="pending")))
        self.cli(*args, code=1)
        self.assertFalse(lock.exists())
        record.write_text(json.dumps(qa))
        self.cli(*args[:-1])
        self.assertFalse(lock.exists())
        self.cli(*args)
        data = lock.read_bytes()
        self.cli(*args)
        self.assertEqual(lock.read_bytes(), data)
        lock.write_text("{}")
        self.cli(*args, code=1)
        self.assertEqual(lock.read_text(), "{}")
        lock.unlink()
        lock.symlink_to(self.spec)
        self.cli(*args, code=1)
        self.assertTrue(lock.is_symlink())


    def test_quick_boundaries(self):
        card = self.prd / "PRD-test.md"
        for title, days, check in [
            ("改一个按钮文案", "8", "保存"), ("改按钮文案", "", "保存"),
            ("改按钮文案", "1", "<填写验收项>"), ("改按钮文案", "0", "保存"),
            ("新增钱包转账", "1", "收款人到账100元"), ("改按钮文案", "1", "允许将钱转给其他账户"),
            ("新增用户登录", "1", "登录成功"), ("改按钮文案", "1\n预计人日：6", "保存")]:
            with self.subTest(title=title, days=days, check=check):
                card.write_text(f"# {title}\n预计人日：{days}\n风险范围：低风险\n- [ ] {check}")
                self.cli(base.HANDOFF, "--quick-prd", card, "-o", self.out, "--strict", code=1)
        self.assertFalse(self.out.exists())
        for title in ("新增钱包转账", "允许将钱转给其他账户", "修改转账按钮文案"):
            self.spec.write_text(f"meta:\n  id: Q1\n  tier: Quick\n  title: {title}\n")
            self.assertIn("TIER-RISK-01", {f["code"] for f in base.lint_spec(self.spec).findings})

    def test_intentions(self):
        for prompt in ("帮我看看这份PRD有没有问题", "请评审这份退款与积分 PRD，指出优先修复项，并给出可粘贴的验收条件。",
                       "看看这份需求方案有没有坑", "这份 PRD 有什么风险？", "帮我看看这个原型"):
            self.assertEqual(route(prompt)[0], "Review", prompt)
        for prompt in ("帮我看看这份PRD并生成原型", "评审这份PRD并修改权限", "评审并重写需求文档"):
            self.assertEqual(route(prompt)[0], "Standard")
        self.assertEqual(route("有个需求想跟你聊聊")[0], "Discover")
        self.assertEqual(route("修改转账按钮文案", 1)[0], "Standard")

    def test_contract(self):
        work, args, _, _ = self.prepare(base.ORDER)
        api = work / "docs/06-handoff/openapi.yaml"
        doc = base.loads_yaml(api.read_text())
        del doc["paths"]["/api/v1/order"]
        api.write_text(base.dumps_yaml(doc))
        self.assertIn("OpenAPI", self.cli(*args, code=1))
        self.assertFalse((work / "docs/05-demo/evidence.lock.json").exists())

    def test_missing_member(self):
        work, args, _, _ = self.prepare(base.ORDER)
        # 精简后允许不双写 receipts/*.json；若 receipts 存在且被篡改则必须拦截，且缺少 members 成员仍阻断。
        for stage, name in [("03-redteam", "arch-reviewer"), ("05-demo", "ux-reviewer")]:
            receipt = work / "docs" / stage / "receipts" / (name + ".json")
            data = receipt.read_bytes()
            receipt.write_text('{"tampered": true}')
            self.assertIn(name, self.cli(*args, code=1))
            receipt.unlink()
            self.cli(*args)
            receipt.write_bytes(data)
        rt = work / "docs/03-redteam/review.json"
        review = json.loads(rt.read_text())
        review["members"].pop("arch-reviewer")
        rt.write_text(json.dumps(review))
        self.assertIn("arch-reviewer", self.cli(*args, code=1))
        review.pop("members")
        rt.write_text(json.dumps(review))
        self.cli(*args, code=1)

    def test_stale_and_draft(self):
        work, args, record, qa = self.prepare(base.ORDER)
        self.cli(*args)
        doc = work / "docs/06-handoff/研发交接说明.md"
        saved = doc.read_bytes()
        (record.parent / qa["cases"][0]["evidence"]).write_text("覆盖")
        self.cli(*args, code=1)
        self.assertFalse(doc.exists())
        self.assertIn(saved, [f.read_bytes() for f in (doc.parent / "history").glob("*.md")])
        self.cli(*args[:-1])
        draft = (doc.parent / "研发交接草稿.md").read_text()
        self.assertNotIn("未通过 0 条", draft)
        self.assertIn("待核验", draft)

    def test_same_version_upgrade(self):
        work, args, record, qa = self.prepare(base.ORDER)
        doc = work / "docs/06-handoff/研发交接说明.md"
        doc.write_text("# 订单 研发与测试交接说明（v1.0）\n\n> 生成日期：`2026-12-26` ｜ 单一事实源：`order.spec.yaml`（由 `build_handoff.py` 自动编译）")
        qa.pop("members")
        record.write_text(json.dumps(qa))
        self.cli(*args, code=1)
        self.assertFalse(doc.exists())
        doc.write_text("# 研发手工说明")
        self.cli(*args, code=1)
        self.assertEqual(doc.read_text(), "# 研发手工说明")

    def test_yaml_host_independence(self):
        import sys
        from unittest.mock import patch
        value = {"type": "on", "date": "2026-12-26", "items": [{"id": "007"}]}
        with patch.dict(sys.modules, {"yaml": None}):
            original = base.dumps_yaml(value)
        with patch.dict(sys.modules, {"yaml": object()}):
            self.assertEqual(base.dumps_yaml(value), original)
            self.assertEqual(base.loads_yaml(original, strict=True), value)
            with self.assertRaises(ValueError):
                base.loads_yaml('a: "unclosed', strict=True)

    def test_impact(self):
        import copy
        other = copy.deepcopy(self.order)
        other["entities"][0]["fields"][0]["required"] = False
        impact = base.diff_specs(self.order, other)["impact"]
        for key, value in (("fields", "ENT_ORDER.order_id"), ("interfaces", "/api/v1/order"),
                           ("roles", "ROLE_BUYER"), ("pages", "order-detail"), ("tests", "TC-UC-001-HAPPY")):
            self.assertIn(value, impact[key], key)

    def test_interview(self):
        from route_task import questions
        self.assertEqual(list(questions({"scenario":"门店退款", "scope":"部分退", "boundary":"仅内部"})), ["mode"])
        self.assertFalse(questions(dict(scenario="门店退款", scope="部分退", boundary="仅内部", mode="极简")))
        self.assertIn("scope", questions({"scope":"待确认"}))

    def test_incomplete_and_accepted_review(self):
        work, args, _, _ = self.prepare(base.ORDER)
        folder = work / "docs/03-redteam"
        red = folder / "review.json"
        data = json.loads(red.read_text())
        members = data["members"]
        item = members["redteam-breaker"]
        def save():
            (folder / "receipts/redteam-breaker.json").write_text(json.dumps(item))
            red.write_text(json.dumps(data))
        item["message_id"] = members["arch-reviewer"]["message_id"]
        save()
        self.cli(*args, code=1)
        item["message_id"] = "unique-sample-id"
        issue = dict(id="F1", severity="P0", summary="文案过长", owner="设计", decision="接受",
                     status="accepted", fix="保留详情", recheck="accepted", residual="小屏截断")
        item["issues"] = [issue]
        save()
        self.cli(*args, code=1)
        issue["severity"] = "P2"
        save()
        self.cli(*args, code=1)
        issue["approved_by"] = "示例产品经理"
        save()
        self.cli(*args)

    def test_resume(self):
        args = [base.HANDOFF, base.ORDER, "--workspace", self.root, "--resume"]
        self.assertEqual(json.loads(self.cli(*args))["next"], "compile")
        work, strict, record, qa = self.prepare(base.ORDER)
        self.assertEqual(json.loads(self.cli(*args))["next"], "handoff")
        self.cli(*strict)
        self.assertEqual(json.loads(self.cli(*args))["next"], "done")
        qa["cases"][0]["status"] = "failed"
        record.write_text(json.dumps(qa))
        result = json.loads(self.cli(*args))
        self.assertEqual(result["next"], "demo")
        self.assertIn("TC-UC-001-HAPPY", str(result["pending"]))
        self.cli(*strict, code=1)
        self.assertFalse((work / "docs/06-handoff/研发交接说明.md").exists())

    def test_review_loop(self):
        work, args, _, _ = self.prepare(base.AI)
        red = work / "docs/03-redteam"
        result = json.loads((red / "review.json").read_text())
        members = result["members"]
        self.assertTrue({"ai-eval-reviewer", "compliance-reviewer"} <= members.keys())
        item = members["arch-reviewer"]
        issue = dict(id="F1", severity="P0", summary="重复入账", owner="研发", decision="修复",
                     status="fixed", fix="增加幂等约束", recheck="pending", residual="无")
        item["issues"].append(issue)
        def save():
            (red / "receipts/arch-reviewer.json").write_text(json.dumps(item))
            (red / "review.json").write_text(json.dumps(result))
        save()
        self.cli(*args, code=1)
        issue["recheck"] = "passed"
        save()
        self.cli(*args)
        self.assertIn("重复入账", (work / "docs/06-handoff/研发交接说明.md").read_text())
        item["version"] = "v0.1"
        save()
        self.cli(*args, code=1)


if __name__ == "__main__":
    unittest.main()
