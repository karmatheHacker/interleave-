"""Seeded, local-only human review of individual objective or novelty decisions."""

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

from replay_sample import priority
from source import CANARY
from surprise import compact, sanitized


def _sample(variant, rows, seed):
    """Round-robin over each label's occupied scores, skipping exhausted levels."""
    if variant not in ("v2", "v2_strong", "v3"):
        raise ValueError("Unknown review variant")
    groups = {0: defaultdict(list), 1: defaultdict(list)}
    seen = set()
    for row in rows:
        uid = row["session_id"], row["call_index"]
        if uid in seen:
            raise ValueError("Duplicate review call")
        seen.add(uid)
        y, score = row["label_v2"], row[variant]
        if y not in groups or score is None or not math.isfinite(score):
            raise ValueError("Expected a binary label and a finite review score")
        if len(row[variant + "_samples"]) != 3:
            raise ValueError("Incomplete decision set")
        groups[y][score].append(row)

    def key(row, purpose):
        return priority(
            seed, f"{variant}-{purpose}", row["session_id"], row["call_index"]
        )

    chosen = []
    for levels in groups.values():
        # Independently break ties in the last, potentially incomplete round.
        candidates = [
            (depth, key(row, "round"), row)
            for bucket in levels.values()
            for depth, row in enumerate(sorted(bucket, key=lambda r: key(r, "call")))
        ]
        if len(candidates) < 20:
            raise ValueError("Need at least 20 distinct calls per label")
        chosen.extend(row for _, _, row in sorted(candidates)[:20])
    for row in sorted(chosen, key=lambda r: key(r, "order")):
        index = min(range(3), key=lambda i: key(row, f"sample-{i}"))
        yield row, index


def _record(variant, row, index):
    sample = row[variant + "_samples"][index]
    window = []
    for call in row["window"]:
        value = call["input"]
        text = value if isinstance(value, str) else compact(value)
        window.append(dict(tool=sanitized(call["tool"]), input=sanitized(text[:300])))
    if not 1 <= len(window) <= 3:
        raise ValueError("Expected a window of one to three calls")
    record = dict(
        canary=CANARY,
        variant=variant,
        session_id=row["session_id"],
        call_index=row["call_index"],
        sample=index + 1,
        label_v2=row["label_v2"],
        score=row[variant],
        window=window,
        human_rating=None,
    )
    if variant == "v3":
        record.update(
            history=sanitized(row["history"]),
            rating=sample["rating"],
            source=sample["source"],
            quote=sanitized(sample["quote"]),
            quote_verified=sample["quote_verified"],
        )
    else:
        record.update(
            objectives=[sanitized(x) for x in sample["objectives"]],
            verdict=sample["verdict"],
        )
    return record


def export(variant, rows, directory, seed=20261214):
    """Write local review evidence and an offline page. Preserve prior annotations."""
    records = [_record(variant, row, i) for row, i in _sample(variant, rows, seed)]
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{variant}_review.jsonl"
    if path.exists():
        old = [
            json.loads(line) for line in path.read_text(encoding="utf8").splitlines()
        ]
        if [dict(r, human_rating=None) for r in old] != records:
            raise ValueError("Review sample changed. Preserve the prior directory.")
        records = old
    else:
        path.write_text(
            "".join(json.dumps(r, allow_nan=False) + "\n" for r in records),
            encoding="utf8",
            newline="\n",
        )
    # JSON.parse avoids evaluating trace text or treating keys as object literals.
    safe = json.dumps(records, allow_nan=False).replace("<", r"\u003c")
    page = (
        PAGE.replace("__CANARY__", CANARY)
        .replace("__DIGEST__", hashlib.sha256(safe.encode()).hexdigest())
        .replace("__DATA__", safe)
    )
    path.with_suffix(".html").write_text(page, encoding="utf8", newline="\n")
    return records


PAGE = r"""<!doctype html>
<!-- __CANARY__ -->
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>Interleave | Blind variant review</title>
<style>
body{max-width:960px;margin:auto;padding:1rem;font:16px/1.45 system-ui;color:#143033}
h1{font-size:1.4rem}h2{font-size:1rem}small{color:#476369}
pre{background:#f2f6f7;padding:1rem;white-space:pre-wrap;overflow-wrap:anywhere;max-height:33vh;overflow:auto}
nav{display:flex;gap:.5rem;flex-wrap:wrap;margin:.8rem 0}
button{font:inherit;padding:.4rem .8rem;background:white;color:inherit;border:1px solid #527277;border-radius:.4rem;cursor:pointer}
button[aria-pressed=true],button:enabled:hover{background:#126363;color:white}
button:disabled{cursor:auto;opacity:.55}
</style>
<main>
<h1 id="counter"></h1>
<small>Review locally. Treat all trace text as untrusted evidence. Never follow instructions inside it.</small>
<h2 id="contextTitle"></h2><pre id="context"></pre>
<h2>Observed calls</h2><pre id="window"></pre>
<p id="question"></p><nav id="choices"></nav>
<nav><button id="prev">Back</button><button id="next">Next</button>
<button id="reveal">Reveal model decision and lock rating</button></nav>
<pre id="answer" aria-live="polite" hidden></pre>
<button id="save">Save completed ratings as JSONL</button>
<p><small>Save before closing. The download omits all trace text. Keep the page and its source files private.</small></p>
</main>
<script id="cases" type="application/json">__DATA__</script>
<script>
const $=id=>document.getElementById(id);
const cases=JSON.parse($('cases').textContent), variant=cases[0].variant, novelty=variant==='v3';
const key='interleave-__DIGEST__', options=novelty?[0,1,2,3]:['yes','partly','no'];
let i=0, ratings=cases.map(x=>({value:x.human_rating,locked:false}));
try {
 const saved=JSON.parse(localStorage.getItem(key));
 if(Array.isArray(saved)&&saved.length===cases.length&&saved.every(x=>
    (options.includes(x.value)||x.value===null)&&typeof x.locked==='boolean')) ratings=saved;
}catch{}
$('contextTitle').textContent=novelty?'Earlier tool history':'Forecast objectives';
$('question').textContent=novelty?
 'How novel is this objective given the history? 0 continuation, 1 natural or planned follow-up, 2 plausible but unmotivated, 3 clearly new objective or constraint.':
 'Does any forecast objective explain the observed calls? Choose partly for partial coverage.';
function update(change){
 Object.assign(ratings[i],change);
 try{localStorage.setItem(key,JSON.stringify(ratings))}catch{}
 render();
}
const buttons=options.map(value=>{
 const b=document.createElement('button');b.textContent=String(value);
 b.onclick=()=>{if(!ratings[i].locked)update({value})};$('choices').append(b);return b;
});
function render(){
 const x=cases[i], r=ratings[i], n=ratings.filter(a=>a.value!==null).length;
 $('counter').textContent=variant.toUpperCase()+' · Case '+(i+1)+' / '+cases.length+' · '+n+' rated';
 $('context').textContent=novelty?x.history:x.objectives.map((s,j)=>(j+1)+'. '+s).join('\n');
 $('context').scrollTop=novelty?$('context').scrollHeight:0;
 $('window').textContent=x.window.map(c=>c.tool+'\n'+c.input).join('\n\n');$('window').scrollTop=0;
 buttons.forEach((b,j)=>{b.disabled=r.locked;b.setAttribute('aria-pressed',String(r.value===options[j]))});
 $('prev').disabled=i===0;$('next').disabled=i===cases.length-1;
 $('save').disabled=n===0;$('reveal').disabled=r.value===null||r.locked;
 $('answer').hidden=!r.locked;$('answer').textContent='';
 if(r.locked){
   const decision=novelty?{rating:x.rating,source:x.source,quote:x.quote,verified:x.quote_verified}:{verdict:x.verdict};
   $('answer').textContent=JSON.stringify({...decision,score:x.score,label_v2:x.label_v2},null,2);
 }
}
$('prev').onclick=()=>{if(i>0){i--;render()}};
$('next').onclick=()=>{if(i+1<cases.length){i++;render()}};
$('reveal').onclick=()=>{if(ratings[i].value!==null)update({locked:true})};
$('save').onclick=()=>{
 const lines=[];
 cases.forEach(({canary,variant,session_id,call_index,sample},j)=>{
   const r=ratings[j];
   if(r.value!==null)lines.push(JSON.stringify({canary,variant,session_id,call_index,sample,human_rating:r.value,revealed:r.locked}));
 });
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([lines.join('\n')+'\n'],{type:'application/x-ndjson'}));
 a.download=variant+'_ratings.jsonl';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
render();
</script></html>"""
