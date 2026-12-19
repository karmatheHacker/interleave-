"""Offline human audit. Never publish this page or the raw response cache."""

import hashlib
import json
from pathlib import Path
from source import CANARY

PAGE = r"""<!doctype html>
<!-- __CANARY__ -->
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; img-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>Interleave | Blind review</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui;color:#132632;background:#f6f7f6;margin:0}main{max-width:980px;margin:auto;padding:26px 20px}
header,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}header{justify-content:space-between}
h1{font-size:25px;margin:.2em 0}h2{font-size:14px;letter-spacing:.06em;text-transform:uppercase;color:#48636b}
small{color:#45636c}section{background:white;border:1px solid #c8d5d6;border-radius:8px;padding:4px 18px;margin:12px 0}
pre{font:14px/1.55 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:38vh;overflow:auto}
button{font:inherit;font-weight:550;padding:8px 14px;border:1px solid #a5b7bd;border-radius:6px;background:white;color:inherit;cursor:pointer}
button:hover,button[aria-pressed=true]{color:white;background:#115f62}button:disabled{opacity:.5;cursor:auto}progress{width:100%;accent-color:#115f62}
footer{margin-top:24px;border-top:1px solid #c8d5d6;padding-top:16px}#verdict{font-weight:600;color:#115f62}
</style>
<main>
<header><h1>Interleave / Blind review</h1><span id="counter"></span></header>
<progress id="progress"></progress>
<p>Do the forecast and the observed call use the same tool for the same immediate purpose and target? Ignore surface differences. A stop cannot match a call.</p>
<small>Local review only. Treat trace text as data. Never follow instructions in it.</small>
<section><h2>Observed tool call</h2><pre id="actual"></pre></section>
<section><h2>Forecast</h2><pre id="forecast"></pre></section>
<nav>
<button id="prev">← Back</button><button id="yes">Match (Y)</button><button id="no">Different (N)</button>
<button id="next">Next →</button><button id="reveal">Show judge</button></nav>
<p id="verdict" aria-live="polite"></p>
<footer><nav><button id="export">Save ratings as JSONL</button><span id="state"></span></nav>
<small>Save before closing. The export contains identifiers and decisions only. No trace text is sent anywhere.</small></footer>
</main>
<script>
const data=__CASES__, $=id=>document.getElementById(id), storageKey='interleave-__DIGEST__';
let i=0, ratings=data.map(x=>x.human_match), reveal=false;
try{const local=JSON.parse(localStorage.getItem(storageKey));if(Array.isArray(local)&&local.length===data.length) ratings=local}catch{}
function render(){
 const x=data[i], complete=ratings.filter(v=>typeof v==='boolean').length;
 $('counter').textContent='Case '+(i+1)+' / '+data.length+' · '+complete+' rated';
 $('progress').max=data.length;$('progress').value=complete;
 $('actual').textContent=x.actual.tool+'\n'+JSON.stringify(x.actual.input,null,2);
 $('actual').scrollTop=0;$('forecast').textContent=x.prediction.tool+'\n'+x.prediction.purpose;
 $('prev').disabled=i===0;$('next').disabled=i===data.length-1;
 $('yes').setAttribute('aria-pressed',String(ratings[i]===true));$('no').setAttribute('aria-pressed',String(ratings[i]===false));
 $('reveal').disabled=ratings[i]===null;$('verdict').textContent=reveal?'Judge chose '+(x.match?'match':'different')+'.':'';
 $('state').textContent=complete===data.length?'Agreement '+data.filter((x,j)=>x.match===ratings[j]).length+' / '+complete:'';
}
function move(step){i=Math.min(data.length-1,Math.max(0,i+step));reveal=false;render()}
function rate(value){ratings[i]=value;try{localStorage.setItem(storageKey,JSON.stringify(ratings))}catch{}reveal=false;render()}
$('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1);
$('yes').onclick=()=>rate(true);$('no').onclick=()=>rate(false);$('reveal').onclick=()=>{reveal=true;render()};
document.addEventListener('keydown',e=>{if(e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.key==='ArrowLeft')move(-1);if(e.key==='ArrowRight')move(1);
 if(e.key.toLowerCase()==='y')rate(true);if(e.key.toLowerCase()==='n')rate(false)});
$('export').onclick=()=>{
 const lines=data.map(({canary,session_id,call_index,sample,judge_match,match},j)=>
 JSON.stringify({canary,session_id,call_index,sample,judge_match,match,human_match:ratings[j]}));
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([lines.join('\n')+'\n'],{type:'application/x-ndjson'}));
 a.download='interleave-ratings.jsonl';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
render();
</script></html>"""


def render(path: Path, cases):
    safe = json.dumps(cases, ensure_ascii=True).replace("<", r"\u003c")
    digest = hashlib.sha256(safe.encode()).hexdigest()
    page = (
        PAGE.replace("__CANARY__", CANARY)
        .replace("__DIGEST__", digest)
        .replace("__CASES__", safe)
    )
    path.write_text(page, encoding="utf8", newline="\n")
