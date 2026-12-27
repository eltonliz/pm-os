"""3.8.0 四级上下文需求注释、跨模块联动矩阵、SVG 图表修复与业务闭环门禁回归测试。"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/pm-prd/scripts"))
sys.path.insert(0, str(ROOT / "skills/pm-handoff/scripts"))

import diagram_svg  # noqa: E402
import spec_lint  # noqa: E402
import spec_to_prd  # noqa: E402
import render_prd  # noqa: E402


class Release380(unittest.TestCase):
    def _sample_spec(self):
        return {
            "meta": {"id": "SPEC-380", "title": "云效 SCRM — 多租户 B2B 客户与销售管理平台", "tier": "deep"},
            "roles": [
                {"id": "ROLE_BOSS", "name": "总经理"},
                {"id": "ROLE_SALES", "name": "销售专员"},
                {"id": "ROLE_FIN", "name": "财务专员"},
            ],
            "entities": [
                {
                    "id": "ENT_ORDER",
                    "name": "销售订单",
                    "fields": [
                        {"name": "order_no", "type": "string", "max_len": 32, "required": True, "description": "订单号"},
                        {"name": "status", "type": "string", "enum_values": ["draft", "approved"], "default": "draft", "required": True, "description": "状态"},
                    ],
                }
            ],
            "state_machines": [
                {"id": f"SM_{i}", "name": f"状态机{i}", "entity": "ENT_ORDER",
                 "states": [{"id": "s1", "label": "待处理", "type": "initial"}, {"id": "s2", "label": "已驳回"}, {"id": "s3", "label": "已完成", "type": "terminal"}],
                 "transitions": [{"from": "s1", "to": "s2", "trigger": "驳回"}, {"from": "s2", "to": "s1", "trigger": "修改重提"}, {"from": "s1", "to": "s3", "trigger": "审批通过"}]}
                for i in range(4)
            ],
            "events": [{"id": "EVT-1", "name": "审批驳回退回", "direction": "reverse"}],
            "use_cases": [
                {"id": "UC-1", "title": "提交销售订单", "role": "ROLE_SALES", "ui_target": "orders#btn-new"},
                {"id": "UC-2", "title": "审批销售订单", "role": "ROLE_FIN", "ui_target": "orders#btn-approve"},
            ],
            "page_ledger": [
                {
                    "l1": "销售管理", "l2": "订单中心",
                    "pages": [{
                        "id": "orders", "name": "订单管理", "default_state": "默认全部订单", "uc_refs": ["UC-1", "UC-2"],
                        "tabs": [{"id": "items", "name": "订单明细", "summary": "产品行汇总", "fields": [{"label": "数量", "type": "整数", "required": True, "rule": ">0"}]}],
                        "modals": [{"id": "new-order", "name": "新增订单", "trigger": "点新增", "submit_linkage": "自动生成审批单", "fields": [{"label": "标题", "type": "文本", "required": True, "rule": "非空"}]}],
                    }],
                }
            ],
            "cross_module_linkages": [{
                "id": "LNK-001", "trigger": "审批通过订单", "state_change": "待审批 → 已通过",
                "page_reactions": ["订单状态更新", "审批单完结"], "downstream_unlock": "解锁回款登记", "reverse_block": "回款后禁删单", "boundary_note": "按分计价",
            }],
            "action_permission_matrix": [{
                "page": "orders", "state": "待审批", "action": "审批通过", "allowed_roles": ["ROLE_FIN", "ROLE_BOSS"], "deny_behavior": "发起人自审拦截",
            }],
        }

    def test_svg_fixes(self):
        sp = self._sample_spec()
        d1 = diagram_svg._render_diag01_tree(sp)
        self.assertIn("云效 SCRM — 多租户 B2B 客户与销售管理平台", d1)
        self.assertNotIn("…", d1)

        d3 = diagram_svg._render_diag03_sequence(sp)
        # primary_actor must come from UC[0].role (ROLE_SALES -> 销售专员), not roles[0] (总经理)
        self.assertIn("销售专员", d3)

        d6 = diagram_svg._render_diag06_statemachine(sp)
        for i in range(4):
            self.assertIn(f"状态机{i}", d6)

    def test_spec_to_prd_v38_sections_and_diag02(self):
        sp = self._sample_spec()
        md = spec_to_prd.compile_markdown(sp, source_sha256="abc123")
        self.assertIn("跨模块流程联动与反向阻断矩阵", md)
        self.assertIn("角色 × 状态 × 操作权限矩阵", md)
        self.assertIn("页面、子页签与弹窗详细交互规格（四级上下文）", md)
        self.assertIn("string(32)", md)
        self.assertIn("枚举：[draft / approved]", md)
        # DIAG-02 mermaid must NOT blindly chain UC_1 --> UC_2
        self.assertNotIn("UC_1 --> UC_2", md)

        payload = spec_to_prd.build_generated_spec_payload(sp, "abc123")
        self.assertIn("orders:items", payload["pageSpecs"])
        self.assertIn("modal:new-order", payload["pageSpecs"])
        self.assertEqual(payload["pageSpecs"]["modal:new-order"]["parentPage"], "orders")
        self.assertEqual(len(payload["crossModuleLinkages"]), 1)

    def test_render_prd_favicon(self):
        with tempfile.TemporaryDirectory() as td:
            md_path = Path(td) / "demo.md"
            md_path.write_text("# 标题\n正文", encoding="utf-8")
            out_html = Path(td) / "demo.html"
            render_prd.render_prd_file(md_path, out_html, "演示")
            html_out = out_html.read_text(encoding="utf-8")
            self.assertIn('rel="icon" type="image/svg+xml"', html_out)

    def test_prototype_shell_v38(self):
        shell = (ROOT / "skills/pm-prototype/assets/html-starter/prototype-shell.html").read_text(encoding="utf-8")
        self.assertNotIn('id="omnibox-input"', shell)
        self.assertIn("function resolvePrdContextKey()", shell)
        self.assertIn("prd-context-crumb", shell)
        self.assertIn("① 页面定位与默认态", shell)
        self.assertIn("⑥ 权限范围与验收要点", shell)
        self.assertNotIn("id=\"prd-drawer-tabs\"", shell)

    def test_spec_lint_new_gates(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.spec.yaml"
            bad.write_text("""
meta:
  id: SPEC-BAD-380
  title: 坏规格测试
  tier: deep
roles:
  - {id: ROLE_A, name: 销售}
state_machines:
  - id: SM_ORDER
    name: 订单状态机
    initial: pending
    terminals: [rejected]
    states:
      - {id: pending, label: 待审, type: initial}
      - {id: rejected, label: 已驳回, type: terminal}
    transitions:
      - {from: pending, to: rejected, trigger: 驳回}
page_ledger:
  - l1: 销售
    l2: 订单
    pages:
      - id: orders
        name: 订单页
        modals:
          - id: m1
            name: 空弹窗
cross_module_linkages:
  - id: LNK-1
    trigger: 审核
    page_reactions: [刷新]
action_permission_matrix:
  - page: missing_page
    state: 待审
    action: 审核
    allowed_roles: [ROLE_MISSING]
""", encoding="utf-8")
            codes = {f["code"] for f in spec_lint.lint_spec(bad).findings}
            for expected in ("SPEC-LINKAGE-01", "SPEC-MODAL-01", "SPEC-TERMINAL-01", "SPEC-RULE-DEAD-01"):
                self.assertIn(expected, codes, f"Missing gate {expected} in {codes}")

    def test_scenario_driven_diagrams_and_er_links(self):
        sp = self._sample_spec()
        sp["meta"]["systems"] = [{"name": "桌面管理后台（PC Web）", "type": "web"}]
        sp["diagrams_config"] = {"hide": ["DIAG-02"]}
        sp["entities"].extend([
            {"id": f"ENT_EXTRA_{i}", "name": f"扩展表{i}", "fields": [
                {"name": "id", "label": "主键", "primary_key": True, "required": True},
                {"name": "order_id", "label": "关联订单", "foreign_key": "ENT_ORDER.order_no", "required": True},
            ]}
            for i in range(9)
        ])
        sp["business_flows"] = [
            {
                "id": f"FLOW-00{i}",
                "name": f"业务场景{i}",
                "roles": ["ROLE_SALES", "ROLE_FIN"],
                "steps": [
                    {"id": "S1", "role": "ROLE_SALES", "label": "发起", "kind": "start", "next": ["S2"]},
                    {"id": "S2", "role": "ROLE_FIN", "label": "审核", "kind": "decision",
                     "branches": [{"condition": "通过", "to": "S3"}, {"condition": "驳回", "to": "S_ERR", "is_exception": True}]},
                    {"id": "S3", "role": "ROLE_FIN", "label": "归档", "kind": "end"},
                    {"id": "S_ERR", "role": "ROLE_SALES", "label": "修改重提", "kind": "exception", "return_to": "S1"},
                ],
                "downstream_closure": "同步看板",
                "reverse_blocking": "已结算禁止撤回",
            }
            for i in range(1, 5)
        ]
        sp["sequence_flows"] = [{
            "name": "订单审批真实时序",
            "participants": ["销售专员", "销售经理", "订单服务"],
            "messages": [
                {"from": "销售专员", "to": "订单服务", "label": "提交订单", "kind": "sync", "group": "发起"},
                {"from": "销售经理", "to": "订单服务", "label": "初审通过", "kind": "sync", "group": "审批"},
            ],
        }]
        # 1. 不截断 4 条场景，且返回 4 张独立 FLOW-* SVG
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "diagrams"
            svg_map, catalog = diagram_svg.ensure_all_diagrams(sp, d)
            for i in range(1, 5):
                fid = f"FLOW-00{i}"
                self.assertIn(fid, svg_map)
                svg_txt = (d / svg_map[fid]).read_text(encoding="utf-8")
                self.assertIn("反向阻断", svg_txt)
                self.assertIn("修改重提", svg_txt)
            # DIAG-02 被 hide 后不出现在 catalog
            self.assertNotIn("DIAG-02", [it["id"] for it in catalog])

        # 2. DIAG-03 真实 sequence_flows 生效；无 sequence_flows 且无外部系统时不塞内部岗位
        d3_real = diagram_svg._render_diag03_sequence(sp)
        self.assertIn("订单审批真实时序", d3_real)
        sp_no_seq = dict(sp)
        sp_no_seq.pop("sequence_flows")
        d3_fallback = diagram_svg._render_diag03_sequence(sp_no_seq)
        self.assertNotIn("异步通知外部系统协同", d3_fallback)

        # 3. DIAG-04 不虚构移动端
        d4 = diagram_svg._render_diag04_arch(sp)
        self.assertIn("桌面管理后台（PC Web）", d4)
        self.assertNotIn("移动工作台", d4)

        # 4. DIAG-05 渲染超过 8 个实体且含 1:N 外键关系汇总
        d5 = diagram_svg._render_diag05_er(sp)
        self.assertIn("扩展表8", d5)
        self.assertIn("主子表外键关联关系", d5)

        # 5. compile_js_bundle 输出 diagramCatalog 且遵守 diagrams_config.hide
        bundle = spec_to_prd.compile_js_bundle(sp, "sha", inline_diagrams=True)
        self.assertIn('"diagramCatalog"', bundle)
        self.assertIn('"FLOW-004"', bundle)
        self.assertNotIn('"id": "DIAG-02"', bundle)

    def test_engineering_depth_prd_and_clean_mermaid(self):
        sp = self._sample_spec()
        sp["meta"]["systems"] = [{"id": "SYS_WEB", "name": "桌面管理后台（PC Web）", "terminal": "PC_WEB", "target_roles": ["销售专员"], "description": "纯PC端"}]
        sp["diagrams_config"] = {"hide": ["DIAG-02"]}
        sp["sequence_flows"] = [{
            "name": "真实审批时序",
            "participants": ["销售专员", "订单服务"],
            "messages": [{"from": "销售专员", "to": "订单服务", "label": "提交订单金额核验", "kind": "sync"}],
        }]
        sp["page_ledger"][0]["pages"][0].update({
            "query_rules": {"filters": ["状态下拉"], "keyword_fields": ["订单号"], "default_sort": "创建时间倒序", "pagination": "每页10条"},
            "io_spec": {"import": "支持CSV导入", "export": "CSV导出防公式注入"},
            "button_matrix": [{"btn": "审批", "roles": "财务", "state": "待审批", "guard": "非自审", "tx_effect": "更新订单与审批单", "rollback": "自审拦截"}],
            "test_cases": ["边界：50000.00直批 vs 50000.01进复核"],
        })
        md = spec_to_prd.compile_markdown(sp, source_sha256="depth1")
        # 隐藏 DIAG-02 不再留空标题
        self.assertNotIn("### DIAG-02", md)
        # DIAG-03 / DIAG-04 Mermaid 与真实配置同步
        self.assertIn("提交订单金额核验", md)
        self.assertIn("桌面管理后台（PC Web）", md)
        self.assertNotIn("移动端", md)
        # 工程级字段编译进 PRD 正文和 payload
        self.assertIn("查询与分页规则", md)
        self.assertIn("跨表写入与联动", md)
        self.assertIn("CSV导出防公式注入", md)
        self.assertIn("50000.00直批", md)
        payload = spec_to_prd.build_generated_spec_payload(sp, "depth1")
        ps = payload["pageSpecs"]["orders"]
        self.assertEqual(ps["queryRules"]["default_sort"], "创建时间倒序")
        self.assertEqual(ps["ioSpec"]["export"], "CSV导出防公式注入")
        self.assertEqual(len(ps["buttonMatrix"]), 1)
        self.assertEqual(len(ps["testCases"]), 1)

    def test_batch5_offline_css_svg_xss_ps1_single_agent_and_scope(self):
        import json
        import re
        # 1. prototype-shell.html offline Tailwind CSS zero missing classes
        shell_html = (ROOT / "skills/pm-prototype/assets/html-starter/prototype-shell.html").read_text(encoding="utf-8")
        css_m = re.search(r'<style id="offline-utilities">([\s\S]*?)</style>', shell_html)
        self.assertIsNotNone(css_m)
        defined = {re.sub(r'\\(.)', r'\1', m.group(1)) for m in re.finditer(r'\.((?:\\.|[A-Za-z0-9_-])+)', css_m.group(1))}
        for must_have in ("bg-blue-600", "border-blue-600", "text-blue-600", "list-disc", "pl-4", "text-[12.5px]", "space-y-1.5", "bg-blue-50/50", "bg-amber-50/70"):
            self.assertIn(must_have, defined, f"Missing offline utility class: {must_have}")
        self.assertIn("max-height: none !important", shell_html)

        # 2. render_prd._sanitize_svg blocks all 6 XSS vectors
        sys.path.insert(0, str(ROOT / "skills/pm-handoff/scripts"))
        import json
        import render_prd
        xss_vectors = [
            '<svg><animate attributeName="href" to="javascript:alert(1)"/></svg>',
            '<svg><set attributeName="onmouseover" to="alert(1)"/></svg>',
            '<svg><a href=javascript:alert(1)><text>x</text></a></svg>',
            '<svg><a href="&#106;avascript:alert(1)"><text>x</text></a></svg>',
            '<svg><use href="data:image/svg+xml;base64,PHN2Zz4="/></svg>',
            '<svg><style>@import url("https://evil.com/x.css");</style></svg>',
        ]
        for vec in xss_vectors:
            cleaned = render_prd._sanitize_svg(vec)
            for bad in ("javascript:", "<animate", "<set", "@import", "evil.com", "data:image/svg+xml"):
                self.assertNotIn(bad, cleaned.lower(), f"SVG sanitizer leaked {bad!r} in {cleaned!r}")

        # 3. PrdDrawer.tsx & mobile-shell.html map queryRules keys to Chinese and use white drawer header
        drawer = (ROOT / "skills/pm-prototype/assets/react-kit/PrdDrawer.tsx").read_text(encoding="utf-8")
        self.assertIn("QUERY_RULE_LABELS", drawer)
        self.assertNotIn("bg-slate-900 text-white flex items-center justify-between", drawer)
        mobile = (ROOT / "skills/pm-prototype/assets/html-starter/mobile-shell.html").read_text(encoding="utf-8")
        self.assertIn("QUERY_RULE_LABELS", mobile)
        self.assertIn(".note-head { background: #FFFFFF;", mobile)

        # 4. build_handoff single-agent mode skips multi-agent review checks structurally
        sys.path.insert(0, str(ROOT / "skills/pm-handoff/scripts"))
        import build_handoff
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "docs/02-prd").mkdir(parents=True)
            sp = self._sample_spec()
            spec_file = root / "docs/02-prd/sample.spec.yaml"
            spec_file.write_text(json.dumps(sp, ensure_ascii=False), encoding="utf-8")
            _, failed_multi = build_handoff.build_handoff_markdown_with_status(sp, spec_file, root, mode="multi-agent")
            md_single, failed_single = build_handoff.build_handoff_markdown_with_status(sp, spec_file, root, mode="single-agent")
            self.assertTrue(any("review.json" in f for f in failed_multi))
            self.assertTrue(all(any(name in f for f in failed_single) for name in ("review.json", "acceptance.json")))
            self.assertIn("单代理模式跳过", md_single)
            self.assertIn("OpenAPI 契约", failed_single)

        # 6. change_scope_guard detects SYNC-DRIFT inside pm-os-features/<id>/<ver>/
        sys.path.insert(0, str(ROOT / "skills/pm-change/scripts"))
        import change_scope_guard
        import time
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            fdir = proj / "pm-os-features" / "feat-a" / "v1"
            (fdir / "docs/02-prd").mkdir(parents=True)
            (fdir / "prototype").mkdir(parents=True)
            (fdir / "docs/02-prd/PRD-feat.md").write_text("# Old PRD\n", encoding="utf-8")
            sf = fdir / "docs/02-prd/feat.spec.yaml"
            sf.write_text("meta:\n  title: old\n", encoding="utf-8")
            snap = change_scope_guard.create_snapshot(proj, "base")["id"]
            time.sleep(0.05)
            sf.write_text("meta:\n  title: new\n", encoding="utf-8")
            res = change_scope_guard.verify_scope(proj, snap, ["pm-os-features/**"])
            self.assertTrue(any("pm-os-features/feat-a/v1/docs/02-prd/PRD-feat.md" in w for w in res["sync_warnings"]))

        # 7. Lite tier allows omitting business_flows without FLOW-CLOSURE-01
        with tempfile.TemporaryDirectory() as td:
            lite_spec = Path(td) / "lite.spec.yaml"
            lite_spec.write_text("""meta:
  id: SPEC-LITE-1
  title: 轻敏捷看板微调
  version: v1.0
  tier: lite
entities:
  - id: ENT_NOTE
    name: 备注
    fields:
      - name: id
        label: 编号
        required: true
use_cases:
  - id: UC-001
    name: 新建备注
    actor: 用户
business_rules:
  - id: BR-001
    rule: 备注不可为空
""", encoding="utf-8")
            rep = spec_lint.lint_spec(lite_spec)
            self.assertNotIn("FLOW-CLOSURE-01", [f["code"] for f in rep.findings])

        # 8. backend/main.py /api/reset defaults closed
        main_py = (ROOT / "skills/pm-prototype/assets/backend/main.py").read_text(encoding="utf-8")
        self.assertIn("PM_OS_ALLOW_RESET", main_py)
        self.assertIn("hmac.compare_digest", main_py)

    @unittest.skipUnless(
        (ROOT / "install.ps1").is_file() and (ROOT / "showcase/b2b-scrm/prd.html").is_file(),
        "仅在完整开源仓库环境运行",
    )
    def test_repo_only_batch5_checks(self):
        # install.ps1 has no PowerShell 7-only 3-arg Join-Path on NativeAgySkill line
        ps1 = (ROOT / "install.ps1").read_text(encoding="utf-8")
        self.assertNotIn('"pm-prd" "SKILL.md"', ps1)

        # showcase/b2b-scrm/prd.html gallery has 10 clean SVGs without FLOW-001 raw filenames or DIAG-02
        prd_html = (ROOT / "showcase/b2b-scrm/prd.html").read_text(encoding="utf-8")
        self.assertIn("共 10 张，离线直显", prd_html)
        self.assertNotIn("10-FLOW-001-", prd_html)
        self.assertNotIn("02-DIAG-02-", prd_html)


if __name__ == "__main__":
    unittest.main()
