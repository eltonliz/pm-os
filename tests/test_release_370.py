"""3.7 工作流分流与增量验收。仅在临时项目模拟验收记录。"""
import copy
import json
import unittest

import test_release_343 as base
import test_release_360 as prior
from route_task import route
from spec_diff import render_delta_markdown


class Workflow(unittest.TestCase):
    setUp = base.Workflow.setUp
    cli = base.Workflow.cli
    build = prior.Delivery.build
    prepare = prior.Delivery.prepare

    def test_route(self):
        self.assertEqual(route("改一个按钮文案", 1)[0], "Quick")
        for text, days in [("改一个按钮文案", 4), ("改一个按钮文案", None),
                           ("改支付按钮文案", 1), ("修改权限提示文案", 1)]:
            self.assertEqual(route(text, days)[0], "Standard")
        self.assertEqual(route("我想做 SCRM")[0], "Discover")
        self.assertEqual(route("仅评审退款原型")[0], "Review")
        self.assertEqual(route("仅评审已有原型")[0], "Review")

    def test_summary(self):
        target = copy.deepcopy(self.order)
        target["use_cases"][0]["exceptions"][0]["user_message"] = "请核对金额"
        diff = base.diff_specs(self.order, target)
        self.assertEqual(len(diff["pm_review"]["reuse"]), 2)
        self.assertIn("待拍板：REQ-001", render_delta_markdown(diff))
        target["roles"][0]["title"] = "调整"
        self.assertFalse(base.diff_specs(self.order, target)["pm_review"]["reuse"])

    def test_conditions(self):
        step = next(s for s in self.order["business_flows"][0]["steps"] if s["kind"] == "decision")
        transitions = self.order["state_machines"][0]["transitions"]
        tr = transitions[0]
        transitions.append(dict(tr, to=next(x["to"] for x in transitions if x["to"] != tr["to"])))
        for label, code in [("", "FLOW-CONDITION"), (step["branches"][0]["condition"], "FLOW-CONFLICT")]:
            step["branches"][1]["condition"] = label
            self.spec.write_text(base.dumps_yaml(self.order))
            codes = {f["code"] for f in base.lint_spec(self.spec).findings}
            self.assertIn(code, codes)
            self.assertIn("SM-CONFLICT", codes)

    def versions(self):
        old, args, _, _ = self.prepare(base.ORDER)
        self.cli(*args)
        self.spec.write_text(base.ORDER.read_text().replace('version: "v1.0"', 'version: "v2.0"', 1)
                             .replace("请输入大于零", "请填写大于零", 1))
        work, args, record, qa = self.prepare(self.spec)
        return old, work, args, record, qa

    def test_reuse(self):
        old, work, args, record, qa = self.versions()
        data = json.loads(self.cli(*args[:-1], "--template", "demo", "--reuse-from", "v1.0"))
        self.assertEqual([r["case_id"] for r in data["cases"] if r["status"] == "pending"], ["TC-UC-001-EXC-01"])
        for key in ("layout", "references"):
            if key in qa:
                data[key] = qa[key]
        data["members"] = qa["members"]
        data.update(status="passed", ux_status="passed", open_p0=0)
        record.write_text(json.dumps(data))
        self.cli(*args, code=1)
        data["cases"][1] = qa["cases"][1]
        record.write_text(json.dumps(data))
        self.cli(*args)
        report = (work / "docs/06-handoff/研发交接说明.md").read_text()
        self.assertIn("复用 v1.0", report)
        self.assertIn("本轮实测 1 条，历史复用 24 条", report)
        self.spec.write_text(self.spec.read_text().replace('version: "v2.0"', 'version: "v3.0"', 1)
                             .replace("大促期间", "促销期间", 1))
        _, third, _, _ = self.prepare(self.spec)
        command = third[:-1] + ["--template", "demo", "--reuse-from"]
        self.cli(*command, "v2.0", code=1)
        full = json.loads(self.cli(*command, "v1.0"))
        self.assertTrue(all(r["status"] == "pending" for r in full["cases"]))
        self.spec.write_bytes((work / "docs/02-prd/source.spec.yaml").read_bytes())
        proof = old / "docs/05-demo" / data["cases"][0]["evidence"]
        proof.write_text("改写")
        self.cli(*args, code=1)
        proof.unlink()
        self.cli(*args, code=1)

    def test_full(self):
        _, work, args, _, _ = self.versions()
        (work / "prototype/extra.js").write_text("console.log(1)")
        cmd = args[:-1] + ["--template", "demo", "--reuse-from"]
        data = json.loads(self.cli(*cmd, "v1.0"))
        self.assertTrue(all(r["status"] == "pending" for r in data["cases"]))
        for bad in ("v2.0", "../v1.0", "v0.1"):
            self.cli(*cmd, bad, code=1)


if __name__ == "__main__":
    unittest.main()
