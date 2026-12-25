/* What the Ward and the Research pages share: the red backdrop with drifting blood cells, search (Ctrl+K), light under the pointer, and tables that sort.
   Nothing here reads or changes a patient's numbers. */
"use strict";
(()=>{
const root=document.documentElement, $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)], lab=document.body.classList.contains("lab"), less=matchMedia("(prefers-reduced-motion:reduce)");
const still=()=>less.matches||root.dataset.motion==="reduce", red=()=>getComputedStyle(root).colorScheme.includes("dark"), esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]);

/* ---------------- the backdrop: the bloodstream from the intro, far out of focus. 30 pictures a second at half size, and none while the page is hidden */
const cv=document.createElement("canvas"); cv.id="blood"; cv.setAttribute("aria-hidden","true"); document.body.prepend(cv);
const g=cv.getContext("2d"), P={x:-9,y:-9}; let W=0,H=0,last=0,cells=[],sprites=[];
// one cell, drawn once for each amount of blur: a disc with a darker dent in the middle
const cell=blur=>{ const c=document.createElement("canvas"), n=c.width=c.height=220, d=c.getContext("2d"); d.filter=`blur(${blur}px)`; const a=d.createRadialGradient(96,84,8,110,110,82); a.addColorStop(0,"#8e1620"); a.addColorStop(.38,"#7a0f19"); a.addColorStop(.72,"#d3323a"); a.addColorStop(1,"#8f1620"); d.fillStyle=a; d.beginPath(); d.arc(110,110,78,0,7); d.fill(); return c; };
function fit(){ W=cv.width=Math.round(innerWidth/2); H=cv.height=Math.round(innerHeight/2); const n=innerWidth<760?9:20; if(cells.length!==n) cells=Array.from({length:n},(_,i)=>{ const z=(i+.5)/n; return {x:Math.random(),y:Math.random(),z,a:Math.random()*6.3,w:(Math.random()-.5)*.25,q:.45+Math.random()*.5,vx:0,vy:0}; }); draw(0); }
function draw(dt){ g.clearRect(0,0,W,H); if(!red()) return; if(!sprites.length) sprites=[cell(9),cell(5),cell(3)];
  for(const c of cells){ const s=(26+c.z*c.z*110)*Math.min(1,W/520+.25); c.x+=dt*(.006+c.z*.016)+c.vx*dt; c.y+=dt*Math.sin(c.a*.7)*.006+c.vy*dt; c.a+=c.w*dt; c.vx*=.96; c.vy*=.96;
    const dx=c.x-P.x, dy=(c.y-P.y)*H/W, d=Math.hypot(dx,dy); if(d<.14&&d>0){ const f=(.14-d)*3*dt; c.vx+=dx/d*f; c.vy+=dy/d*f; }       // the pointer pushes them gently aside
    if(c.x>1.25){ c.x=-.25; c.y=Math.random(); } if(c.y>1.3) c.y=-.25; if(c.y<-.3) c.y=1.25;
    g.save(); g.globalAlpha=.12+c.z*.14; g.translate(c.x*W,c.y*H); g.rotate(c.a); g.scale(1,c.q); g.drawImage(sprites[c.z<.4?2:c.z<.75?1:0],-s/2,-s/2,s,s); g.restore(); } }
const tick=t=>{ requestAnimationFrame(tick); if(document.hidden||still()||t-last<32) return; const dt=Math.min(.06,(t-last)/1000); last=t; if(red()) draw(dt); };
addEventListener("resize",fit); new MutationObserver(()=>draw(0)).observe(root,{attributes:true,attributeFilter:["data-theme","class"]}); fit(); requestAnimationFrame(tick);

/* ---------------- light under the pointer, and a ring where a button is pressed */
const LIT=".lab section,.stat,.rec,.scard,.setrow,.preset,.flow button,#cc tbody tr,.evg canvas";
addEventListener("pointermove",e=>{ P.x=e.clientX/innerWidth; P.y=e.clientY/innerHeight; const el=e.target.closest?.(LIT); if(!el) return; const r=el.getBoundingClientRect(); el.style.setProperty("--mx",e.clientX-r.left+"px"); el.style.setProperty("--my",e.clientY-r.top+"px"); },{passive:true});
document.documentElement.addEventListener("pointerleave",()=>{ P.x=P.y=-9; });
addEventListener("pointerdown",e=>{ const b=e.target.closest?.(".b,#go,#play,button.stat"); if(!b||b.disabled||still()) return; const r=b.getBoundingClientRect(), s=document.createElement("i"); s.className="press"; s.style.left=e.clientX-r.left+"px"; s.style.top=e.clientY-r.top+"px"; b.append(s); setTimeout(()=>s.remove(),500); });

/* ---------------- research tables sort when a heading is chosen. "No reading" always goes last */
if(lab){
  const value=td=>{ const t=(td?.querySelector("b,.tag")||td)?.childNodes[0]?.textContent?.trim()||td?.textContent.trim()||"", n=t.replace(/,/g,"").match(/^[-+]?\d+(\.\d+)?/); return !t||/^(no|not) /.test(t)?null:n?+n[0]:t.toLowerCase(); };
  const sort=th=>{ const tb=th.closest("table").tBodies[0], i=th.cellIndex, up=th.getAttribute("aria-sort")!=="ascending"; $$("th",th.parentNode).forEach(x=>x.removeAttribute("aria-sort")); th.setAttribute("aria-sort",up?"ascending":"descending");
    [...tb.rows].map(r=>[value(r.cells[i]),r]).sort(([a],[b])=>a==null||b==null?(a==null)-(b==null):(typeof a==="number"&&typeof b==="number"?a-b:String(a).localeCompare(String(b)))*(up?1:-1)).forEach(([,r])=>tb.append(r)); };
  const ready=()=>$$("main table:not([data-s])").forEach(t=>{ t.dataset.s=1; if(!t.tBodies[0]||t.tBodies[0].rows.length<3||$("td[colspan],td[rowspan]",t)) return; $$("thead th",t).forEach(h=>{ if(h.textContent.trim()&&h.textContent!=="Compare"){ h.tabIndex=0; h.classList.add("sorts"); h.title="Sort by "+h.textContent.toLowerCase(); } }); });
  new MutationObserver(ready).observe($("#main"),{childList:true,subtree:true});
  addEventListener("click",e=>{ const h=e.target.closest?.("th.sorts"); if(h) sort(h); }); addEventListener("keydown",e=>{ if(e.key==="Enter"&&e.target.matches?.("th.sorts")) sort(e.target); });
}

/* ---------------- search: every page, bed and common action, from both sites */
const go=u=>()=>{ const [path,hash]=u.split("#"); if(path===location.pathname){ if(location.hash==="#"+hash) return; location.hash=hash; } else location.href=u; };
const APP=[["Ward","ward","beds patients home"],["Patient","patient","monitor chart vitals"],["Alert history","alerts","log events"],["Why this answer","why","explain reason"],["Care checklist","care","sepsis bundle lactate antibiotics"],["Score calculator","scores","news2 qsofa sirs"],["Evidence","evidence","results tests"],["Limits","limits","caveats"],["Settings","settings","theme text size sound contrast"]];
const LABS=[["Command Center","command","ward beds timeline"],["SI Intelligence Engine","engine","model networks"],["Research Laboratory","lab","experiment compare train"],["Fairness and Equity","fairness","skin tone age bias"],["Simulation Studio","sim","simulate patient"],["Explainability","explain","why reason"],["Model Monitoring","drift","shift"],["Dataset Explorer","data","records"],["Hardware and Edge SI","hardware","jetson sensors"],["SI Innovation Center","innovation","idea"],["Developer Tools","tools","api"],["Safety and Governance","safety","risk rules"],["Publication Center","publish","notebook paper"]];
function items(){ const out=[]; 
  if(!lab) $$("#rows .prow .open").forEach(b=>out.push([b.textContent.trim(),"Bed",()=>b.click(),"patient bed "+(b.closest(".prow").querySelector(".pst")?.textContent||"")]));
  else $$("#cc tbody tr").forEach(r=>{ const a=$("[data-look]",r), b=$("td:nth-child(2) b",r); if(a&&b) out.push([b.textContent.trim()+": why this answer","Bed",()=>a.click(),"patient explain"]); });
  APP.forEach(([n,h,k])=>out.push([n,"Ward app",go("/app#"+h),k])); LABS.forEach(([n,h,k])=>out.push([n,"Research",go("/lab#"+h),k]));
  if(!lab&&$("#replay")&&!$("#replay").hidden) out.push([$("#go").classList.contains("on")?"Pause the ward":"Play the ward","Action",()=>$("#go").click(),"start stop time replay"]);
  if(!lab&&$("#wardNew")?.offsetParent) out.push(["New practice patients","Action",()=>$("#wardNew").click(),"random simulate"]);
  if(!lab) out.push(["Help","Action",()=>$("#helpBtn").click(),"how to use keys shortcuts"]);
  out.push(["Watch the trailer","Home page",()=>{ location.href="/"; },"intro story website"]); return out; }
const box=document.createElement("dialog"); box.id="find"; box.setAttribute("aria-label","Search Prodrome");
box.innerHTML=`<input id="findQ" type="text" role="combobox" aria-expanded="true" aria-controls="findL" aria-autocomplete="list" aria-label="Search pages, beds and actions" placeholder="Search pages, beds and actions" autocomplete="off" spellcheck="false"><ul id="findL" role="listbox" aria-label="Results"></ul><p class="hint"><kbd>↑</kbd> <kbd>↓</kbd> to choose, <kbd>Enter</kbd> to open, <kbd>Esc</kbd> to close</p>`; document.body.append(box);
const q=$("#findQ"), ul=$("#findL"); let all=[], hits=[], on=0;
const score=([n,,,k],s)=>{ const a=n.toLowerCase(), i=a.indexOf(s); if(i===0) return 0; if(i>0) return a[i-1]===" "?1:3; return (k||"").toLowerCase().split(" ").some(w=>w.startsWith(s))?2:s.split(" ").every(w=>(a+" "+k).toLowerCase().includes(w))?4:9; };
const paint=()=>{ ul.innerHTML=hits.length?hits.map((h,i)=>`<li role="option" id="find${i}" data-i="${i}" aria-selected="${i===on}"><span>${esc(h[0])}</span><small>${h[1]}</small></li>`).join(""):`<li class="nil">Nothing matches.</li>`; if(hits.length) q.setAttribute("aria-activedescendant","find"+on); else q.removeAttribute("aria-activedescendant"); $("#find"+on)?.scrollIntoView({block:"nearest"}); };
const seek=()=>{ const s=q.value.trim().toLowerCase(); on=0; hits=s?all.map(h=>[score(h,s),h]).filter(x=>x[0]<9).sort((a,b)=>a[0]-b[0]).map(x=>x[1]):all; paint(); };
const run=i=>{ const h=hits[i]; if(!h) return; box.close(); setTimeout(h[2],0); };
const show=()=>{ if($("dialog[open]")) return; all=items(); q.value=""; seek(); box.showModal(); q.focus(); };
q.oninput=seek; box.onkeydown=e=>{ if(e.key==="ArrowDown"||e.key==="ArrowUp"){ e.preventDefault(); if(hits.length){ on=(on+(e.key==="ArrowDown"?1:-1)+hits.length)%hits.length; paint(); } } else if(e.key==="Enter"){ e.preventDefault(); run(on); } };
ul.onclick=e=>{ const li=e.target.closest("li[data-i]"); if(li) run(+li.dataset.i); }; ul.onpointermove=e=>{ const li=e.target.closest("li[data-i]"); if(li&&+li.dataset.i!==on){ $("#find"+on)?.setAttribute("aria-selected","false"); on=+li.dataset.i; li.setAttribute("aria-selected","true"); q.setAttribute("aria-activedescendant",li.id); } }; box.onclick=e=>{ if(e.target===box) box.close(); };
$("#findBtn").onclick=show; addEventListener("keydown",e=>{ if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==="k"){ e.preventDefault(); e.stopPropagation(); box.open?box.close():show(); } },true);
})();
