"""在临时目录用 Playwright CLI 执行生成的业务场景并核验每份观测证据。"""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skills" / x / "scripts") for x in ("pm-prd", "pm-handoff")]
from yaml_lite import loads_yaml, dumps_yaml
from spec_to_prd import impact_runtime
from build_handoff import _browser_proof, _required_cases

# 独立业务夹具。只测试生成器、浏览器与证据校验链路，非真实 WMS。
STOCK = """<!doctype html><meta charset="utf-8"><select id="role">
<option value="guest">访客</option><option value="store">仓管</option></select>
<input id="qty" type="number"><button id="ship">确认出库</button>
<output id="stock"></output><p id="result"></p>
<script>
const byId=id=>document.getElementById(id);
let count=Number(localStorage.getItem('count')??10);
byId('stock').textContent=count;
byId('ship').onclick=()=>{
 const amount=Number(byId('qty').value);
 const error=byId('role').value!=='store'?'无权出库':
   (!Number.isInteger(amount)||amount<1||amount>count?'数量超限':'');
 if(!error){
   const before={units:count};
   count-=amount;
   localStorage.setItem('count',count);
   byId('stock').textContent=count;
   window.dispatchEvent(new CustomEvent('pm-os:impact',{detail:{uc:'UC-W',before,after:{units:count}}}));
 }
 byId('result').textContent=error||'出库完成';
};
</script>"""


def stock_spec():
    checks = []
    for key, role, qty, outcome, remaining in [
        ("DENY","guest",1,"无权出库",10), ("OVER","store",11,"数量超限",10),
        ("NORMAL","store",3,"出库完成",7), ("LIMIT","store",10,"出库完成",0)
    ]:
        checks.append(dict(id=key, name=outcome, steps=[
            ["select","#role",role], ["fill","#qty",str(qty)], ["click","#ship"],
            ["expect","#result",outcome],
            *([["exact","#pm-os-impact td:last-child",str(-qty)],["click","#pm-os-impact button"]]
              if remaining != 10 else [["count","#pm-os-impact",0]]),
            ["reload"], ["exact","#stock",str(remaining)]
        ]))
    return {"meta":{"id":"SPEC-WMS","title":"库存扣减"},
            "use_cases":[dict(id="UC-W",priority="P0",title="确认出库",role="store",
                              operation="quantity",effect_sample="扣减三件",effect_deltas={"units":-3},
                              ui_target="warehouse#ship",browser_checks=checks)]}


def run_case(folder, spec, entry, cli):
    folder.mkdir(exist_ok=True)
    proto = folder / "prototype"
    proto.mkdir(exist_ok=True)
    index = proto / "index.html"
    index.write_bytes(entry)
    sha = hashlib.sha256(spec.read_bytes()).hexdigest()[:12]
    cases = {row["case_id"]:row for row in _required_cases(loads_yaml(spec.read_text(),strict=True))
             if row["type"] == "browser"}
    if len(cases) != {"scrm":16, "warehouse":4, "notes":2}[folder.name]:
        raise ValueError(f"{folder.name} 声明场景数变化，请核对是否漏测")
    script = ROOT / "skills/pm-redteam/scripts/gen_attack_tests.py"
    subprocess.run([sys.executable,script,spec,"--playwright-out",folder/"suite.spec.ts"],check=True)
    use = {"viewport":{"width":1600,"height":990}}
    if os.getenv("PM_OS_BROWSER_CHANNEL"):
        use["channel"] = os.environ["PM_OS_BROWSER_CHANNEL"]
    config = {"workers":2,"fullyParallel":True,"timeout":20000,"use":use,"reporter":"list"}
    (folder/"playwright.config.cjs").write_text("module.exports="+json.dumps(config))
    subprocess.run(["node",cli,"test","suite.spec.ts"],cwd=folder,check=True,
                   env=dict(os.environ,PROTOTYPE_URL=index.as_uri()))
    verified = set()
    proofs = {}
    for log in (folder/"test-results").glob("*/browser.log"):
        data = json.loads(log.read_text())
        cid = data["case_id"]
        if cid in verified or not _browser_proof(folder,log,cases[cid],sha):
            raise ValueError(f"{cid} 证据重复或不匹配")
        verified.add(cid)
        proofs[cid] = log
        forged = folder/"invalid.log"
        forged.write_text(json.dumps(dict(data,observations=[])))
        if _browser_proof(folder,forged,cases[cid],sha):
            raise ValueError("丢失观测值后仍通过")
        if _browser_proof(folder,log,cases[cid],"expired"):
            raise ValueError("旧规格仍通过")
    if not verified or verified != cases.keys():
        raise ValueError(f"存在未执行的浏览器场景 {cases.keys()-verified}")
    print(folder.name, "核验浏览器证据", len(verified), flush=True)
    return proofs


# 在临时工作区验通正式交接和证据损坏后的撤回。评审状态由夹具提供。
NOTE = """<!doctype html><meta charset="utf-8"><label>个人备注<input id="note"></label><button id="save" data-uc="UC-001">保存</button><output id="result"></output><p id="saved"></p><script>
const q=id=>document.getElementById(id);
q('saved').textContent=localStorage.getItem('note');
q('save').onclick=()=>{let value=q('note').value.trim();if(!value){q('result').textContent='请输入备注';return;}localStorage.setItem('note',value);q('saved').textContent=value;q('result').textContent='已保存'};
</script>"""


def test_delivery(work, cli):
    doc={"meta":{"id":"SPEC-NOTE","title":"保存个人备注","version":"v1.0","tier":"lite","estimated_days":2},
         "roles":[dict(id="ROLE_PM",name="产品经理")],
         "entities":[dict(id="ENT_NOTE",name="备注",fields=[dict(name="body",label="内容",type="string",required=True)])],
         "business_rules":[dict(id="BR-001",name="非空",formula_or_constraint="备注去除空格后不能为空")],
         "use_cases":[dict(id="UC-001",priority="P1",role="ROLE_PM",title="记录个人备注",ui_target="notes#save",steps=["填写备注并保存"],postconditions=["刷新后内容保留"],rules=["BR-001"],
           browser_checks=[dict(id="SAVE",name="保存后刷新",steps=[["fill","#note","回访"],["click","#save"],["reload"],["exact","#saved","回访"]]),dict(id="EMPTY",name="空值拒绝",steps=[["fill","#note","  "],["click","#save"],["exact","#result","请输入备注"]])])]}
    spec = work/"note.spec.yaml"
    spec.write_text(dumps_yaml(doc))
    folder = work/"notes"
    folder.mkdir()
    (folder/"prototype").mkdir()
    (folder/"prototype/index.html").write_text(NOTE)
    scripts = ROOT/"skills"
    compiler = scripts/"pm-prd/scripts/spec_to_prd.py"
    handoff = scripts/"pm-handoff/scripts/build_handoff.py"
    target = folder/"docs/06-handoff"
    red = folder/"docs/03-redteam"
    demo = folder/"docs/05-demo"
    for path in (red,demo,target,folder/"docs/02-prd"):
        path.mkdir(parents=True)
    subprocess.run([sys.executable,compiler,spec,"-o",folder/"docs/02-prd/PRD-notes.md",
                    "--html",target/"PRD-notes.html","--tests-out",red/"test-cases.json",
                    "--openapi-out",target/"openapi.yaml"],check=True)
    proofs = run_case(folder,spec,NOTE.encode(),cli)
    args = [sys.executable,handoff,spec,"--project-root",folder,"--mode","single-agent"]
    for stage, path, title, file in [("redteam",red,"红队评审报告","review.json"),
                                      ("demo",demo,"Demo验收报告","acceptance.json")]:
        (path/(title+".md")).write_text("临时集成测试，评审为夹具。\n交接结论：通过\n")
        data = json.loads(subprocess.check_output(args+["--template",stage],text=True))
        data.update(status="passed",open_p0=0)
        if stage == "demo":
            data.update(ux_status="passed")
            for case in data["cases"]:
                log = proofs[case["case_id"]]
                name = case["case_id"]+".log"
                shutil.copyfile(log, demo/name)
                case.update(status="passed",actual=json.loads(log.read_text())["observations"][-1][-1],evidence=name)
        (path/file).write_text(json.dumps(data))
    out = target/"交接.md"
    strict = args+["--strict","-o",out]
    subprocess.run(strict,check=True)
    if "本轮实测 2 条" not in out.read_text() or not (demo/"evidence.lock.json").exists():
        raise ValueError("未按真实证据定稿")
    (demo/name).write_text("{}")
    result = subprocess.run(strict,capture_output=True,text=True)
    if result.returncode != 1 or out.exists() or "自动化观测记录" not in result.stderr:
        raise ValueError("损坏的浏览器证据未触发撤回")
    print("notes 真实浏览器记录通过严格交接，损坏证据后撤回正式件", flush=True)


def main():
    cli = Path(subprocess.check_output(["node","-p",'require.resolve("playwright/package.json")'],
                                      text=True).strip()).with_name("cli.js")
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        # Playwright 主包自带同一个 test runner。临时入口让生成文件也能在仅装主包时直接执行。
        module = work / "node_modules/@playwright/test"
        module.mkdir(parents=True)
        (module/"index.js").write_text("module.exports=require("+json.dumps(str(cli.with_name("test.js")))+")")
        test_delivery(work,cli)
        scrm = ROOT/"showcase/b2b-scrm"
        run_case(work/"scrm", scrm/"scrm-b2b.spec.yaml", (scrm/"prototype.html").read_bytes(),cli)
        spec = work/"stock.yaml"
        spec.write_text(dumps_yaml(stock_spec()))
        html = STOCK + "<script>" + impact_runtime(stock_spec()) + "</script>"
        run_case(work/"warehouse",spec,html.encode(),cli)


if __name__ == "__main__":
    main()
