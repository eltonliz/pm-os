#!/usr/bin/env python3
"""PM-OS 本地与 CI 共享回归测试套件（零第三方依赖）。"""
from __future__ import annotations

import importlib.util
import json
import py_compile
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "pm-prd" / "scripts"))

import spec_lint  # noqa: E402
from yaml_lite import loads_yaml  # noqa: E402


def test_manifests_and_docs() -> None:
    ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    pj = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    cpj = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    mpj = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    assert pj["version"] == ver, f"plugin.json version {pj['version']} != {ver}"
    assert cpj["version"] == ver, f".claude-plugin/plugin.json version {cpj['version']} != {ver}"
    assert mpj["plugins"][0]["version"] == ver, f"marketplace.json version != {ver}"

    for label, txt in [
        ("plugin.json", json.dumps(pj, ensure_ascii=False)),
        (".claude-plugin/plugin.json", json.dumps(cpj, ensure_ascii=False)),
        (".claude-plugin/marketplace.json", json.dumps(mpj, ensure_ascii=False)),
    ]:
        assert "15" in txt, f"{label} description missing skill count 15"
        assert "PM-OS 3.0" not in txt, f"{label} still has stale PM-OS 3.0"
        assert "12 工程级" not in txt and "12 个工程级" not in txt, f"{label} still has stale 12 skill count"

    ps1 = (ROOT / "install.ps1").read_bytes()
    assert ps1.startswith(b"\xef\xbb\xbf"), "install.ps1 missing UTF-8 BOM"
    assert b".workbuddy" in ps1, "install.ps1 missing .workbuddy"
    print("  [PASS] Manifests, docs & install.ps1 BOM")


def test_py_compile_and_yaml_strict() -> None:
    py_files = [p for p in ROOT.rglob("*.py") if ".git" not in p.parts]
    for p in py_files:
        py_compile.compile(str(p), doraise=True)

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
    print("  [PASS] Negative gates (yaml_lite strict, schema, completeness, no false domain trigger, per-entity idem)")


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
            assert len(list(diag_dir.glob("*.svg"))) == 6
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


def main() -> int:
    print("Running PM-OS regression suite...")
    test_manifests_and_docs()
    test_py_compile_and_yaml_strict()
    test_yaml_and_spec_negative_gates()
    test_official_specs_and_attack_tests()
    test_memory_sync_noise_filter()
    print("ALL REGRESSION TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
