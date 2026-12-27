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
        log_lines = [base.fixture_log(qa, c) for c in qa["cases"]]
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

    def test_qa_log_phantom_selector_blocked(self):
        work, args, record, qa = self.prepare(base.ORDER)
        demo_dir = record.parent
        # 制造一个不存在的 DOM ID 选择器
        log_lines = [json.dumps(dict(json.loads(base.fixture_log(qa, c)), selector="dashboard#btn-phantom-refresh"), ensure_ascii=False) for c in qa["cases"]]
        (demo_dir / "qa-phantom.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        for c in qa["cases"]:
            c["evidence"] = "qa-phantom.log"
        record.write_text(json.dumps(qa), encoding="utf-8")
        err = self.cli(*args, code=1)
        self.assertIn("原型中不存在的元素", err)
        self.assertIn("dashboard#btn-phantom-refresh", err)

        # 换为原型中真实存在的选择器后可通过（不改动原型文件，避免影响 ux-reviewer 指纹）
        log_lines_ok = [json.dumps(dict(json.loads(base.fixture_log(qa, c)), selector="dashboard#btn-toggle-prd"), ensure_ascii=False) for c in qa["cases"]]
        (demo_dir / "qa-real.log").write_text("\n".join(log_lines_ok) + "\n", encoding="utf-8")
        for c in qa["cases"]:
            c["evidence"] = "qa-real.log"
        record.write_text(json.dumps(qa), encoding="utf-8")
        self.cli(*args)

    def test_stack_threshold_and_route_pages(self):
        import subprocess, sys
        rt_script = base.ROOT / "skills/pm-prd/scripts/route_task.py"
        r4 = json.loads(subprocess.check_output([sys.executable, str(rt_script), "做个管理台", "--pages", "4"], text=True))
        self.assertEqual(r4["prototype_stack"], "html-singlefile")
        r12 = json.loads(subprocess.check_output([sys.executable, str(rt_script), "做个管理台", "--pages", "12"], text=True))
        self.assertEqual(r12["prototype_stack"], "react")

        def make_spec(page_count: int, allow_large: bool = False):
            meta = {"id": "SPEC-STK", "title": "栈分流", "tier": "lite", "estimated_days": 2}
            if allow_large:
                meta["allow_singlefile_large"] = True
            return {
                "meta": meta,
                "roles": [{"id": "ROLE_A", "name": "操作员"}],
                "entities": [{"id": "ENT_A", "name": "记录", "fields": [{"name": "id", "type": "string"}]}],
                "business_rules": [{"id": "BR-1", "formula_or_constraint": "非空"}],
                "page_ledger": [{"l1": "主模块", "l2": "子模块", "pages": [
                    {"id": f"p{i}", "name": f"页{i}", "priority": "P1", "uc_refs": ["UC-1"] if i == 1 else []}
                    for i in range(1, page_count + 1)
                ]}],
                "use_cases": [{"id": "UC-1", "priority": "P1", "role": "ROLE_A", "title": "查看", "ui_target": "p1#btn", "steps": ["点击"], "postconditions": ["展示"], "exceptions": [{"category": "data", "error_code": "E1", "scenario": "空", "user_message": "空", "handling": "提示"}]}],
            }

        proto_dir = self.root / "stk_proto"
        proto_dir.mkdir(exist_ok=True)
        (proto_dir / "index.html").write_text("<html><body><main>ok</main></body></html>", encoding="utf-8")

        for count, allow, exp_sev in [(4, False, None), (8, False, "P1"), (20, False, "P0"), (20, True, "P1")]:
            self.spec.write_text(base.dumps_yaml(make_spec(count, allow)))
            rep = base.lint_spec(self.spec, proto_dir=proto_dir)
            hits = [f for f in rep.findings if f["code"] == "PROTO-STACK-01"]
            if exp_sev is None:
                self.assertEqual(hits, [], f"{count} pages should not trigger PROTO-STACK-01")
            else:
                self.assertEqual(len(hits), 1, rep.findings)
                self.assertEqual(hits[0]["severity"], exp_sev, hits)

    def test_drawer_humanize_and_lang_gate(self):
        import spec_to_prd
        raw_spec = {
            "meta": {"id": "SPEC-HZ", "title": "纯中文清洗", "version": "v1.0"},
            "roles": [{"id": "ROLE_WH", "name": "仓管员"}],
            "entities": [{"id": "ENT_INBOUND_ORDER", "name": "入库单", "fields": [{"name": "qty_on_hand", "label": "现有量"}]}],
            "business_rules": [{
                "id": "BR-1",
                "formula_or_constraint": "执行条件更新 WHERE qty_on_hand >= req_qty，关联 ENT_INBOUND_ORDER 且 approved_by 不得等于 created_by，流水为 Append-Only",
            }],
            "page_ledger": [{"l1": "入库", "l2": "作业", "pages": [{"id": "inbound", "name": "入库单", "priority": "P0", "uc_refs": ["UC-1"]}]}],
            "use_cases": [{"id": "UC-1", "priority": "P0", "role": "ROLE_WH", "title": "提交入库", "ui_target": "inbound#btn-ok", "rules": ["BR-1"], "postconditions": ["更新 ENT_INBOUND_ORDER"], "exceptions": []}],
        }
        payload = spec_to_prd.build_generated_spec_payload(raw_spec, "sha123456789")
        blob = json.dumps(payload["pageSpecs"], ensure_ascii=False)
        for bad_tok in ("WHERE", "qty_on_hand", "req_qty", "ENT_INBOUND_ORDER", "approved_by", "created_by", "Append-Only"):
            self.assertNotIn(bad_tok, blob)

        proto_dir = self.root / "hz_proto"
        proto_dir.mkdir(exist_ok=True)
        (proto_dir / "index.html").write_text(
            "<html><body><main></main><script>const PRD_PAGE_SPECS = { inbound: { bizRules: ['WHERE qty_on_hand >= 0 and ENT_ORDER'] } };</script></body></html>",
            encoding="utf-8",
        )
        self.spec.write_text(base.dumps_yaml(raw_spec))
        rep = base.lint_spec(self.spec, proto_dir=proto_dir)
        self.assertTrue(any(f["code"] == "PROTO-LANG-01" for f in rep.findings), rep.findings)

    def test_offline_css_gate_and_attack_probes(self):
        import sys
        rt_dir = str(base.ROOT / "skills/pm-redteam/scripts")
        if rt_dir not in sys.path:
            sys.path.insert(0, rt_dir)
        import spec_lint, gen_attack_tests
        # 1. 官方两个壳模板与 showcase 原型必须 0 条缺失 CSS 类
        for rel in (
            "skills/pm-prototype/assets/html-starter/prototype-shell.html",
            "skills/pm-prototype/assets/html-starter/mobile-shell.html",
            "showcase/b2b-scrm/prototype.html",
        ):
            src = (base.ROOT / rel).read_text(encoding="utf-8")
            self.assertEqual(spec_lint._scan_missing_offline_css_classes(src), [], f"{rel} missing CSS classes")

        # 2. 缺失类必须被 PROTO-CSS-01 捕获
        bad_html = '<html><head><style>.bg-white{background:#fff}</style></head><body><main class="bg-white text-indigo-800 border-indigo-600"></main></body></html>'
        missing = spec_lint._scan_missing_offline_css_classes(bad_html)
        self.assertIn("text-indigo-800", missing)
        self.assertIn("border-indigo-600", missing)

        # 3. gen_attack_tests 生成脚本包含 4 项自适应健康探针
        pw = gen_attack_tests.generate_playwright_spec(base.loads_yaml(base.ORDER.read_text(encoding="utf-8")), "sha")
        self.assertIn("全局反假原型与体验健康探针", pw)
        self.assertIn("select[data-tbl-status]", pw)
        self.assertIn("#hdr-role-select", pw)
        self.assertIn(".bg-rose-700", pw)

    def test_openapi_append_only_actions_and_error_enum(self):
        import spec_to_prd
        sp = {
            "meta": {"id": "SPEC-OA", "title": "契约升级", "version": "v1.0"},
            "entities": [
                {"id": "ENT_AUDIT_LOG", "name": "审计日志", "fields": [{"name": "audit_id", "type": "string", "required": True}]},
                {"id": "ENT_STOCK_LEDGER", "name": "库存台账", "fields": [{"name": "ledger_no", "type": "string"}]},
                {"id": "ENT_CUSTOM_LOG", "name": "只读记录", "append_only": True, "fields": [{"name": "id", "type": "string"}]},
                {"id": "ENT_INVENTORY", "name": "库存", "fields": [{"name": "qty", "type": "int"}]},
            ],
            "api_actions": [
                {"entity": "ENT_INVENTORY", "action": "freeze", "summary": "冻结库存"},
            ],
            "use_cases": [{
                "id": "UC-1", "title": "冻结", "priority": "P0",
                "exceptions": [{"category": "data", "error_code": "ERR_FREEZE_QTY", "scenario": "超限", "user_message": "超限", "handling": "拦截"}],
            }],
        }
        oa = spec_to_prd.compile_openapi(sp, "sha123")
        self.assertNotIn("post", oa["paths"]["/api/v1/audit-log"])
        self.assertNotIn("post", oa["paths"]["/api/v1/stock-ledger"])
        self.assertNotIn("post", oa["paths"]["/api/v1/custom-log"])
        self.assertIn("post", oa["paths"]["/api/v1/inventory"])
        self.assertIn("/api/v1/inventory/{id}/freeze", oa["paths"])
        self.assertEqual(oa["components"]["schemas"]["ErrorResponse"]["properties"]["code"]["enum"], ["ERR_FREEZE_QTY"])

    def test_handoff_money_fields_and_receipt_refs(self):
        work, args, record, qa = self.prepare(base.ORDER)
        # 删除 receipts 目录，模拟单点记录模式
        import shutil
        for d in (work / "docs/03-redteam/receipts", work / "docs/05-demo/receipts"):
            if d.exists():
                shutil.rmtree(d)
        self.cli(*args)
        ho = (work / "docs/06-handoff/研发交接说明.md").read_text(encoding="utf-8")
        self.assertNotIn("/receipts/", ho)
        self.assertIn("#members.arch-reviewer", ho)

        # 验证 total_qty / balance_after 不被误判为金额字段
        import sys
        ho_dir = str(base.ROOT / "skills/pm-handoff/scripts")
        if ho_dir not in sys.path:
            sys.path.insert(0, ho_dir)
        import build_handoff
        sp = {
            "meta": {"id": "SPEC-M", "title": "数量非金额", "version": "v1.0"},
            "entities": [{"id": "ENT_X", "name": "库存单", "fields": [
                {"name": "total_qty", "type": "int"},
                {"name": "balance_after", "type": "int"},
                {"name": "unit_cost_fen", "type": "bigint", "precision": "fen"},
                {"name": "pay_amount", "type": "bigint"},
            ]}],
            "roles": [], "use_cases": [],
        }
        sp_path = self.root / "money.spec.yaml"
        sp_path.write_text(base.dumps_yaml(sp), encoding="utf-8")
        md, _ = build_handoff.build_handoff_markdown_with_status(sp, sp_path, self.root, mode="single-agent")
        self.assertNotIn("total_qty:int", md)
        self.assertNotIn("balance_after:int", md)
        self.assertIn("unit_cost_fen:bigint(fen)", md)
        self.assertIn("pay_amount:bigint", md)

    def test_review_records_rejects_empty_message_id(self):
        import sys
        ho_dir = str(base.ROOT / "skills/pm-handoff/scripts")
        if ho_dir not in sys.path:
            sys.path.insert(0, ho_dir)
        import review_records
        work, args, _, _ = self.prepare(base.ORDER)
        rt = work / "docs/03-redteam/review.json"
        data = json.loads(rt.read_text(encoding="utf-8"))
        data["members"]["arch-reviewer"]["message_id"] = ""
        rt.write_text(json.dumps(data), encoding="utf-8")
        rec_path = work / "docs/03-redteam/receipts/arch-reviewer.json"
        if rec_path.exists():
            rec_path.write_text(json.dumps(data["members"]["arch-reviewer"]), encoding="utf-8")
        self.cli(*args, code=1)

    def test_race_role_and_spec_lang_gates(self):
        sp = {
            "meta": {"id": "SPEC-RG", "title": "门禁", "tier": "deep", "out_of_scope": ["独立待办（拍板点 ① 排除）"]},
            "roles": [{"id": "ROLE_ADMIN", "name": "管理员"}, {"id": "ROLE_ERP", "name": "ERP 外部系统"}],
            "entities": [{"id": "ENT_INV", "name": "库存", "fields": [{"name": "id", "type": "string"}]}],
            "business_rules": [{"id": "BR-1", "formula_or_constraint": "扣减库存不得为负"}],
            "use_cases": [{
                "id": "UC-1", "priority": "P0", "role": "ROLE_ADMIN", "title": "库存扣减",
                "ui_target": "inv#btn", "steps": ["扣减"], "postconditions": ["完成"],
                "exceptions": [{"category": "concurrency", "error_code": "E1", "scenario": "并发扣减超卖", "user_message": "重试", "handling": "原子锁"}],
                "browser_checks": [
                    {"id": "OK", "name": "正常", "steps": [["click", "#a"], ["expect", "#b", "ok"]]},
                    {"id": "DENY", "name": "拒绝", "steps": [["click", "#a"], ["expect", "#b", "no"]]},
                ],
            }],
        }
        proto_dir = self.root / "rg_proto"
        proto_dir.mkdir(exist_ok=True)
        (proto_dir / "index.html").write_text(
            "<html><body><main></main><script>const ROLES = [{ id: 'ROLE_ADMIN' }, { id: 'ROLE_GHOST' }];</script></body></html>",
            encoding="utf-8",
        )
        self.spec.write_text(base.dumps_yaml(sp), encoding="utf-8")
        codes = {f["code"] for f in base.lint_spec(self.spec, proto_dir=proto_dir).findings}
        self.assertIn("WEB-RACE-01", codes)
        self.assertIn("SPEC-LANG-01", codes)
        self.assertIn("PROTO-ROLE-01", codes)

    def test_diag06_distinct_channel_y_and_trae_cn_support(self):
        import diagram_svg, re
        sp = {
            "meta": {"id": "SPEC-SM", "title": "状态机间距"},
            "state_machines": [{
                "id": "SM_TEST", "name": "多回退状态机",
                "states": [
                    {"id": "s1", "label": "S1", "type": "initial"},
                    {"id": "s2", "label": "S2"},
                    {"id": "s3", "label": "S3"},
                    {"id": "s4", "label": "S4"},
                    {"id": "s5", "label": "S5", "type": "terminal"},
                ],
                "transitions": [
                    {"from": "s1", "to": "s2", "trigger": "t1"},
                    {"from": "s1", "to": "s5", "trigger": "jump1"},
                    {"from": "s2", "to": "s5", "trigger": "jump2"},
                    {"from": "s1", "to": "s4", "trigger": "jump3"},
                    {"from": "s2", "to": "s4", "trigger": "jump4"},
                    {"from": "s5", "to": "s1", "trigger": "rev1"},
                    {"from": "s4", "to": "s1", "trigger": "rev2"},
                    {"from": "s3", "to": "s1", "trigger": "rev3"},
                    {"from": "s5", "to": "s2", "trigger": "rev4"},
                    {"from": "s4", "to": "s2", "trigger": "rev5"},
                ],
            }],
        }
        svg = diagram_svg._render_diag06_statemachine(sp)
        arc_ys = [int(y) for y in re.findall(r'L \d+ (\d+) L \d+ \1', svg)]
        self.assertEqual(len(arc_ys), 9)
        self.assertEqual(len(arc_ys), len(set(arc_ys)), f"overlapping arc Y coords: {arc_ys}")

        self.assertIn(".trae-cn/skills", (base.ROOT / "install.sh").read_text(encoding="utf-8"))
        ps1_bytes = (base.ROOT / "install.ps1").read_bytes()
        self.assertTrue(ps1_bytes.startswith(b"\xef\xbb\xbf"))
        self.assertIn(".trae-cn", ps1_bytes.decode("utf-8-sig"))
        self.assertIn(".trae-cn", (base.ROOT / "scripts/pm_os_update.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
