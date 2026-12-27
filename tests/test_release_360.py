"""3.6 交替编译与逐分支验收，仅操作临时项目。"""
import json
import unittest

import test_release_343 as base

COMPILER = base.PRD / "scripts/spec_to_prd.py"


class Delivery(unittest.TestCase):
    setUp = base.Workflow.setUp
    cli = base.Workflow.cli

    def build(self, spec):
        self.cli(COMPILER, spec, "--workspace", self.root)
        meta = base.loads_yaml(spec.read_text())["meta"]
        return self.root / "pm-os-features" / meta["id"] / meta["version"]

    def prepare(self, spec):
        work = self.build(spec)
        doc = base.loads_yaml(spec.read_text())
        shell = (base.SKILLS / "pm-prototype/assets/html-starter/prototype-shell.html").read_text()
        buttons = "".join(f'<button data-uc="{u["id"]}">操作</button>' for u in doc["use_cases"])
        (work / "prototype/index.html").write_text(shell.replace("</body>", buttons + "</body>"))
        self.build(spec)
        for folder, name in [("03-redteam", "红队评审报告"), ("05-demo", "Demo验收报告")]:
            (work / "docs" / folder / (name + ".md")).write_text("交接结论：通过")
        args = [base.HANDOFF, spec, "--workspace", self.root]
        red = json.loads(self.cli(*args, "--template", "redteam"))
        base.simulate_members(work / "docs/03-redteam", red)
        red.update(status="passed", open_p0=0)
        (work / "docs/03-redteam/review.json").write_text(json.dumps(red))
        qa = json.loads(self.cli(*args, "--template", "demo"))
        base.simulate_members(work / "docs/05-demo", qa)
        base.simulate_outcomes(qa)
        qa.update(status="passed", ux_status="passed", open_p0=0)
        demo = work / "docs/05-demo"
        for row in qa["cases"]:
            row.update(status="passed", actual="模拟浏览器检查结果", evidence=row["case_id"] + ".txt")
            (demo / row["evidence"]).write_text(base.fixture_log(qa, row))
        record = demo / "acceptance.json"
        record.write_text(json.dumps(qa))
        return work, args + ["--strict"], record, qa

    def test_workspace(self):
        a, check_a, _, qa = self.prepare(base.ORDER)
        self.assertEqual(len(qa["cases"]), 25)
        self.cli(*check_a)
        def files(root):
            return {p.relative_to(root):p.read_bytes() for p in root.rglob("*") if p.is_file()}
        saved = files(a)
        b, check_b, _, qa = self.prepare(base.AI)
        self.assertEqual(len(qa["cases"]), 17)
        self.cli(*check_b)
        self.assertEqual(saved, files(a))
        other = files(b)
        self.build(base.ORDER)
        self.cli(*check_a)
        self.assertEqual(other, files(b))
        self.assertFalse((self.ho / "openapi.yaml").exists())
        self.assertGreaterEqual(len(list((a / "docs/02-prd/diagrams").glob("*.svg"))), 7)
        self.assertIn("TC-UC-001-EXC-01.txt", (a / "docs/06-handoff/研发交接说明.md").read_text())

    def test_branch(self):
        work, args, record, qa = self.prepare(base.ORDER)
        row = qa["cases"][1]
        self.assertEqual(row["case_id"], "TC-UC-001-EXC-01")
        self.assertIn("请输入", row["user_message"])
        for key, bad in [("status","skipped"), ("actual"," "), ("expected","改写预期"),
                         ("uc_id","UC-002"), ("evidence","../bad.txt"), ("method","mock"), ("evidence",qa["cases"][0]["evidence"])]:
            old, row[key] = row[key], bad
            record.write_text(json.dumps(qa))
            self.assertIn(row["case_id"], self.cli(*args, code=1))
            row[key] = old
        for cases in (qa["cases"][:1] + qa["cases"][2:], qa["cases"] + [row],
                      [{"uc_id": "UC-001", "status":"passed"}]):
            record.write_text(json.dumps(dict(qa, cases=cases)))
            self.cli(*args, code=1)
        self.assertFalse((work / "docs/06-handoff/研发交接说明.md").exists())
        record.write_text(json.dumps(qa))
        self.cli(*args)

    def test_baseline(self):
        a = self.build(base.ORDER)
        self.build(base.AI)
        tool = base.SKILLS / "pm-change/scripts/baseline_extract.py"
        output = self.root / "baseline.spec.yaml"
        self.cli(tool, self.root, "-o", output, code=1)
        self.assertFalse(output.exists())
        self.cli(tool, a, "-o", output)
        roles = {r["id"] for r in base.loads_yaml(output.read_text())["roles"]}
        self.assertIn("ROLE_BUYER", roles)
        self.assertNotIn("ROLE_STAFF", roles)
        (a / "docs/02-prd/other.spec.yaml").write_bytes(base.AI.read_bytes())
        self.cli(tool, a, "-o", output, code=1)

    def test_redirect(self):
        root = self.build(base.ORDER)
        oa = root / "docs/06-handoff/openapi.yaml"
        oa.unlink()
        other = self.root / "other.yaml"
        other.write_text("保留")
        oa.symlink_to(other)
        self.cli(COMPILER, base.ORDER, "--workspace", self.root, code=2)
        self.assertEqual(other.read_text(), "保留")

    def test_versions(self):
        a = self.build(base.ORDER)
        self.order["meta"]["version"] = "v2.0"
        self.spec.write_text(base.dumps_yaml(self.order))
        self.assertNotEqual(a, self.build(self.spec))
        self.order["meta"]["version"] = "../oops"
        self.spec.write_text(base.dumps_yaml(self.order))
        self.cli(COMPILER, self.spec, "--workspace", self.root, code=2)
        self.cli(COMPILER, base.ORDER, "--workspace", self.root, "-o", self.out, code=2)
        self.assertFalse(self.out.exists())

    def test_shared_legacy_directory(self):
        self.cli(COMPILER, base.ORDER, "-o", self.prd / "PRD-a.md")
        self.cli(COMPILER, base.AI, "-o", self.prd / "PRD-b.md", code=1)
        self.assertFalse((self.prd / "PRD-b.md").exists())


if __name__ == "__main__":
    unittest.main()
