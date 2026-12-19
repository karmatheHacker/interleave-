"""Build in memory so reruns do not depend on a previously rendered page."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest

import explorer
from source import CANARY


class Explorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        source = json.loads((root / "evidence.json").read_text(encoding="utf-8"))
        cls.stress, cls.fresh = source["stress"], source.get("fresh")
        cls.robustness = source.get("robustness")
        cls.page = explorer.render(cls.stress, cls.fresh, cls.robustness)
        cls.payload = cls.page.split('id="stress">')[1].split("</script>")[0]

    def test_static_and_reproducible(self):
        self.assertEqual(
            self.page, explorer.render(self.stress, self.fresh, self.robustness)
        )
        self.assertIn(CANARY, self.page)
        self.assertIn("default-src 'none'", self.page)
        self.assertNotRegex(
            self.page, r"(?i)https?://|<input|<iframe|<script src|fetch\("
        )
        with self.assertRaises(ValueError):
            explorer.render({"synthetic": False})

    def test_only_scoped_fresh_aggregates(self):
        embedded = json.loads(self.payload)["fresh"]
        if not self.fresh:
            self.assertIsNone(embedded)
            return
        for key in ("primary", "refined"):
            row, source = embedded[key], self.fresh[key]
            for metric in (
                "gap_auroc",
                "gap_precision_90",
                "residual_auroc",
                "residual_precision_90",
                "delta_precision_90",
            ):
                for block in ("point", "ci95"):
                    self.assertEqual(row[block][metric], source[block][metric])
            for field in ("sessions", "positives", "gaps"):
                self.assertEqual(row[field], source[field])
        for name in self.fresh["strata"]:
            if name.startswith(("repo/", "contributor/")):
                self.assertNotIn(name.split("/", 1)[1], self.page)
        self.assertNotIn("transcript_sha256", self.page)
        self.assertNotIn("provenance", self.page)
        self.assertEqual(set(embedded), {"primary", "refined", "groups"})

    def test_only_primary_estimates_and_cost(self):
        embedded = json.loads(self.payload)
        self.assertEqual(embedded["seed"], self.stress["seed"])
        self.assertEqual(embedded["worst"], self.stress["worst"])
        for item, source in zip(embedded["cells"], self.stress["cells"], strict=True):
            for key, value in item.items():
                if key not in ("point", "ci95"):
                    self.assertEqual(value, source[key])
            self.assertEqual(set(item["point"]), set(item["ci95"]))
            for key, value in item["point"].items():
                self.assertTrue(key == "cost" or key.startswith(source["score"] + "_"))
                self.assertEqual(value, source["point"][key])
                self.assertEqual(item["ci95"][key], source["ci95"][key])
                if item["status"] != "ok":
                    self.assertIsNone(value)

    @unittest.skipUnless(shutil.which("node"), "optional Node smoke test")
    def test_controls_and_rendering(self):
        script = self.page.split("<script>")[1].split("</script>")[0]
        prefix = """
const assert=require('node:assert/strict');
const nodes={stress:{textContent:PAYLOAD},sensor:{value:'S1'}};
const document={getElementById(id){return nodes[id]??={setAttribute(k,v){this[k]=v},focus(){this.focused=true}}}};
""".replace("PAYLOAD", json.dumps(self.payload))
        checks = """
assert.equal($('real').hidden,!fresh);
assert.equal($('sim').hidden,!!fresh);
if(fresh){
 for(const rule of ['primary','refined']){
  $('rule').value=rule;
  $('rule').onchange();
  const r=fresh[rule];
  assert.equal($('realSupport').textContent,support(r));
  assert.ok($('gain').innerHTML.includes(estimate(r,'delta_precision_90')));
  for(const score of ['gap','residual']) for(const metric of ['auroc','precision_90'])
   assert.ok($('headline').innerHTML.includes(estimate({...r,score},metric)));
 }
 for(const [key,group] of Object.entries(fresh.groups)){
  $('family').value=key;
  $('family').onchange();
  assert.doesNotMatch($('strata').innerHTML,/undefined|NaN|null/);
  for(const r of Object.values(group)) assert.ok($('strata').innerHTML.includes(support(r)));
  if(key==='sensors') assert.match($('familyNote').textContent,/Simulated/);
 }
 $('realTab').onkeydown({key:'ArrowRight',preventDefault(){}});
 assert.equal($('simTab').focused,true);
 assert.equal($('simTab')['aria-selected'],'true');
 $('realTab').onclick();
 assert.equal($('sim').hidden,true);
}
$('simTab').onclick();
assert.equal($('sim').hidden,false);
assert.equal($('scenario').value,String(base));
assert.equal(($('grid').innerHTML.match(/<button/g)||[]).length,cross.length);
for(const s of Object.keys(views)){
  $('sensor').value=s;
  $('sensor').onchange();
  for(const t of ticks) for(const p of pads){
    $('tick').value=String(t);
    $('padding').value=p;
    $('tick').onchange();
    assert.equal(Number($('scenario').value),index(p,t));
    assert.match($('grid').innerHTML,/aria-pressed="true"/);
  }
  for(let i=0;i<rows.length;i++){
    $('scenario').value=String(i);
    $('scenario').onchange();
    const r=cell(i);
    assert.ok($('details').innerHTML.includes(name(r)));
    assert.ok($('compare').innerHTML.includes(support(r)));
    assert.ok($('compare').innerHTML.includes(estimate(cell(base),'auroc')));
    if(r.failure==='NA') assert.ok($('compare').innerHTML.includes('<strong>NA</strong>'));
    for(const id of ['compare','details','grid','sensors','worst'])
      assert.doesNotMatch($(id).innerHTML,/undefined|NaN|null/);
  }
}
$('reset').onclick();
assert.equal($('sensor').value,'S1');
assert.equal($('scenario').value,String(base));
"""
        proc = subprocess.run(
            [shutil.which("node"), "-"],
            input=(prefix + script + checks).encode(),
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(
            proc.returncode, 0, proc.stderr.decode(errors="replace")[-1000:]
        )
