"""3.5 范围、流程与交付追溯回归。"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_release_343 as base
from spec_to_prd import compile_test_cases


class Traceability(unittest.TestCase):
    setUp = base.Workflow.setUp
    cli = base.Workflow.cli

    def codes(self, doc):
        self.spec.write_text(base.dumps_yaml(doc))
        return {f["code"] for f in base.lint_spec(self.spec).findings if f["severity"] == "P0"}

    def test_flow(self):
        self.assertFalse(self.codes(self.order))
        steps = self.order["business_flows"][0]["steps"]
        steps[1]["branches"][0]["to"] = "S1"
        self.assertTrue({"FLOW-UNREACHABLE", "FLOW-NO-EXIT"} <= self.codes(self.order))
        steps[1]["branches"][0]["to"] = "S3"
        steps[-1]["next"] = ["S_ERR"]
        self.assertIn("FLOW-NO-EXIT", self.codes(self.order))
        steps[-1].update(kind="handoff", owner="客服主管", next=[])
        self.assertFalse(self.codes(self.order))

    def test_content(self):
        for field in ("role", "steps", "postconditions"):
            doc = copy.deepcopy(self.order)
            del doc["use_cases"][0][field]
            self.assertIn("UC-CONTENT", self.codes(doc))
        for field in ("scenario", "handling", "error_code", "user_message"):
            doc = copy.deepcopy(self.order)
            doc["use_cases"][0]["exceptions"][0][field] = " "
            self.assertIn("UC-EXC-02", self.codes(doc))

    def test_scope(self):
        meta = self.order["meta"]
        meta["excluded_standard_modules"] = ["order-detail"]
        self.assertIn("SCOPE-CONFLICT", self.codes(self.order))
        meta["excluded_standard_modules"] = []
        meta["user_custom_features"] = ["自动退积分"]
        self.assertIn("REQ-MISSING", self.codes(self.order))
        meta["requirements"] = [{"id":"REQ-1", "title":"自动退积分", "source":"访谈", "confirmed_by":"PM", "uc_refs":["UC-X"]}]
        self.assertIn("REQ-REF", self.codes(self.order))
        meta["requirements"][0]["uc_refs"] = ["UC-001"]
        self.assertFalse(self.codes(self.order))
        before = copy.deepcopy(self.order)
        meta["requirements"][0]["uc_refs"] = ["UC-002"]
        impact = base.diff_specs(before, self.order)["blast_radius"]
        self.assertTrue({"UC-001","UC-002"} <= set(impact["affected_use_cases"]))

    def test_algorithm(self):
        changed = copy.deepcopy(self.order)
        changed["algorithms"][0]["formula"] = "修改累计扣回口径"
        impact = base.diff_specs(self.order, changed)["blast_radius"]
        self.assertIn("UC-001", impact["affected_use_cases"])
        self.assertIn("order-detail#btn-refund-submit", impact["affected_ui_targets"])
        del changed["algorithms"][0]["uc_refs"]
        self.assertIn("ALG-001", base.diff_specs(self.order, changed)["blast_radius"]["unmapped_algorithms"])

    def test_linked_p1(self):
        self.order["meta"]["requirements"][0]["uc_refs"].append("UC-004")
        self.assertFalse(self.codes(self.order))
        (self.qa / "Demo验收报告.md").write_text("交接结论：待确认")
        qa = base.json.loads(self.cli(base.HANDOFF, self.spec, "--template", "demo"))
        self.assertIn("UC-004", [r["uc_id"] for r in qa["cases"]])

    def test_evidence(self):
        for path in (base.ORDER, base.AI):
            doc = base.loads_yaml(path.read_text())
            self.assertFalse(self.codes(doc))
            for case in compile_test_cases(doc)["cases"]:
                if case["priority"] == "P0":
                    self.assertTrue(case["requirement_ids"])
                    if case["type"].startswith("exception"):
                        self.assertTrue(case["error_code"] and case["user_message"])
        # 复用退款项目的完整交接流程，避免沿用上一次校验的 AI 规格。
        self.spec.write_bytes(base.ORDER.read_bytes())
        base.Workflow.test_strict(self)
        text = next((self.ho / "history").glob("*.md")).read_text()
        for word in ("REQ-001", "TC-UC-001-HAPPY", "order-detail#btn-refund-submit", "result.txt"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
