"""Temporary business evidence fixtures only. Never writes user projects."""
import json
import unittest

import test_release_343 as base
import test_release_360 as prior
from outcome_checks import errors, policy, reference_errors, layout_errors, validate_contract
from spec_to_prd import compile_test_cases


class Outcomes(unittest.TestCase):
    setUp = base.Workflow.setUp
    cli = base.Workflow.cli
    prepare = prior.Delivery.prepare
    build = prior.Delivery.build

    def test_effects(self):
        uc = dict(id="UC-1", title="退款并扣回积分", effect_deltas={"points":-30, "cash":300, "held":0})
        case = compile_test_cases({"use_cases":[uc]})["cases"][0]
        case["outcome"] = {}
        base.simulate_outcomes({"cases":[case]})
        rule, obs = case["outcome_rule"], case["outcome"]
        self.assertFalse(errors(rule,obs))
        for bad in [dict(level="simulated"),dict(level="integration_pending"),dict(target_scope="B"),
                    dict(trace_source="other"),dict(replay_count=2),dict(control_after={"value":0}),
                    dict(refresh=obs["before"]),dict(replay={}),dict(pages=["one","one"])]:
            self.assertTrue(errors(rule,dict(obs,**bad)),bad)
        for wrong in (True, 80, 70.0, "70"):
            state = dict(obs["after"],points=wrong)
            self.assertTrue(errors(rule,dict(obs,after=state,refresh=state,replay=state)))
        for d in ({}, {"fee":True}, {"points":0}, {"qty":"-1"}, []):
            with self.assertRaises(ValueError):
                validate_contract(dict(uc,effect_deltas=d))

    def test_routes(self):
        happy = {"type":"happy_path"}
        self.assertIsNone(policy({"title":"查询付款记录"}, happy))
        self.assertIsNone(policy({"title":"保存个人备注"},happy))
        for title in ("发放会员权益","扣减配额","发放优惠券","redeem credits"):
            self.assertTrue(policy({"title":title},happy)["numeric"])
        self.assertEqual(policy({},{"type":"exception:concurrency"})["mode"],"race")
        self.assertEqual(policy({"high_risk":True},{"type":"exception:data"})["mode"],"branch")

    def test_shared_log_rejects_text_only_and_tampering(self):
        work,args,record,data = self.prepare(base.ORDER)
        case = data["cases"][0]
        log = record.parent / case["evidence"]
        original = log.read_text()
        for bad in (case["case_id"]+" "+case["actual"], original+"\n"+original,
                    json.dumps(dict(json.loads(original),prototype_sha256="old"))):
            log.write_text(bad)
            self.assertIn("JSON 行日志",self.cli(*args,code=1))
        log.write_text(original)
        race = next(c for c in data["cases"] if c.get("outcome_rule",{}).get("mode")=="race")
        race["outcome"]["results"]=["applied","applied"]
        race["outcome"]["refresh"]=race["outcome"]["before"]
        record.write_text(json.dumps(data))
        result=self.cli(*args,code=1)
        self.assertIn("刷新后结果丢失",result)
        self.assertIn("后续冲突",result)
        self.assertFalse((record.parent/"evidence.lock.json").exists())

    def test_audit_is_read_only(self):
        work,args,record,data = self.prepare(base.ORDER)
        cmd = args[:-1] + ["--audit-demo"]
        self.assertTrue(json.loads(self.cli(*cmd))["passed"])
        data["cases"][0].pop("outcome")
        record.write_text(json.dumps(data))
        before = record.read_bytes()
        self.assertIn("缺少原型实测",self.cli(*cmd,code=1))
        self.assertEqual(before,record.read_bytes())
        self.assertFalse(record.with_name("evidence.lock.json").exists())
        self.assertFalse((work/"docs/06-handoff/研发交接说明.md").exists())

    def test_seed_and_viewport(self):
        edge=dict(source_id="refund",target_id="payment",source={"tenant":"A"},target={"tenant":"A"},
                  requires="paid",actual="paid")
        self.assertFalse(reference_errors([edge]))
        self.assertTrue(reference_errors([dict(edge,actual="pending")]))
        self.assertTrue(reference_errors([dict(edge,target={"tenant":"B"})]))
        rows=[dict(width=w,left=20,right=140,clip_left=10,clip_right=150,unobstructed=True) for w in (1280,1440)]
        self.assertFalse(layout_errors(rows))
        for bad in [dict(clip_right=120),dict(unobstructed=False),dict(left=-1)]:
            self.assertTrue(layout_errors([rows[1],dict(rows[0],**bad)]))


if __name__ == "__main__":
    unittest.main()
