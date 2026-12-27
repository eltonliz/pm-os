"""3.8.0 增补回归。交接记录由临时夹具构造，不作为项目验收证据。"""
import copy
import json
import unittest

import test_release_343 as base
import test_release_360 as prior
from route_task import route
from spec_to_prd import compile_test_cases

class Audit(unittest.TestCase):
    setUp = base.Workflow.setUp
    cli = base.Workflow.cli
    build = prior.Delivery.build
    prepare = prior.Delivery.prepare

    def test_single_evidence(self):
        work, args, record, qa = self.prepare(base.ORDER)
        args += ["--mode", "single-agent"]
        out = work / "docs/06-handoff/研发交接说明.md"
        for folder in (work / "docs/03-redteam", record.parent):
            for path in (folder / "receipts").glob("*.json"):
                path.unlink()
        record.unlink()
        self.cli(*args, code=1)
        self.assertFalse(out.exists())
        for key, value in (("status","pending"),("open_p0",1),("ux_status","failed")):
            record.write_text(json.dumps(dict(qa, **{key:value})))
            self.cli(*args, code=1)
        for status in ("failed", "pending", "skipped"):
            broken = copy.deepcopy(qa)
            broken["cases"][0]["status"] = status
            record.write_text(json.dumps(broken))
            self.cli(*args, code=1)
            self.assertFalse(out.exists())
        record.write_text(json.dumps(qa))
        first = qa["cases"][0]
        proof = record.parent / first["evidence"]
        saved = proof.read_bytes()
        for text in ("通过", first["case_id"], first["actual"]):
            proof.write_text(text)
            self.cli(*args, code=1)
            self.assertFalse(out.exists())
        proof.write_bytes(saved)
        self.cli(*args)
        self.assertIn("本轮实测", out.read_text())
        self.assertIn("done", self.cli(*args[:-3], "--resume", "--mode", "single-agent"))
        (record.parent / qa["cases"][0]["evidence"]).write_text("变更证据")
        self.cli(*args, code=1)
        self.assertFalse(out.exists())

    def test_risk(self):
        for task in ("只改提示文案，同时允许财务跳过审批","将华东销售可见客户从本人扩大到全公司",
                     "售后完成后自动冲回推广员佣金，支持部分退货","仓库放行负数出库","允许全员导出客户手机号"):
            self.assertEqual(route(task, 2)[0],"Standard",task)
        self.assertEqual(route("只改支付按钮文案为「立即付款」",1)[0],"Quick")
        self.assertEqual(route("评审这份PRD，看有没有问题，并修复所有问题",2)[0],"Standard")
        self.spec.write_text(base.ORDER.read_text().replace('tier: "deep"', 'tier: "lite"'))
        self.assertIn("TIER-RISK-01",{x["code"] for x in base.lint_spec(self.spec).findings})

    def test_refund_rounding(self):
        self.spec.write_text(base.ORDER.read_text().replace("ceil(", "floor("))
        self.assertIn("RULE-CALC",{x["code"] for x in base.lint_spec(self.spec).findings})

    def test_business_rejections(self):
        doc = base.loads_yaml(base.ORDER.read_text())
        for path, value, code in [
            (("algorithms",0,"allocation","examples",0,"expected"),[0,0,1],"RULE-CALC"),
            (("business_rules",1,"algorithm_ref"),"ALG-MISSING","RULE-CALC"),
            (("use_cases",3,"exceptions"),[],"RULE-COVERAGE"),
            (("use_cases",0,"browser_checks"),[dict(id="NO",name="缺少结果",steps=[["click","#pay"]])],"WEB-CASE"),
            (("meta","require_permission_matrix"),True,"RULE-PERMISSION"),
        ]:
            changed = copy.deepcopy(doc)
            row = changed
            for key in path[:-1]:
                row = row[key]
            row[path[-1]] = value
            self.spec.write_text(base.dumps_yaml(changed))
            self.assertIn(code,{x["code"] for x in base.lint_spec(self.spec).findings},path)

    def test_stock_change(self):
        doc = {"meta":{"id":"SPEC-WMS","title":"库存出库","tier":"standard"},"roles":[{"id":"ROLE_STORE"},{"id":"ROLE_GUEST"}],
               "page_ledger":[{"pages":[{"id":"warehouse","uc_refs":["UC-W"]}]}],
               "action_permission_matrix":[{"page":"warehouse","state":"待出库","action":"出库",
                 "allowed_roles":["ROLE_STORE"],"denied_roles":["ROLE_GUEST"]}],
               "use_cases":[{"id":"UC-W","role":"ROLE_STORE","ui_target":"warehouse#out","priority":"P1",
                             "title":"出库","exceptions":[{"category":"permission","scenario":"无权出库"}]}]}
        target = copy.deepcopy(doc)
        target["action_permission_matrix"][0]["allowed_roles"].append("ROLE_GUEST")
        diff=base.diff_specs(doc,target)
        self.assertTrue(diff["blast_radius"]["requires_redteam_rereview"])
        self.assertIn("UC-W",diff["blast_radius"]["affected_use_cases"])
        for key,value in [("pages","warehouse"),("roles","ROLE_GUEST"),("tests","TC-UC-W-HAPPY")]:
            self.assertIn(value,diff["impact"][key])
        self.assertNotEqual(compile_test_cases(doc)["cases"],compile_test_cases(target)["cases"])
        self.spec.write_text(base.dumps_yaml(target))
        self.assertIn("RULE-PERMISSION",{x["code"] for x in base.lint_spec(self.spec).findings})

    def test_real_world_lite_quick_closure_desktop_svg_and_hooks(self):
        import importlib.util
        import tempfile
        from pathlib import Path

        # 1. 真实 2 人日 Lite Spec（含 SPEC-TODO-001、data_scope 键名、校验文案与 1 类异常）不得触发误杀 P0
        lite = {
            "meta": {"id": "SPEC-TODO-001", "title": "个人待办增加标签筛选", "version": "v1.0", "tier": "lite", "estimated_days": 2},
            "roles": [{"id": "ROLE_USER", "name": "普通用户", "data_scope": "仅本人待办"}],
            "entities": [{"id": "ENT_TODO", "name": "待办事项", "fields": [{"name": "todo_id", "type": "string", "required": True}, {"name": "tag", "type": "string"}]}],
            "business_rules": [{"id": "BR-001", "title": "标签校验", "formula_or_constraint": "单次最多选 5 个标签"}],
            "use_cases": [{
                "id": "UC-001", "priority": "P0", "role": "ROLE_USER", "title": "按标签筛选待办", "ui_target": "notes#filter",
                "steps": ["选择标签"], "postconditions": ["列表仅展示匹配标签的待办"],
                "exceptions": [{"category": "boundary", "error_code": "ERR_TAG_MAX", "scenario": "超过 5 个标签", "user_message": "最多选择 5 个标签", "handling": "拦截勾选"}],
            }],
        }
        self.spec.write_text(base.dumps_yaml(lite))
        rep = base.lint_spec(self.spec)
        self.assertEqual(rep.p0_count, 0, rep.findings)

        # 2. 自然语言样式微调路由到 Quick；Quick 卡同一否定分句含多个风险词不误杀
        self.assertEqual(route("帮我把登录按钮从蓝色改成绿色", 0.5)[0], "Quick")
        card = self.prd / "PRD-quick-natural.md"
        card.write_text("# 首页 · 修改登录按钮文案\n预计人日：0.5\n风险范围：低风险\n- 不涉及任何权限、金额或接口变更\n- [ ] 按钮文案改为「登录 / 注册」\n")
        self.cli(base.HANDOFF, "--quick-prd", card, "-o", self.out, "--strict")

        # 3. CLOSURE-03 自然语言复合实体名简称与 entity_refs 均不误杀
        meet = {
            "meta": {"id": "SPEC-MEET-001", "title": "内部会议室预约系统", "version": "v1.0", "tier": "standard", "domains": ["oa_hrm"]},
            "roles": [{"id": "ROLE_EMP", "name": "员工", "data_scope": "本人预约"}],
            "entities": [{"id": "ENT_BOOKING", "name": "会议室预约单", "fields": [{"name": "booking_id", "type": "string", "required": True}]}],
            "business_rules": [{"id": "BR-001", "title": "时段冲突校验", "formula_or_constraint": "同一时段不可重复预约"}],
            "page_ledger": [{"l1": "行政", "l2": "会议室", "pages": [{"id": "rooms", "name": "会议室预约", "priority": "P0", "uc_refs": ["UC-001"]}]}],
            "business_flows": [{"id": "FLOW-001", "name": "预约流程", "steps": [
                {"id": "S1", "label": "发起预约", "kind": "start", "page": "rooms", "next": ["S2"]},
                {"id": "S2", "label": "校验冲突", "kind": "decision", "page": "rooms", "branches": [{"condition": "冲突", "to": "S_ERR"}, {"condition": "空闲", "to": "S_END"}]},
                {"id": "S_ERR", "label": "提示冲突", "kind": "exception", "page": "rooms"},
                {"id": "S_END", "label": "预约完成", "kind": "end", "page": "rooms"},
            ]}],
            "use_cases": [{
                "id": "UC-001", "priority": "P0", "role": "ROLE_EMP", "title": "预约会议室并查看排期", "ui_target": "rooms#btn-book",
                "steps": ["选择会议室与时间段并提交"], "postconditions": ["生成预约单并可在列表中查看"],
                "exceptions": [
                    {"category": "concurrency", "error_code": "E1", "scenario": "抢订冲突", "user_message": "已被占用", "handling": "返回409"},
                    {"category": "data", "error_code": "E2", "scenario": "时间非法", "user_message": "结束时间须晚于开始时间", "handling": "返回400"},
                    {"category": "permission", "error_code": "E3", "scenario": "访客预约", "user_message": "仅内部员工可用", "handling": "返回403"},
                ],
            }],
        }
        self.spec.write_text(base.dumps_yaml(meet))
        meet_rep = base.lint_spec(self.spec)
        self.assertEqual(meet_rep.p0_count, 0, meet_rep.findings)

        # 4. B 端桌面壳 prototype-shell.html 编译后真实内联 >= 7 张 SVG
        root = self.build(base.ORDER)
        desktop_index = root / "prototype/index.html"
        desktop_index.write_bytes((base.SKILLS / "pm-prototype/assets/html-starter/prototype-shell.html").read_bytes())
        self.build(base.ORDER)
        self.assertGreaterEqual(desktop_index.read_bytes().count(b"data:image/svg+xml;base64,PHN2Zy"), 7)

        # 5. Antigravity hooks.json 跨平台相对路径 + Stop/SessionStart 分流 + prd_guard 轮内节流
        hooks_cfg = json.loads((base.ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertNotIn("${PLUGIN_ROOT}", json.dumps(hooks_cfg))
        self.assertIn("Stop", hooks_cfg["pm-os-memory-sync"])
        self.assertIn("SessionStart", hooks_cfg["pm-os-update-check"])
        spec_mod = importlib.util.spec_from_file_location("prd_guard_381", base.ROOT / "hooks/prd_guard.py")
        pg = importlib.util.module_from_spec(spec_mod)
        spec_mod.loader.exec_module(pg)
        self.assertEqual(pg.handle_antigravity({"hookEventName": "PreInvocation", "invocationNum": 2, "cwd": str(self.root)}), {})

        # 6. 统一 QA 日志可被同批多分支共享（按 case_id + actual 逐条核验），不同 UC 不可复用同一张截图
        work, args, record, qa = self.prepare(base.ORDER)
        demo_dir = record.parent
        log_lines = [f"{c['case_id']} | {c['actual']}" for c in qa["cases"]]
        (demo_dir / "qa-unified.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        for c in qa["cases"]:
            c["evidence"] = "qa-unified.log"
        record.write_text(json.dumps(qa), encoding="utf-8")
        self.cli(*args)
        # 不同 UC 共用同一张 PNG 仍被拒绝
        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        (demo_dir / "shared.png").write_bytes(png_bytes)
        ucs = []
        for c in qa["cases"]:
            if c["uc_id"] not in ucs:
                ucs.append(c["uc_id"])
            if len(ucs) <= 2 and c["uc_id"] in ucs:
                c["evidence"] = "shared.png"
        if len(ucs) >= 2:
            record.write_text(json.dumps(qa), encoding="utf-8")
            self.cli(*args, code=1)

if __name__ == "__main__":
    unittest.main()
