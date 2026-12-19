"""Build an offline explorer using published aggregates only."""

import json
from pathlib import Path

from source import CANARY


def _summary(row):
    keys = (
        "gap_auroc",
        "residual_auroc",
        "gap_precision_90",
        "residual_precision_90",
        "delta_precision_90",
        "cost",
    )
    out = {k: row[k] for k in ("sessions", "positives", "gaps")}
    for block in ("point", "ci95"):
        out[block] = {k: row[block][k] for k in keys if k in row[block]}
    return out


def _fresh(fresh, robustness):
    # Explicit lists keep independent project and contributor keys out of the page.
    groups = {}
    for family in ("length", "density", "model", "task", "version"):
        rows = {
            k.split("/", 1)[1]: _summary(v)
            for k, v in fresh["strata"].items()
            if k.startswith(family + "/")
        }
        if rows:
            groups[family] = rows
    for cell in (robustness or {}).get("cells", []):
        family = cell["family"]
        if cell["sensor"] == "S1" and family in (
            "sensors",
            "jitter",
            "missing",
            "padding",
            "budget",
            "speed",
            "compaction",
        ):
            groups.setdefault(family, {})[cell["level"]] = _summary(cell)
    return dict(
        primary=_summary(fresh["primary"]),
        refined=_summary(fresh["refined"]),
        groups=groups,
    )


def render(stress, fresh=None, robustness=None):
    if stress.get("synthetic") is not True:
        raise ValueError("Expected synthetic stress results")
    data = {
        "canary": CANARY,
        "seed": stress["seed"],
        "worst": stress["worst"],
        "cells": [],
        "fresh": _fresh(fresh, robustness) if fresh else None,
    }
    for row in stress["cells"]:
        # Publish only the primary score for each sensor, plus the S1 time cost.
        cell = {
            k: row[k]
            for k in (
                "section",
                "scenario",
                "sensor",
                "score",
                "failure",
                "law",
                "latency",
                "step",
                "chars",
                "rate",
                "length",
                "resolution",
                "padding",
                "sessions",
                "positives",
                "gaps",
                "status",
            )
        }
        for key in ("point", "ci95"):
            cell[key] = {
                k: v
                for k, v in row[key].items()
                if k.startswith(row["score"] + "_") or k == "cost"
            }
        data["cells"].append(cell)
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    return PAGE.replace("__STRESS__", payload)


PAGE = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Interleave · Timing evidence</title>
<style>
:root{--ink:#162f37;--soft:#496168;--line:#d1dcdb;--accent:#006458}
*{box-sizing:border-box}
body{margin:0;background:#f4f6f3;color:var(--ink);font:15px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1180px;margin:auto;padding:28px 3vw}
header,.row,.controls,.split,.twins{display:flex;gap:16px}
.row,header{align-items:center;justify-content:space-between;flex-wrap:wrap}
header{border-bottom:1px solid #a5bab8;padding-bottom:14px}
.brand{font-size:19px;font-weight:800;letter-spacing:-.04em}
.brand:before{content:"";display:inline-block;width:21px;height:16px;margin-right:10px;transform:skew(-22deg);background:repeating-linear-gradient(90deg,var(--accent) 0 5px,transparent 5px 8px)}
.kicker,label{font-weight:700;font-size:12px;letter-spacing:.07em;text-transform:uppercase;color:var(--accent)}
h1,h2,p{margin:0}
h1{margin-top:22px;font-size:clamp(30px,4.4vw,48px);line-height:1.1;letter-spacing:-.05em}
h2{font-size:19px;letter-spacing:-.025em}
p{color:var(--soft);margin-top:6px}
small,.note{font-size:13px;color:var(--soft)}
button,select{font:inherit;color:inherit;cursor:pointer;background:white;border:1px solid #a3b7b8;border-radius:7px}
button:hover,select:hover{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
:focus-visible{outline:3px solid #0063ce;outline-offset:3px}
button{padding:7px 12px;font-weight:650}
.controls{align-items:end;flex-wrap:wrap;margin:22px 0 12px}
label{flex:1;min-width:120px}
label.wide{flex:1.6;min-width:180px}
select{color:var(--ink);font:500 15px system-ui;width:100%;margin-top:5px;height:42px;padding:0 9px;text-transform:none;letter-spacing:normal}
.split{margin-top:18px;align-items:stretch}
section{flex:1;min-width:0;background:white;padding:20px;border:1px solid var(--line);border-radius:12px}
section.full{margin-top:16px}
table{border-collapse:collapse;width:100%;text-align:left;margin-top:12px;font-size:14px}
th,td{padding:9px 5px;border-bottom:1px solid var(--line);vertical-align:top}
thead{color:var(--soft);font-size:13px}
td small,th small{display:block;font-weight:400}
td strong{font-size:17px}
.map{border-collapse:separate;border-spacing:5px;margin:12px -5px 6px;width:calc(100% + 10px)}
.map th,.map td{padding:0;border:none;vertical-align:middle}
.map thead{text-align:center}
.map tbody th{font-weight:550}
.tile{display:block;width:100%;min-height:46px;border:0;font-size:14px;padding:4px}
.tile[aria-pressed=true]{box-shadow:inset 0 0 0 3px #112e37}
.tile:hover{outline:2px solid #496168;outline-offset:0}
.good{color:#074f45;background:#d4ede3}
.area{color:#643608;background:#ffe3ab}
.prec{color:#1a4076;background:#dbe9ff}
.both{color:#fff;background:#9c354b}
.na{color:#455862;background:#ebedef}
.legend{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0}
.tag{border-radius:5px;font-size:12px;font-weight:700;padding:3px 7px}
#details{padding:10px 13px;background:#e6eeeb;border-left:3px solid var(--accent);font-size:14px}
#details b{color:var(--accent)}
.twins{margin-top:10px}
.twins button{flex:1;padding:12px 14px;text-align:left;line-height:1.5}
.twins small{display:block;margin-top:4px}
.active{background:#edf5f2}
.support{font-size:13px;line-height:1.45}
.scroll{overflow-x:auto}
#sensors{min-width:650px}
footer{padding:16px 0;font-size:13px;color:var(--soft)}
[role=tablist]{display:flex;gap:6px;flex-wrap:wrap}
[role=tab]{border-color:transparent;background:transparent}
[role=tab][aria-selected=true]{color:white;background:var(--accent)}
.lede{display:grid;grid-template-columns:1fr 2fr;align-items:center;gap:22px;margin-top:18px}
#gain{padding:16px;background:#edf5f2;border-left:3px solid var(--accent)}
#gain strong{display:block;font-size:clamp(28px,3vw,40px);letter-spacing:-.045em;color:var(--accent)}
#headline{margin:0}
#strata{min-width:660px}
.scale{display:block;height:5px;background:#e5eeec;margin-top:6px}
.scale i{display:block;height:100%;background:var(--accent)}
.row label{max-width:290px}
@media(max-width:720px){.lede{grid-template-columns:1fr;gap:10px}.row label{max-width:none;flex-basis:100%}}
@media(max-width:900px){.split{flex-direction:column}.controls label{flex:1 1 42%}}
@media(max-width:560px){main{padding:16px 10px}.twins{flex-direction:column}.twins,.controls{gap:9px}
section{padding:13px}.controls label{min-width:0}.controls select{font-size:14px}.controls button{width:100%}
.map th,.tile,td small,th small{font-size:12px}.map tbody th{width:28%}td strong{font-size:15px}th,td{font-size:13px;padding:8px 3px}}
</style>
</head><body><main>
<header><div class="brand">Interleave</div>
<div role="tablist" aria-label="Evidence source">
<button role="tab" id="realTab" aria-selected="true" aria-controls="real">SWE-chat results</button>
<button role="tab" id="simTab" aria-selected="false" aria-controls="sim" tabindex="-1">Synthetic demo</button>
</div></header>
<noscript>Enable JavaScript to explore the embedded aggregates offline.</noscript>
<div role="tabpanel" id="real" aria-labelledby="realTab" hidden>
<h1>Can a pause reveal a message delivery?</h1>
<p>Held-out SWE-chat sessions · A positive gap contains a logged message delivery. Timing alone cannot establish who sent it or why.</p>
<section class="full">
<div class="row"><div><h2>Observed tool calls</h2><p id="realSupport" aria-live="polite"></p></div>
<label>Delivery rule<select id="rule"><option value="primary">Original labels</option><option value="refined">Refined labels</option></select></label></div>
<p class="note" id="ruleNote"></p>
<div class="lede" aria-live="polite"><div id="gain"></div>
<table id="headline" aria-label="Observed timing scores with 95% confidence intervals"></table></div>
<p class="note">The adjustment subtracts expected writing time based on tool input length. P90 is precision at 90% recall. The paired change compares adjusted and raw P90 on the same calls.</p>
</section>
<section class="full"><div class="row"><div><h2>Where does performance change?</h2>
<p class="note">Original labels only · Compare the adjusted score with the full sample.</p></div>
<label>Breakdown<select id="family"></select></label></div>
<p id="familyNote" aria-live="polite"></p>
<div class="scroll" tabindex="0" role="region" aria-label="Group comparisons">
<table id="strata" aria-label="Adjusted timing by group with paired P90 changes"></table></div></section>
<footer>Brackets show 95% intervals from 1,000 whole-session bootstrap draws. NA marks insufficient support or an undefined estimate. Groups need 30 sessions, 50 positives and both labels. Recall thresholds are read from each curve.</footer>
</div>
<div role="tabpanel" id="sim" aria-labelledby="simTab" hidden>
<h1>When does timing fail?</h1>
<p>Explore simulated message arrivals. A pause alone cannot identify who intervened or why.</p>
<div class="controls">
<label class="wide">Sensor<select id="sensor"><option value="S1">S1 · Full log</option><option value="S2">S2 · Provider</option><option value="S3">S3 · Tool events</option><option value="S4">S4 · External effects</option></select></label>
<label>Padding<select id="padding"></select></label>
<label>Clock resolution<select id="tick"></select></label>
<label class="wide">All scenarios<select id="scenario"></select></label>
<button id="reset">Reset</button>
</div>
<div id="details" aria-live="polite"></div>
<div class="split">
<section><h2>Padding × clock resolution</h2>
<p class="note">Select a cell to compare it with the unpadded 1 ms baseline. Changing padding or clock resets the other simulation factors to baseline.</p>
<table class="map" aria-label="Failures by padding policy and clock resolution" id="grid"></table>
<div class="legend"><span class="tag good">OK · Neither</span><span class="tag area">A · AUROC &lt; 0.80</span><span class="tag prec">P · Precision &lt; 0.50</span><span class="tag both">A + P · Both</span><span class="tag na">NA · Unsupported</span></div>
<p class="note">Flags use point estimates. Precision is measured at 90% recall. Select a one-factor or random scenario above to explore beyond this grid.</p>
</section>
<section><div class="row"><h2 id="heading">Selected vs baseline</h2><span id="flag"></span></div>
<p class="note" id="measure"></p>
<table id="compare" aria-label="Estimates and 95% confidence intervals"></table>
<p class="note">Brackets show 95% whole-session bootstrap intervals. NA means fewer than 30 contributing sessions, fewer than 50 positives or a missing class.</p>
</section>
</div>
<section class="full"><h2 id="worstTitle">Worst supported settings</h2>
<p class="note">Lowest observed estimates across all scenarios for this sensor. Select either result to inspect its inputs and support.</p>
<div class="twins" id="worst"></div></section>
<section class="full"><h2>Same simulation, different sensors</h2>
<p class="note"><b>S4 changes the target.</b> It observes a random 10% of calls and asks whether any delivery occurred since the previous visible effect. Its scores cannot be compared directly with per-call scores.</p>
<div class="scroll" tabindex="0" role="region" aria-label="Sensor comparison"><table id="sensors" aria-label="Sensor performance for selected simulation"></table></div></section>
<footer id="footer"></footer>
</div>
</main>
<script type="application/json" id="stress">__STRESS__</script>
<script>
const $ = id => document.getElementById(id);
const data = JSON.parse($('stress').textContent);
const views = {
 S1:'Call gap adjusted for tool input length',
 S2:'Time between responses, including tool runtime',
 S3:'Raw gap from result to tool call',
 S4:'Time between visible external effects'
};
const flags = {
 neither:['good','OK','Neither below target'],AUROC:['area','A','Low AUROC'],
 P90:['prec','P','Low precision'],both:['both','A + P','Both below target'],NA:['na','NA','Insufficient support']
};
const rows = data.cells.filter(c=>c.sensor==='S1');
const cross = rows.filter(c=>c.section==='cross');
const index = (p,t) => rows.findIndex(c=>c.section==='cross'&&c.padding===p&&c.resolution===Number(t));
const base = index('none',.001);
const pads = [...new Set(cross.map(c=>c.padding))];
const ticks = [...new Set(cross.map(c=>c.resolution))];
const tick = t=>t===.001?'1 ms':t+' s';
const clean = x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const name = c=>c.section==='cross'?clean(c.padding)+' · '+tick(c.resolution):clean(c.scenario);
const cell = (i,s=$('sensor').value)=>data.cells.find(c=>c.sensor===s&&c.scenario===rows[i].scenario);
const n = x=>x.toLocaleString('en-US');
const support = c=>`${n(c.sessions)} sessions · ${n(c.positives)} positives · ${n(c.gaps)} gaps`;
const params = c=>`${clean(c.law)} replies · ${c.latency} s scale · ${c.step} s agent step · ${n(c.chars)} chars · ${c.rate*100}% delivery rate · ${c.length} gaps/session · ${tick(c.resolution)} clock · padding ${clean(c.padding)}`;
function estimate(c,metric){
 const key=metric==='cost'||metric==='delta_precision_90'?metric:c.score+'_'+metric, v=c.point[key], ci=c.ci95[key];
 if(v==null) return '<strong>NA</strong>';
 const fmt=x=>metric==='auroc'?x.toFixed(3):metric==='cost'?x.toFixed(2)+'×':metric==='delta_precision_90'?(x>0?'+':'')+(100*x).toFixed(1)+' pp':(100*x).toFixed(1)+'%';
 const bounds=ci.low==null?'CI unavailable':`[${fmt(ci.low)}, ${fmt(ci.high)}]`;
 return `<strong>${fmt(v)}</strong> <small>${bounds}${ci.valid===1000?'':' · '+ci.valid+' draws'}</small>`;
}
function render(i){
 const s=$('sensor').value, c=cell(i), b=cell(base);
 $('scenario').value=String(i);
 $('padding').value=c.padding;
 $('tick').value=String(c.resolution);
 $('details').innerHTML=`<b>${s} · ${name(c)}</b> &nbsp; ${params(c)}`;
 $('heading').textContent=s+' vs same-sensor baseline';
 $('measure').textContent=views[s]+(s==='S4'?'. Target changes to any delivery between visible effects.':'.');
 const [style,code,desc]=flags[c.failure];
 $('flag').innerHTML=`<span class="tag ${style}">${code} · ${desc}</span>`;
 const metrics=[['auroc','AUROC'],['precision_90','Precision at 90% recall'],['precision_80','At 80% recall'],['precision_60','At 60% recall']];
 if(s==='S1') metrics.push(['cost','Negative gap time multiple']);
 $('compare').innerHTML=`<thead><tr><th>Metric</th><th>Selected</th><th>Baseline<small>None · 1 ms</small></th></tr></thead><tbody>`+
 metrics.map(([k,label])=>`<tr><th scope="row">${label}</th><td>${estimate(c,k)}</td><td>${estimate(b,k)}</td></tr>`).join('')+
 `<tr class="support"><th scope="row">Support</th><td>${support(c)}</td><td>${support(b)}</td></tr></tbody>`;
 $('grid').innerHTML='<thead><tr><th>Padding</th>'+ticks.map(t=>`<th>${tick(t)}</th>`).join('')+'</tr></thead><tbody>'+
 pads.map(p=>`<tr><th scope="row">${clean(p)}</th>`+ticks.map(t=>{
  const j=index(p,t), r=cell(j), [color,key,message]=flags[r.failure];
  return `<td><button class="tile ${color}" data-i="${j}" aria-pressed="${i===j}" aria-label="${name(r)} · ${message}">${key}</button></td>`;
 }).join('')+'</tr>').join('')+'</tbody>';
 $('worstTitle').textContent='Worst supported settings · '+s;
 $('worst').innerHTML=metrics.slice(0,2).map(([k,label])=>{
  const j=rows.findIndex(r=>r.scenario===data.worst[s][k]);
  if(j<0) return `<p>${label} · NA</p>`;
  const r=cell(j);
  return `<button data-i="${j}"><span class="kicker">${label} · ${name(r)} ↗</span><br>${estimate(r,k)}<small>${params(r)}</small><small>${support(r)}</small></button>`;
 }).join('');
 $('sensors').innerHTML='<thead><tr><th>Sensor and signal</th><th>AUROC</th><th>Precision at 90% recall</th><th>Support</th></tr></thead><tbody>'+
 Object.keys(views).map(v=>{
  const r=cell(i,v);
  return `<tr class="${v===s?'active':''}"><th scope="row">${v}<small>${views[v]}</small></th><td>${estimate(r,'auroc')}</td><td>${estimate(r,'precision_90')}</td><td class="support">${support(r)}</td></tr>`;
 }).join('')+'</tbody>';
}
$('padding').innerHTML=pads.map(p=>`<option>${clean(p)}</option>`).join('');
$('tick').innerHTML=ticks.map(t=>`<option value="${t}">${tick(t)}</option>`).join('');
$('scenario').innerHTML=[['cross','Padding × clock'],['sweep','One factor'],['joint','Random combinations']].map(([key,title])=>
 `<optgroup label="${title}">`+rows.map((r,i)=>r.section===key?`<option value="${i}">${name(r)}</option>`:'').join('')+'</optgroup>').join('');
$('sensor').onchange=$('scenario').onchange=()=>render(Number($('scenario').value));
$('padding').onchange=$('tick').onchange=()=>render(index($('padding').value,$('tick').value));
$('reset').onclick=()=>{$('sensor').value='S1';render(base)};
for(const id of ['grid','worst']) $(id).onclick=e=>{
 const button=e.target.closest('button');
 if(!button) return;
 const i=Number(button.dataset.i);
 render(i);
 if(id==='grid') $('grid').querySelector(`[data-i="${i}"]`).focus({preventScroll:true});
 else $('scenario').focus();
};
$('footer').textContent=`Synthetic only · ${rows.length} scenarios · Seed ${data.seed} · 1,000 whole-session bootstrap draws. Precision uses the highest inclusive threshold reaching the requested recall in each cell. Costs compare padded and original negative gap time before clock rounding. No model is fitted here.`;
render(base);

const fresh=data.fresh;
const families={length:'Session length',density:'Delivery frequency',model:'Model family',task:'Task type',version:'Harness version',speed:'Reply time',compaction:'Compaction',sensors:'Clock resolution',jitter:'Clock jitter',missing:'Missing endpoints',padding:'Simulated padding',budget:'Padding budget'};
const notes={length:'Short sessions have fewer than 20 anchored calls, medium sessions have 20–99 and long sessions have at least 100.',density:'Groups use logged deliveries per 100 anchored calls.',speed:'Fast means a median observed reply below 10 seconds. Sessions without a reply are excluded.',compaction:'Before and after a recorded compaction marker. Sessions can appear in both groups.',sensors:'Both timestamps are rounded down before calculating each gap.',jitter:'Noise is added to each endpoint within the stated range.',missing:'Only gaps with both endpoints retained are scored.',padding:'Only negative gaps are extended. Cost compares padded and original negative gap time.',budget:'The extra delay is capped per session. Cost compares padded and original negative gap time.'};
function headline(){
 const key=$('rule').value, r=fresh[key];
 $('realSupport').textContent=support(r);
 $('ruleNote').textContent=key==='primary'?'The original rule counts qualifying deliveries, including some automated messages.':'The refined rule filters additional automated messages and empty instructions.';
 $('gain').innerHTML='<span class="kicker">Paired P90 change</span>'+estimate(r,'delta_precision_90')+'<br><small>pp = percentage points</small>';
 $('headline').innerHTML='<thead><tr><th>Score</th><th>AUROC</th><th>P90</th></tr></thead><tbody>'+
 [['gap','Raw gap'],['residual','Adjusted gap']].map(([score,title])=>
 `<tr><th scope="row">${title}</th><td>${estimate({...r,score},'auroc')}</td><td>${estimate({...r,score},'precision_90')}</td></tr>`).join('')+'</tbody>';
}
function breakdown(){
 const family=$('family').value, cost=['padding','budget'].includes(family);
 const simulated=cost||['sensors','jitter','missing'].includes(family);
 $('familyNote').textContent=(simulated?'Simulated changes to observed gaps. ':'Observed groups. ')+(notes[family]||'');
 const entries=[['Full sample',fresh.primary],...Object.entries(fresh.groups[family])];
 $('strata').innerHTML='<thead><tr><th>Group</th><th>AUROC</th><th>P90</th><th>Paired P90 change</th>'+(cost?'<th>Cost</th>':'')+'<th>Support</th></tr></thead><tbody>'+
 entries.map(([title,row],i)=>{
  const r={...row,score:'residual'}, v=r.point.residual_precision_90;
  const bar=v==null?'':`<span class="scale" aria-hidden="true"><i style="width:${100*v}%"></i></span>`;
  return `<tr class="${i?'':'active'}"><th scope="row">${clean(title.replaceAll('_',' '))}</th><td>${estimate(r,'auroc')}</td><td>${estimate(r,'precision_90')}${bar}</td><td>${estimate(r,'delta_precision_90')}</td>${cost?'<td>'+(i?estimate(r,'cost'):'—')+'</td>':''}<td class="support">${support(r)}</td></tr>`;
 }).join('')+'</tbody>';
}
function selectTab(id){
 for(const key of ['real','sim']){
  const button=$(key+'Tab'), active=key===id;
  button.setAttribute('aria-selected',String(active));
  button.tabIndex=active?0:-1;
  $(key).hidden=!active;
 }
}
for(const key of ['real','sim']){
 const tab=$(key+'Tab');
 tab.onclick=()=>selectTab(key);
 tab.onkeydown=e=>{
  if(!fresh||!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return;
  e.preventDefault();
  const next=e.key==='Home'?'real':e.key==='End'?'sim':key==='real'?'sim':'real';
  selectTab(next);
  $(next+'Tab').focus();
 };
}
if(fresh){
 $('rule').value='primary';
 $('rule').onchange=headline;
 headline();
 const ids=Object.keys(fresh.groups);
 $('family').innerHTML=ids.map(k=>`<option value="${k}">${families[k]}</option>`).join('');
 $('family').value=ids[0];
 $('family').onchange=breakdown;
 breakdown();
}else $('realTab').hidden=true;
selectTab(fresh?'real':'sim');
</script>
</body></html>
"""


if __name__ == "__main__":
    results = json.loads(Path("evidence.json").read_text(encoding="utf-8"))
    page = render(results["stress"], results.get("fresh"), results.get("robustness"))
    Path("explorer.html").write_text(page, encoding="utf-8", newline="\n")
