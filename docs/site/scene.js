/* One small message bridge keeps the main thread free for trace inspection.
   The renderer functions also work locally on browsers without canvas workers. */
function mountScene(id, initialize) {
  let target = document.getElementById(id);
  if (!target || !target.getContext) return;
  let visible=false, worker=null, direct=null, pending=false;
  let motion=!matchMedia('(prefers-reduced-motion: reduce)').matches;
  const coarse=matchMedia('(pointer:coarse)').matches;
  function dispatch(kind,value) {
    if (worker) worker.postMessage({kind,value});
    else if (direct && direct[kind]) direct[kind](value);
  }
  function update() {
    pending=false;
    if (!visible) return;
    const box=target.getBoundingClientRect();
    if (box.width && box.height) {
      dispatch('size',[Math.round(box.width),Math.round(box.height),Math.min(devicePixelRatio||1,2)]);
      if(id==='flight') dispatch('scroll', -box.top/box.height);
      if(id==='weather') dispatch('journey',window.scrollY/Math.max(1,innerHeight));
    }
  }
  function schedule(){if(visible&&!pending){pending=true;requestAnimationFrame(update)}}
  function sync(){
    if(visible)update();
    dispatch('motion',motion);
    dispatch('visible',visible&&!document.hidden);
  }
  function pointer(event){
    if (!visible||!motion) return;
    const box=target.getBoundingClientRect();
    dispatch('point',[event.clientX-box.left,event.clientY-box.top,event.movementX||0,event.pointerType==='touch']);
  }
  function bind(){
    const receiver=id==='weather'?window:target;
    receiver.addEventListener('pointermove',pointer,{passive:true});
    receiver.addEventListener('pointerleave',()=>dispatch('leave'));
    target.addEventListener('pointerdown',()=>dispatch('press'),{passive:true});
    if(observer)observer.observe(target);
    if(sizer)sizer.observe(target);
  }
  function local(){
    if(worker){worker.terminate();worker=null}
    const replacement=target.cloneNode(false);
    target.replaceWith(replacement);
    if(observer)observer.unobserve(target);
    if(sizer)sizer.unobserve(target);
    target=replacement;
    direct=initialize(target,()=>document.createElement('canvas'),coarse);
    bind();sync();
  }
  function start(){
    if(!(target.transferControlToOffscreen && window.Worker && window.OffscreenCanvas))return local();
    const code = `"use strict";
      let scene;
      const initialize=${initialize.toString()};
      self.onmessage=({data})=>{
        if(data.canvas){
          scene=initialize(data.canvas,()=>new OffscreenCanvas(1,1),data.coarse);
          self.postMessage("ready");
        }else if(scene && scene[data.kind])scene[data.kind](data.value);
      }`;
    let url;
    try{
      url=URL.createObjectURL(new Blob([code],{type:'text/javascript'}));
      worker=new Worker(url,{name:'Interleave '+id});
      worker.onmessage=()=>URL.revokeObjectURL(url);
      worker.onerror=()=>{URL.revokeObjectURL(url);local()};
      const canvas=target.transferControlToOffscreen();
      worker.postMessage({canvas,coarse},[canvas]);
      bind();
    }catch(error){
      if(url)URL.revokeObjectURL(url);
      local();
    }
  }
  const observer=window.IntersectionObserver ? new IntersectionObserver(([entry])=>{
    visible=entry.isIntersecting;
    if(visible&&!worker&&!direct)start();
    sync();
  },{rootMargin:id==='garden'?'280px 0px':'0px'}) : null;
  const sizer=window.ResizeObserver ? new ResizeObserver(schedule):null;
  if(observer)observer.observe(target);
  else{visible=true;start();sync()}
  if(!sizer)window.addEventListener('resize',schedule);
  if(id==='flight'||id==='weather')window.addEventListener('scroll',schedule,{passive:true});
  document.addEventListener('visibilitychange',sync);
  window.addEventListener('interleave-motion',e=>{
    motion=e.detail;
    dispatch('motion',motion);
  });
}
