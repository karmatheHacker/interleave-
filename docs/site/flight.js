/* A Lepidoptera study in type. Each scale is a projected, illuminated glyph. */
mountScene('flight',function butterfly(canvas, surface, coarse){
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext('2d', {alpha:true});
  if (!ctx) return;
  const {sin, cos, abs, PI, max, min, floor} = Math;
  let seed = 831;
  function rng(){seed = Math.imul(1664525,seed)+1013904223>>>0; return seed/4294967296}
  const twopi=2*PI, mix=(a,b,u)=>a+(b-a)*u, limit=x=>max(0,min(1,x));
  // Hand-drawn forewings and hindwings are sampled once. Along each radial vein
  // the scales travel at a different depth when the wings close.
  const map=surface();
  map.width=420; map.height=690;
  const g=map.getContext('2d',{willReadFrequently:true});
  g.translate(0,345);
  g.lineCap='round';
  function path(d,fill,stroke,w=1){
    const p=new Path2D(d);
    if(fill){g.fillStyle=fill;g.fill(p)}
    if(stroke){g.strokeStyle=stroke;g.lineWidth=w;g.stroke(p)}
    return p
  }
  function dot(x,y,rx,ry,a,col){
    g.beginPath();g.ellipse(x,y,rx,ry,a,0,twopi);g.fillStyle=col;g.fill();
  }
  const fore='M10 -38 C42 -116 133 -209 264 -259 Q324 -282 368 -268 C385 -244 345 -186 349 -160 Q347 -129 318 -96 Q315 -63 287 -44 Q286 -21 257 -5 Q251 20 222 28 Q209 48 178 53 C125 55 67 22 14 -10 Z';
  const hind='M12 -22 C81 -24 157 -32 227 6 C246 19 254 37 254 60 Q254 95 230 118 Q236 151 204 165 Q192 198 165 195 Q154 220 168 265 C178 294 154 310 148 270 Q142 209 118 210 Q89 239 66 200 Q36 209 32 166 Q16 155 15 110 Z';
  const silk=g.createLinearGradient(10,0,340,-130);
  silk.addColorStop(0,'#453378');silk.addColorStop(.24,'#e7deff');
  silk.addColorStop(.59,'#bfa1ff');silk.addColorStop(1,'#6747b8');
  const core='#130e22', milk='#fff7ea', violet='#d3c2ff', apricot='#ff8b4b';
  path(hind,'#4b3381',violet,4);
  g.save();g.clip(new Path2D(hind));
  path("M16 -24 Q170 -36 240 36 Q249 91 205 118 Q187 161 156 168 Q135 184 106 179 Q52 208 35 140Z",silk);
  const ribs=[[54,211],[87,211],[148,262],[174,202],[211,172],[245,123],[257,75],[249,39]];
  for(let k=0;k<ribs.length;k++){
    let [x,y]=ribs[k];
    path('M22 2 Q'+(x*.7-12)+' '+(y*.37+12)+' '+x+' '+y,null,core,5);
    if(k>0){
      let px=(x+ribs[k-1][0])*.43,py=(y+ribs[k-1][1])*.42;
      if(k===2||k===3)py=178;
      dot(px,py,15,18,-.3,core);dot(px,py,11,13,-.25,apricot);
      dot(px-3,py-3,7,8,0,'#291437');dot(px-4,py-5,3,4,0,milk);
      dot(px*.84,py*.81,6,9,-.5,milk);
    }
  }
  path("M27 129 Q56 167 102 153 T185 120 Q220 105 236 48",null,core,8);
  path("M28 131 Q56 169 102 155 T185 122 Q220 107 236 50",null,milk,2.7);
  g.restore();
  path(fore,core,'#e5d3ff',4.5);
  g.save();g.clip(new Path2D(fore));
  path("M13 -41 Q156 -238 345 -260 Q301 -183 294 -156 L262 -100 L232 -52 L190 -14 Q157 25 96 15 Q36 3 13 -17Z",silk);
  path("M14 -28 C52 -110 217 -242 353 -256 C224 -213 86 -85 14 -28",milk);
  path("M36 -33 Q145 -157 222 -152 Q186 -72 87 -42Z",'#a883ed');
  path("M17 -14 Q73 -93 198 -118 Q208 -98 183 -72 Q157 -56 130 -28 L101 -12 Q50 -2 17 -14Z",null,core,8);
  const primaries=[[355,-258,228,-177],[378,-228,225,-143],[364,-176,195,-109],[336,-123,182,-84],[309,-68,156,-59],[272,-25,130,-31],[243,20,100,-16],[194,54,70,-3]];
  for (const [x,y,ax,ay] of primaries) {
    path('M'+ax+' '+ay+' Q'+(ax*.42+x*.58)+' '+(ay*.47+y*.53-11)+' '+x+' '+y,null,core,6);
  }
  path("M34 -24 Q98 -123 226 -154 L212 -131 Q116 -105 34 -24",null,core,4);
  path("M236 -156 Q268 -212 328 -228 Q296 -202 275 -168 Z",apricot);
  let marks=[[344,-229,18,5],[330,-189,14,7],[316,-148,19,8],[286,-104,16,9],[258,-61,16,7],[229,-24,16,7],[196,4,13,7],[163,21,12,5]];
  for(const [i,[x,y,rx,ry]] of marks.entries()){
    let theta=-1+i*.16;
    dot(x,y,rx,ry,theta,i%3===2?apricot:milk);
    dot(x+14,y+16,rx*.5,ry*.63,theta,violet);
    dot(x+23,y+22,rx*.34,ry*.32,theta,milk);
    if(i>1)dot(x-24,y-9,rx*.49,ry*.83,theta,apricot);
  }
  path("M15 -20 Q111 4 207 21 Q124 41 15 -20",violet);
  for(let i=0;i<28;i++){
    const x=25+rng()*180;
    path('M17 -20 L'+x+' '+(10-rng()*x*.69-15),null,i%2?core:milk,.8+rng()*1.1);
  }
  g.restore();
  path("M2 -76 Q10 -74 12 -47 Q21 -14 13 14 Q8 105 3 120 L0 119Z",milk);
  for(let j=1;j<=9;j++)dot(3,4+11*j,9-j*.5,2,0,'#5d4d88');
  dot(4,-77,8,14,0,apricot);
  path("M4 -75 C24 -110 21 -148 66 -186",null,milk,3);
  dot(66,-187,3,8,.62,milk);
  const pixels=g.getImageData(0,0,420,690).data;
  const chars=" .:;-~=+*ox%#@";
  const colors=['#544476','#8873ae','#9b83d9','#af91f8','#c7adff','#d5c1ff','#ecdaff','#fff9f1','#ff8746','#ffb680','#ffe2bd'];
  const atlas=surface(), pen=atlas.getContext('2d');
  const pitch=32; atlas.width=chars.length*pitch; atlas.height=colors.length*pitch;
  pen.textAlign='center';pen.textBaseline='middle';pen.font='bold 26px "Courier New",monospace';
  for(let j=0;j<colors.length;j++){
    pen.fillStyle=colors[j];
    for(let i=0;i<chars.length;i++)pen.fillText(chars[i],pitch*(i+.5),pitch*(j+.54));
  }
  let body=[], loose=[];
  for(let row=0;row<107;row++)for(let col=0;col<78;col++){
    let x=2.5+col*5,y=row*6-300;
    const idx=4*(floor(x)+(y+345)*420);
    let r=pixels[idx],green=pixels[idx+1],b=pixels[idx+2],opacity=pixels[idx+3];
    if(opacity<50||r<25)continue;
    const f=limit(r/240+(.5-rng())*.39+sin(x*.09+y*.067)*.08);
    let rank=1+floor(f*11);
    if(f<.39&&rng()>.67)continue;
    let color=r-b>30?(r-green>65?8:9):r>231?7:floor(6*f);
    if(r-b>30)rank=9+floor(rng()*5);
    if(x<14)rank=11+floor(rng()*3);
    for(const side of [-1,1])body.push({x:x*side,y,z:rng()*3,rank,color,off:rng(),s:side,u:x/370,phase:row*.043+col*.02,
      beat:sin(x*.043)+.56*cos(x*.081)+.28*sin(x*.17),along:sin(row*.6+col*.062)});
  }
  for(let j=0;j<305;j++){
    const angle=rng()*twopi,rad=.68+rng()*.49;
    loose.push({x:cos(angle)*rad*422,y:sin(angle)*rad*333,o:rng(),rate:.25+.5*rng(),code:j%17===0?7:1+floor(rng()*4)})
  }
  let playing=false,visible=false,raf=0;
  let px=-1000,py=-1000,tx=0,ty=0,lean=0,elev=0,impulse=-10;
  let scale=1,t=0,prev=0,scroll=0,zoom=1;
  let width=0,height=0,ratio=1;
  function draw(){
    const w=canvas.width,h=canvas.height;
    ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,w,h);
    const cx=w*.5,cy=h*.51;
    ctx.setTransform(scale,0,0,scale,cx,cy);
    const dip=.5-.5*cos(t*1.56), flutter=(.5-.5*cos(t*1.56))**4;
    const burst=max(0,1-abs(t-impulse-.63)/.63);
    const roll=-.207+.029*sin(t*.95)+lean*.13-.16*scroll;
    const cr=cos(roll),sr=sin(roll),driftX=5*sin(t*.83)+lean*23,driftY=12*cos(t*1.56)+elev*18;
    const sz=zoom*(1-.12*scroll);
    for(let k=0;k<loose.length;k++){
      const s=loose[k],phase=s.o*13+t*s.rate;
      const x=s.x+cos(phase)*14+lean*(s.o-.5)*36, y=s.y+sin(phase)*24-20*scroll;
      ctx.globalAlpha=.25+.5*(.5+.5*cos(phase*1.5));
      ctx.drawImage(atlas,s.code*pitch,(k%7?5:9)*pitch,pitch,pitch,x-6,y-6,13,13);
    }
    ctx.globalAlpha=1;
    const sweep=(t*.34)%2.8-1.1;
    for(let i=0;i<body.length;i++){
      const p=body[i], {u,s}=p;
      // Rotate around the thorax. Hindwing tips follow with a slight delay.
      const a=.16+.11*dip+.59*flutter + .12*sin(p.phase+t*1.56)*u + s*(.12+.18*lean)+burst*.52;
      const height=abs(p.x)*sin(a)+p.z+sin(p.phase*1.32+t)*7*u;
      const depth=sz*1100/(1100-height);
      const xx=p.x*cos(a), yy=p.y+height*(.13-elev*.23)-u*12;
      let x=(cr*xx-sr*yy)*depth+driftX,y=(sr*xx+cr*yy)*depth+driftY;
      const dx=x-px,dy=y-py,d2=dx*dx+dy*dy;
      const wind=(d2<14400?(1-d2/14400)**2:0)*.75;
      const displace=burst*burst*p.off*76;
      x+=dx*wind+displace*s;
      y+=dy*wind+displace*p.along;
      // As the page moves into the experiment, the wings become a mirrored
      // pair of decorative waves. No research measurements enter this canvas.
      const morph=limit((scroll-.025)*1.95-p.off*.22);
      if(morph>0){
        const m=morph*morph*(3-2*morph);
        const fold=4*m*(1-m);
        const curve=(70+36*p.beat)*(p.y<0?-1:1);
        x=mix(x,p.x,m)+fold*p.along*35;
        y=mix(y,130+curve*(.12+abs(p.y)/290)+15*sin(t*.75+p.x*.01),m)+fold*(p.off-.5)*130;
      }
      const lit=abs(p.x/440+p.y/890-sweep)<.09 || wind>.1;
      const index=morph>.70 && p.y>0?8:lit ? (p.color>=8?10:7):p.color;
      const glyph=lit ? min(13,p.rank+2) : p.rank;
      const radius=(5.1+.45*p.off)*depth*(1-.26*morph);
      ctx.drawImage(atlas,glyph*pitch,index*pitch,pitch,pitch,x-radius,y-radius,2*radius,2*radius);
    }
  }
  function frame(now){
    if(!visible||!playing){raf=0;prev=0;return}
    if(now-prev>=(coarse?47:32)){
      if(prev)t+=min(.085,(now-prev)*.001);
      prev=now;
      lean+=.09*(tx-lean);elev+=.09*(ty-elev);

      draw()
    }
    raf=requestAnimationFrame(frame);
  }
  function wake(){if(!raf&&playing&&visible)raf=requestAnimationFrame(frame)}
  return {
    size([w,h,r]){
      if(w===width&&h===height&&r===ratio)return;
      width=w;height=h;ratio=r;
      canvas.width=Math.ceil(w*r);canvas.height=Math.ceil(h*r);
      scale=min(canvas.width/940,canvas.height/806);
      zoom=w<470 ? .98 : 1;
      draw();
    },
    point([x,y,dx,touch]){
      if(!playing||touch)return;
      tx=2*x/width-1;ty=2*y/height-1;
      px=tx*canvas.width/(2*scale);py=ty*canvas.height/(2*scale);
    },
    leave(){tx=ty=0;px=py=-1000},
    press(){if(playing)impulse=t},
    scroll(v){if(playing)scroll=limit(v)},
    motion(on){
      if(playing===on)return;
      playing=on;
      if(!playing){t=0;impulse=-10;tx=ty=lean=elev=scroll=0;px=py=-1000;draw()}
      wake();
    },
    visible(on){visible=on;wake()}
  };
});
