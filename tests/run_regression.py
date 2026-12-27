#!/usr/bin/env python3
"""PM-OS 本地与 CI 共享回归测试套件（零第三方依赖）。"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from collections import deque

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "pm-prd" / "scripts"))

import spec_lint  # noqa: E402
from yaml_lite import dumps_yaml, loads_yaml  # noqa: E402


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_manifests_and_docs() -> None:
    ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    pj = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    cpj = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    mpj = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    assert pj["version"] == ver, f"plugin.json version {pj['version']} != {ver}"
    assert cpj["version"] == ver, f".claude-plugin/plugin.json version {cpj['version']} != {ver}"
    assert mpj["plugins"][0]["version"] == ver, f"marketplace.json version != {ver}"
    major_minor = ".".join(ver.split(".")[:2])
    assert f"PM-OS {major_minor}" in pj.get("displayName", ""), f"plugin.json displayName {pj.get('displayName')!r} != PM-OS {major_minor}"

    sync_mod = _load_module("sync_shared_regression", "scripts/sync_shared.py")
    assert sync_mod.sync_all(ROOT, check_only=True) == [], "Shared mirror files out of sync"
    assert sync_mod.check_version_parity(ROOT) == [], "Version parity check failed"

    for label, txt in [
        ("plugin.json", json.dumps(pj, ensure_ascii=False)),
        (".claude-plugin/plugin.json", json.dumps(cpj, ensure_ascii=False)),
        (".claude-plugin/marketplace.json", json.dumps(mpj, ensure_ascii=False)),
    ]:
        assert "15" in txt, f"{label} description missing skill count 15"
        assert "PM-OS 3.0" not in txt, f"{label} still has stale PM-OS 3.0"
        assert "16 个工程级" not in txt and "16 个 工程级" not in txt, f"{label} still has stale 16 skill count"

    ps1 = (ROOT / "install.ps1").read_bytes()
    assert ps1.startswith(b"\xef\xbb\xbf"), "install.ps1 missing UTF-8 BOM"
    assert b".workbuddy" in ps1, "install.ps1 missing .workbuddy"
    print("  [PASS] Manifests, docs & install.ps1 BOM")


def test_py_compile_and_yaml_strict() -> None:
    py_files = [p for p in ROOT.rglob("*.py") if ".git" not in p.parts]
    # 显式把 .pyc 写入临时目录，避免系统 Python 把缓存定向到沙箱不可写的 ~/Library/Caches。
    with tempfile.TemporaryDirectory(prefix="pm-os-pyc-") as pyc_dir:
        for idx, p in enumerate(py_files):
            py_compile.compile(str(p), cfile=str(Path(pyc_dir) / f"{idx}_{p.stem}.pyc"), doraise=True)

    yml_files = [p for p in ROOT.rglob("*.y*ml") if ".git" not in p.parts]
    for p in yml_files:
        loads_yaml(p.read_text(encoding="utf-8"), strict=True)
    print(f"  [PASS] py_compile ({len(py_files)} files) & strict YAML ({len(yml_files)} files)")


def test_yaml_and_spec_negative_gates() -> None:
    # 1. yaml_lite strict mode rejects malformed inputs
    bad_yamls = [
        ("garbage", "::::\n  - [\n"),
        ("unclosed_quote", 'a: "unclosed\n'),
        ("dup_key", "x: 1\nx: 2\n"),
        ("tab_indent", "a:\n\tb: 1\n"),
    ]
    for name, raw in bad_yamls:
        raised = False
        try:
            loads_yaml(raw, strict=True)
        except ValueError:
            raised = True
        assert raised, f"yaml_lite strict=True failed to reject {name}"

    with tempfile.TemporaryDirectory(prefix="pm-os-neg-") as td:
        tdir = Path(td)
        # 2. Malformed Spec structures must produce P0
        bad_specs = {
            "fields_str": "meta:\n  id: S1\n  title: T\nentities:\n  - id: E1\n    name: E\n    fields:\n      - not-a-dict\nuse_cases:\n  - id: UC-1\n    title: U\nbusiness_rules:\n  - id: BR-1\n    rule: ok\n",
            "events_str": "meta:\n  id: S1\n  title: T\nentities:\n  - id: E1\n    name: E\nevents:\n  - x\nuse_cases:\n  - id: UC-1\n    title: U\nbusiness_rules:\n  - id: BR-1\n    rule: ok\n",
            "rule_int": "meta:\n  id: S1\n  title: T\nentities:\n  - id: E1\n    name: E\nuse_cases:\n  - id: UC-1\n    title: U\nbusiness_rules:\n  - id: BR-1\n    rule: 123\n",
            "role_refs_str": "meta:\n  id: S1\n  title: T\nentities:\n  - id: E1\n    name: E\nuse_cases:\n  - id: UC-1\n    title: U\n    role_refs: ROLE_X\nbusiness_rules:\n  - id: BR-1\n    rule: ok\n",
            "minimal_standard": "meta:\n  id: S1\n  title: 极简空壳\n  tier: Standard\n",
        }
        for name, txt in bad_specs.items():
            p = tdir / f"{name}.spec.yaml"
            p.write_text(txt, encoding="utf-8")
            r = spec_lint.lint_spec(p)
            assert r.p0_count > 0, f"Malformed spec '{name}' unexpectedly passed with 0 P0!"

        # 3. Quick tier minimal spec is allowed
        qp = tdir / "quick.spec.yaml"
        qp.write_text("meta:\n  id: Q1\n  title: 快闪小工具\n  tier: Quick\n", encoding="utf-8")
        qr = spec_lint.lint_spec(qp)
        assert qr.p0_count == 0, f"Quick tier minimal spec failed: {qr.findings}"

        # 4. P1-4: domain declaration alone must not force DOM-TAX-01
        fp = tdir / "fin_export.spec.yaml"
        fp.write_text(
            "meta:\n  id: FIN-1\n  title: 财务报表导出工具\n  tier: Standard\n  domains: [finance]\n"
            "entities:\n  - id: ENT_REP\n    name: 报表任务\nuse_cases:\n  - id: UC-1\n    title: 导出报表\n"
            "business_rules:\n  - id: BR-1\n    rule: 仅导出脱敏汇总数据\n",
            encoding="utf-8",
        )
        fr = spec_lint.lint_spec(fp)
        assert "DOM-TAX-01" not in fr.stats["triggered_domain_assertions"], "DOM-TAX-01 false positive on finance domain"

        # 5. P2-1: per-entity idempotency check catches second money entity missing idempotency_key
        mp = tdir / "multi_money.spec.yaml"
        mp.write_text(
            "meta:\n  id: PAY-1\n  title: 支付退款\n  tier: Standard\n"
            "entities:\n  - id: ENT_PAY\n    name: 支付单\n    idempotency_key: pay_req_no\n    fields:\n      - name: pay_req_no\n        type: varchar\n      - name: amount\n        type: bigint\n"
            "  - id: ENT_REFUND\n    name: 退款单\n    fields:\n      - name: refund_amount\n        type: bigint\n"
            "use_cases:\n  - id: UC-1\n    title: 发起支付与退款\nbusiness_rules:\n  - id: BR-1\n    rule: 支付与退款需防重\n",
            encoding="utf-8",
        )
        mr = spec_lint.lint_spec(mp)
        assert any(f["code"] == "DOM-PAY-02" and "ENT_REFUND" in f["location"] for f in mr.findings), mr.findings
        # 6. Business closure gate (FLOW-CLOSURE-01 broken target P0 & FLOW-CLOSURE-02 archive cascade P1)
        bp = tdir / "broken_flow.spec.yaml"
        bp.write_text(
            "meta:\n  id: FLOW-BAD\n  title: 断链测试\n  tier: Standard\n"
            "entities:\n"
            "  - id: ENT_ACC\n    name: 支付账户\n    fields:\n      - name: account_id\n        type: string\n      - name: is_archived\n        type: boolean\n"
            "  - id: ENT_RULE\n    name: 周期规则\n    fields:\n      - name: account_id\n        type: string\n"
            "use_cases:\n  - id: UC-1\n    title: 新建规则\n"
            "business_rules:\n  - id: BR-1\n    rule: 仅校验名称不为空\n"
            "business_flows:\n"
            "  - id: FLOW-001\n    name: 测试流程\n    steps:\n"
            "      - id: S1\n        label: 发起\n        kind: start\n        next: [S_MISSING]\n"
            "      - id: S2\n        label: 结束\n        kind: end\n",
            encoding="utf-8",
        )
        br = spec_lint.lint_spec(bp)
        assert any(f["code"] == "FLOW-CLOSURE-01" and f["severity"] == "P0" for f in br.findings), br.findings
        assert any(f["code"] == "FLOW-CLOSURE-02" for f in br.findings), br.findings

        # 7. Mobile-shell prototype gate: mobile-shell.html passes clean & missing tree triggers PROTO-TREE-01
        mob_spec = tdir / "mobile.spec.yaml"
        mob_spec.write_text(
            "meta:\n  id: MOB-1\n  title: 轻记小程序\n  tier: Standard\n"
            "  value_review: {problem: 漏记, reuse: 沿用列表, minimum: 单笔记账, excluded: 不做预算, success: 当天能查到, decision: proceed}\n"
            "  systems:\n    - id: SYS_MP\n      name: 小程序\n      terminal: MINIPROGRAM\n"
            "roles:\n  - id: ROLE_USER\n    name: 用户\nentities:\n  - id: ENT_NOTE\n    name: 记录\n"
            "use_cases:\n  - id: UC-001\n    priority: P0\n    title: 记一笔\n    effect_sample: 记录一元\n    effect_deltas: {amount: 100}\n    role: ROLE_USER\n    postconditions: [记录已保存]\n    ui_target: home\n"
            "    steps:\n      - 创建 ENT_NOTE 记录并保存\n      - 查询 ENT_NOTE 列表并核对金额\n"
            "    exceptions:\n"
            "      - category: data\n        error_code: ERR_DATA\n        scenario: 金额为空\n        user_message: 请输入金额\n        handling: 拦截\n"
            "      - category: concurrency\n        error_code: ERR_CONCURRENCY\n        scenario: 连点提交\n        user_message: 处理中\n        handling: 防重\n"
            "      - category: permission\n        error_code: ERR_PERMISSION\n        scenario: 未登录\n        user_message: 请先登录\n        handling: 拦截\n"
            "business_rules:\n  - id: BR-1\n    rule: 金额大于零\n"
            "page_ledger:\n"
            "  - l1: 首页\n    l2: 记账\n    pages:\n"
            "      - id: home\n        name: 轻记首页\n        priority: P0\n"
            "        default_state: 默认展示记账入口\n        entry_from: []\n        uc_refs: [UC-001]\n"
            "decision_matrices:\n"
            "  - id: DM-MOB-01\n    name: 记录类型 × 异常分流决策矩阵\n"
            "    x_axis: 操作类型\n    x_values: [记账, 修改]\n"
            "    y_axis: 记录状态\n    y_values: [正常, 异常]\n"
            "    cells:\n"
            "      \"正常|记账\": 正常创建记录并保存\n"
            "      \"正常|修改\": 校验权限后更新记录\n"
            "      \"异常|记账\": 提示校验失败并保留输入\n"
            "      \"异常|修改\": 回滚到修改前快照并提示重试\n"
            "business_flows:\n"
            "  - id: FLOW-MOB-01\n    name: 记账闭环\n    steps:\n"
            "      - id: S1\n        label: 发起记账\n        kind: start\n        next: [S2]\n"
            "      - id: S2\n        label: 校验并分流\n        kind: decision\n        branches:\n"
            "          - condition: 成功\n            to: S3\n"
            "          - condition: 失败\n            to: S_ERR\n            is_exception: true\n"
            "      - id: S3\n        label: 完成记账\n        kind: end\n"
            "      - id: S_ERR\n        label: 拦截并提示\n        kind: exception\n        next: [S1]\n",
            encoding="utf-8",
        )
        mob_proto = tdir / "mob_proto"
        mob_proto.mkdir()
        shutil.copy(
            ROOT / "skills" / "pm-prototype" / "assets" / "html-starter" / "mobile-shell.html",
            mob_proto / "index.html",
        )
        raw_mob = (mob_proto / "index.html").read_text(encoding="utf-8").replace("__PROJECT_TITLE__", "轻记小程序")
        (mob_proto / "index.html").write_text(raw_mob, encoding="utf-8")
        mr_ok = spec_lint.lint_spec(mob_spec, proto_dir=mob_proto)
        assert mr_ok.p0_count == 0 and mr_ok.p1_count == 0, f"mobile-shell.html lint issues: {mr_ok.findings}"

        bad_mob = tdir / "bad_mob"
        bad_mob.mkdir()
        (bad_mob / "index.html").write_text(
            "<!DOCTYPE html><html><body><main><button data-uc='UC-001'>记一笔</button><div>拍板点 ① 盲区扫描</div></main></body></html>",
            encoding="utf-8",
        )
        mr_bad = spec_lint.lint_spec(mob_spec, proto_dir=bad_mob)
        bad_codes = {f["code"] for f in mr_bad.findings}
        assert "PROTO-TREE-01" in bad_codes and "PROTO-LANG-01" in bad_codes, mr_bad.findings
    print("  [PASS] Negative gates (yaml_lite strict, schema, closure, mobile shell, no false domain trigger, per-entity idem)")


def test_official_specs_and_attack_tests() -> None:
    specs = [
        ROOT / "skills" / "pm-prd" / "assets" / "example-order-refund-points.spec.yaml",
        ROOT / "skills" / "pm-prd" / "assets" / "example-ai-enterprise-rag-agent.spec.yaml",
    ]
    with tempfile.TemporaryDirectory(prefix="pm-os-pos-") as td:
        tdir = Path(td)
        for sp in specs:
            r = spec_lint.lint_spec(sp)
            assert r.p0_count == 0, f"{sp.name} failed spec_lint: {r.findings}"
            out_md = tdir / f"{sp.stem}.md"
            diag_dir = tdir / f"{sp.stem}_diagrams"
            subprocess.run(
                [sys.executable, str(ROOT / "skills" / "pm-prd" / "scripts" / "spec_to_prd.py"),
                 str(sp), "-o", str(out_md), "--diagrams-dir", str(diag_dir)],
                check=True, stdout=subprocess.DEVNULL,
            )
            assert len(list(diag_dir.glob("*.svg"))) >= 7
            assert (diag_dir / "00-DIAG-00-核心业务闭环流程图.svg").exists(), "Missing DIAG-00 core business flowchart"
            pw_out = tdir / f"{sp.stem}.spec.ts"
            py_out = tdir / f"test_{sp.stem.replace('-', '_')}.py"
            subprocess.run(
                [sys.executable, str(ROOT / "skills" / "pm-redteam" / "scripts" / "gen_attack_tests.py"),
                 str(sp), "--playwright-out", str(pw_out), "--pytest-out", str(py_out)],
                check=True, stdout=subprocess.DEVNULL,
            )
            py_txt = py_out.read_text(encoding="utf-8")
            assert "test_spec_model_state_machine_invariants" in py_txt
            # Execute the generated model-level assertions directly (stub pytest if absent)
            if "pytest" not in sys.modules:
                import types
                stub = types.ModuleType("pytest")
                stub.mark = types.SimpleNamespace(parametrize=lambda *a, **kw: (lambda fn: fn))
                stub.skip = lambda msg="": None
                sys.modules["pytest"] = stub
            ns = {}
            exec(compile(py_txt, str(py_out), "exec"), ns)
            ns["test_spec_model_state_machine_invariants"]()
            ns["test_spec_model_event_pairing_and_matrices"]()
    print("  [PASS] Official specs compile + offline model-level attack assertions")


def test_memory_sync_noise_filter() -> None:
    spec = importlib.util.spec_from_file_location("memory_sync", ROOT / "hooks" / "memory_sync.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory(prefix="pm-os-mem-") as td:
        ws = Path(td)
        (ws / "docs" / "99-memory").mkdir(parents=True)
        (ws / "docs" / "README.md").write_text("# unrelated\n", encoding="utf-8")
        res = mod.sync_memory(ws, trigger="test")
        assert res["reason"] == "no_pm_artifact_diff", f"Unexpected memory write on non-PM doc: {res}"
    print("  [PASS] memory_sync noise filter")


def test_p0_01_updater_install_path_and_scoped_rollback() -> None:
    upd = _load_module("pm_os_update_regression", "scripts/pm_os_update.py")
    assert upd._safe_install_path("") is None
    assert upd._safe_install_path("   ") is None
    assert upd._safe_install_path("relative/pm-os") is None
    assert upd._safe_install_path("/") is None
    assert upd._safe_install_path(str(Path.home())) is None
    assert upd._safe_install_path(str(Path.cwd())) is None
    assert upd._safe_install_path(str(Path.cwd().parent / "pm-os" / "cache")) is not None

    old_cwd = Path.cwd()
    old_env = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "PM_OS_HOME")}
    try:
        with tempfile.TemporaryDirectory(prefix="pm-os-p001-") as td:
            base = Path(td)
            home = base / "home"
            work = base / "workspace"
            (home / ".claude" / "plugins").mkdir(parents=True)
            (home / ".claude" / "skills" / "pm-prd").mkdir(parents=True)
            (home / ".claude" / "skills" / "user-skill").mkdir(parents=True)
            (home / ".claude" / "commands").mkdir(parents=True)
            (home / ".claude" / "agents").mkdir(parents=True)
            (work / "docs").mkdir(parents=True)

            os.environ["HOME"] = str(home)
            os.environ["USERPROFILE"] = str(home)
            os.environ["PM_OS_HOME"] = str(base / "pm-os-state")
            os.chdir(work)

            (work / "docs" / "keep.md").write_text("DO-NOT-OVERWRITE", encoding="utf-8")
            (home / ".claude" / "skills" / "user-skill" / "SKILL.md").write_text("USER SKILL", encoding="utf-8")
            (home / ".claude" / "skills" / "pm-prd" / "SKILL.md").write_text("OLD PM SKILL", encoding="utf-8")
            (home / ".claude" / "commands" / "user.md").write_text("USER CMD", encoding="utf-8")
            (home / ".claude" / "commands" / "pm-prd.md").write_text("OLD PM CMD", encoding="utf-8")
            (home / ".claude" / "agents" / "custom.md").write_text("USER AGENT", encoding="utf-8")
            (home / ".claude" / "agents" / "arch-reviewer.md").write_text("OLD PM AGENT", encoding="utf-8")

            legit_install = home / ".claude" / "plugins" / "cache" / "pm-os" / "pm-os" / "0.0.1"
            legit_install.mkdir(parents=True)
            (legit_install / "OLD").write_text("old-install", encoding="utf-8")
            inst_file = home / ".claude" / "plugins" / "installed_plugins.json"
            inst_file.write_text(
                json.dumps(
                    {
                        "plugins": {
                            "pm-os@marketplace": [
                                {"installPath": "", "version": "0"},
                                {"installPath": str(legit_install), "version": "0"},
                            ]
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            upd.apply_update_from_source(ROOT)
            ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
            assert (work / "docs" / "keep.md").read_text(encoding="utf-8") == "DO-NOT-OVERWRITE"
            assert not (work / "VERSION").exists(), "empty installPath overwrote cwd/VERSION"
            assert (legit_install / "VERSION").read_text(encoding="utf-8").strip() == ver
            loaded_inst = json.loads(inst_file.read_text(encoding="utf-8"))
            entries = loaded_inst["plugins"]["pm-os@marketplace"]
            assert entries[0]["version"] == "0", "empty installPath entry must not be touched"
            assert entries[1]["version"] == ver, "legit installPath version was not refreshed"
            assert (home / ".pm-os-updater" / "pm_os_update.py").read_bytes() == (
                ROOT / "scripts" / "pm_os_update.py"
            ).read_bytes()
            assert (home / ".pm-os-updater" / "VERSION").read_text(encoding="utf-8").strip() == ver
            assert (home / ".claude" / "skills" / "user-skill" / "SKILL.md").exists()
            assert (home / ".claude" / "commands" / "user.md").exists()
            assert (home / ".claude" / "agents" / "custom.md").exists()

            # 独立安装的更新器必须优先读同目录 VERSION，而不是错误回退 3.0.0
            copied_spec = importlib.util.spec_from_file_location(
                "pm_os_update_copied_regression", home / ".pm-os-updater" / "pm_os_update.py"
            )
            copied = importlib.util.module_from_spec(copied_spec)
            copied_spec.loader.exec_module(copied)
            assert copied.read_local_version() == ver
            (home / ".pm-os-updater" / "VERSION").write_text("9.9.9\n", encoding="utf-8")
            assert copied.read_local_version() == "9.9.9"

            new_user_skill = home / ".claude" / "skills" / "user-new-after-update"
            new_user_skill.mkdir(parents=True)
            (new_user_skill / "SKILL.md").write_text("NEW USER SKILL", encoding="utf-8")
            old_ver, restored = upd.rollback_last_update()
            assert old_ver == ver
            assert restored
            assert (new_user_skill / "SKILL.md").exists(), "rollback deleted unrelated skill created after backup"
            assert (home / ".claude" / "skills" / "pm-prd" / "SKILL.md").read_text(encoding="utf-8") == "OLD PM SKILL"
            assert (home / ".claude" / "commands" / "pm-prd.md").read_text(encoding="utf-8") == "OLD PM CMD"
            assert (home / ".claude" / "agents" / "arch-reviewer.md").read_text(encoding="utf-8") == "OLD PM AGENT"
            assert (home / ".claude" / "skills" / "user-skill" / "SKILL.md").exists()
            assert (home / ".claude" / "commands" / "user.md").exists()
            assert (home / ".claude" / "agents" / "custom.md").exists()
            assert (legit_install / "OLD").read_text(encoding="utf-8") == "old-install"
    finally:
        os.chdir(old_cwd)
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    print("  [PASS] P0-01 updater empty installPath guard + scoped rollback + updater sync")


def test_p0_02_prototype_shell_scope_xss_and_rbac() -> None:
    html_path = ROOT / "skills" / "pm-prototype" / "assets" / "html-starter" / "prototype-shell.html"
    txt = html_path.read_text(encoding="utf-8")
    assert "openPage(" not in txt, "prototype-shell still calls undefined openPage()"
    assert "onclick=\"navigateTo('blueprint')\"" in txt
    assert "function getScopedOrders()" in txt
    # Dashboard KPI / charts / blueprint / todos / omnibox / table all use the same scope helper.
    assert txt.count("getScopedOrders()") >= 9
    assert "state.orders.filter(o => o.status === 'pending').length" not in txt
    assert "state.orders.filter(o => o.status !== 'cancelled')" not in txt
    assert ".replace(/'/g, '&#39;')" in txt
    assert "safeCell" in txt and "/^[\\s]*[=+\\-@]|^[\\t\\r\\n]/.test(s)" in txt
    assert "const cmp = av > bv ? 1 : av < bv ? -1 : 0;" in txt
    assert "orderSeq" in txt and "function nextOrderId()" in txt
    assert "canApprove: true" in txt and "canApprove: false" in txt
    assert "activePrdId && (a.ucId === state.activePrdId || a.id === state.activePrdId)" in txt
    assert "a.precondition || a.guard" in txt and "a.errorDisplay || a.error" in txt
    assert "PM_OS_SPEC_BUNDLE_START" in txt and "window.__PM_OS_SPEC__" in txt
    # The two roles deliberately carry different allowedPages & maker-checker capabilities.
    m_admin = re.search(r"id: 'ROLE_ADMIN'[^\n]*allowedPages: \[([^\]]+)\]", txt)
    m_ops = re.search(r"id: 'ROLE_OPS'[^\n]*allowedPages: \[([^\]]+)\]", txt)
    assert m_admin and m_ops
    assert m_admin.group(1) != m_ops.group(1)
    assert "'audit_logs'" in m_admin.group(1) and "'audit_logs'" not in m_ops.group(1)
    assert "btn-export-prd-md" in txt and "a.downstreamEffect" in txt and "a.interactionNotes" in txt

    node = shutil.which("node")
    if node:
        m = re.search(r"<script>\s*(.*)\s*</script>\s*</body>", txt, re.S)
        assert m
        with tempfile.TemporaryDirectory(prefix="pm-os-p002-") as td:
            js = Path(td) / "prototype-shell.js"
            js.write_text(m.group(1), encoding="utf-8")
            subprocess.run([node, "--check", str(js)], check=True, stdout=subprocess.DEVNULL)
    print("  [PASS] P0-02 prototype-shell scope/esc/CSV/ids/RBAC/spec-bundle static checks")


def test_p0_03_diagram_refresh_and_render_prd_svg_namespacing() -> None:
    import diagram_svg

    spec1 = {
        "meta": {"id": "SG-1", "title": "刷新测试"},
        "entities": [{"id": "ENT_A", "name": "单据", "fields": [{"name": "id", "type": "string"}]}],
        "use_cases": [{"id": "UC-1", "title": "发起单据", "role": "ROLE_A"}],
    }
    with tempfile.TemporaryDirectory(prefix="pm-os-p003-") as td:
        d = Path(td) / "diagrams"
        result = diagram_svg.ensure_svg_diagrams(spec1, d)
        assert len(result) == 7
        assert (d / "00-DIAG-00-核心业务闭环流程图.svg").exists()
        old = (d / result["DIAG-00"]).read_text(encoding="utf-8")
        assert "pm-os-spec-sha:" in old

        spec2 = copy.deepcopy(spec1)
        spec2["use_cases"].append({"id": "UC-2", "title": "新增审批", "role": "ROLE_B"})
        spec2["use_cases"][0]["title"] = "新增审批"
        diagram_svg.ensure_svg_diagrams(spec2, d)
        new = (d / result["DIAG-00"]).read_text(encoding="utf-8")
        assert new != old, "ensure_svg_diagrams reused stale DIAG-00 after spec changed"
        assert "新增审批" in new or "UC-2" in new
        old_sha_line = old.splitlines()[0]
        new_sha_line = new.splitlines()[0]
        assert old_sha_line != new_sha_line

        manual = '<svg xmlns="http://www.w3.org/2000/svg" id="handmade"><text>手工图</text></svg>'
        manual_path = d / result["DIAG-01"]
        manual_path.write_text(manual, encoding="utf-8")
        diagram_svg.ensure_svg_diagrams(spec2, d, preserve_custom_svg=True)
        assert manual_path.read_text(encoding="utf-8") == manual
        # 内置旧图（含 spec 指纹）在 preserve 模式下仍按最新 Spec 刷新
        spec3 = copy.deepcopy(spec2)
        spec3["use_cases"].append({"id": "UC-3", "title": "第三版新增", "role": "ROLE_C"})
        spec3["use_cases"][0]["title"] = "第三版新增"
        diagram_svg.ensure_svg_diagrams(spec3, d, preserve_custom_svg=True)
        assert "第三版新增" in (d / result["DIAG-00"]).read_text(encoding="utf-8")
        diagram_svg.ensure_svg_diagrams(spec3, d)
        assert manual_path.read_text(encoding="utf-8") != manual, "default mode must overwrite manual DIAG-01"

    rd = _load_module("render_prd_regression", "skills/pm-handoff/scripts/render_prd.py")
    with tempfile.TemporaryDirectory(prefix="pm-os-p003-render-") as td:
        root = Path(td)
        sub = root / "prd" / "sub"
        diag = root / "prd" / "diagrams"
        sub.mkdir(parents=True)
        diag.mkdir(parents=True)
        sample = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
            '<defs><marker id="arrow"><path d="M0 0 L1 1"/></marker></defs>'
            '<path marker-end="url(#arrow)" d="M0 0 L5 5"/><use href="#arrow"/></svg>'
        )
        (diag / "x.svg").write_text(sample, encoding="utf-8")
        rd._SVG_INSTANCE_SEQ = 0
        html1 = rd.md_inline("![图](../diagrams/x.svg)", base_dir=sub, diagrams_dir=diag)
        assert 'id="svg1_arrow"' in html1
        assert "url(#svg1_arrow)" in html1 and 'href="#svg1_arrow"' in html1
        html2 = rd.md_inline("![图](../diagrams/x.svg)", base_dir=sub, diagrams_dir=diag)
        assert 'id="svg2_arrow"' in html2
        assert html1.count('id="svg1_arrow"') == 1 and "svg1_arrow" not in html2

        md = "- ![列表图](../diagrams/x.svg)\n\n| 图 |\n| --- |\n| ![表格图](../diagrams/x.svg) |\n\n> ![引用图](../diagrams/x.svg)"
        body, _ = rd.markdown_to_html(md, base_dir=sub, diagrams_dir=diag)
        assert body.count("<svg") == 3, "list/table/blockquote SVG not inlined"
        ids = re.findall(r'\bid="([^"]+)"', body)
        assert len(ids) == len(set(ids)), "inline SVG ids collided across list/table/blockquote"
        assert "核心业务与架构矢量图" in rd._load_embedded_diagrams(diag)
        escaped, _ = rd.markdown_to_html("<details>\n<summary><img src=x onerror=alert(1)></summary>\n</details>")
        assert "&lt;img" in escaped and "<img src=x" not in escaped
    src = (ROOT / "skills" / "pm-handoff" / "scripts" / "render_prd.py").read_text(encoding="utf-8")
    assert "display: block !important; break-inside" in src
    print("  [PASS] P0-03 diagram stale refresh + SVG id namespacing + inline rendering + summary escaping")


def test_p0_04_spec_lint_closure_and_proto_gates() -> None:
    with tempfile.TemporaryDirectory(prefix="pm-os-p004-") as td:
        root = Path(td)
        qspec = root / "quick.spec.yaml"
        qspec.write_text("meta:\n  id: Q1\n  title: 快闪小工具\n  tier: Quick\n", encoding="utf-8")

        # PROTO-DOM-01 must strip ALL <script> blocks (incl. head CDN script) before checking <body>.
        dom_dir = root / "dom_proto"
        dom_dir.mkdir()
        (dom_dir / "index.html").write_text(
            '<!DOCTYPE html><html><head><script src="https://cdn.tailwindcss.com/3.4.17"></script></head>'
            "<body><main><div>未闭合</main></body></html>",
            encoding="utf-8",
        )
        r = spec_lint.lint_spec(qspec, proto_dir=dom_dir)
        assert any(f["code"] == "PROTO-DOM-01" and f["severity"] == "P0" for f in r.findings), r.findings

        # Single-file HTML must catch visible ERR_* leaks (not just JSX-only).
        lang_dir = root / "lang_proto"
        lang_dir.mkdir()
        (lang_dir / "index.html").write_text(
            "<!DOCTYPE html><html><body><main><div>ERR_PAY_001 支付失败</div></main></body></html>",
            encoding="utf-8",
        )
        rlang = spec_lint.lint_spec(qspec, proto_dir=lang_dir)
        assert any(f["code"] == "PROTO-LANG-01" for f in rlang.findings), rlang.findings

        # React branch must catch workflow process jargon（拍板点 ① / 盲区扫描）.
        react_dir = root / "react_proto"
        (react_dir / "src").mkdir(parents=True)
        (react_dir / "package.json").write_text('{"name":"x"}', encoding="utf-8")
        (react_dir / "src" / "App.tsx").write_text(
            "export default function App(){ return <div>拍板点 ① 盲区扫描</div>; }\n", encoding="utf-8"
        )
        rreact = spec_lint.lint_spec(qspec, proto_dir=react_dir)
        assert any(f["code"] == "PROTO-LANG-01" for f in rreact.findings), rreact.findings

        # _scan_user_pitfalls must also run for single-file HTML at stage=prototype.
        seen_stages = []
        orig_scan = spec_lint._scan_user_pitfalls

        def spy_scan(text, stage, target_kind, spec_path, report):
            seen_stages.append(stage)

        spec_lint._scan_user_pitfalls = spy_scan
        try:
            spec_lint.lint_spec(qspec, proto_dir=lang_dir)
        finally:
            spec_lint._scan_user_pitfalls = orig_scan
        assert "prototype" in seen_stages, seen_stages

        # FLOW-CLOSURE-01: missing business_flows is a P0 for Deep, P1 for Standard.
        deep = root / "deep.spec.yaml"
        deep.write_text("meta:\n  id: D1\n  title: t\n  tier: Deep\n", encoding="utf-8")
        dr = spec_lint.lint_spec(deep)
        assert any(f["code"] == "FLOW-CLOSURE-01" and f["severity"] == "P0" for f in dr.findings), dr.findings
        std = root / "standard.spec.yaml"
        std.write_text("meta:\n  id: S1\n  title: t\n  tier: Standard\n", encoding="utf-8")
        sr = spec_lint.lint_spec(std)
        assert any(f["code"] == "FLOW-CLOSURE-01" and f["severity"] == "P1" for f in sr.findings), sr.findings

        # FLOW-CLOSURE-02 must also read formula_or_constraint / summary.
        for idx, key in enumerate(("formula_or_constraint", "summary")):
            c2 = root / f"c2_{idx}.spec.yaml"
            c2.write_text(
                "meta:\n  id: C2\n  title: t\n  tier: Quick\n"
                "entities:\n"
                "  - id: ENT_ACC\n    name: 账户\n    fields:\n"
                "      - name: account_id\n        type: string\n"
                "      - name: is_archived\n        type: boolean\n"
                "  - id: ENT_RULE\n    name: 规则\n    fields:\n"
                "      - name: account_id\n        type: string\n"
                "business_rules:\n"
                "  - id: BR-1\n    rule: 仅校验名称不为空\n"
                f"    {key}: 归档后下游在途单据保留历史快照，不得静默删除\n"
                "use_cases:\n  - id: UC-1\n    title: 新建规则\n",
                encoding="utf-8",
            )
            c2r = spec_lint.lint_spec(c2)
            assert not any(f["code"] == "FLOW-CLOSURE-02" for f in c2r.findings), (key, c2r.findings)

        # PROTO-DIAGRAM-01 requires all seven diagrams incl. DIAG-00.
        diag_spec_dir = root / "diagtest"
        diag_spec_dir.mkdir()
        ds = diag_spec_dir / "d.spec.yaml"
        ds.write_text("meta:\n  id: DG\n  title: t\n  tier: Quick\n", encoding="utf-8")
        diagrams = diag_spec_dir / "diagrams"
        diagrams.mkdir()
        for i in range(1, 6):
            (diagrams / f"0{i}-DIAG-0{i}-x.svg").write_text("<svg/>", encoding="utf-8")
        dr5 = spec_lint.lint_spec(ds)
        assert any(f["code"] == "PROTO-DIAGRAM-01" for f in dr5.findings), dr5.findings
        (diagrams / "00-DIAG-00-core.svg").write_text("<svg/>", encoding="utf-8")
        (diagrams / "06-DIAG-06-state.svg").write_text("<svg/>", encoding="utf-8")
        dr7 = spec_lint.lint_spec(ds)
        assert not any(f["code"] == "PROTO-DIAGRAM-01" for f in dr7.findings), dr7.findings
    print("  [PASS] P0-04 spec_lint DOM/LANG/pitfalls/FLOW-CLOSURE/7-diagram gates")


def test_p0_05_page_primary_key_and_same_source_bundle() -> None:
    import spec_to_prd

    with tempfile.TemporaryDirectory(prefix="pm-os-p005-") as td:
        root = Path(td)
        spec_path = root / "pk.spec.yaml"
        base_text = (
            "meta:\n  id: PK-1\n  title: 主键对齐\n  tier: Standard\n"
            "page_ledger:\n"
            "  - l1: 交易\n    l2: 售后\n    pages:\n"
            "      - id: refunds\n        name: 售后退款\n        priority: P0\n"
            "        default_state: 默认展示待处理退款\n        entry_from: []\n        uc_refs: [UC-001]\n"
            "use_cases:\n"
            "  - id: UC-001\n    title: 发起退款\n    priority: P0\n    role: ROLE_BUYER\n"
            "    ui_target: refunds#btn-apply-refund\n    steps: [提交退款申请]\n    postconditions: [退款申请已保存]\n    rules: [BR-1]\n"
            "    exceptions:\n"
            "      - category: data\n        error_code: ERR_DATA\n        scenario: 金额为空\n        user_message: 请输入退款金额\n        handling: 拦截\n"
            "      - category: concurrency\n        error_code: ERR_CONCURRENCY\n        scenario: 连点提交\n        user_message: 处理中\n        handling: 防重\n"
            "      - category: permission\n        error_code: ERR_PERMISSION\n        scenario: 越权\n        user_message: 无权操作\n        handling: 拦截\n"
            "business_rules:\n  - id: BR-1\n    formula_or_constraint: 退款金额不得超过可退余额\n"
            "business_flows:\n"
            "  - id: FLOW-PK-1\n    name: 退款主链\n    steps:\n"
            "      - id: S1\n        label: 发起\n        kind: start\n        next: [S2]\n"
            "      - id: S2\n        label: 校验\n        kind: decision\n        branches:\n"
            "          - condition: 成功\n            to: S3\n"
            "          - condition: 失败\n            to: S_ERR\n            is_exception: true\n"
            "      - id: S3\n        label: 完成\n        kind: end\n"
            "      - id: S_ERR\n        label: 退回\n        kind: exception\n        next: [S1]\n"
        )
        spec_path.write_text(base_text, encoding="utf-8")
        spec = loads_yaml(base_text)
        r = spec_lint.lint_spec(spec_path)
        assert not any(f["code"] == "UC-PAGE-01" for f in r.findings), r.findings

        bad_path = root / "bad-pk.spec.yaml"
        bad_path.write_text(base_text.replace("refunds#btn-apply-refund", "not-in-ledger#btn"), encoding="utf-8")
        br = spec_lint.lint_spec(bad_path)
        assert any(f["code"] == "UC-PAGE-01" for f in br.findings), br.findings

        explicit = copy.deepcopy(spec)
        explicit["use_cases"][0]["page_id"] = "refunds"
        explicit["use_cases"][0]["ui_target"] = "btn-apply-refund"
        ex_path = root / "explicit-pk.spec.yaml"
        ex_path.write_text(dumps_yaml(explicit), encoding="utf-8")
        er = spec_lint.lint_spec(ex_path)
        assert not any(f["code"] == "UC-PAGE-01" for f in er.findings), er.findings

        payload = spec_to_prd.build_generated_spec_payload(spec, "abc123def456")
        for key in ("sourceSha256", "stateMachines", "pageSpecs", "functionTree", "businessFlows", "acceptedRisks"):
            assert key in payload, f"missing generated bundle key {key}"
        assert payload["sourceSha256"] == "abc123def456"
        assert "refunds" in payload["pageSpecs"]
        assert "refunds#btn-apply-refund" not in payload["pageSpecs"]
        action = payload["pageSpecs"]["refunds"]["actions"][0]
        assert action["ucId"] == "UC-001"
        assert payload["pageSpecs"]["refunds"]["bizRules"], "business_rules.rule text not attached to pageSpecs"
        assert payload["businessFlows"]
        js = spec_to_prd.compile_js_bundle(spec, "abc123def456")
        assert "window.__PM_OS_SPEC__" in js and '"pageSpecs"' in js and '"sourceSha256"' in js

        inject_html = root / "index.html"
        inject_html.write_text(
            "<html><body><script>\n// PM_OS_SPEC_BUNDLE_START\nwindow.__PM_OS_SPEC__ = null;\n"
            "// PM_OS_SPEC_BUNDLE_END\nconsole.log('ok');\n</script></body></html>",
            encoding="utf-8",
        )
        spec_to_prd.inject_spec_bundle_into_html(inject_html, spec, "abc123def456")
        injected = inject_html.read_text(encoding="utf-8")
        assert "window.__PM_OS_SPEC__ = {" in injected
        assert "window.__PM_OS_SPEC__ = null;" not in injected
        assert "refunds" in injected and "abc123def456" in injected

        md = root / "PRD-主键对齐-v1.0.md"
        js_out = root / "prototype" / "spec-bundle.js"
        inject_cab = root / "cab.html"
        inject_cab.write_text(inject_html.read_text(encoding="utf-8"), encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "skills" / "pm-prd" / "scripts" / "spec_to_prd.py"),
                str(spec_path),
                "-o",
                str(md),
                "--js-out",
                str(js_out),
                "--inject-html",
                str(inject_cab),
                "--skip-lint",
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stderr
        assert js_out.is_file() and "window.__PM_OS_SPEC__" in js_out.read_text(encoding="utf-8")
        assert "window.__PM_OS_SPEC__ = {" in inject_cab.read_text(encoding="utf-8")

    for fp in [ROOT / "skills" / "pm-prototype" / "SKILL.md", ROOT / "commands" / "pm-prototype.md"]:
        t = fp.read_text(encoding="utf-8")
        assert "PRD-<需求名>-v1.0.md" in t, f"{fp} PRD naming not unified"
        assert "<需求名>-PRD.md" not in t
    for fp in list((ROOT / "skills").glob("*/SKILL.md")) + list((ROOT / "commands").glob("*.md")):
        assert "<需求名>-PRD.md" not in fp.read_text(encoding="utf-8"), f"{fp} has stale PRD naming"
    schema = (ROOT / "skills" / "pm-prd" / "assets" / "spec-schema.yaml").read_text(encoding="utf-8")
    assert "page_id:" in schema and "refunds#btn-apply-refund" in schema
    print("  [PASS] P0-05 page_id split + js-out/inject-html + PRD naming unified")


def test_p0_06_handoff_state_guard_fingerprints_and_pure_scan() -> None:
    bh = _load_module("build_handoff_regression", "skills/pm-handoff/scripts/build_handoff.py")
    no_sm = {"meta": {"id": "H-NS", "title": "无状态机"}, "entities": [{"id": "ENT_NOTE", "name": "记录", "fields": []}]}
    sm = {
        "meta": {"id": "H-SM", "title": "有状态机"},
        "entities": [
            {"id": "ENT_ORDER", "name": "订单", "idempotency_key": "order_no", "fields": [{"name": "order_no", "type": "string"}]},
            {"id": "ENT_LOG", "name": "日志", "idempotency_key": "log_no", "fields": [{"name": "log_no", "type": "string"}]},
        ],
        "state_machines": [
            {
                "id": "SM_ORDER",
                "entity": "ENT_ORDER",
                "initial": "pending",
                "terminals": ["done"],
                "states": [{"id": "pending", "type": "initial"}, {"id": "done", "type": "terminal"}],
                "transitions": [{"from": "pending", "to": "done"}],
            }
        ],
        "events": [
            {"id": "EVT-1", "name": "订单完成事件", "state_machine": "SM_ORDER", "delivery_mode": "async_mq"},
            {"id": "EVT-2", "name": "跨实体通用通知事件", "delivery_mode": "async_mq"},
        ],
    }
    with tempfile.TemporaryDirectory(prefix="pm-os-p006-") as td:
        root = Path(td)
        p1 = root / "single"
        (p1 / "prototype").mkdir(parents=True)
        (p1 / "docs" / "02-prd").mkdir(parents=True)
        (p1 / "prototype" / "index.html").write_text("<html><body>mobile shell</body></html>", encoding="utf-8")
        no_sm_path = p1 / "docs" / "02-prd" / "no_sm.spec.yaml"
        no_sm_path.write_text(dumps_yaml(no_sm), encoding="utf-8")
        c1, _ = bh._scan_project_checks(p1, spec_path=no_sm_path, spec=no_sm)
        assert dict(c1)["状态机 Guard"] is True, "C 端无状态机原型被误杀"

        sm_path = p1 / "docs" / "02-prd" / "sm.spec.yaml"
        sm_path.write_text(dumps_yaml(sm), encoding="utf-8")
        c2, _ = bh._scan_project_checks(p1, spec_path=sm_path, spec=sm)
        assert dict(c2)["状态机 Guard"] is False, "有状态机 Spec 缺 Guard 应拦截"
        (p1 / "prototype" / "index.html").write_text(
            "<html><script>window.__PM_OS_SPEC__ = null;</script><body>ok</body></html>", encoding="utf-8"
        )
        c2b, _ = bh._scan_project_checks(p1, spec_path=sm_path, spec=sm)
        assert dict(c2b)["状态机 Guard"] is False, "未注入真实状态机的被动 __PM_OS_SPEC__ 不得通过"
        sm_sha = hashlib.sha256(sm_path.read_bytes()).hexdigest()[:12]
        (p1 / "prototype" / "index.html").write_text(
            f'<html><script>window.__PM_OS_SPEC__ = {{"sourceSha256": "{sm_sha}", "stateMachines": [{{"id": "SM_ORDER"}}]}};</script><body>ok</body></html>',
            encoding="utf-8",
        )
        c3, _ = bh._scan_project_checks(p1, spec_path=sm_path, spec=sm)
        assert dict(c3)["状态机 Guard"] is True, "真实注入 __PM_OS_SPEC__ 状态机产物应通过"
        assert dict(c3)["同源指纹一致"] is True
        (p1 / "docs" / "06-handoff").mkdir(parents=True, exist_ok=True)
        (p1 / "docs" / "06-handoff" / "PRD-x-v1.0.html").write_text(
            "<p>源规格指纹：<code>deadbeef1234</code></p>", encoding="utf-8"
        )
        assert bh._compiled_artifacts_fingerprint_ok(p1, sm_sha) is False, "过期的 HTML PRD 指纹应拦截"
        (p1 / "docs" / "06-handoff" / "PRD-x-v1.0.html").write_text(
            f"<p>源规格指纹：<code>{sm_sha}</code></p>", encoding="utf-8"
        )
        assert bh._compiled_artifacts_fingerprint_ok(p1, sm_sha) is True

        p2 = root / "react"
        (p2 / "prototype" / "src").mkdir(parents=True)
        (p2 / "docs" / "02-prd").mkdir(parents=True)
        (p2 / "docs" / "06-handoff").mkdir(parents=True)
        (p2 / "prototype" / "package.json").write_text("{}", encoding="utf-8")
        (p2 / "prototype" / "src" / "spec-generated.ts").write_text(
            "export const SOURCE_SPEC_SHA256 = 'starter-template';\n", encoding="utf-8"
        )
        c4, _ = bh._scan_project_checks(p2, spec_path=sm_path, spec=sm)
        assert dict(c4)["状态机 Guard"] is False, "starter-template Guard 不得放行"
        assert dict(c4)["同源指纹一致"] is False
        expected = hashlib.sha256(sm_path.read_bytes()).hexdigest()[:12]
        (p2 / "prototype" / "src" / "spec-generated.ts").write_text(
            f'export const SOURCE_SPEC_SHA256 = "{expected}";\n', encoding="utf-8"
        )
        c5, _ = bh._scan_project_checks(p2, spec_path=sm_path, spec=sm)
        assert dict(c5)["状态机 Guard"] is True
        assert dict(c5)["同源指纹一致"] is True
        (p2 / "docs" / "02-prd" / "PRD-x-v1.0.md").write_text("源规格指纹：`deadbeef1234`", encoding="utf-8")
        assert bh._compiled_artifacts_fingerprint_ok(p2, expected) is False
        (p2 / "docs" / "02-prd" / "PRD-x-v1.0.md").write_text(f"源规格指纹：`{expected}`", encoding="utf-8")
        (p2 / "docs" / "06-handoff" / "openapi.yaml").write_text(
            "info:\n  x-source-spec-sha256: deadbeef1234\n", encoding="utf-8"
        )
        assert bh._compiled_artifacts_fingerprint_ok(p2, expected) is False

        # Diagram copy must not happen inside read-only scan.
        p3 = root / "diagram"
        (p3 / "docs" / "02-prd" / "diagrams").mkdir(parents=True)
        (p3 / "docs" / "06-handoff").mkdir(parents=True)
        (p3 / "docs" / "02-prd" / "diagrams" / "00-DIAG-00-core.svg").write_text("<svg/>", encoding="utf-8")
        (p3 / "docs" / "06-handoff" / "PRD-x.md").write_text("![x](diagrams/00-DIAG-00-core.svg)", encoding="utf-8")
        quick = p3 / "quick.md"
        quick.write_text("# quick\n", encoding="utf-8")
        bh._scan_project_checks(p3, quick_prd=quick)
        assert not (p3 / "docs" / "06-handoff" / "diagrams").exists(), "read-only scan copied diagrams"
        bh.sync_handoff_diagrams(p3)
        assert (p3 / "docs" / "06-handoff" / "diagrams" / "00-DIAG-00-core.svg").is_file()

        # Unbound events must be listed once under 通用/跨实体事件, not attached to every entity.
        p4 = root / "events"
        p4.mkdir()
        sm_event_path = p4 / "sm_event.spec.yaml"
        sm_event_path.write_text(dumps_yaml(sm), encoding="utf-8")
        md, _ = bh.build_handoff_markdown_with_status(sm, sm_event_path, p4)
        order_row = next(line for line in md.splitlines() if line.startswith("| `ENT_ORDER`"))
        log_row = next(line for line in md.splitlines() if line.startswith("| `ENT_LOG`"))
        assert "EVT-1" in order_row and "EVT-2" not in order_row
        assert "EVT-2" not in log_row
        assert "通用/跨实体事件" in md
        assert "EVT-2" in md.split("### 通用/跨实体事件")[1]

        # Narrow stray-script regex: normal migrations are allowed, temp apply_* patches are still dirty.
        p5 = root / "dirty"
        (p5 / "scripts").mkdir(parents=True)
        qpath = p5 / "quick.md"
        qpath.write_text("# 快闪\n", encoding="utf-8")
        (p5 / "scripts" / "apply_migration_2026.py").write_text("# migration\n", encoding="utf-8")
        cd1, _ = bh._scan_project_checks(p5, quick_prd=qpath)
        assert dict(cd1)["目录洁净"] is True, "正常迁移脚本被误杀"
        (p5 / "scripts" / "apply_hotfix.py").write_text("# temp\n", encoding="utf-8")
        cd2, _ = bh._scan_project_checks(p5, quick_prd=qpath)
        assert dict(cd2)["目录洁净"] is False

        local_yaml = ROOT / "skills" / "pm-handoff" / "scripts" / "yaml_lite.py"
        assert local_yaml.is_file()
        assert local_yaml.read_bytes() == (ROOT / "skills" / "pm-prd" / "scripts" / "yaml_lite.py").read_bytes()
        standalone = root / "standalone"
        standalone.mkdir()
        shutil.copy2(ROOT / "skills" / "pm-handoff" / "scripts" / "build_handoff.py", standalone / "build_handoff.py")
        shutil.copy2(local_yaml, standalone / "yaml_lite.py")
        proc = subprocess.run(
            [sys.executable, "-c", "import build_handoff; print(build_handoff.loads_yaml('a: 1')['a'])"],
            cwd=str(standalone),
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": ""},
        )
        assert proc.returncode == 0 and proc.stdout.strip() == "1", proc.stderr
    print("  [PASS] P0-06 handoff state guard + fingerprints + pure scan + event binding + local yaml_lite")


def test_p0_07_attack_generator_matrix_concurrency_and_idor() -> None:
    gen = _load_module("gen_attack_tests_regression", "skills/pm-redteam/scripts/gen_attack_tests.py")
    if "pytest" not in sys.modules:
        import types

        stub = types.ModuleType("pytest")
        stub.mark = types.SimpleNamespace(parametrize=lambda *a, **kw: (lambda fn: fn))
        stub.skip = lambda msg="": None
        sys.modules["pytest"] = stub

    bad_matrix = {
        "meta": {"id": "MX-1"},
        "decision_matrices": [
            {
                "id": "DM-1",
                "x_values": ["A", "B"],
                "y_values": ["X", "Y"],
                "cells": {"X|A": "a", "X|B": "b", "Y|A": "c"},  # missing Y|B
            }
        ],
    }
    py = gen.generate_pytest_attacks(bad_matrix)
    ns = {}
    exec(compile(py, "generated-matrix.py", "exec"), ns)
    try:
        ns["test_spec_model_event_pairing_and_matrices"]()
    except AssertionError as exc:
        assert "Y|B" in str(exc), str(exc)
    else:
        raise AssertionError("missing x_values/y_values cartesian cell was not caught")
    bad_matrix["decision_matrices"][0]["cells"]["Y|B"] = "d"
    ns = {}
    exec(compile(gen.generate_pytest_attacks(bad_matrix), "generated-matrix-ok.py", "exec"), ns)
    ns["test_spec_model_event_pairing_and_matrices"]()

    term_spec = {
        "meta": {"id": "TERM-1"},
        "state_machines": [
            {
                "id": "SM1",
                "states": [{"id": "a", "type": "normal"}, {"id": "b", "type": "normal"}],
                "terminals": ["b"],
                "transitions": [{"from": "a", "to": "b"}],
            }
        ],
    }
    ns = {}
    exec(compile(gen.generate_pytest_attacks(term_spec), "generated-term.py", "exec"), ns)
    ns["test_spec_model_state_machine_invariants"]()

    two_sm = {
        "meta": {"id": "MULTI-1"},
        "entities": [{"id": "ENT_ORDER", "name": "订单"}],
        "state_machines": [
            {"id": "SM_PAY", "entity": "ENT_ORDER", "states": [{"id": "a"}, {"id": "b"}], "terminals": ["b"], "transitions": [{"from": "a", "to": "b"}]},
            {"id": "SM_FULFILL", "entity": "ENT_ORDER", "states": [{"id": "c"}, {"id": "d"}], "terminals": ["d"], "transitions": [{"from": "c", "to": "d"}]},
        ],
    }
    multi_txt = gen.generate_pytest_attacks(two_sm)
    assert "/api/v1/order/{item_id}/sm-pay/transitions/{dst}" in multi_txt
    assert "/api/v1/order/{item_id}/sm-fulfill/transitions/{dst}" in multi_txt
    assert "def _prepare_source_state" in multi_txt

    perm_spec = {
        "meta": {"id": "PERM-1"},
        "roles": [{"id": "ROLE_A", "data_scope": "tenant_id == ctx.tenant_id"}],
        "use_cases": [
            {
                "id": "UC-1",
                "exceptions": [
                    {"category": "permission", "scenario": "跨租户越权", "user_message": "您无权访问该数据"}
                ],
            }
        ],
    }
    perm_txt = gen.generate_pytest_attacks(perm_spec)
    assert "ROLE_DATA_SCOPES" in perm_txt and "PERMISSION_CASES" in perm_txt
    assert "test_live_breaker_idor_cross_scope_contract_403" in perm_txt
    assert "role_scopes" not in perm_txt  # generated fixture carries actual values, not a placeholder
    ns = {}
    exec(compile(perm_txt, "generated-perm.py", "exec"), ns)
    ns["test_spec_model_role_data_scope_and_permission_contract"]()

    pw_spec = {
        "meta": {"id": "PW-1", "title": "退款原型"},
        "use_cases": [
            {
                "id": "UC-001",
                "priority": "P0",
                "title": "发起退款",
                "ui_target": "refunds#btn-apply-refund",
                "exceptions": [{"category": "concurrency", "scenario": "连续双击提交退款"}],
            }
        ],
        "ai_spec": {
            "agent_tools": [
                {"name": "tool_create_payment_draft", "access": "write_high_risk", "require_human_confirm": True}
            ]
        },
    }
    pw = gen.generate_playwright_spec(pw_spec)
    assert 'data-nav-id="${"refunds"}"' in pw
    assert 'data-nav-id="${"refunds#btn-apply-refund"}"' not in pw
    assert "toBeVisible()" in pw and "toBeAttached()" not in pw
    assert "badgeText" in pw
    assert "test.skip(" in pw and "未验证业务结果" in pw
    assert "hasStateDelta" not in pw and "force: true" not in pw
    assert "toContainText(value)" in pw and "page.context().newPage()" in pw
    assert "AI-GATE" in pw and "confirmHit" in pw and "cancelBtn" in pw and "refusalHit" in pw
    print("  [PASS] P0-07 attack matrix y/x + terminals + multi-SM path + fixture + 403 IDOR + PW assertions")


def test_p0_08_spec_diff_full_blocks_and_baseline_extractors() -> None:
    import spec_to_prd

    sd = _load_module("spec_diff_regression", "skills/pm-change/scripts/spec_diff.py")
    be = _load_module("baseline_extract_regression", "skills/pm-change/scripts/baseline_extract.py")

    base = {
        "meta": {
            "id": "BASE",
            "title": "基线",
            "systems": [{"id": "SYS_1", "name": "后台", "terminal": "PC_WEB"}],
            "out_of_scope": ["旧边界"],
            "rollout": {"feature_flag": "flag_a", "rollback_plan": "关开关"},
            "accepted_risks": [{"id": "RISK-1", "scene": "场景", "risk": "旧风险", "user_decision": "接受"}],
        },
        "algorithms": [{"id": "ALG-1", "name": "分摊算法", "formula": "a + b"}],
        "accounting_rules": [{"id": "AR-1", "scene": "退款", "debit": "借", "credit": "贷"}],
        "business_flows": [{"id": "FLOW-1", "name": "主链", "steps": [{"id": "S1"}]}],
        "configs": [{"key": "K-1", "name": "阈值", "default_value": "1"}],
        "page_ledger": [{"l1": "交易", "l2": "售后", "pages": [{"id": "p1", "name": "退款页", "entry_from": []}]}],
        "metrics_catalog": [{"id": "MET-1", "name": "退款率", "formula": "a/b"}],
        "nfr_sla": {"peak_tps": "100", "latency_p95": "<300ms"},
        "master_data": [{"entity_ref": "ENT_A", "scope": "旧范围"}],
        "business_rules": [{"id": "BR-1", "title": "规则", "rule": "旧规则"}],
        "decision_matrices": [{"id": "DM-1", "name": "矩阵", "x_values": ["A"], "y_values": ["X"], "cells": {"X|A": "v"}}],
        "state_machines": [
            {
                "id": "SM-1",
                "states": [{"id": "a", "type": "initial"}, {"id": "b", "type": "terminal"}],
                "terminals": ["b"],
                "transitions": [{"from": "a", "to": "b", "side_effects": ["旧副作用"]}],
            }
        ],
        "use_cases": [
            {
                "id": "UC-1",
                "title": "用例",
                "steps": ["s1"],
                "exceptions": [],
                "rules": [],
                "role": "R1",
                "role_refs": ["R1"],
                "events": [],
                "input_fields": [],
                "preconditions": [],
                "postconditions": [],
                "priority": "P0",
                "ui_target": "p1#btn",
            }
        ],
    }

    def expect_change(mut, kind: str, level: str | None = None) -> None:
        target = copy.deepcopy(base)
        mut(target)
        diff = sd.diff_specs(base, target)
        assert any(c["kind"] == kind for c in diff["changes"]), (kind, diff["changes"])
        if level is not None:
            assert diff["change_level"] == level, (kind, diff["change_level"], diff["changes"])

    expect_change(lambda t: t["algorithms"][0].__setitem__("formula", "a+b+1"), "algorithm", "HEAVY")
    expect_change(lambda t: t["accounting_rules"][0].__setitem__("debit", "新借"), "accounting_rule", "HEAVY")
    expect_change(lambda t: t["business_flows"][0].__setitem__("name", "新主链"), "business_flow", "HEAVY")
    expect_change(lambda t: t["configs"][0].__setitem__("default_value", "2"), "config", "STANDARD")
    expect_change(lambda t: t["page_ledger"][0]["pages"][0].__setitem__("default_state", "默认筛选"), "page", "STANDARD")
    expect_change(lambda t: t["metrics_catalog"][0].__setitem__("formula", "a/(b+1)"), "metric", "STANDARD")
    expect_change(lambda t: t["nfr_sla"].__setitem__("peak_tps", "200"), "nfr_sla", "STANDARD")
    expect_change(lambda t: t["master_data"][0].__setitem__("scope", "新范围"), "master_data")
    expect_change(lambda t: t["meta"]["systems"][0].__setitem__("name", "后台2"), "system")
    expect_change(lambda t: t["meta"]["out_of_scope"].append("新增边界"), "out_of_scope")
    expect_change(lambda t: t["meta"]["rollout"].__setitem__("feature_flag", "flag_b"), "rollout")
    expect_change(lambda t: t["meta"]["accepted_risks"][0].__setitem__("risk", "新风险"), "accepted_risk")
    expect_change(lambda t: t["business_rules"][0].__setitem__("rule", "新规则"), "business_rule", "HEAVY")
    expect_change(lambda t: t["state_machines"][0]["transitions"][0].__setitem__("side_effects", ["新副作用"]), "transition_side_effect", "HEAVY")
    expect_change(lambda t: t["use_cases"][0].__setitem__("role_refs", ["R2"]), "use_case", "HEAVY")

    # Non-dict cells must not crash the diff.
    bad_cells = copy.deepcopy(base)
    bad_cells["decision_matrices"][0]["cells"] = ["not", "a", "dict"]
    bad_diff = sd.diff_specs(base, bad_cells)
    assert any(c["kind"] == "decision_matrix_cells" for c in bad_diff["changes"]), bad_diff["changes"]
    assert bad_diff["change_level"] == "HEAVY"

    # Entity id matching must not confuse ENT_ORDER with ENT_ORDER_ITEM.
    assert not sd._contains_id_token('{"id": "ENT_ORDER_ITEM"}', "ENT_ORDER")
    assert sd._contains_id_token('{"id": "ENT_ORDER"}', "ENT_ORDER")
    b2 = {
        "entities": [
            {"id": "ENT_ORDER", "name": "订单", "fields": [{"name": "a", "type": "string", "required": False}]},
            {"id": "ENT_ORDER_ITEM", "name": "明细", "fields": []},
        ],
        "use_cases": [{"id": "UC-ITEM", "title": "明细", "role": "R", "role_refs": [], "rules": [], "events": [], "ui_target": "p#x"}],
    }
    t2 = copy.deepcopy(b2)
    t2["entities"][0]["fields"][0]["type"] = "bigint"
    d2 = sd.diff_specs(b2, t2)
    assert "UC-ITEM" not in d2["blast_radius"]["affected_use_cases"], d2["blast_radius"]

    with tempfile.TemporaryDirectory(prefix="pm-os-p008-") as td:
        root = Path(td)

        # Recover state machines / events / business rules / roles from existing Spec first.
        p_spec = root / "specproj"
        (p_spec / "docs" / "02-prd").mkdir(parents=True)
        existing = {
            "meta": {"id": "EXIST"},
            "roles": [{"id": "ROLE_A", "name": "角色A", "data_scope": "tenant"}],
            "state_machines": [{"id": "SM_EXIST", "states": [{"id": "a"}], "terminals": ["a"], "transitions": []}],
            "events": [{"id": "EVT-X", "name": "事件"}],
            "business_rules": [{"id": "BR-X", "rule": "旧规则"}],
        }
        (p_spec / "docs" / "02-prd" / "existing.spec.yaml").write_text(dumps_yaml(existing), encoding="utf-8")
        b_spec = be.extract_baseline(p_spec)
        assert b_spec["roles"] == existing["roles"]
        assert b_spec["state_machines"] == existing["state_machines"]
        assert b_spec["events"] == existing["events"]
        assert b_spec["business_rules"] == existing["business_rules"]

        # Fallback to prototype/src/spec-generated.ts when no spec yaml exists.
        p_ts = root / "tsproj"
        (p_ts / "prototype" / "src").mkdir(parents=True)
        ts_spec = {
            "meta": {"id": "TS-1", "title": "TS 基线"},
            "entities": [{"id": "ENT_ORDER", "name": "订单", "fields": [{"name": "id", "type": "string", "required": True}]}],
            "state_machines": [
                {
                    "id": "SM_ORDER",
                    "entity": "ENT_ORDER",
                    "initial": "pending",
                    "terminals": ["done"],
                    "states": [{"id": "pending", "type": "initial"}, {"id": "done", "type": "terminal"}],
                    "transitions": [{"from": "pending", "to": "done"}],
                }
            ],
            "business_rules": [{"id": "BR-1", "rule": "退款额度不得超过实付金额"}],
            "page_ledger": [{"l1": "交易", "pages": [{"id": "home", "name": "首页"}]}],
            "use_cases": [
                {
                    "id": "UC-1",
                    "title": "查看首页",
                    "priority": "P0",
                    "ui_target": "home#btn",
                    "rules": ["BR-1"],
                    "exceptions": [],
                    "input_fields": [],
                    "acceptance_criteria": [],
                }
            ],
        }
        (p_ts / "prototype" / "src" / "spec-generated.ts").write_text(
            spec_to_prd.compile_typescript(ts_spec, "deadbeef"), encoding="utf-8"
        )
        b_ts = be.extract_baseline(p_ts)
        assert any(sm.get("id") == "SM_ORDER" for sm in b_ts["state_machines"]), b_ts["state_machines"]
        assert any("退款额度" in str(r.get("rule") or r.get("title") or "") for r in b_ts["business_rules"]), b_ts["business_rules"]

        # SQL inline comments & multi-word types.
        p_sql = root / "sqlproj"
        p_sql.mkdir()
        (p_sql / "schema.sql").write_text(
            "CREATE TABLE orders (\n"
            "  id BIGINT PRIMARY KEY,\n"
            "  status TEXT NOT NULL, -- not unique\n"
            "  amount DOUBLE PRECISION NOT NULL,\n"
            "  updated_at TIMESTAMP WITH TIME ZONE NOT NULL,\n"
            "  note TEXT DEFAULT 'https://example.com' -- keep url\n"
            ");\n",
            encoding="utf-8",
        )
        sql_ents = be.extract_sql_entities(p_sql)
        fmap = {f["name"]: f for f in sql_ents[0]["fields"]}
        assert fmap["status"]["unique"] is False, "inline -- not unique comment leaked into UNIQUE"
        assert fmap["amount"]["type"] == "double precision", fmap["amount"]
        assert fmap["updated_at"]["type"] == "timestamp with time zone", fmap["updated_at"]

        # Prisma comments with braces must not truncate the model.
        p_prisma = root / "prismaproj"
        p_prisma.mkdir()
        (p_prisma / "schema.prisma").write_text(
            "model User {\n"
            "  id String @id\n"
            "  // comment with stray } and { braces\n"
            "  name String\n"
            "}\n"
            "model Order {\n"
            "  id String @id\n"
            "}\n",
            encoding="utf-8",
        )
        pr_ents = {e["id"]: e for e in be.extract_prisma_entities(p_prisma)}
        assert {f["name"] for f in pr_ents["ENT_USER"]["fields"]} == {"id", "name"}, pr_ents["ENT_USER"]

        # TS URL comments preserved and nested objects flattened with parent prefix.
        p_types = root / "typesproj"
        p_types.mkdir()
        (p_types / "models.ts").write_text(
            "export interface DemoConfig {\n"
            "  callbackUrl: string; // https://example.com/docs\n"
            "  nested: {\n"
            "    foo: string;\n"
            "    bar?: number;\n"
            "  };\n"
            "  end: boolean;\n"
            "}\n",
            encoding="utf-8",
        )
        ts_ents = be.extract_ts_interfaces(p_types)
        demo = next(e for e in ts_ents if e["name"] == "DemoConfig")
        names = {f["name"] for f in demo["fields"]}
        assert {"callbackUrl", "nested.foo", "nested.bar", "end"} <= names, names
        assert "foo" not in names and "bar" not in names
        cb = next(f for f in demo["fields"] if f["name"] == "callbackUrl")
        assert cb["type"] == "string", cb

        # OpenAPI $ref / allOf / oneOf resolution.
        p_oa = root / "oaproj"
        p_oa.mkdir()
        oa_doc = {
            "openapi": "3.0.3",
            "components": {
                "schemas": {
                    "Base": {
                        "type": "object",
                        "properties": {"id": {"type": "string"}, "created_at": {"type": "string", "format": "date-time"}},
                        "required": ["id"],
                    },
                    "RefUser": {
                        "allOf": [
                            {"$ref": "#/components/schemas/Base"},
                            {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
                        ]
                    },
                    "Choice": {
                        "oneOf": [
                            {"$ref": "#/components/schemas/Base"},
                            {"type": "object", "properties": {"extra": {"type": "integer"}}, "required": ["extra"]},
                        ]
                    },
                }
            },
            "paths": {},
        }
        (p_oa / "openapi.yaml").write_text(dumps_yaml(oa_doc), encoding="utf-8")
        oa_ents = {e["id"]: e for e in be.extract_openapi(p_oa)[0]}
        assert {"id", "created_at", "name"} <= {f["name"] for f in oa_ents["ENT_REF_USER"]["fields"]}, oa_ents.get("ENT_REF_USER")
        assert {"id", "created_at", "extra"} <= {f["name"] for f in oa_ents["ENT_CHOICE"]["fields"]}, oa_ents.get("ENT_CHOICE")
    print("  [PASS] P0-08 spec_diff full-block levels + baseline spec/TS/SQL/Prisma/OpenAPI recovery")


def test_b2_01_closure_gates_and_waivers() -> None:
    """CLOSURE-01~06 正负向门禁与显式 waiver 必须都生效。"""
    def base_spec() -> dict:
        return {
            "meta": {"id": "CLOSE-BASE-1", "title": "闭环基线", "tier": "standard"},
            "roles": [{"id": "ROLE_A", "name": "业务员"}],
            "entities": [{"id": "ENT_X", "name": "记录", "fields": [{"name": "record_id", "type": "string"}]}],
            "business_rules": [{"id": "BR-1", "rule": "仅允许创建并查询当前记录"}],
            "use_cases": [{
                "id": "UC-1", "title": "创建并查询记录", "priority": "P0",
                "role": "ROLE_A", "ui_target": "home#btn-submit",
                "steps": ["创建 ENT_X 记录并保存", "查询 ENT_X 记录列表"],
                "exceptions": [
                    {"category": "data", "scenario": "内容为空", "handling": "拦截"},
                    {"category": "concurrency", "scenario": "重复提交", "handling": "幂等拦截"},
                    {"category": "permission", "scenario": "越权", "handling": "拒绝"},
                ],
                "rules": ["BR-1"],
            }],
            "business_flows": [{
                "id": "FLOW-1", "name": "记录闭环",
                "steps": [
                    {"id": "S1", "label": "发起", "page": "home", "kind": "start", "next": ["S2"]},
                    {"id": "S2", "label": "校验", "page": "home", "kind": "decision",
                     "branches": [{"condition": "通过", "to": "S3"}, {"condition": "失败", "to": "E1", "is_exception": True}]},
                    {"id": "S3", "label": "完成", "page": "home", "kind": "end"},
                    {"id": "E1", "label": "异常", "page": "home", "kind": "exception", "next": ["S1"]},
                ],
            }],
            "page_ledger": [{"l1": "首页", "l2": "记录", "pages": [{"id": "home", "name": "记录首页"}]}],
        }

    with tempfile.TemporaryDirectory(prefix="pm-os-b201-") as td:
        def lint_obj(spec: dict, name: str):
            p = Path(td) / f"{name}.spec.yaml"
            p.write_text(dumps_yaml(spec), encoding="utf-8")
            return spec_lint.lint_spec(p)

        baseline = lint_obj(base_spec(), "baseline")
        assert not [f for f in baseline.findings if f["code"].startswith("CLOSURE-")], baseline.findings

        # CLOSURE-01：业务角色必须被 UC.role/role_refs 引用；外部只读虚拟角色豁免；waiver 留痕。
        s = base_spec()
        s["roles"].append({"id": "ROLE_UNUSED", "name": "悬空业务角色"})
        s["roles"].append({"id": "ROLE_EXT", "name": "外部监听", "role_type": "external_readonly"})
        r = lint_obj(s, "c01_missing")
        assert any(f["code"] == "CLOSURE-01" and f["location"] == "roles.ROLE_UNUSED" and f["severity"] == "P0" for f in r.findings), r.findings
        assert not any(f["code"] == "CLOSURE-01" and "ROLE_EXT" in f["location"] for f in r.findings), r.findings
        approval = {"scope": "本期", "owner": "测试负责人", "approval": "TEST-1",
                    "compensation": "人工复核", "expires_on": "2099-12-31"}
        s["meta"]["waived_assertions"] = [{**approval, "id": "CLOSURE-01", "reason": "线下人工承接，负责人已签字并约定下迭代接入"}]
        r = lint_obj(s, "c01_waived")
        assert not any(f["code"] == "CLOSURE-01" for f in r.findings), r.findings
        assert any("CLOSURE-01(" in x for x in r.stats.get("waived_assertions", [])), r.stats

        # CLOSURE-02：每条 transition 必须能追溯到 use_cases / events / timeout_rule。
        s = base_spec()
        s["state_machines"] = [{
            "id": "SM_X", "entity": "ENT_X", "initial": "a", "terminals": ["b"],
            "states": [{"id": "a", "type": "normal"}, {"id": "b", "type": "terminal"}],
            "transitions": [{"from": "a", "to": "b", "trigger": "神秘回调触发完成", "guard": "ok"}],
        }]
        r = lint_obj(s, "c02_trigger")
        assert any(f["code"] == "CLOSURE-02" and f["severity"] == "P1" and "神秘回调" in f["message"] for f in r.findings), r.findings
        s["use_cases"][0]["steps"].append("收到神秘回调触发完成后落终态")
        r = lint_obj(s, "c02_trigger_ok")
        assert not any(f["code"] == "CLOSURE-02" for f in r.findings), r.findings

        # CLOSURE-02：多前驱中间态的失败出口必须覆盖所有前驱，或收敛人工/终态。
        s = base_spec()
        s["state_machines"] = [{
            "id": "SM_MULTI", "entity": "ENT_X", "initial": "a", "terminals": ["done"],
            "states": [
                {"id": "a", "type": "normal"}, {"id": "c", "type": "normal"},
                {"id": "processing", "type": "intermediate", "timeout_rule": "30 分钟超时自动回退"},
                {"id": "done", "type": "terminal"},
            ],
            "transitions": [
                {"from": "a", "to": "c", "trigger": "进入分支", "guard": "g"},
                {"from": "a", "to": "processing", "trigger": "首次提交", "guard": "g"},
                {"from": "c", "to": "processing", "trigger": "二次提交", "guard": "g"},
                {"from": "processing", "to": "done", "trigger": "办理成功", "guard": "g"},
                {"from": "processing", "to": "a", "trigger": "办理失败且此前无部分完成", "guard": "g", "is_reverse": True},
            ],
        }]
        r = lint_obj(s, "c02_symmetry")
        assert any(f["code"] == "CLOSURE-02" and "未覆盖前驱" in f["message"] for f in r.findings), r.findings
        s["state_machines"][0]["transitions"].append({
            "from": "processing", "to": "c", "trigger": "办理失败且已有部分完成", "guard": "g", "is_reverse": True,
        })
        r = lint_obj(s, "c02_symmetry_ok")
        assert not any(f["code"] == "CLOSURE-02" and "未覆盖前驱" in f["message"] for f in r.findings), r.findings

        # CLOSURE-03：核心实体缺产生 P0；master_data 引用必须说明归档/停用承接。
        s = base_spec()
        s["entities"].append({"id": "ENT_ORPHAN", "name": "孤儿实体", "fields": [{"name": "orphan_id", "type": "string"}]})
        r = lint_obj(s, "c03_orphan")
        assert any(f["code"] == "CLOSURE-03" and f["severity"] == "P0" and "ENT_ORPHAN" in f["location"] for f in r.findings), r.findings

        s = base_spec()
        s["entities"].append({"id": "ENT_SUPPLIER", "name": "供应商主数据", "fields": [{"name": "supplier_id", "type": "string"}]})
        s["entities"][0]["fields"].append({"name": "supplier_id", "type": "string"})
        s["master_data"] = [{"entity_ref": "ENT_SUPPLIER"}]
        r = lint_obj(s, "c03_master")
        assert any(f["code"] == "FLOW-CLOSURE-02" and "ENT_SUPPLIER" in f["location"] for f in r.findings), r.findings
        assert any(f["code"] == "CLOSURE-03" and "归档/停用未闭环" in f["message"] for f in r.findings), r.findings
        s["business_rules"].append({"id": "BR-2", "rule": "供应商归档/停用后，下游在途单据继续引用历史快照，新建单据禁止选择失效供应商"})
        r = lint_obj(s, "c03_master_ok")
        assert not any(f["code"] == "FLOW-CLOSURE-02" and "ENT_SUPPLIER" in f["location"] for f in r.findings), r.findings
        assert not any(f["code"] == "CLOSURE-03" and "归档/停用未闭环" in f["message"] for f in r.findings), r.findings

        # CLOSURE-04：异步 MQ/人工补偿必须配运维补偿 UC；阈值无 configs 强提醒。
        s = base_spec()
        s["events"] = [{"id": "EVT-1", "name": "异步补偿事件", "direction": "forward", "delivery_mode": "async_mq"}]
        r = lint_obj(s, "c04_async")
        assert any(f["code"] == "CLOSURE-04" and f["severity"] == "P1" and "异常补偿" in f["message"] for f in r.findings), r.findings
        s["roles"].append({"id": "ROLE_OPS", "name": "财务运维专员"})
        s["use_cases"].append({
            "id": "UC-OPS", "title": "异常补偿、重试与人工干预", "priority": "P1", "role": "ROLE_OPS",
            "ui_target": "home#btn-ops", "steps": ["运维对死信队列发起补偿重试并人工干预"],
        })
        r = lint_obj(s, "c04_async_ok")
        assert not any(f["code"] == "CLOSURE-04" and "异常补偿" in f["message"] for f in r.findings), r.findings

        s = base_spec()
        s["business_rules"][0]["rule"] = "订单金额超过 10000 元需人工审批"
        r = lint_obj(s, "c04_numeric")
        assert any(f["code"] == "CLOSURE-04" and f["severity"] == "P1" and "configs" in f["message"] for f in r.findings), r.findings
        s["configs"] = [{"key": "order.manual_threshold", "name": "人工审批阈值", "default_value": "10000"}]
        r = lint_obj(s, "c04_numeric_ok")
        assert not any(f["code"] == "CLOSURE-04" and "configs" in f["message"] for f in r.findings), r.findings

        # CLOSURE-05：Standard/Deep 缺 page_ledger、P0 主键未命中、资金领域无矩阵均 P0。
        s = base_spec()
        del s["page_ledger"]
        r = lint_obj(s, "c05_no_ledger")
        assert any(f["code"] == "CLOSURE-05" and f["severity"] == "P0" and "page_ledger" in f["message"] for f in r.findings), r.findings
        s = base_spec()
        s["use_cases"][0]["ui_target"] = "missing-page#btn-submit"
        r = lint_obj(s, "c05_bad_page")
        assert any(f["code"] == "CLOSURE-05" and f["severity"] == "P0" and "未命中 page_ledger" in f["message"] for f in r.findings), r.findings

        s = base_spec()
        s["entities"][0]["idempotency_key"] = "record_id"
        s["business_rules"][0]["rule"] = "退款申请需校验可退余额并幂等处理"
        r = lint_obj(s, "c05_matrix")
        assert any(f["code"] == "CLOSURE-05" and f["severity"] == "P0" and f["location"] == "decision_matrices" for f in r.findings), r.findings
        s["meta"]["matrix_waiver"] = "临时"
        r = lint_obj(s, "c05_legacy_waiver")
        assert any(f["code"] == "CLOSURE-05" and f["location"] == "decision_matrices" for f in r.findings), r.findings
        del s["meta"]["matrix_waiver"]
        s["meta"]["waived_assertions"] = [{**approval, "id": "CLOSURE-05", "reason": "单笔退款不存在多态叠加，已确认人工复核 SOP"}]
        r = lint_obj(s, "c05_matrix_waived")
        assert not any(f["code"] == "CLOSURE-05" for f in r.findings), r.findings

        # CLOSURE-06：handoff 必须有 notifications/channel+fallback；行为指标要有 tracking_events。
        s = base_spec()
        s["business_flows"][0]["steps"][2]["kind"] = "handoff"
        r = lint_obj(s, "c06_handoff")
        assert any(f["code"] == "CLOSURE-06" and f["severity"] == "P1" for f in r.findings), r.findings
        s["notifications"] = [{"channel": "站内信", "fallback": "发送失败重试 3 次后转人工客服队列"}]
        r = lint_obj(s, "c06_handoff_ok")
        assert not any(f["code"] == "CLOSURE-06" for f in r.findings), r.findings

        s = base_spec()
        s["meta"]["metrics"] = [{"type": "北极星指标", "name": "下单转化率", "formula": "支付人数 / 访问人数"}]
        r = lint_obj(s, "c06_metric")
        assert any(f["code"] == "CLOSURE-06" and f["severity"] == "P1" and "tracking_events" in f["message"] for f in r.findings), r.findings
        s["tracking_events"] = [{"name": "order_paid", "trigger": "支付成功"}]
        r = lint_obj(s, "c06_metric_ok")
        assert not any(f["code"] == "CLOSURE-06" for f in r.findings), r.findings

    print("  [PASS] B2-01 CLOSURE-01~06 positive/negative gates + explicit waivers")


def test_b2_02_schema_and_official_deep_benchmarks() -> None:
    """schema 新块、PRD 编译章节与两份官方 Deep 标杆的零缺口。"""
    schema_path = ROOT / "skills" / "pm-prd" / "assets" / "spec-schema.yaml"
    schema = loads_yaml(schema_path.read_text(encoding="utf-8"))
    for key in ("notifications", "tracking_events"):
        assert schema.get(key), f"spec-schema missing {key}"
    assert "waived_assertions" in schema.get("meta", {}), "schema must document meta.waived_assertions"

    sp_order = ROOT / "skills" / "pm-prd" / "assets" / "example-order-refund-points.spec.yaml"
    sp_ai = ROOT / "skills" / "pm-prd" / "assets" / "example-ai-enterprise-rag-agent.spec.yaml"
    order = loads_yaml(sp_order.read_text(encoding="utf-8"))
    ai = loads_yaml(sp_ai.read_text(encoding="utf-8"))

    for sp, spec, name in ((sp_order, order, "order"), (sp_ai, ai, "ai")):
        r = spec_lint.lint_spec(sp)
        assert r.p0_count == 0 and r.p1_count == 0, f"{name} benchmark has gaps: {r.findings}"
        for key in ("business_flows", "page_ledger", "configs", "metrics_catalog", "nfr_sla", "notifications", "tracking_events"):
            assert spec.get(key), f"{name} benchmark must include {key}"
        ledger = {str(pg.get("id")) for grp in spec["page_ledger"] for pg in grp.get("pages", [])}
        for uc in spec["use_cases"]:
            if str(uc.get("priority", "")).upper() == "P0":
                pid = str(uc.get("page_id") or str(uc.get("ui_target") or "").split("#", 1)[0]).strip()
                assert pid in ledger, f"{name} {uc.get('id')} page {pid} missing from ledger"
        for notif in spec["notifications"]:
            assert str(notif.get("channel") or "").strip() and str(notif.get("fallback") or "").strip()

    o_ents = {e["id"] for e in order["entities"]}
    assert {"ENT_REFUND_ORDER", "ENT_ORDER_ITEM", "ENT_MERCHANT_DEBT", "ENT_MEMBER_ACCOUNT"} <= o_ents
    sm_order = next(sm for sm in order["state_machines"] if sm["id"] == "SM_ORDER")
    assert any(t.get("from") == "refunding" and t.get("to") == "partial_refunded" and "失败" in str(t.get("trigger") or "")
               for t in sm_order["transitions"]), "SM_ORDER missing partial-refund failure fallback"
    sm_member = next(sm for sm in order["state_machines"] if sm["id"] == "SM_MEMBER_LEVEL")
    assert sm_member["entity"] == "ENT_MEMBER_ACCOUNT"
    assert "downgraded" not in sm_member.get("terminals", [])
    assert any(t.get("from") == "downgraded" and t.get("to") == "active_vip" for t in sm_member["transitions"])
    assert any(uc.get("role") == "ROLE_FINANCE_AUDITOR" for uc in order["use_cases"])
    assert any(uc.get("role") == "ROLE_CUSTOMER_SERVICE" for uc in order["use_cases"])

    a_roles = {r["id"] for r in ai["roles"]}
    assert {"ROLE_KB_ADMIN", "ROLE_AI_EVAL_OP", "ROLE_FINANCE_AUDITOR"} <= a_roles
    a_ents = {e["id"] for e in ai["entities"]}
    assert {"ENT_KB_DOC", "ENT_PAYMENT_DRAFT", "ENT_BADCASE", "ENT_TENANT_QUOTA"} <= a_ents
    sm_ai = next(sm for sm in ai["state_machines"] if sm["id"] == "SM_AI_RUN")
    retr = next(st for st in sm_ai["states"] if st["id"] == "retrieving")
    assert str(retr.get("timeout_rule") or "").strip()
    assert any(t.get("from") == "retrieving" and t.get("to") == "cancelled" and t.get("is_reverse") for t in sm_ai["transitions"])
    assert ai.get("decision_matrices"), "AI benchmark should carry explicit decision matrix"

    spec_to_prd = _load_module("spec_to_prd_b202", "skills/pm-prd/scripts/spec_to_prd.py")
    md_order = spec_to_prd.compile_markdown(order)
    md_ai = spec_to_prd.compile_markdown(ai)
    assert "跨角色触达与通知降级契约" in md_order and "行为指标埋点事件字典" in md_order
    assert "跨角色触达与通知降级契约" in md_ai and "行为指标埋点事件字典" in md_ai
    assert "NOTIF-001" in md_order and "refund_apply_submit" in md_order

    print("  [PASS] B2-02 schema notifications/tracking compile into PRD + 2 zero-gap Deep benchmarks")


def test_b2_03_domain_state_machine_graph_health() -> None:
    """全仓领域知识状态机图论健康度：无孤岛、无死锁、终态无出边、全部可达终态。"""
    domains_dir = ROOT / "skills" / "pm-prd" / "references" / "domains"

    def iter_sms(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "state_machines":
                    if isinstance(v, list):
                        yield from (x for x in v if isinstance(x, dict))
                    elif isinstance(v, dict):
                        if "states" in v:
                            yield v
                        else:
                            yield from (x for x in v.values() if isinstance(x, dict) and "states" in x)
                else:
                    yield from iter_sms(v)
        elif isinstance(obj, list):
            for x in obj:
                yield from iter_sms(x)

    def sid(state) -> str:
        if isinstance(state, str):
            return state
        return str(state.get("id") or state.get("name") or state.get("state") or "")

    checked = 0
    files = 0
    for fp in sorted(domains_dir.rglob("*.yml")):
        data = loads_yaml(fp.read_text(encoding="utf-8"), strict=True)
        file_checked = False
        for sm in iter_sms(data):
            transitions = sm.get("transitions") or []
            if not transitions:
                continue
            file_checked = True
            checked += 1
            name = sm.get("id") or sm.get("name") or sm.get("entity") or fp.name
            states = [(sid(s), s) for s in (sm.get("states") or []) if sid(s)]
            ids = {x for x, _ in states}
            initial = str(sm.get("initial") or sm.get("initial_state") or "")
            if not initial:
                initial = next((i for i, s in states if isinstance(s, dict) and (s.get("is_initial") or s.get("initial"))), states[0][0] if states else "")
            terminals = {str(x) for x in (sm.get("terminals") or [])}
            terminals |= {i for i, s in states if isinstance(s, dict) and (s.get("is_final") or s.get("is_terminal") or s.get("type") == "terminal")}
            assert initial in ids, f"{fp.name} / {name}: initial {initial!r} not in states"
            assert terminals, f"{fp.name} / {name}: no terminal states"
            assert terminals <= ids, f"{fp.name} / {name}: unknown terminal {terminals - ids}"
            adj = {i: [] for i in ids}
            rev = {i: set() for i in ids}
            for tr in transitions:
                fr, to = str(tr.get("from") or ""), str(tr.get("to") or "")
                assert fr in ids and to in ids, f"{fp.name} / {name}: transition references unknown state {fr!r}->{to!r}"
                adj[fr].append(to)
                rev[to].add(fr)
            seen = {initial}
            queue = deque([initial])
            while queue:
                cur = queue.popleft()
                for nxt in adj[cur]:
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
            assert seen == ids, f"{fp.name} / {name}: unreachable island states {sorted(ids - seen)}"
            for st in sorted(ids):
                if st in terminals:
                    assert not adj[st], f"{fp.name} / {name}: terminal {st} has outgoing edge"
                else:
                    assert adj[st], f"{fp.name} / {name}: non-terminal deadlock state {st}"
            can = set(terminals)
            queue = deque(terminals)
            while queue:
                cur = queue.popleft()
                for prev in rev[cur]:
                    if prev not in can:
                        can.add(prev)
                        queue.append(prev)
            assert can == ids, f"{fp.name} / {name}: states unable to reach a terminal (livelock): {sorted(ids - can)}"
        if file_checked:
            files += 1
    assert checked >= 45, f"domain graph coverage unexpectedly low: {checked}"
    assert files >= 20, f"domain graph file coverage unexpectedly low: {files}"
    print(f"  [PASS] B2-03 {checked} domain-knowledge state machine graphs healthy across {files} files")


def test_b3_01_yaml_lite_and_pitfall_engine_hardening() -> None:
    # P1-01: YAML scalar quoting, block scalar indentation/folding and flow-only parsing.
    original = {"date": "2026-12-20", "flag": "yes", "text": "a\rb", "on": "on"}
    assert loads_yaml(dumps_yaml(original)) == original
    assert loads_yaml("expr: [1, 2] + [3, 4]\n")["expr"] == "[1, 2] + [3, 4]"
    assert loads_yaml("desc: >\n  line1\n\n  line2\n")["desc"] == "line1\nline2"
    assert loads_yaml("desc: >\n  line1\n\n\n  line2\n")["desc"] == "line1\n\nline2"
    assert loads_yaml("desc: |\n    indented first\n  less indent\n")["desc"] == "indented first\nless indent"
    try:
        loads_yaml("a:\n  b: 1\n   c: 2\n", strict=True)
        raise AssertionError("strict yaml_lite failed to reject over-indented continuation")
    except ValueError:
        pass
    yaml_files = [
        ROOT / "skills" / "pm-prd" / "scripts" / "yaml_lite.py",
        ROOT / "skills" / "pm-change" / "scripts" / "yaml_lite.py",
        ROOT / "skills" / "pm-redteam" / "scripts" / "yaml_lite.py",
        ROOT / "skills" / "pm-handoff" / "scripts" / "yaml_lite.py",
    ]
    hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in yaml_files}
    assert len(hashes) == 1, "yaml_lite.py copies drifted"

    # P1-02: project/global IDs, scoped builtin disable, regex validation, corrupt library refusal.
    with tempfile.TemporaryDirectory(prefix="pm-os-pitfall-b3-") as td:
        old_home = os.environ.get("PM_OS_HOME")
        os.environ["PM_OS_HOME"] = str(Path(td) / "home")
        try:
            pe = _load_module("pitfall_engine_b3", "scripts/pitfall_engine.py")
            proj = Path(td) / "project"
            proj.mkdir()
            r1 = pe.add_pitfall("prototype", "项目坑一", "项目规则一", project_root=proj)
            r2 = pe.add_pitfall("prototype", "项目坑二", "项目规则二", project_root=proj)
            assert r1["item"]["id"] == "PPIT-001" and r2["item"]["id"] == "PPIT-002"
            rg = pe.add_pitfall(
                "prototype", "全局坑", "全局规则", project_root=proj, scope="global", confirm_global=True
            )
            assert rg["item"]["id"] == "GPIT-001"
            rp = pe.add_pitfall("prototype", "模式坑", "模式规则", project_root=proj, pattern="DEBUG_ONLY")
            assert rp["item"]["auto_check"]["type"] == "forbidden_regex"
            try:
                pe.add_pitfall(
                    "prototype", "坏正则", "坏规则", project_root=proj, pattern="[", pattern_type="required_regex"
                )
                raise AssertionError("invalid required_regex was accepted")
            except ValueError:
                pass

            assert pe.set_pitfall_status("PIT-BASE-01", "disabled", project_root=proj)
            assert "PIT-BASE-01" in pe._read_disabled_builtins(pe.project_pitfalls_path(proj))
            assert "PIT-BASE-01" not in pe._read_disabled_builtins(pe.global_pitfalls_path())
            other = Path(td) / "other"
            other.mkdir()
            assert any(x["id"] == "PIT-BASE-01" for x in pe.load_pitfalls(project_root=other))
            try:
                pe.set_pitfall_status("PIT-BASE-02", "disabled")
                raise AssertionError("global builtin disable without confirmation must be rejected")
            except PermissionError:
                pass
            assert pe.set_pitfall_status("PIT-BASE-02", "disabled", confirm_global=True)
            assert "PIT-BASE-02" in pe._read_disabled_builtins(pe.global_pitfalls_path())

            project_file = pe.project_pitfalls_path(proj)
            before = project_file.read_text(encoding="utf-8")
            project_file.write_text("broken: [unclosed\n", encoding="utf-8")
            try:
                pe.load_pitfalls(project_root=proj)
                raise AssertionError("corrupt PITFALLS.yml was silently treated as empty")
            except ValueError:
                pass
            assert project_file.read_text(encoding="utf-8") == "broken: [unclosed\n"
            project_file.write_text(before, encoding="utf-8")
        finally:
            if old_home is None:
                os.environ.pop("PM_OS_HOME", None)
            else:
                os.environ["PM_OS_HOME"] = old_home
    print("  [PASS] B3-01 yaml_lite scalar/block hardening + pitfall scope/ID/regex/parse safety")


def test_b3_02_hook_protocols_memory_state_and_installers() -> None:
    import contextlib
    import io

    # P1-03: update_check must speak host JSON protocols instead of printing raw text.
    uc = _load_module("update_check_b3", "hooks/update_check.py")
    saved_upd = uc.upd

    class _FakeUpd:
        CHECK_TTL_SEC = 100

        @staticmethod
        def load_state():
            return {"last_check_ts": 0, "auto_update": False}

        @staticmethod
        def save_state(st):
            return None

        @staticmethod
        def read_local_version(root):
            return "3.3.0"

        @staticmethod
        def fetch_remote_version(timeout=2.0):
            return "3.4.0"

        @staticmethod
        def is_newer(a, b):
            return True

    try:
        uc.upd = _FakeUpd
        for payload, expected_key in [
            ({"hook_event_name": "SessionEnd", "session_id": "s1"}, "hookSpecificOutput"),
            ({"hookEventName": "PostInvocation", "artifactDirectoryPath": "/tmp/x"}, "injectSteps"),
        ]:
            old_stdin = sys.stdin
            sys.stdin = io.StringIO(json.dumps(payload))
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    uc.main()
            finally:
                sys.stdin = old_stdin
            parsed = json.loads(out.getvalue().strip())
            assert expected_key in parsed, parsed
    finally:
        uc.upd = saved_upd

    pg = _load_module("prd_guard_b3", "hooks/prd_guard.py")
    assert "待补充" in pg.strip_code_for_placeholder_scan("零改动，逻辑待补充\n")
    assert pg.strip_code_for_placeholder_scan("~~~\nTODO\n~~~\n") == ""
    assert pg.EN_PLACEHOLDER_RE.search("todo")
    assert "待确认" in pg.ZH_PLACEHOLDERS and "暂定" in pg.ZH_PLACEHOLDERS

    with tempfile.TemporaryDirectory(prefix="pm-os-p0-remind-") as td:
        ws = Path(td) / "ws"
        (ws / "docs" / "02-prd").mkdir(parents=True)
        (ws / "docs" / "00-discover" / "discover.md").parent.mkdir(parents=True)
        (ws / "docs" / "00-discover" / "discover.md").write_text("# 发现\n", encoding="utf-8")
        (ws / "docs" / "02-prd" / "PRD.md").write_text("# PRD\n", encoding="utf-8")
        old_inspect = pg.inspect_target
        old_pm = pg._load_pitfall_mod
        try:
            pg._load_pitfall_mod = lambda: None
            pg.inspect_target = lambda p: ["Spec 静态校验未通过：[BAD][P0] 示例阻断"] if p.name.endswith(".spec.yaml") else []
            # Add a spec file so candidate scan includes a P0-producing target.
            (ws / "docs" / "02-prd" / "main.spec.yaml").write_text("meta:\n  id: S\n", encoding="utf-8")
            payload = {"hookEventName": "PostInvocation", "cwd": str(ws), "artifactDirectoryPath": td}
            a = pg.handle_antigravity(payload)
            b = pg.handle_antigravity(payload)
            assert "injectSteps" in a and "injectSteps" in b, "P0 reminder was suppressed by last_sig"
            state_txt = (Path(td) / "scratch" / ".pm_os_prd_guard.json").read_text(encoding="utf-8")
            assert '"had_p0": true' in state_txt
        finally:
            pg.inspect_target = old_inspect
            pg._load_pitfall_mod = old_pm

    ms = _load_module("memory_sync_b3", "hooks/memory_sync.py")
    for ext in (".svg", ".css", ".sql", ".prisma", ".jsx", ".mjs"):
        assert ext in ms.TRACKED_EXTS
    with tempfile.TemporaryDirectory(prefix="pm-os-mem-state-") as td:
        ws = Path(td)
        (ws / "docs" / "99-memory").mkdir(parents=True)
        (ws / "docs" / "README.md").write_text("# unrelated\n", encoding="utf-8")
        r = ms.sync_memory(ws, trigger="test")
        assert r["reason"] == "no_pm_artifact_diff"
        st = json.loads((ws / "docs" / "99-memory" / ".sync_state.json").read_text(encoding="utf-8"))
        assert "docs/README.md" in st["files"], "no_pm_artifact_diff did not refresh state fingerprint"
        (ws / "docs" / "ANOTHER.md").write_text("# another noise\n", encoding="utf-8")
        r2 = ms.sync_memory(ws, trigger="test")
        assert r2["reason"] == "no_pm_artifact_diff"
        st2 = json.loads((ws / "docs" / "99-memory" / ".sync_state.json").read_text(encoding="utf-8"))
        assert "docs/ANOTHER.md" in st2["files"]

    with tempfile.TemporaryDirectory(prefix="pm-os-mem-cap-") as td:
        ws = Path(td)
        (ws / "docs" / "02-prd").mkdir(parents=True)
        (ws / "docs" / "02-prd" / "PRD.md").write_text("# 新产物\n", encoding="utf-8")
        day = __import__("datetime").datetime.now().strftime("%Y-%m-%d")
        dd = ws / "docs" / "99-memory" / "daily"
        dd.mkdir(parents=True)
        (dd / f"{day}.md").write_text("# cap\n" + "\n## old\n" * 30, encoding="utf-8")
        rc = ms.sync_memory(ws, trigger="test")
        assert rc["reason"] == "daily_snapshot_cap_reached"
        stc = json.loads((ws / "docs" / "99-memory" / ".sync_state.json").read_text(encoding="utf-8"))
        assert "docs/02-prd/PRD.md" in stc["files"], "cap branch did not refresh state fingerprint"

    sh = (ROOT / "install.sh").read_text(encoding="utf-8")
    ps1 = (ROOT / "install.ps1").read_text(encoding="utf-8-sig")
    assert "PM-OS 3.3" not in sh and "PM-OS 3.3" not in ps1
    assert "pitfall_engine.py" in sh and "pitfall_engine.py" in ps1
    assert "--enable-auto" in ps1 and "AutoUpdate" in ps1
    assert "rm -rf \"$HOME/.pm-os-updater\"" in sh
    if shutil.which("bash"):
        subprocess.run(["bash", "-n", str(ROOT / "install.sh")], check=True)
    print("  [PASS] B3-02 hook JSON protocols/P0 repeat/memory state locks/installer parity")


def test_b3_03_change_scope_guard_anchor_restore_sync_and_memory() -> None:
    mod = _load_module("change_scope_guard_b3", "skills/pm-change/scripts/change_scope_guard.py")
    with tempfile.TemporaryDirectory(prefix="pm-os-scope-anchor-") as td:
        proj = Path(td)
        (proj / "src").mkdir()
        (proj / "src" / "nav.tsx").write_text(
            "const NAV_ITEMS = [{ id: 'dashboard' }, { id: 'orders' }];\n"
            "const BUSINESS_SEED = [{ id: 'business-seed-001' }];\n"
            "const pages = [{ pageId: 'ledger' }];\n",
            encoding="utf-8",
        )
        anchors = mod._extract_anchors(proj, ["src/nav.tsx"])
        navs = set(anchors["nav_anchors"])
        assert {"dashboard", "orders", "ledger"} <= navs, navs
        assert "business-seed-001" not in navs, "generic business-field id leaked into nav anchors"
        assert mod._is_sensitive_file("secrets/token.txt")
        assert mod._is_sensitive_file(".ssh/id_rsa")
        assert not mod._is_sensitive_file("src/App.tsx")

        # Legacy verification must also leave concurrent edits untouched.
        (proj / "docs" / "02-prd").mkdir(parents=True)
        prd = proj / "docs" / "02-prd" / "PRD.md"
        prd.write_text("# PRD\n<a data-nav-id=\"orders\">订单</a>\n", encoding="utf-8")
        mod.create_snapshot(proj, "base")
        prd.write_text("# PRD\n<a data-nav-id=\"orders\">订单</a>\n", encoding="utf-8")
        (proj / "docs" / "02-prd" / "stray.md").write_text("stray\n", encoding="utf-8")
        r = mod.verify_scope(
            proj, "latest", allow_patterns=["docs/02-prd/PRD.md"], auto_restore_stray=True
        )
        assert not r["restored"] and r["stray_added"] == ["docs/02-prd/stray.md"]
        assert not r["lost_nav_anchors"], "anchors still judged against stale pre-restore file set"
        assert (proj / "docs" / "02-prd" / "stray.md").read_text() == "stray\n"

    with tempfile.TemporaryDirectory(prefix="pm-os-scope-sync-") as td:
        proj = Path(td)
        spec = proj / "docs" / "02-prd" / "orders.spec.yaml"
        spec.parent.mkdir(parents=True)
        spec.write_text("meta:\n  id: SPEC-ORDERS\n", encoding="utf-8")
        files = {
            "docs/02-prd/PRD.md": "源规格指纹：`111111111111`\n",
            "prototype/src/spec-generated.ts": 'export const SOURCE_SPEC_SHA256 = "111111111111";\n',
            "prototype/index.html": 'window.__PM_OS_SPEC__ = {"sourceSha256": "111111111111"};',
            "openapi.yaml": "info:\n  x-source-spec-sha256: 111111111111\n",
            "docs/06-handoff/handoff.html": "<p>源规格指纹：111111111111</p>",
        }
        old = __import__("time").time() - 100
        for rel, txt in files.items():
            p = proj / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt, encoding="utf-8")
            os.utime(p, (old, old))
        os.utime(spec, (old - 20, old - 20))
        mod.create_snapshot(proj, "sync-base")
        spec.write_text("meta:\n  id: SPEC-ORDERS\n  version: 2\n", encoding="utf-8")
        res = mod.verify_scope(proj, "latest", allow_patterns=["docs/02-prd/orders.spec.yaml"])
        warnings = "\n".join(res["sync_warnings"])
        for label in ("prototype/index.html", "openapi.yaml", "docs/06-handoff/handoff.html"):
            assert label in warnings, f"{label} missing from sync validation: {warnings}"
        assert "SYNC-FINGERPRINT" in warnings

    with tempfile.TemporaryDirectory(prefix="pm-os-scope-rollback-") as td:
        proj = Path(td)
        (proj / "docs" / "99-memory").mkdir(parents=True)
        (proj / "docs" / "02-prd").mkdir(parents=True)
        mem = proj / "docs" / "99-memory" / "MEMORY.md"
        prd = proj / "docs" / "02-prd" / "PRD.md"
        mem.write_text("旧记忆\n", encoding="utf-8")
        prd.write_text("旧PRD\n", encoding="utf-8")
        snap = mod.create_snapshot(proj, "rollback-base")
        mem.write_text("新记忆必须保留\n", encoding="utf-8")
        prd.write_text("新PRD应回滚\n", encoding="utf-8")
        mod.rollback_snapshot(proj, snap["id"], dry_run=False, restore=["docs/02-prd/PRD.md"])
        assert mem.read_text(encoding="utf-8") == "新记忆必须保留\n"
        assert prd.read_text(encoding="utf-8") == "旧PRD\n"
    print("  [PASS] B3-03 narrowed nav anchors + read-only verification + 5-target sync + memory rollback exclusion")


def test_b3_04_doc_ingest_formats_and_domain_match() -> None:
    import datetime as _dt
    import zlib
    import zipfile

    di = _load_module("doc_ingest_b3", "skills/pm-domain-learn/scripts/doc_ingest.py")
    with tempfile.TemporaryDirectory(prefix="pm-os-docx-") as td:
        p = Path(td) / "sample.docx"
        ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        xml = (
            f'<w:document xmlns:w="{ns}"><w:body>'
            "<w:p><w:r><w:t>标题段落</w:t></w:r></w:p>"
            "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>单元格A</w:t></w:r></w:p></w:tc>"
            "<w:tc><w:p><w:r><w:t>单元格B</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
            "<w:p><w:r><w:t>尾段</w:t></w:r></w:p>"
            "</w:body></w:document>"
        )
        with zipfile.ZipFile(p, "w") as zf:
            zf.writestr("word/document.xml", xml)
        txt = di._extract_docx(p)
        lines = txt.splitlines()
        assert lines == ["标题段落", "单元格A | 单元格B", "尾段"], lines
        assert txt.count("单元格A") == 1, "docx table cell paragraph was duplicated"

    with tempfile.TemporaryDirectory(prefix="pm-os-xlsx-") as td:
        p = Path(td) / "sample.xlsx"
        main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
        wb = (
            f'<workbook xmlns="{main_ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="订单表" sheetId="1" r:id="rId1"/><sheet name="结算表" sheetId="2" r:id="rId2"/></sheets>'
            "</workbook>"
        )
        rels = (
            f'<Relationships xmlns="{rel_ns}">'
            '<Relationship Id="rId1" Type="http://example/worksheet" Target="worksheets/sheet2.xml"/>'
            '<Relationship Id="rId2" Type="http://example/worksheet" Target="worksheets/sheet10.xml"/>'
            "</Relationships>"
        )
        sheet1 = (
            f'<worksheet xmlns="{main_ns}"><sheetData><row r="1">'
            '<c r="A1" t="inlineStr"><is><t>订单</t></is></c><c r="C1"><v>42</v></c>'
            "</row></sheetData></worksheet>"
        )
        sheet2 = f'<worksheet xmlns="{main_ns}"><sheetData><row r="1"><c r="A1"><v>7</v></c></row></sheetData></worksheet>'
        with zipfile.ZipFile(p, "w") as zf:
            zf.writestr("xl/workbook.xml", wb)
            zf.writestr("xl/_rels/workbook.xml.rels", rels)
            zf.writestr("xl/worksheets/sheet2.xml", sheet1)
            zf.writestr("xl/worksheets/sheet10.xml", sheet2)
        xt = di._extract_xlsx(p)
        assert "## 工作表: 订单表" in xt and "## 工作表: 结算表" in xt
        assert xt.index("## 工作表: 订单表") < xt.index("## 工作表: 结算表")
        assert "订单 |  | 42" in xt, f"empty spreadsheet cell was not preserved: {xt}"

    with tempfile.TemporaryDirectory(prefix="pm-os-pdf-") as td:
        p = Path(td) / "flate.pdf"
        payload = b"BT (Compressed business report text 1234567890 orders customers invoices) Tj ET"
        raw = (
            b"%PDF-1.4\n1 0 obj\n<< /Length 123 /Filter /FlateDecode >>\nstream\n"
            + zlib.compress(payload)
            + b"\nendstream\nendobj\n%%EOF\n"
        )
        p.write_bytes(raw)
        pdf_txt, state = di._extract_pdf_fallback(p)
        assert "Compressed business report" in pdf_txt and state == "partial"

    hp = di._HtmlTextExtractor()
    hp.feed("<p>&amp;lt;b&amp;gt;</p><script>var x = 'TODO';</script>")
    assert "&lt;b&gt;" in "".join(hp.parts)
    assert "TODO" not in "".join(hp.parts)

    summary = {"headings": [], "entities": [], "roles": [], "states": [], "rules": [], "apis": [], "diagnostics": [], "blind_spots": [], "missing_materials": []}
    sk1 = di.build_knowledge_skeleton(Path("客户订单资料.docx"), summary)
    sk2 = di.build_knowledge_skeleton(Path("设备巡检资料.docx"), summary)
    assert sk1["domain_id"].startswith("learned_domain_") and sk2["domain_id"].startswith("learned_domain_")
    assert sk1["domain_id"] != sk2["domain_id"]
    a = di.analyze_corpus([{"text": "金额按分存储，客户提交订单后财务审核。", "code": "ok", "ext": ".md"}])
    assert any("口径精度" in d["severity"] for d in a["diagnostics"]), "single-character 分 still falsely satisfies precision rule"
    b = di.analyze_corpus([{"text": "金额字段使用整数分存储，客户提交订单后财务审核。", "code": "ok", "ext": ".md"}])
    assert not any("口径精度" in d["severity"] for d in b["diagnostics"])

    dm = _load_module("domain_match_b3", "skills/pm-prd/scripts/domain_match.py")
    assert dm._match_kw("order", "customers create orders today")
    assert dm._match_kw("inventory", "inventories are low")
    assert not dm._match_kw("order", "disorder")
    with tempfile.TemporaryDirectory(prefix="pm-os-domain-match-") as td:
        base = Path(td)
        (base / "active").mkdir()
        (base / "active" / "main.yml").write_text("domain_id: active\n", encoding="utf-8")
        (base / "DOMAIN-REGISTRY.yml").write_text(
            "registry:\n"
            "  categories:\n"
            "    - id: activecat\n"
            "      name: 活跃父域\n"
            "      path: active\n"
            "      status: active\n"
            "      knowledge_file: main.yml\n"
            "      keywords: [通用词]\n"
            "      sub_domains:\n"
            "        - id: planned-sub\n"
            "          name: 待建子域\n"
            "          status: planned\n"
            "          keywords: [refundo]\n"
            "          knowledge_file: missing.yml\n",
            encoding="utf-8",
        )
        old_dir = dm.DOMAINS_DIR
        dm.DOMAINS_DIR = base
        try:
            old_argv = sys.argv[:]
            sys.argv = ["domain_match.py", "refundo", "--json"]
            import io
            import contextlib
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                dm.main()
            sys.argv = old_argv
            matches = json.loads(out.getvalue())["matches"]
            assert matches and matches[0]["sub_domains"][0]["status"] == "planned"
            assert any(x.endswith("active/main.yml") for x in matches[0]["recommended_files"]), "planned subdomain lost active parent file fallback"
        finally:
            dm.DOMAINS_DIR = old_dir
    print("  [PASS] B3-04 docx/html/xlsx/pdf ingest + Chinese domain slug + domain matching tolerance/fallback")


def test_b3_05_react_mobile_and_backend_static_contracts() -> None:
    mobile = (ROOT / "skills" / "pm-prototype" / "assets" / "html-starter" / "mobile-shell.html").read_text(encoding="utf-8")
    for needle in (
        "localStorage.getItem(STORAGE_KEY)",
        "localStorage.setItem(STORAGE_KEY",
        "function submitRecord",
        "function advanceRecord",
        "ACCEPTED_RISKS",
        "scope-modal",
        "../docs/02-prd/diagrams/",
        "diagramFallbackSvg",
        "handleDiagramError",
    ):
        assert needle in mobile, f"mobile-shell missing {needle}"
    node = shutil.which("node")
    if node:
        m = re.search(r"<script>\s*(.*?)\s*</script>", mobile, re.S)
        assert m
        with tempfile.TemporaryDirectory(prefix="pm-os-mobile-js-") as td:
            js = Path(td) / "mobile.js"
            js.write_text(m.group(1), encoding="utf-8")
            subprocess.run([node, "--check", str(js)], check=True, stdout=subprocess.DEVNULL)

    app = (ROOT / "skills" / "pm-prototype" / "assets" / "react-starter" / "src" / "App.tsx").read_text(encoding="utf-8")
    for needle in (
        "window.localStorage.getItem(STORAGE_KEY)",
        "window.localStorage.setItem(",
        "submitLock",
        "disabled={submitting}",
        "transitionRow",
        "currentRole.allowedPages",
        "maskCost",
        "page_id",
        "mergedPageSpecs",
        "id: 'diag-00'",
        "activeUcId={activeUcId}",
    ):
        assert needle in app, f"App.tsx missing {needle}"
    assert app.count("id: 'diag-0") >= 7, "SAMPLE_DIAGRAMS must include DIAG-00 through DIAG-06"
    drawer = (ROOT / "skills" / "pm-prototype" / "assets" / "react-starter" / "src" / "components" / "PrdDrawer.tsx").read_text(encoding="utf-8")
    assert "getElementById(`prd-action-${activeUcId}`)" in drawer and "scrollIntoView" in drawer
    inline_dist = (ROOT / "skills" / "pm-prototype" / "assets" / "react-starter" / "inline-dist.mjs").read_text(encoding="utf-8")
    assert "modulepreload" in inline_dist and "getAttr" in inline_dist
    if node:
        with tempfile.TemporaryDirectory(prefix="pm-os-inline-") as td:
            tdp = Path(td)
            d = tdp / "dist"
            d.mkdir()
            (d / "index.html").write_text(
                '<html><head><link href="./a.css" rel="stylesheet"><link href="./chunk.js" rel="modulepreload">'
                '<script type="module" src="./main.js"></script></head></html>',
                encoding="utf-8",
            )
            (d / "a.css").write_text("body{color:red}", encoding="utf-8")
            (d / "chunk.js").write_text("export const sharedValue = 42;", encoding="utf-8")
            (d / "main.js").write_text("console.log(1);", encoding="utf-8")
            subprocess.run(
                [node, str(ROOT / "skills" / "pm-prototype" / "assets" / "react-starter" / "inline-dist.mjs")],
                cwd=td,
                check=True,
                stdout=subprocess.DEVNULL,
            )
            packed = (d / "index.html").read_text(encoding="utf-8")
            assert "<style>\nbody{color:red}\n</style>" in packed, packed
            assert "export const sharedValue = 42;" in packed, "modulepreload chunk was not inlined"
            assert "rel=\"modulepreload\"" not in packed

    backend = (ROOT / "skills" / "pm-prototype" / "assets" / "backend" / "main.py").read_text(encoding="utf-8")
    for needle in (
        "def _validate_entity_slug",
        "def _assert_owner",
        "status_code=403",
        "BEGIN IMMEDIATE",
        "_idem_record",
        "endpoint",
        "entity_slug",
        "params_hash",
        "idempotency_records SET item_id",
    ):
        assert needle in backend, f"backend missing {needle}"
    assert backend.count("PRAGMA journal_mode=WAL") == 1, "WAL must only be set at initialization"
    conn_part = backend.split("def get_conn", 1)[1].split("def init_db", 1)[0]
    assert "journal_mode" not in conn_part
    print("  [PASS] B3-05 mobile/React starter real persistence+forms+role gate + backend IDOR/idempotency/WAL checks")


def test_b4_01_stage_timing_and_agent_scopes() -> None:
    wf = (ROOT / "skills" / "pm-workflow" / "SKILL.md").read_text(encoding="utf-8")
    assert "Stage 3：Spec & 契约红队评审" in wf
    assert "Stage 4.5：UX 与原型独立体验评审" in wf
    assert "docs/06-handoff/openapi.yaml" in wf and "轻量 OpenAPI 契约草案" in wf
    assert "Pytest" in wf and "docs/03-redteam/" in wf and "Playwright" in wf
    assert "Stage 3：后" not in wf
    assert "Step 1 优先激活" in wf and "Step 4 Pass 2" in wf and "Step 5 多角色" in wf
    stage3_block = wf.split("3. **Stage 3", 1)[1].split("4. **Stage 4", 1)[0]
    assert "ux-reviewer" not in stage3_block
    stage45_block = wf.split("4.5. **Stage 4.5", 1)[1].split("5. **Stage 5", 1)[0]
    assert "ux-reviewer" in stage45_block and "docs/04-ux/" in stage45_block and "prototype/src/" in stage45_block

    prd_skill = (ROOT / "skills" / "pm-prd" / "SKILL.md").read_text(encoding="utf-8")
    assert "轻量 OpenAPI" in prd_skill and "Stage 3" in prd_skill
    rt = (ROOT / "skills" / "pm-redteam" / "SKILL.md").read_text(encoding="utf-8")
    assert "Stage 3 · Spec & 契约红队" in rt and "Stage 4.5 · UX 与原型独立体验评审" in rt
    assert "docs/06-handoff/openapi.yaml" in rt and "docs/03-redteam/test_spec_attacks.py" in rt
    arch = (ROOT / "agents" / "arch-reviewer.md").read_text(encoding="utf-8")
    ux = (ROOT / "agents" / "ux-reviewer.md").read_text(encoding="utf-8")
    assert "轻量" in arch and "openapi.yaml" in arch and "Stage 3 Spec & 契约红队" in arch
    assert "Stage 4.5" in ux and "docs/04-ux/" in ux and "prototype/src/" in ux and "Stage 4 尚未执行" not in ux
    print("  [PASS] B4-01 Stage 2 draft OpenAPI -> Stage 3 contract redteam -> Stage 4.5 UX on real prototype")


def test_b4_02_commands_terms_templates_and_docs_consistency() -> None:
    read = lambda rel: (ROOT / rel).read_text(encoding="utf-8")
    ch = read("commands/pm-change.md")
    assert "Step 0" in ch and "意图裁判" in ch and "change_scope_guard.py snapshot" in ch and "verify" in ch
    proto_cmd = read("commands/pm-prototype.md")
    assert "mobile-shell.html" in proto_cmd and "Pass 1" in proto_cmd and "Pass 2" in proto_cmd
    assert "PROTO-DOM-01" in proto_cmd and "PROTO-SHELL-01" in proto_cmd and "PROTO-FLOW-01" in proto_cmd
    prd_cmd = read("commands/pm-prd.md")
    assert "Stage 0" in prd_cmd and "excluded_standard_modules" in prd_cmd and "business_flows" in prd_cmd
    assert "DIAG-00" in prd_cmd and "7 类" in prd_cmd
    ho = read("commands/pm-handoff.md")
    assert "--strict" in ho and "--quick-prd" in ho and "洁净" in ho
    lr = read("commands/pm-learn.md")
    assert "文件解析明细" in lr and "已学到的结构化业务资产" in lr and "未学成内容与信息盲区" in lr
    for p in (ROOT / "commands").glob("*.md"):
        tx = p.read_text(encoding="utf-8")
        assert not re.search(
            r"(?<!<PM-OS插件根目录>/skills/)(?:pm-change|pm-prd|pm-redteam)/scripts/", tx
        ), p

    ux = loads_yaml(read("skills/pm-ux/references/ux-standards.yml"), strict=True)
    assert "错误码" not in ux["four_states_contract"]["error"] or "仅留" in ux["four_states_contract"]["error"]
    assert "纯中文业务人话" in ux["four_states_contract"]["error"]
    assert ux["mobile_shell_isolation"]["shell_width"] == "392px"
    assert "更多 → 范围与边界" in ux["mobile_shell_isolation"]["accepted_risks"]
    assert "四级上下文「需求注释」" in ux["prd_annotation_standard"]["name"]
    uml = loads_yaml(read("skills/pm-prd/references/uml-standards.yml"), strict=True)
    ids = [x["id"] for x in uml["seven_required_diagrams"]]
    assert ids == ["DIAG-00", "DIAG-01", "DIAG-02", "DIAG-03", "DIAG-04", "DIAG-05", "DIAG-06"]
    assert "7 类完整源码" in uml["default_renderer"]["fallback"]

    disc = read("skills/pm-discover/SKILL.md")
    assert "仅模式 B/C 对标竞品菜单" in disc and "模式 A" in disc and "禁止联网对标竞品菜单" in disc
    for rela in ("skills/pm-discover/references/brainstorm-standards.yml", "skills/pm-discover/references/human-confirm-protocol.yml"):
        data = loads_yaml(read(rela), strict=True)
        assert "3~4" in read(rela) and "accepted_risks" in read(rela)
        assert "禁止开场" in read(rela)
    change = read("skills/pm-change/SKILL.md")
    assert "项目级 `--scope project --severity P1`" in change and "--scope global --confirm-global" in change

    for rel in (
        "skills/pm-workflow/SKILL.md", "skills/pm-discover/SKILL.md", "skills/pm-prd/SKILL.md",
        "skills/pm-ux/SKILL.md", "skills/pm-prototype/SKILL.md", "skills/pm-change/SKILL.md",
    ):
        tx = read(rel)
        assert "pitfall_engine.py" in tx and "--brief" in tx and "MEMORY.md" in tx, rel
    for rel in ("README.md", "docs/ARCHITECTURE.md", "docs/USER-GUIDE.md", "skills/pm-workflow/SKILL.md"):
        tx = read(rel)
        assert "PM-OS " + read("VERSION").strip().rsplit(".", 1)[0] in tx, rel
        assert "PM-OS 3.3" not in tx and "PM-OS 3.1" not in tx
    assert "PM-OS 3.0" not in read("skills/pm-workflow/SKILL.md")
    ug = read("docs/USER-GUIDE.md")
    obsolete_terms = ("4" + "-Tab", "390" + "px", "[" + "?]")
    for old in obsolete_terms:
        assert old not in ug
    assert "consumer" in ug and "| **直播电商 / 泛娱乐 / SCRM / SaaS / 物流" not in ug
    headings = re.findall(r"^### 场景 (\d+)：", ug, flags=re.M)
    assert headings == [str(i) for i in range(1, 8)], headings
    for p in list((ROOT / "commands").glob("*.md")) + list((ROOT / "docs").glob("*.md")):
        tx = p.read_text(encoding="utf-8")
        assert all(old not in tx for old in obsolete_terms), p

    for rel in (
        "skills/pm-prd/assets/prd-quick-template.md",
        "skills/pm-prd/assets/prd-standard-template.md",
        "skills/pm-prd/assets/prd-deep-template.md",
        "skills/pm-prd/assets/prd-ai-template.md",
    ):
        tx = read(rel)
        for required in ("business_flows", "page_ledger", "configs", "DIAG-00", "DIAG-06"):
            assert required in tx, f"{rel} missing {required}"
        assert "ERR_" not in tx, f"{rel} still exposes ERR_* in business body"
    ai = read("skills/pm-prd/assets/prd-ai-template.md")
    assert "completed --> [*]" in ai and "blocked --> [*]" in ai
    assert "ENT_AI_CONVERSATION" in ai and "ROLE_USER" in ai and "UC-AI-001" in ai
    assert "版本回滚" in ai and "数据与工具补偿" in ai
    print("  [PASS] B4-02 command guardrails/plugin-root paths + terminology + 4 templates + docs consistency")


def test_b5_01_ci_guardrails_exit_codes_and_prototype_static_handlers() -> None:
    ci = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    assert "assert len(cmds) == 13" in ci and "assert len(skills) == 15" in ci
    assert 'grep -q "PPIT-001"' in ci and 'grep -q "PIT-001"' not in ci
    assert "python3 tests/run_regression.py" in ci

    # CLI contract: deprecated auto-restore reports out-of-scope changes without writing.
    guard = ROOT / "skills" / "pm-change" / "scripts" / "change_scope_guard.py"
    with tempfile.TemporaryDirectory(prefix="pm-os-b5-scope-cli-") as td:
        proj = Path(td)
        (proj / "src").mkdir()
        (proj / "src" / "keep.txt").write_text("keep\n", encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(guard), "snapshot", "--project-root", str(proj)],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stderr
        (proj / "stray.txt").write_text("stray\n", encoding="utf-8")
        r2 = subprocess.run(
            [sys.executable, str(guard), "verify", "--project-root", str(proj),
             "--allow", "src/keep.txt", "--auto-restore-stray"],
            capture_output=True, text=True,
        )
        assert r2.returncode == 1, (r2.returncode, r2.stdout, r2.stderr)
        assert (proj / "stray.txt").read_text() == "stray\n"
        (proj / "stray.txt").unlink()
        r3 = subprocess.run(
            [sys.executable, str(guard), "verify", "--project-root", str(proj),
             "--allow", "src/keep.txt", "--auto-restore-stray"],
            capture_output=True, text=True,
        )
        assert r3.returncode == 0, (r3.returncode, r3.stdout, r3.stderr)

    # Static inline-handler smoke: every onclick="fn(" in the shipped shell must be defined.
    shell = (ROOT / "skills" / "pm-prototype" / "assets" / "html-starter" / "prototype-shell.html").read_text(encoding="utf-8")
    handlers = set(re.findall(r'onclick="\s*([A-Za-z_$][\w$]*)\s*\(', shell))
    assert handlers
    for name in handlers:
        assert re.search(rf"(?:window\.){re.escape(name)}\s*=", shell), f"undefined inline onclick handler: {name}"
    print("  [PASS] B5-01 CI counts/pitfall ID, change-scope CLI exit contract, prototype static handler smoke")


def test_b5_02_all_domains_assertions_and_thin_knowledge_completion() -> None:
    all_rules = loads_yaml((ROOT / "skills" / "pm-prd" / "references" / "domain-assertions.yml").read_text(encoding="utf-8"), strict=True)["assertions"]
    domains = {r["domain"] for r in all_rules}
    assert len(domains) == 24, sorted(domains)
    assert len(all_rules) == 45
    assert all(r.get("check_type") for r in all_rules)
    lint_src = (ROOT / "skills" / "pm-prd" / "scripts" / "spec_lint.py").read_text(encoding="utf-8")
    assert "require_guardrail_terms" in lint_src

    # Each formerly uncovered domain has at least one executable assertion that reports when its guardrail is absent.
    cases = {
        "consumer": ("账号注销隐私保护", "DOM-CONS-01"),
        "scrm": ("企业微信私域触达", "DOM-SCRM-01"),
        "cross_border": ("跨境多币种", "DOM-CB-01"),
        "oa_hrm": ("离职审批", "DOM-HRM-01"),
        "data_bi": ("数据权限看板", "DOM-BI-01"),
        "supply_chain": ("临期批次管理", "DOM-SCM-01"),
        "b2b_distribution": ("经销商信用额度", "DOM-B2B-01"),
        "ecommerce": ("电商订单", "DOM-ECOM-01"),
        "live_ecommerce": ("直播电商带货", "DOM-LIVECOM-01"),
        "live": ("直播打赏虚拟礼物", "DOM-LIVE-01"),
        "thirdparty": ("第三方开放平台 Webhook 回调", "DOM-3P-01"),
        "industrial": ("MES 生产工单", "DOM-IND-01"),
    }
    for dom, (title, expected) in cases.items():
        spec = {"meta": {"id": f"SPEC-B5-{dom}", "title": title, "domains": [dom]}}
        report = spec_lint.LintReport()
        triggered, _, _ = spec_lint.check_domain_assertions(spec, report)
        assert expected in triggered, (dom, triggered)
        assert any(f["code"] == expected and f["severity"] == "P1" for f in report.findings), (dom, report.findings)

    thin = [
        "b2b_distribution/b2b_distribution-knowledge.yml", "consumer/consumer-guardrails.yml",
        "cross_border/cross_border-knowledge.yml", "data_bi/data_bi-knowledge.yml",
        "education/education-knowledge.yml", "finance/finance-knowledge.yml",
        "fintech/fintech-knowledge.yml", "gov/gov-knowledge.yml",
        "healthcare/healthcare-knowledge.yml", "industrial/industrial-knowledge.yml",
        "oa_hrm/oa_hrm-knowledge.yml", "supply_chain/supply_chain-knowledge.yml",
    ]
    for rel in thin:
        d = loads_yaml((ROOT / "skills" / "pm-prd" / "references" / "domains" / rel).read_text(encoding="utf-8"), strict=True)["domain"]
        sms = d["part2_flows"]["state_machines"]
        assert len(sms) >= 2, rel
        objects = d["part17_business_data_objects"]["data_objects"]
        assert len(objects) >= 2, rel
        assert all(str(o.get("idempotency_key") or "").strip() for o in objects), rel
        assert str(d["part17_business_data_objects"].get("reconciliation_rule") or "").strip(), rel
        rules = d["part19_business_rules"]["rules"]
        assert rules and all(str(r.get("formula") or "").strip() and str(r.get("rounding_policy") or "").strip() for r in rules), rel

    ex = (ROOT / "skills" / "pm-redteam" / "references" / "expert-checklists.yml").read_text(encoding="utf-8")
    for term in ("consumer:", "scrm:", "cross_border:", "oa_hrm:", "data_bi:", "supply_chain:", "b2b_distribution:", "industrial:", "thirdparty:", "live_ecommerce:"):
        assert term in ex, term
    print("  [PASS] B5-02 45 assertions/24 domains, 12 thin libraries enriched, expert checklists extended")


def test_b5_03_pm_launch_and_lifecycle_tools() -> None:
    launch = (ROOT / "skills" / "pm-launch" / "SKILL.md").read_text(encoding="utf-8")
    for term in ("GTM", "产研", "客服", "运营", "法务", "应用商店", "小程序", "灰度", "观察窗口", "客服 SOP", "人工干预", "7 / 14 / 30", "功能下线"):
        assert term in launch, term
    assert (ROOT / "skills" / "pm-launch" / "references" / "launch-readiness-checklist.yml").exists()
    assert (ROOT / "skills" / "pm-launch" / "assets" / "launch-review-template.md").exists()
    cmd = (ROOT / "commands" / "pm-launch.md").read_text(encoding="utf-8")
    assert cmd.startswith("---\n") and "pm-launch" in cmd and "7/14/30" in cmd and "docs/07-launch/" in cmd
    assert "pm-launch" in (ROOT / "install.sh").read_text(encoding="utf-8")
    assert "pm-launch" in (ROOT / "install.ps1").read_text(encoding="utf-8-sig")
    for d in ("README.md", "docs/ARCHITECTURE.md", "docs/USER-GUIDE.md"):
        tx = (ROOT / d).read_text(encoding="utf-8")
        assert "13" in tx and "15" in tx, d
    discard_assets = [
        "assets/user-interview-guide-template.md",
        "assets/complaint-ticket-clustering-template.md",
        "assets/unit-economics-card-template.md",
    ]
    disc = (ROOT / "skills" / "pm-discover" / "SKILL.md").read_text(encoding="utf-8")
    for asset in discard_assets:
        assert (ROOT / "skills" / "pm-discover" / asset).exists(), asset
        assert asset in disc, asset
    for term in ("用户访谈提纲", "客诉工单聚类", "单位经济", "LTV/CAC", "毛利"):
        assert term in disc, term
    plan = (ROOT / "skills" / "pm-plan" / "SKILL.md").read_text(encoding="utf-8")
    for term in ("A/B 实验", "MDE", "样本量", "SRM", "租户串扰"):
        assert term in plan, term
    assert (ROOT / "skills" / "pm-plan" / "references" / "experiment-design-card.md").exists()
    print("  [PASS] B5-03 pm-launch GTM/review/sunset + discover research cards + pm-plan A/B experiment card")


def test_v342_round2_audit_fixes() -> None:
    """全面锁定 v3.4.2 二轮审查修复的所有 P0/P1 防回归契约。"""
    import zlib
    import spec_to_prd

    # 1. pm_os_update: unsafe rollback target guard + IDE pitfall_engine sync
    upd = _load_module("pm_os_update_v342", "scripts/pm_os_update.py")
    assert upd._is_safe_restore_target("", "dir") is None
    assert upd._is_safe_restore_target("/", "dir") is None
    assert upd._is_safe_restore_target(str(Path.home()), "dir") is None
    assert upd._is_safe_restore_target("relative/path", "dir") is None
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-upd-") as td:
        root = Path(td)
        fake_bkp = root / "backup"
        fake_bkp.mkdir()
        (fake_bkp / "manifest.json").write_text(
            json.dumps({"items": [{"backup": "000_x", "original": "", "kind": "dir"}]}),
            encoding="utf-8",
        )
        (fake_bkp / "000_x").mkdir()
        try:
            upd._restore_backup_dir(fake_bkp)
            raise AssertionError("unsafe empty original path was not blocked")
        except RuntimeError as exc:
            assert "不安全的回滚目标路径" in str(exc), str(exc)

        fake_home = root / "home"
        ide_dir = fake_home / ".cursor" / "skills"
        ide_dir.mkdir(parents=True)
        old_home = os.environ.get("HOME")
        try:
            os.environ["HOME"] = str(fake_home)
            upd.apply_update_from_source(ROOT)
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home
        assert (ide_dir / "pm-prd" / "scripts" / "pitfall_engine.py").is_file()
        assert (ide_dir / "pm-pitfalls" / "scripts" / "pitfall_engine.py").is_file()

    # 2. spec_lint: spec-schema.yaml 0 P0 / 0 P1, HTML <script> ERR_* scan, CLOSURE-05 waiver isolation, UC role_refs
    schema_rep = spec_lint.lint_spec(ROOT / "skills" / "pm-prd" / "assets" / "spec-schema.yaml")
    assert schema_rep.p0_count == 0 and schema_rep.p1_count == 0, schema_rep.findings
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-lint-") as td:
        proj = Path(td)
        proto_dir = proj / "prototype"
        proto_dir.mkdir()
        (proto_dir / "index.html").write_text(
            '<html><body><button data-uc="UC-1">提交</button></body>'
            '<script>const msg = "ERR_ORDER_EXPIRED";</script></html>',
            encoding="utf-8",
        )
        mini_spec = {
            "meta": {"id": "LINT-HTML-1", "title": "演示", "tier": "quick"},
            "roles": [{"id": "ROLE_A", "name": "操作员"}],
            "use_cases": [{"id": "UC-1", "title": "提交", "priority": "P0", "role_refs": ["ROLE_MISSING"]}],
        }
        sp = proj / "demo.spec.yaml"
        sp.write_text(dumps_yaml(mini_spec), encoding="utf-8")
        rep_html = spec_lint.lint_spec(sp, proto_dir=proto_dir)
        assert any(f["code"] == "PROTO-LANG-01" for f in rep_html.findings), rep_html.findings
        assert any(f["code"] == "UC-REF-01" and "ROLE_MISSING" in f["message"] for f in rep_html.findings), rep_html.findings

        # Waiving DOM-PAY-01 must NOT waive CLOSURE-05 2D matrix requirement.
        matrix_spec = {
            "meta": {
                "id": "LINT-MX-1",
                "title": "退款分摊矩阵校验",
                "tier": "standard",
                "waivers": [{"code": "DOM-PAY-01", "reason": "仅豁免精度"}],
            },
            "roles": [{"id": "ROLE_A", "name": "用户"}],
            "entities": [{"id": "ENT_ORDER", "name": "订单", "fields": [{"name": "order_id", "type": "string"}]}],
            "use_cases": [{"id": "UC-1", "title": "申请部分退款并退回优惠券", "priority": "P0", "role": "ROLE_A"}],
            "business_rules": [{"id": "BR-1", "rule": "支持部分退款与满减券分摊"}],
            "business_flows": [{
                "id": "FLOW-1", "name": "退款",
                "steps": [
                    {"id": "S1", "label": "申请", "kind": "start", "next": ["S2"]},
                    {"id": "S2", "label": "完成", "kind": "end", "next": []},
                ],
            }],
        }
        sp2 = proj / "mx.spec.yaml"
        sp2.write_text(dumps_yaml(matrix_spec), encoding="utf-8")
        rep_mx = spec_lint.lint_spec(sp2)
        assert any(f["code"] == "CLOSURE-05" for f in rep_mx.findings), rep_mx.findings

    # 3. spec_diff notifications/tracking_events + role_refs blast_radius
    sd = _load_module("spec_diff_v342", "skills/pm-change/scripts/spec_diff.py")
    sd_base = {
        "roles": [{"id": "ROLE_A", "name": "A"}],
        "notifications": [{"id": "N-1", "channel": "sms", "template": "旧模板"}],
        "tracking_events": [{"id": "T-1", "name": "click_buy", "trigger": "旧触发"}],
        "use_cases": [{"id": "UC-9", "title": "下单", "role_refs": ["ROLE_A"]}],
    }
    sd_new = copy.deepcopy(sd_base)
    sd_new["notifications"][0]["template"] = "新模板"
    sd_new["tracking_events"][0]["trigger"] = "新触发"
    sd_new["roles"][0]["data_scope"] = "tenant_id == ctx.tenant_id"
    d_out = sd.diff_specs(sd_base, sd_new)
    kinds = {c["kind"] for c in d_out["changes"]}
    assert "notification" in kinds and "tracking_event" in kinds, kinds
    assert "UC-9" in d_out["blast_radius"]["affected_use_cases"], d_out["blast_radius"]

    # 4. baseline_extract SQL /* ) */ comment & single-line nested TS object
    be = _load_module("baseline_extract_v342", "skills/pm-change/scripts/baseline_extract.py")
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-be-") as td:
        p = Path(td)
        (p / "s.sql").write_text(
            "CREATE TABLE invoices (\n  /* note with ) paren */\n  id BIGINT PRIMARY KEY,\n  total_fen BIGINT NOT NULL\n);\n",
            encoding="utf-8",
        )
        (p / "m.ts").write_text(
            "export interface ShipTo {\n  /* block comment */\n  address: { city: string; zip: string };\n  phone: string;\n}\n",
            encoding="utf-8",
        )
        sql_e = be.extract_sql_entities(p)
        assert {f["name"] for f in sql_e[0]["fields"]} == {"id", "total_fen"}, sql_e
        ts_e = be.extract_ts_interfaces(p)
        ts_names = {f["name"] for f in ts_e[0]["fields"]}
        assert {"address.city", "address.zip", "phone"} <= ts_names, ts_names

    # 5. change_scope_guard: openapi.yaml + HTML PRD <code>sha</code> + FUNCTION_TREE
    csg = _load_module("csg_v342", "skills/pm-change/scripts/change_scope_guard.py")
    assert any("home" in b for b in csg._nav_block_texts("const FUNCTION_TREE = [{id:'home'}];"))
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-csg-") as td:
        proj = Path(td)
        (proj / "docs" / "02-prd").mkdir(parents=True)
        (proj / "docs" / "06-handoff").mkdir(parents=True)
        (proj / "prototype").mkdir(parents=True)
        sp = proj / "docs" / "02-prd" / "demo.spec.yaml"
        sp.write_text("meta:\n  id: D1\n  title: Demo\n", encoding="utf-8")
        (proj / "docs" / "06-handoff" / "openapi.yaml").write_text(
            "info:\n  x-source-spec-sha256: deadbeef0000\n", encoding="utf-8"
        )
        (proj / "docs" / "06-handoff" / "PRD-demo.html").write_text(
            "<p>源规格指纹：<code>deadbeef0000</code></p>", encoding="utf-8"
        )
        snap = csg.create_snapshot(proj)
        sp.write_text("meta:\n  id: D1\n  title: Demo Updated\n", encoding="utf-8")
        vr = csg.verify_scope(proj, snap["id"], allow_patterns=["docs/**"])
        assert any("openapi.yaml" in s for s in vr["sync_warnings"]), vr["sync_warnings"]
        assert any("PRD-demo.html" in s for s in vr["sync_warnings"]), vr["sync_warnings"]

    # 6. hooks: prd_guard 0-P0 & corrupt PITFALLS.yml; memory_sync 07-launch; update_check JSON "{}"
    pg = _load_module("prd_guard_v342", "hooks/prd_guard.py")
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-hooks-") as td:
        hp = Path(td)
        (hp / "docs" / "02-prd").mkdir(parents=True)
        (hp / "docs" / "07-launch").mkdir(parents=True)
        (hp / "docs" / "99-memory").mkdir(parents=True)
        (hp / "docs" / "99-memory" / "PITFALLS.yml").write_text(":::corrupt: [yaml\n", encoding="utf-8")
        prd_f = hp / "docs" / "02-prd" / "PRD-test.md"
        prd_f.write_text("# 测试\n暂无方案，待补充\n", encoding="utf-8")
        issues = pg.inspect_prd(prd_f)
        assert any("占位符" in x for x in issues), issues

        launch_f = hp / "docs" / "07-launch" / "上线发布与复盘-v1.0.md"
        launch_f.write_text("# 发布复盘\n", encoding="utf-8")
        ms = _load_module("memory_sync_v342", "hooks/memory_sync.py")
        assert ms._is_pm_artifact_path("docs/07-launch/上线发布与复盘-v1.0.md")
        scanned = ms.scan_workspace_files(hp)
        assert "docs/07-launch/上线发布与复盘-v1.0.md" in scanned, scanned

        # update_check early-return must emit valid JSON "{}"
        fake_home = hp / "u_home"
        fake_home.mkdir()
        (fake_home / ".pm-os-update.json").write_text(
            json.dumps({"auto_update": False, "last_check": "2099-01-01T00:00:00Z"}),
            encoding="utf-8",
        )
        uc_proc = subprocess.run(
            [sys.executable, str(ROOT / "hooks" / "update_check.py")],
            input="{}",
            capture_output=True,
            text=True,
            env={**os.environ, "HOME": str(fake_home)},
        )
        assert uc_proc.returncode == 0 and uc_proc.stdout.strip() == "{}", (uc_proc.stdout, uc_proc.stderr)

    # 7. domain-assertions non-self-satisfying & 11 thin domain libraries clean
    all_asserts = loads_yaml(
        (ROOT / "skills" / "pm-prd" / "references" / "domain-assertions.yml").read_text(encoding="utf-8"),
        strict=True,
    )["assertions"]
    for a in all_asserts:
        if a.get("check_type") != "require_guardrail_terms":
            continue
        trig = {str(x).lower() for x in (a.get("trigger_keywords") or []) + (a.get("secondary_keywords") or [])}
        req = {str(x).lower() for x in (a.get("required_any") or [])}
        overlap = trig & req
        assert not overlap, f"Self-satisfying assertion {a.get('id')}: overlap={overlap}"

    thin_11 = [
        "b2b_distribution/b2b_distribution-knowledge.yml",
        "cross_border/cross_border-knowledge.yml",
        "data_bi/data_bi-knowledge.yml",
        "education/education-knowledge.yml",
        "finance/finance-knowledge.yml",
        "fintech/fintech-knowledge.yml",
        "gov/gov-knowledge.yml",
        "healthcare/healthcare-knowledge.yml",
        "industrial/industrial-knowledge.yml",
        "oa_hrm/oa_hrm-knowledge.yml",
        "supply_chain/supply_chain-knowledge.yml",
    ]
    for rel in thin_11:
        raw_txt = (ROOT / "skills" / "pm-prd" / "references" / "domains" / rel).read_text(encoding="utf-8")
        assert "按 action 条件校验：" not in raw_txt, f"Boilerplate rule left in {rel}"
        d = loads_yaml(raw_txt, strict=True)["domain"]
        for obj in d["part17_business_data_objects"]["data_objects"]:
            fnames = {str(f.get("field_name") or "").strip() for f in (obj.get("fields") or [])}
            idem = str(obj.get("idempotency_key") or "").strip()
            parts = [x.strip() for x in re.split(r"[+/]", idem) if x.strip()]
            assert parts and all(pt in fnames for pt in parts), (rel, obj.get("object_name"), idem, fnames)

    # 8. mobile-shell + prototype-shell injection & XSS/static handler checks + backend IDOR check
    mshell_path = ROOT / "skills" / "pm-prototype" / "assets" / "html-starter" / "mobile-shell.html"
    pshell_path = ROOT / "skills" / "pm-prototype" / "assets" / "html-starter" / "prototype-shell.html"
    mshell_txt = mshell_path.read_text(encoding="utf-8")
    pshell_txt = pshell_path.read_text(encoding="utf-8")
    assert "cloneDefaultState" in mshell_txt and "PM_OS_SPEC_BUNDLE_START" in mshell_txt
    assert not re.search(r"""onclick="[^"]*'\$\{esc\(""", mshell_txt), "XSS breakout in mobile-shell.html"
    assert not re.search(r"""onclick="[^"]*'\$\{esc\(""", pshell_txt), "XSS breakout in prototype-shell.html"
    m_handlers = set(re.findall(r'onclick="\s*([A-Za-z_$][\w$]*)\s*\(', mshell_txt)) - {"if"}
    assert m_handlers
    for name in m_handlers:
        assert re.search(rf"(?:function\s+{re.escape(name)}\s*\(|window\.{re.escape(name)}\s*=)", mshell_txt), f"undefined mobile onclick: {name}"
    ex_spec = loads_yaml(
        (ROOT / "skills" / "pm-prd" / "assets" / "example-order-refund-points.spec.yaml").read_text(encoding="utf-8"),
        strict=True,
    )
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-inj-") as td:
        for src_p in (mshell_path, pshell_path):
            dst_p = Path(td) / src_p.name
            shutil.copy2(src_p, dst_p)
            spec_to_prd.inject_spec_bundle_into_html(dst_p, ex_spec, "abc123def456")
            injected = dst_p.read_text(encoding="utf-8")
            assert '"sourceSha256": "abc123def456"' in injected, src_p.name

    backend_txt = (ROOT / "skills" / "pm-prototype" / "assets" / "backend" / "main.py").read_text(encoding="utf-8")
    assert "def list_items" in backend_txt
    list_section = backend_txt.split("def list_items", 1)[1].split("def ", 1)[0]
    assert "WHERE owner_id = ?" in list_section and "if x_user_id:" not in list_section, "GET /api/items IDOR guard missing"
    assert '@app.get("/api/v1/{entity_slug}/{item_id}"' in backend_txt
    assert '@app.post("/api/v1/{entity_slug}"' in backend_txt

    # 9. render_prd SVG namespacing with quotes/spaces/<style>
    rp = _load_module("render_prd_v342", "skills/pm-handoff/scripts/render_prd.py")
    svg_in = (
        '<svg><style>#c1 { fill: red; }</style><defs><clipPath id="c1"/></defs>'
        '<g clip-path="url(\'#c1\')" filter="url( #c1 )" data-href="#c1"><use xlink:href="#c1"/></g></svg>'
    )
    svg_out = rp._namespace_svg_ids(svg_in)
    m_id = re.search(r'<clipPath id="([^"]+)c1"/>', svg_out)
    assert m_id, svg_out
    pfx = m_id.group(1)
    assert f"#{pfx}c1" in svg_out and f"url('#{pfx}c1')" in svg_out and f"url(#{pfx}c1)" in svg_out
    assert f'xlink:href="#{pfx}c1"' in svg_out and 'data-href="#c1"' in svg_out, svg_out

    # 10. pitfall_engine --disable/--enable symmetry & global guard & new stages
    pe_script = ROOT / "scripts" / "pitfall_engine.py"
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-pe-") as td:
        pe_home = Path(td) / "home"
        pe_proj = Path(td) / "proj"
        pe_proj.mkdir()
        env_pe = {**os.environ, "PM_OS_HOME": str(pe_home)}
        r_dis = subprocess.run(
            [sys.executable, str(pe_script), "--disable", "PIT-BASE-01"],
            cwd=str(pe_proj), capture_output=True, text=True, env=env_pe,
        )
        assert r_dis.returncode == 0, r_dis.stderr
        r_en = subprocess.run(
            [sys.executable, str(pe_script), "--enable", "PIT-BASE-01"],
            cwd=str(pe_proj), capture_output=True, text=True, env=env_pe,
        )
        assert r_en.returncode == 0, r_en.stderr
        r_g = subprocess.run(
            [sys.executable, str(pe_script), "--disable", "GPIT-001"],
            cwd=str(pe_proj), capture_output=True, text=True, env=env_pe,
        )
        assert r_g.returncode != 0 and "Traceback" not in r_g.stderr, (r_g.returncode, r_g.stderr)
        for stg in ("plan", "redteam", "launch"):
            r_s = subprocess.run(
                [sys.executable, str(pe_script), "--project-root", str(pe_proj), "--stage", stg, "--brief"],
                capture_output=True, text=True, env=env_pe,
            )
            assert r_s.returncode == 0, (stg, r_s.stderr)

    # 11. yaml_lite folded >- blank line & 4-way SHA256 sync
    assert loads_yaml("text: >-\n  line1\n\n  line2\n", strict=True) == {"text": "line1\nline2"}
    yl_hashes = {
        hashlib.sha256((ROOT / "skills" / sk / "scripts" / "yaml_lite.py").read_bytes()).hexdigest()
        for sk in ("pm-prd", "pm-change", "pm-redteam", "pm-handoff")
    }
    assert len(yl_hashes) == 1, "yaml_lite.py drift across 4 skills"

    # 12. doc_ingest PDF stream ending with \n + precision detection
    di = _load_module("doc_ingest_v342", "skills/pm-domain-learn/scripts/doc_ingest.py")
    raw_pdf_stream = b"BT (Hello PDF FlateDecode stream verification payload with sufficient text length 1234567890) Tj ET"
    comp = zlib.compress(raw_pdf_stream) + b"\n"
    fake_pdf = b"%PDF-1.4\n1 0 obj\n<< /Filter /FlateDecode /DecodeParms << /Columns 4 >> /Length 99 >>\nstream\n" + comp + b"endstream\nendobj\n%%EOF"
    with tempfile.TemporaryDirectory(prefix="pm-os-v342-pdf-") as td:
        pdf_p = Path(td) / "sample.pdf"
        pdf_p.write_bytes(fake_pdf)
        out_txt, mode = di._extract_pdf_fallback(pdf_p)
        assert mode == "partial" and "Hello PDF FlateDecode" in out_txt, (mode, out_txt)
    corpus = di.analyze_corpus([{"file": "a.md", "ext": ".md", "code": "ok", "text": "订单金额100元按3人分摊，每月结算。"}])
    assert any("精度" in d.get("severity", "") or "尾差" in d.get("finding", "") for d in corpus["diagnostics"]), corpus["diagnostics"]
    corpus_ok = di.analyze_corpus([{"file": "b.md", "ext": ".md", "code": "ok", "text": "订单金额按 BIGINT 整数分存储。"}])
    assert not any("精度" in d.get("severity", "") for d in corpus_ok["diagnostics"]), corpus_ok["diagnostics"]

    # 13. All 13 commands/*.md portability check (no bare relative assets/references/scripts paths)
    for cmd_p in sorted((ROOT / "commands").glob("*.md")):
        cmd_tx = cmd_p.read_text(encoding="utf-8")
        bare = re.findall(r"(?<![A-Za-z0-9_>/])(?:assets|references|scripts)/[A-Za-z0-9_.\-/]+", cmd_tx)
        assert not bare, f"Non-portable relative path in {cmd_p.name}: {bare}"

    print("  [PASS] v3.4.2 round-2 audit regression suite (all 13 hardening areas)")


def main() -> int:
    print("Running PM-OS regression suite...")
    test_manifests_and_docs()
    test_py_compile_and_yaml_strict()
    test_yaml_and_spec_negative_gates()
    test_official_specs_and_attack_tests()
    test_memory_sync_noise_filter()
    test_p0_01_updater_install_path_and_scoped_rollback()
    test_p0_02_prototype_shell_scope_xss_and_rbac()
    test_p0_03_diagram_refresh_and_render_prd_svg_namespacing()
    test_p0_04_spec_lint_closure_and_proto_gates()
    test_p0_05_page_primary_key_and_same_source_bundle()
    test_p0_06_handoff_state_guard_fingerprints_and_pure_scan()
    test_p0_07_attack_generator_matrix_concurrency_and_idor()
    test_p0_08_spec_diff_full_blocks_and_baseline_extractors()
    test_b2_01_closure_gates_and_waivers()
    test_b2_02_schema_and_official_deep_benchmarks()
    test_b2_03_domain_state_machine_graph_health()
    test_b3_01_yaml_lite_and_pitfall_engine_hardening()
    test_b3_02_hook_protocols_memory_state_and_installers()
    test_b3_03_change_scope_guard_anchor_restore_sync_and_memory()
    test_b3_04_doc_ingest_formats_and_domain_match()
    test_b3_05_react_mobile_and_backend_static_contracts()
    test_b4_01_stage_timing_and_agent_scopes()
    test_b4_02_commands_terms_templates_and_docs_consistency()
    test_b5_01_ci_guardrails_exit_codes_and_prototype_static_handlers()
    test_b5_02_all_domains_assertions_and_thin_knowledge_completion()
    test_b5_03_pm_launch_and_lifecycle_tools()
    test_v342_round2_audit_fixes()
    print("ALL REGRESSION TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
