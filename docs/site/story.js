/* The native scroll position moves the camera from the meadow to the lake. */
(() => {
  const $=selector=>document.querySelector(selector);
  const dialog=$('#chapters'),opener=$('#open-chapters');
  opener.onclick=()=>dialog.showModal();
  $('#close-chapters').onclick=()=>dialog.close();
  dialog.addEventListener('click',e=>{
    if(e.target.closest('a'))dialog.close();
    if(e.target===dialog){
      const b=dialog.getBoundingClientRect();
      if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dialog.close();
    }
  });
  const reduce=()=>document.documentElement.hasAttribute('data-still');
  const scenes=['#trail','#lab','#pond','#findings','#method','#limits'].map($);
  const [meadow,forest,lake,shade,glow,first,flight,west,east,branch,water]=[
    '.dusk','.forest','.lake','.twilight','.shine','.hero-copy','.stage','.west','.east','#trail .scene-copy','#pond .scene-copy'
  ].map($);
  const sat=v=>Math.max(0,Math.min(1,v));
  function ramp(v){v=sat(v);return v*v*(3-2*v)}
  function alpha(node,value){
    const next=(Math.round(value*250)/250).toString();
    if(node.style.opacity!==next)node.style.opacity=next;
  }
  function place(node,x,y,s=1,r=0){
    const next='translate3d('+x.toFixed(2)+'px,'+y.toFixed(2)+'px,0) scale('+s.toFixed(4)+') rotate('+r.toFixed(2)+'deg)';
    if(node.style.transform!==next)node.style.transform=next;
  }
  let raf=0, x=0,y=0,dx=0,dy=0,prev=0;
  function paint(now) {
    raf=0;
    const h=innerHeight,w=innerWidth,still=reduce(),motion=still?0:1;
    const [a,b,c,d,e,f]=scenes.map(s=>s.getBoundingClientRect().top/h);
    const onPath=ramp((.99-a)/.86),onWater=ramp((.97-c)/.84);
    const reading=ramp((1.09-b)/.67)*(1-ramp((1-c)/.78));
    const notes=ramp((1.13-d)/.73);
    const end=ramp((1.02-f)/.87);
    const shift=1-Math.exp(-Math.min(90,now-prev)/180);
    prev=now;
    x+=(dx*motion-x)*shift;
    y+=(dy*motion-y)*shift;
    alpha(meadow,1-onPath);
    alpha(forest,onPath*(1-onWater));
    alpha(lake,onWater*(1-end*.68));
    alpha(shade,.92*reading+notes*(.74+.11*ramp(1-e)-.16*end));
    alpha(flight,still?1:1-ramp((.77-a)/.59));
    const sway=motion*Math.min(1,w/1200);
    if(onPath<1)place(meadow,x*10,-onPath*h*.032*motion+y*6,1.02+.14*onPath*motion);
    if(onPath>0&&onWater<1)place(forest,x*16*sway,y*12*sway,1+.18*motion*(.19+.81*sat((1-a)*.31)));
    if(onWater>0)place(lake,x*12*sway,y*7*sway,1.03+.07*notes*motion);
    if(!still) {
      alpha(first,1-ramp((.95-a)/.52));
      place(first,0,Math.max(0,1-a)*h*.13);
      const k=sat((1-a)/1.88);
      const horizontal=Math.sin(k*5.7);
      const vertical=Math.sin(k*9);
      place(west,w*(.12+.075*horizontal-.25*k),h*(-.2+.39*k+.045*vertical),.75+k,-20+40*vertical);
      place(east,w*(-.14-.087*horizontal+.25*k),h*(-.15+.34*k-.065*vertical),.8+.68*k,24-45*vertical);
      const progress=sat(1-a);
      alpha(branch,ramp(progress/.47));branch.style.translate='0 '+(55*(1-progress)).toFixed(2)+'px';
      alpha(water,ramp((1-c)/.46));water.style.translate='0 '+(55*sat(c)).toFixed(2)+'px';
    } else {
      for(const el of [branch,water,west,east,first]){
        el.style.removeProperty('opacity');el.style.removeProperty('translate');el.style.removeProperty('transform')
      }
    }
    glow.style.display=onWater>.99?'none':'';
    if(!still && (Math.abs(dx-x)+Math.abs(dy-y)>.012))schedule();
  }
  function schedule(){if(!raf)raf=requestAnimationFrame(paint)}
  for(const event of ['scroll','resize','pageshow','interleave-motion','hashchange'])window.addEventListener(event,schedule,{passive:true});
  if('ResizeObserver' in window)new ResizeObserver(schedule).observe(document.body);
  window.addEventListener('pointermove',ev=>{
    if(reduce()||ev.pointerType==='touch')return;
    dx=.5-ev.clientX/innerWidth;dy=.5-ev.clientY/innerHeight;schedule();
  },{passive:true});
  paint(performance.now());
  const entrance=['.brand','.hero .eyebrow','h1','.lead','.hero .actions','.credits'];
  const reveal=(el,delay=0)=>{
    if(reduce()||!el.animate)return;
    const a=el.animate([{opacity:.02,translate:'0 16px'},{opacity:1,translate:'0 0'}],{duration:850,easing:'cubic-bezier(.18,.69,.21,1)',delay,fill:'backwards'});
    a.onfinish=()=>a.cancel();
  };
  if(!location.hash)entrance.forEach((q,i)=>reveal($(q),i*65));
  if('IntersectionObserver' in window){
    const observer=new IntersectionObserver(entries=>{
      for(const entry of entries)if(entry.isIntersecting){
        reveal(entry.target);observer.unobserve(entry.target);
      }
    },{threshold:.08});
    document.querySelectorAll('.chapter,.cost,#method>div,#limits h2,.gain').forEach(el=>observer.observe(el));
  }

  // An optional, locally synthesized soundscape. The page starts silent.
  const button=$('#sound');
  const Context=window.AudioContext||window.webkitAudioContext;
  if(!Context)return;
  button.hidden=false;
  const pitches=[146.832,220,277.183,329.628,440,493.883,554.365,659.255];
  let audio,master,timer,sequence=0,enabled=false;
  function bell(index,volume,duration){
    if(!enabled||!audio||document.hidden||audio.state!=='running')return;
    const now=audio.currentTime;
    for(const partial of [1,2.003]){
      const src=audio.createOscillator(),g=audio.createGain();
      src.type='sine';src.frequency.value=pitches[index]*partial;
      g.gain.setValueAtTime(.00001,now);
      g.gain.exponentialRampToValueAtTime(volume/(partial**2),now+.095);
      g.gain.exponentialRampToValueAtTime(.00001,now+duration/partial);
      src.connect(g).connect(master);src.start(now);src.stop(now+duration);
    }
  }
  function stanza(){
    const melody=[2,4,6,5,3,0,1,2,3,5,4,1];
    bell(melody[sequence%melody.length],.08,6);
    if(sequence%3===0)bell(sequence%2, .045,8);
    sequence++;
    timer=setTimeout(stanza,[2200,3200,4100,1800][sequence%4]);
  }
  async function toggle(){
    if(!audio){
      audio=new Context();master=audio.createGain();master.gain.value=0;master.connect(audio.destination)
    }
    clearTimeout(timer);
    enabled=!enabled;
    if(enabled)await audio.resume();
    master.gain.setTargetAtTime(enabled?.46:0,audio.currentTime,.16);
    if(enabled)stanza();
    button.lastElementChild.textContent=enabled?'Sound on':'Sound off';
    button.setAttribute('aria-pressed',String(enabled));
  }
  button.onclick=()=>toggle().catch(()=>{button.lastElementChild.textContent='Sound unavailable';button.disabled=true});
  document.addEventListener('visibilitychange',()=>{
    if(!audio||!enabled)return;
    if(document.hidden)audio.suspend();else audio.resume();
  });
  document.addEventListener('click',e=>{
    if(!enabled||!e.target.closest('a,summary,#lab-again,#lab-a,#lab-b,#lab-tie,#lab-remove'))return;
    bell(e.target.closest('#lab-remove')?4:7,.05,2.2);
  });
})();
