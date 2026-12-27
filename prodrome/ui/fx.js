/* Small moving parts shared by the Ward and the Research pages: a burst of cells, numbers that count up, and a crowd of patients that sorts itself.
   Nothing here makes up a number: every count is passed in by the page. With "reduce motion" on, the end result shows at once. */
"use strict";
/* Records and models use °C. People in the US read °F, so every temperature is changed here, just before it is shown. */
const degF=c=>c==null?c:+c*1.8+32, degC=f=>f==null?f:+((f-32)/1.8).toFixed(1);
const showT=(k,v)=>v==null?v:k==="temp"||k==="t_core"||k==="t_periph"?degF(v):k==="t_gradient"||k==="temp_trend"?v*1.8:v;
const FX=(()=>{
  const still=()=>matchMedia("(prefers-reduced-motion:reduce)").matches||document.documentElement.dataset.motion==="reduce";
  const ink=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim()||"#c4161c";
  /* Larger text leaves less room, so the page has to choose its layout as a narrower screen would. Media queries only know the real
     screen, so each one is rewritten: at 1.3 times the text, "max-width:880px" becomes 1144px. */
  let sized=1; const zoom=()=>+document.documentElement.style.getPropertyValue("--zoom")||1;
  const scaleQuery=(q,z)=>q.replace(/((?:min|max)-(?:width|height)\s*:\s*)([\d.]+)px/g,(_,a,n)=>a+Math.round(n*z*100)/100+"px");
  function fit(z){ z=+z||1; document.documentElement.style.setProperty("--zoom",z); if(z===sized) return; sized=z;
    const walk=rules=>{ for(const r of rules){ if(r.media){ r._q??=r.media.mediaText; r.media.mediaText=scaleQuery(r._q,z); } if(r.cssRules) walk(r.cssRules); } };
    for(const s of document.styleSheets) try{ walk(s.cssRules); }catch{} }
  /* a burst of red cells from a point on the screen */
  let cv=null, bits=[], going=0, last=0;
  function burst(x,y,n=42,colours=["#e8232b","#ff6d66","#b3141b","#ffe9e6"]){
    if(still()) return;
    if(!cv){ cv=document.createElement("canvas"); cv.id="fx"; cv.setAttribute("aria-hidden","true"); cv.style.cssText="position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:90"; document.body.append(cv); }
    cv.width=innerWidth; cv.height=innerHeight;
    for(let i=0;i<n;i++){ const a=Math.random()*6.283, v=120+Math.random()*420; bits.push({x,y,vx:Math.cos(a)*v,vy:Math.sin(a)*v-80,r:3+Math.random()*5,t:0,life:.6+Math.random()*.6,c:colours[i%colours.length],turn:Math.random()*3}); }
    if(!going){ last=performance.now(); going=requestAnimationFrame(tick); }
  }
  function tick(now){ const dt=Math.min(.12,(now-last)/1000), g=cv.getContext("2d"); last=now; g.clearRect(0,0,cv.width,cv.height); bits=bits.filter(b=>(b.t+=dt)<b.life);
    for(const b of bits){ b.vx*=1-2.2*dt; b.vy=b.vy*(1-2.2*dt)+260*dt; b.x+=b.vx*dt; b.y+=b.vy*dt; b.turn+=dt*5; const k=1-b.t/b.life; g.globalAlpha=Math.min(1,k*1.8); g.fillStyle=b.c; g.beginPath(); g.ellipse(b.x,b.y,b.r,b.r*(.45+.55*Math.abs(Math.cos(b.turn))),b.turn*.4,0,7); g.fill(); g.globalAlpha*=.45; g.fillStyle="#5c070c"; g.beginPath(); g.arc(b.x,b.y,b.r*.38,0,7); g.fill(); }
    g.globalAlpha=1; going=bits.length?requestAnimationFrame(tick):0; if(!going) g.clearRect(0,0,cv.width,cv.height); }
  const from=(el,n,c)=>{ const r=el.getBoundingClientRect(); burst(r.left+r.width/2,r.top+r.height/2,n,c); };
  /* a number that runs from one value to another */
  function count(el,a,b,say,ms=700){ const me=el._run=(el._run||0)+1; if(still()){ el.textContent=say(b); return; } const t0=performance.now(); (function f(t){ if(el._run!==me||!el.isConnected) return; const k=Math.min(1,Math.max(0,(t-t0)/ms)), e=1-(1-k)**3; el.textContent=say(a+(b-a)*e); if(k<1) requestAnimationFrame(f); })(t0); }
  /* A crowd: one dot per patient, waiting in a ball. Opening it blows the ball apart, and the dots settle into two groups.
     o = {total, ask, views:[{name, hit, yes, no, note}]}; hit is how many of total belong to the first group. */
  function crowd(box,o){
    box.classList.add("crowd"); box.innerHTML=`<div class="cstage"><canvas aria-hidden="true"></canvas><button type="button" class="copen">${o.ask}</button><div class="cl" hidden><b></b><span></span></div><div class="cr" hidden><b></b><span></span></div></div><div class="cviews" role="group" aria-label="Choose what to show" hidden>${o.views.map((v,i)=>`<button type="button" class="b small" data-i="${i}" aria-pressed="false">${v.name}</button>`).join("")}</div><p class="cnote" role="status"></p>`;
    const c=box.querySelector("canvas"), g=c.getContext("2d"), stage=c.parentNode, L=box.querySelector(".cl"), R=box.querySelector(".cr"), N=o.total; let w=0,h=0,at=-1,id=0,seen=0,was=[0,0],s=6;
    const P=Array.from({length:N},(_,i)=>({a:i*2.39996,q:Math.sqrt((i+.5)/N),x:0,y:0,vx:0,vy:0,k:.6+((i*7919)%97)/97}));
    const spot=()=>{ const rad=Math.min(h*.42,w*.3); if(at<0){ s=Math.max(4,rad/Math.sqrt(N)*1.45); P.forEach(p=>{ p.tx=w/2+Math.cos(p.a)*p.q*rad; p.ty=h/2+Math.sin(p.a)*p.q*rad; }); return; }
      const hit=o.views[at].hit, half=w/2-22, top=74, room=h-top-6; s=Math.min(16,Math.sqrt(half*room/N)*.98); let per=Math.floor(half/s); while(Math.ceil(Math.max(hit,N-hit)/per)*s>room&&s>3){ s-=.25; per=Math.floor(half/s); }
      P.forEach((p,i)=>{ const yes=i<hit, j=yes?i:i-hit; p.tx=(yes?4:w/2+18)+(j%per+.5)*s; p.ty=top+(Math.floor(j/per)+.5)*s; }); };
    const draw=()=>{ g.clearRect(0,0,w,h); const yes=ink("--ai"), no=ink("--alertline"), dull=ink("--mid"), hit=at<0?0:o.views[at].hit, r=Math.max(1.5,s*.38); P.forEach((p,i)=>{ g.beginPath(); g.arc(p.x,p.y,r,0,7); if(at<0){ g.fillStyle=dull; g.fill(); } else if(i<hit){ g.fillStyle=yes; g.fill(); } else { g.strokeStyle=no; g.lineWidth=Math.max(1.4,r*.45); g.stroke(); } }); };
    const step=now=>{ id=0; let far=0; const n=Math.min(10,Math.max(1,Math.round((now-seen)/16.7))); seen=now; for(let i=0;i<n;i++){ far=0; for(const p of P){ p.vx=(p.vx+(p.tx-p.x)*.022*p.k)*.86; p.vy=(p.vy+(p.ty-p.y)*.022*p.k)*.86; p.x+=p.vx; p.y+=p.vy; far=Math.max(far,Math.abs(p.tx-p.x)+Math.abs(p.ty-p.y)); } } draw(); if(far>.4&&c.isConnected) id=requestAnimationFrame(step); };
    const move=jump=>{ spot(); if(jump||still()){ P.forEach(p=>{ p.x=p.tx; p.y=p.ty; p.vx=p.vy=0; }); draw(); } else if(!id){ seen=performance.now(); id=requestAnimationFrame(step); } };
    const show=i=>{ const v=o.views[i], first=at<0; at=i; box.querySelector(".copen").hidden=true; L.hidden=R.hidden=false; box.querySelector(".cviews").hidden=o.views.length<2; box.querySelectorAll("[data-i]").forEach((b,j)=>{ b.setAttribute("aria-pressed",j===i); b.classList.toggle("primary",j===i); });
      if(first&&!still()) P.forEach(p=>{ const f=16+p.k*26; p.vx=Math.cos(p.a)*f; p.vy=Math.sin(p.a)*f; });
      count(L.querySelector("b"),was[0],v.hit,x=>Math.round(x)); count(R.querySelector("b"),was[1],N-v.hit,x=>Math.round(x)); was=[v.hit,N-v.hit]; L.querySelector("span").textContent=v.yes; R.querySelector("span").textContent=v.no; box.querySelector(".cnote").textContent=v.note; move(); };
    const fit=()=>{ const d=Math.min(2,devicePixelRatio||1); if(!stage.clientWidth) return; w=stage.clientWidth; h=stage.clientHeight; c.width=w*d; c.height=h*d; g.setTransform(d,0,0,d,0,0); move(true); }; new ResizeObserver(fit).observe(stage); fit();
    box.querySelector(".copen").onclick=e=>{ from(e.currentTarget,30); show(0); }; box.querySelectorAll("[data-i]").forEach(b=>b.onclick=()=>show(+b.dataset.i));
  }
  addEventListener("hashchange",()=>{ bits=[]; });
  // any button marked data-boom lets go a small burst when pressed
  addEventListener("click",e=>{ const b=e.target.closest?.("[data-boom]"); if(b&&!b.disabled) from(b,+b.dataset.boom||24); },true);
  return {burst,from,count,crowd,still,ink,fit,zoom};
})();
