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

    def test_original_false_passes_cannot_finalize(self):
        work, args, record, qa = self.prepare(base.ORDER)
        for i, update, message in [
            (0, dict(before={"refunded_fen":0,"points":100},after={"refunded_fen":-300,"points":130},
                     trace_count=2,replay_count=2), "变化量与规格不符"),
            (1, dict(effect="compensated",response="已成功退款",before={"paid":100},after={"paid":-50}), "异常处理方式"),
            (2, dict(before={"refunded_fen":0,"points":100},after={"refunded_fen":3000,"points":40}), "points 变化量"),
        ]:
            with self.subTest(message=message):
                data = json.loads(json.dumps(qa))
                row = data["cases"][i]
                row["outcome"].update(update, refresh=update["after"], replay=update["after"])
                log = record.parent / row["evidence"]
                log.write_text(base.fixture_log(data,row))
                record.write_text(json.dumps(data))
                self.assertIn(message,self.cli(*args,code=1))
                self.assertFalse((work/"docs/06-handoff/研发交接说明.md").exists())
                self.assertFalse(record.with_name("evidence.lock.json").exists())
                log.write_text(base.fixture_log(qa,qa["cases"][i]))
        record.write_text(json.dumps(qa))
        self.cli(*args)

    def test_structured_risk_and_changes(self):
        from route_task import route
        from copy import deepcopy
        self.assertEqual(route("请对最新版的工作流进行挑刺")[0],"Review")
        for title in ("新增会员权益发放","修改会员等级折扣"):
            self.assertEqual(route(title,1)[0],"Standard")
        a = dict(id="UC-1",title="发起退款",steps=["选择订单，提交原路退款"],postconditions=["退款完成"])
        b = dict(a,title="查询订单后发起退款")
        happy = dict(type="happy_path")
        self.assertEqual(policy(a,happy),policy(b,happy))
        self.assertTrue(policy(b,happy)["numeric"])
        self.assertTrue(policy({"title":"查看并发放优惠券"},happy)["numeric"])
        for key,v in (("effect_deltas",{"points":30}),("high_risk",False),("browser_checks",[])):
            old = deepcopy(self.order)
            old["use_cases"][0].update(high_risk=True,browser_checks=[{"id":"A"}])
            new = deepcopy(old)
            new["use_cases"][0][key]=v
            diff = base.diff_specs(old,new)
            self.assertEqual(diff["change_level"],"HEAVY")
            self.assertTrue(diff["blast_radius"]["requires_redteam_rereview"])

    def test_strategy_matrix(self):
        from outcome_checks import STRATEGIES
        for strategy, results in STRATEGIES.items():
            with self.subTest(strategy=strategy):
                branch = dict(race_strategy=strategy)
                if strategy in ("merge","parallel"):
                    branch.update(effect_deltas={"units":-2})
                rule=policy(dict(operation="quantity",effect_deltas={"units":-1}),
                            dict(type="exception:concurrency"),branch)
                before={"units":10}
                after={"units":10 if strategy=="reject_all" else 10+rule["deltas"]["units"]}
                obs=dict(level="prototype",source_id="X",target_id="X",control_id="Y",
                         source_scope="aa",target_scope="aa",trace_source="X",trace_scope="aa",
                         trace_count=rule.get("traces",0),before=before,after=after,refresh=after,
                         control_before=before,control_after=before,pages=["p","q"],actors=["A","B"],
                         results=results,conflict_message="重复")
                self.assertFalse(errors(rule,obs))
                self.assertTrue(errors(rule,dict(obs,results=["invalid","invalid"])))
                self.assertTrue(errors(rule,dict(obs,after={"units":1},refresh={"units":1})))

    def test_simple_write_and_missing_math(self):
        happy = dict(type="happy_path")
        rule = policy({"operation":"config"},happy)
        obs = dict(level="prototype",target_id="setting",pages=["settings"],
                   before={"quota":1},after={"quota":2},refresh={"quota":2})
        self.assertFalse(errors(rule,obs))
        qty = policy({"operation":"quantity"},happy)
        self.assertIn("effect_deltas",str(errors(qty,obs)))
        validate_contract(dict(effect_deltas={"free":-1,"reserved":1},balance_groups=[["free","reserved"]]))
        with self.assertRaises(ValueError):
            validate_contract(dict(effect_deltas={"free":-1,"reserved":2},balance_groups=[["free","reserved"]]))

    def test_scope_and_layout_coverage(self):
        from outcome_checks import value_errors, layout_plan
        self.assertTrue(value_errors({"meta":{"tier":"deep"}}))
        self.assertFalse(value_errors({"meta":{"tier":"lite"}}))
        work,args,record,data = self.prepare(base.ORDER)
        self.assertTrue({375,390,1280,1440}.issubset({r["width"] for r in data["layout_plan"]}))
        data["layout"].pop()
        data["layout_plan"].pop()
        data["references"].pop()
        data["reference_plan"].pop()
        record.write_text(json.dumps(data))
        failed=self.cli(*args,code=1)
        self.assertIn("缺测",failed)
        self.assertIn("缺少关联样本",failed)
        self.assertTrue(layout_errors([dict(width=w,left=1,right=2,clip_left=0,clip_right=w,unobstructed=True)
                                       for w in (1280,1440)]))
        self.assertTrue(reference_errors([dict(source_id="p",target_id="q",source={"a":1},target={"a":1})]))

    def test_seed_and_viewport(self):
        edge=dict(uc_id="UC-1",source_id="refund",target_id="payment",source={"tenant":"A"},target={"tenant":"A"},
                  requires="paid",actual="paid")
        self.assertFalse(reference_errors([edge]))
        self.assertTrue(reference_errors([dict(edge,actual="pending")]))
        self.assertTrue(reference_errors([dict(edge,target={"tenant":"B"})]))
        rows=[dict(page="detail",action="submit",state="default",width=w,left=20,right=140,clip_left=10,clip_right=150,unobstructed=True) for w in (1280,1440)]
        self.assertFalse(layout_errors(rows))
        for bad in [dict(clip_right=120),dict(unobstructed=False),dict(left=-1)]:
            self.assertTrue(layout_errors([rows[1],dict(rows[0],**bad)]))


if __name__ == "__main__":
    unittest.main()
