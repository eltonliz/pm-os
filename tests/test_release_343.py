"""3.4.3 工作流反例。只操作临时工作区，使用实际 CLI。"""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
PRD = SKILLS / "pm-prd"
sys.path[:0] = [str(PRD / "scripts"), str(SKILLS / "pm-change/scripts")]
from yaml_lite import dumps_yaml, loads_yaml
from spec_lint import lint_spec
from spec_diff import diff_specs
from baseline_extract import extract_baseline
from change_scope_guard import create_snapshot

ORDER = PRD / "assets/example-order-refund-points.spec.yaml"
AI = PRD / "assets/example-ai-enterprise-rag-agent.spec.yaml"
HANDOFF = SKILLS / "pm-handoff/scripts/build_handoff.py"
GUARD = SKILLS / "pm-change/scripts/change_scope_guard.py"


def simulate_outcomes(data):
    """Synthetic observations for CLI fixtures only. Never read a real project."""
    for row in data["cases"]:
        if "outcome" not in row:
            continue
        from outcome_checks import STRATEGIES
        rule = row["outcome_rule"]
        mode = rule["mode"]
        deltas = row["outcome_rule"].get("deltas", {"value": 1})
        before = {k: 100 for k in deltas}
        after = {k: 100 + v for k, v in deltas.items()}
        for k, value in rule.get("state", {}).items():
            before[k], after[k] = "initial", value
        if rule.get("effect") in ("blocked", "rollback") or rule.get("strategy") == "reject_all":
            after = dict(before)
        row["outcome"].update(level="prototype", source_id="sample", source_scope="A",
            target_id="A-1", target_scope="A", control_id="B-1",
            control_before={"value": 1}, control_after={"value": 1}, pages=["detail","history"],
            before=before, after=after, refresh=after, replay=after, trace_source="sample",
            trace_scope="A", trace_count=rule.get("traces",0), replay_count=rule.get("traces",0), actors=["a","b"],
            results=STRATEGIES[rule.get("strategy", "exclusive")], conflict_message="stale",
            response=rule.get("response","denied"), effect=rule.get("effect","blocked"))
    if "references" in data:
        data["references"] = [dict(uc_id=uid,source_id="sample", target_id="A-1", source={"scope":"A"}, target={"scope":"A"}) for uid in data["reference_plan"]]
    if "layout" in data:
        data["layout"] = [dict(r,left=20,right=100,clip_left=0,clip_right=r["width"],unobstructed=True) for r in data["layout_plan"]]


def fixture_log(data, row):
    item = {k: data[k] for k in ("source_spec_sha256", "prototype_sha256")}
    item.update({k: row.get(k) for k in ("case_id", "actual", "outcome")})
    return json.dumps(item, ensure_ascii=False)


def simulate_members(folder, data):
    """只为隔离测试写入模拟成员回传。"""
    inbox = folder / "receipts"
    inbox.mkdir(exist_ok=True)
    for name, item in data["members"].items():
        item.update(message_id=f"sample-{name}", summary="模拟独立评审结果", status="passed")
        (inbox / (name + ".json")).write_text(json.dumps(item))


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.docs = self.root / "docs"
        self.prd = self.docs / "02-prd"
        self.rt = self.docs / "03-redteam"
        self.qa = self.docs / "05-demo"
        self.ho = self.docs / "06-handoff"
        self.proto = self.root / "prototype"
        for folder in (self.prd, self.rt, self.qa, self.ho, self.proto):
            folder.mkdir(parents=True)
        self.spec = self.prd / "order.spec.yaml"
        shutil.copyfile(ORDER, self.spec)
        self.order = loads_yaml(ORDER.read_text())
        self.out = self.ho / "交接.md"

    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, code, (args, p.stdout, p.stderr))
        self.assertNotIn("Traceback", p.stderr)
        return p.stdout + p.stderr

    def test_parallel_and_stale(self):
        db = self.root / "schema.sql"
        db.write_text("CREATE TABLE old_customer (id INT PRIMARY KEY);")
        snap = create_snapshot(self.root)["id"]
        db.write_text("CREATE TABLE new_customer (id INT PRIMARY KEY);")
        extra = self.root / "parallel.md"
        extra.write_text("保留")
        create_snapshot(self.root, "parallel")
        self.assertIn("--snapshot", self.cli(GUARD, "verify", "--allow", "target.md", code=1))
        self.cli(GUARD, "verify", "--allow", "target.md", "--snapshot", snap,
                 "--auto-restore-stray", code=1)
        self.assertIn("new_customer", db.read_text())
        self.assertEqual(extra.read_text(), "保留")
        ids = [e["id"] for e in extract_baseline(self.root)["entities"]]
        self.assertEqual(ids, ["ENT_NEW_CUSTOMER"])
        self.cli(GUARD, "rollback", "--snapshot", snap, "--dry-run")
        self.cli(GUARD, "rollback", "--snapshot", snap, code=1)
        self.cli(GUARD, "rollback", "--snapshot", "latest", "--restore", "schema.sql", code=1)
        self.assertIn("new_customer", db.read_text())
        result = json.loads(self.cli(GUARD, "rollback", "--snapshot", snap, "--restore", "schema.sql"))
        self.assertIn("old_customer", db.read_text())
        self.assertEqual(extra.read_text(), "保留")
        backup = self.root / ".pm-os-snapshots" / result["backup"] / "files/schema.sql"
        self.assertIn("new_customer", backup.read_text())

    def test_risk(self):
        for key, value in (("role", "ROLE_CUSTOMER_SERVICE"), ("role_refs", ["ROLE_CUSTOMER_SERVICE"])):
            changed = copy.deepcopy(self.order)
            changed["use_cases"][0][key] = value
            self.assertTrue(diff_specs(self.order, changed)["blast_radius"]["requires_redteam_rereview"])
        changed = copy.deepcopy(self.order)
        changed["meta"]["tier"] = "quick"
        self.spec.write_text(dumps_yaml(changed))
        self.assertIn("TIER-RISK-01", [f["code"] for f in lint_spec(self.spec).findings])
        changed["meta"]["tier"] = "quik"
        self.spec.write_text(dumps_yaml(changed))
        self.assertIn(("META-TIER-01", "P0"), [(f["code"], f["severity"]) for f in lint_spec(self.spec).findings])
        ai = loads_yaml(AI.read_text())
        ai["ai_spec"]["agent_tools"][1]["require_human_confirm"] = False
        other = copy.deepcopy(ai)
        other["meta"]["waived_assertions"] = [{"id": "DOM-AI-04", "reason": "临时"}]
        self.assertEqual(diff_specs(ai, other)["change_level"], "HEAVY")
        self.spec.write_text(dumps_yaml(other))
        self.assertGreater(lint_spec(self.spec).p0_count, 0)

        waiver = other["meta"]["waived_assertions"][0]
        waiver.update(scope="本期", compensation="人工", owner="测试", approval="TEST-2", expires_on="2099-12-31")
        self.spec.write_text(dumps_yaml(other))
        self.assertIn("WAIVER-02", [f["code"] for f in lint_spec(self.spec).findings])
        waiver.update(id="CLOSURE-01", expires_on="2000-01-01")
        self.spec.write_text(dumps_yaml(other))
        self.assertIn("WAIVER-01", [f["code"] for f in lint_spec(self.spec).findings])

    def test_quick(self):
        card = self.prd / "PRD-quick.md"
        args = [HANDOFF, "--quick-prd", card, "--strict", "-o", self.out]
        for text in ("# 库存扣减", "# 改列名", "# 发放积分\n风险范围：低风险",
                     "# 本期不改退款，但增加库存扣减\n风险范围：低风险"):
            card.write_text(text + "\n- [ ] 已检查")
            self.cli(*args, code=1)
        card.write_text("# 改列名\n风险范围：低风险\n预计人日：1\n本期不改退款。\n- [ ] 显示客户名称")
        html = self.ho / "PRD-quick.html"
        html.write_text("手工文件")
        self.cli(*args, code=1)
        self.assertEqual(html.read_text(), "手工文件")
        html.unlink()
        self.cli(*args)
        self.assertIn("客户名称", (self.ho / "PRD-quick.html").read_text())
        card.write_text("# 改按钮文案\n风险范围：低风险\n预计人日：1\n- [ ] 显示保存按钮")
        self.cli(*args)
        self.assertIn("保存按钮", (self.ho / "PRD-quick.html").read_text())

    def test_strict(self):
        index = self.proto / "index.html"
        shell = (SKILLS / "pm-prototype/assets/html-starter/prototype-shell.html").read_text()
        buttons = "".join(f'<button data-uc="{u["id"]}">操作</button>' for u in self.order["use_cases"])
        index.write_text(shell.replace("</body>", buttons + "</body>"))
        md, html = self.prd / "PRD-order.md", self.ho / "PRD-order.html"
        self.cli(PRD / "scripts/spec_to_prd.py", self.spec, "-o", md, "--html", html,
                 "--openapi-out", self.ho / "openapi.yaml", "--inject-html", index,
                 "--tests-out", self.rt / "test-cases.json")
        args = [HANDOFF, self.spec, "--strict", "-o", self.out]
        red, demo = self.rt / "红队评审报告-v1.0.md", self.qa / "Demo验收报告-v1.0.md"
        red.write_text("P0 未解决")
        demo.write_text("UC-001 验收失败")
        self.cli(*args, code=1)
        self.assertFalse(self.out.exists())
        red.write_text("交接结论：通过\n本轮复评完成，无遗留问题")
        demo.write_text("交接结论：通过\n验收通过，详情见截图")
        proof = self.qa / "result.txt"
        rt = json.loads(self.cli(HANDOFF, self.spec, "--template", "redteam"))
        qa = json.loads(self.cli(HANDOFF, self.spec, "--template", "demo"))
        simulate_members(self.rt, rt)
        simulate_members(self.qa, qa)
        simulate_outcomes(qa)
        rt.update(status="passed", open_p0=0, report=red.name)
        qa.update(status="passed", open_p0=0, report=demo.name, ux_status="passed")
        for case in qa["cases"]:
            if case != qa["cases"][0]:
                proof = self.qa / (case["case_id"] + ".txt")
            case.update(status="passed", method="browser", evidence=proof.name, actual="状态已更新")
            proof.write_text(fixture_log(qa, case))
        def save():
            (self.rt / "review.json").write_text(json.dumps(rt))
            (self.qa / "acceptance.json").write_text(json.dumps(qa))
        save()
        diagram = next((self.prd / "diagrams").glob("*.svg"))
        (self.ho / "PRD-copy.md").write_text(f"![图](diagrams/{diagram.name})")
        self.cli(*args)
        self.assertTrue((self.ho / "diagrams" / diagram.name).is_file())
        good = self.out.read_bytes()
        for obj, key, bad in [(rt, "open_p0", 1), (rt, "open_p0", False), (rt, "status", "failed"),
                              (qa, "source_spec_sha256", "old"), (qa, "ux_status", "pending"),
                              (qa, "cases", qa["cases"][:-1]), (qa["cases"][0], "status", "skipped"),
                              (qa["cases"][0], "evidence", "missing.png")]:
            old, obj[key] = obj[key], bad
            save()
            error = self.cli(*args, code=1)
            if bad == "skipped":
                self.assertIn(obj["uc_id"], error)
                self.assertIn("必测分支验收 24/25", error)
            obj[key] = old
        save()
        current = index.read_text()
        index.write_text(current.replace(buttons, ""))
        self.assertIn("PROTO-COV-01", self.cli(*args, code=1))
        index.write_text(current)
        for target, text in [(html, "<h1>其他项目</h1>"), (index, index.read_text() + "变更"),
                             (self.rt / "test-cases.json", "{}"), (self.qa / "acceptance.json", "{")]:
            old = target.read_bytes()
            target.write_text(text)
            self.cli(*args, code=1)
            target.write_bytes(old)
        demo.write_text("交接结论：未通过")
        qa["report_sha256"] = hashlib.sha256(demo.read_bytes()).hexdigest()
        save()
        self.cli(*args, code=1)
        demo.write_text("交接结论：通过\n验收通过，详情见截图")
        qa["report_sha256"] = hashlib.sha256(demo.read_bytes()).hexdigest()
        save()
        self.cli(*args)
        md.unlink()
        self.cli(*args, code=1)
        self.assertFalse(self.out.exists())
        self.assertIn(good, [f.read_bytes() for f in (self.ho / "history").glob("*.md")])

    def test_points(self):
        for src in (ORDER, PRD / "assets/spec-schema.yaml"):
            doc = loads_yaml(src.read_text())
            rule = next(b for b in doc["business_rules"] if b["id"] == "BR-002")
            self.assertNotIn("ceil(", rule["formula_or_constraint"])
            self.assertEqual(rule["algorithm_ref"], doc["algorithms"][0]["id"])
            text = doc["algorithms"][0]["formula"]
            self.assertIn("max(0, min(原发放积分, ceil(原发放积分 × 累计成功退款计分金额分 / 原计分金额分)) - 已扣回积分)", text)
        def deductions(parts):
            refunded = taken = 0
            result = []
            for part in parts:
                refunded += part
                delta = max(0, min(2, (2 * refunded + 199) // 200) - taken)
                result.append(delta)
                taken += delta
            return result
        self.assertEqual(deductions([40, 40, 40]), [1, 0, 1])
        self.assertEqual(sum(deductions([120])), sum(deductions([40, 40, 40])))
        self.assertEqual(sum(deductions([1] * 200)), 2)


if __name__ == "__main__":
    unittest.main()
