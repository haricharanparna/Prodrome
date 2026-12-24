"use strict";
/* The Ward's front page: six real past ICU patients, replayed hour by hour (prodrome/replay.py, docs/REAL_WARD.md).
   The server sends one hour at a time and nothing later. One dot is one recorded value; lines only join neighbouring hours. */
const PV = {hr:{name:"Heart rate",c:"#4be07a",d:0,u:"",lo:40,hi:140}, rr:{name:"Breathing",c:"#f5e663",d:0,u:"",lo:6,hi:36}, spo2:{name:"Oxygen",c:"#45d6ee",d:0,u:"%",lo:86,hi:100},
  temp:{name:"Temperature",c:"#ff93be",d:1,u:"°",lo:35,hi:39.5}, sbp:{name:"Blood pressure",c:"#f5f5f5",d:0,u:"",lo:80,hi:180}}, PKEYS = Object.keys(PV);
const WORD = {URGENT:"URGENT", CHECK:"CHECK SOON", SENSOR:"CHECK SENSOR", OK:"No warning", WAITING:"Waiting", ENDED:"Record ended"};
const TAGC = {URGENT:"ALERT", CHECK:"REVIEW", SENSOR:"GONE"}, SPAN = 12, MOVE = 380;
/* pure:start (tests/test_replay.py runs this block in Node) */
const count = (n, one, many) => `${n} ${n===1?one:many}`;
const headline = beds => { const n=s=>beds.filter(b=>b.status===s).length, u=n("URGENT"), c=n("CHECK"), g=n("SENSOR");
  if(!beds.length) return "";
  if(beds.every(b=>b.status==="ENDED")) return "The replay is over.";
  if(beds.every(b=>b.status==="WAITING")) return "Waiting for the first readings.";
  if(u) return `${count(u,"patient needs","patients need")} help now.`;
  if(c) return `${count(c,"patient needs","patients need")} a check soon.`;
  return g?`${count(g,"sensor needs","sensors need")} a check.`:"No one needs help right now."; };
const ago = h => h==null?"":h<1?"":h===1?"1 hour ago":`${h} hours ago`;
// Pieces of line: only readings from neighbouring hours are joined, so a missed hour stays a gap.
const pieces = (t, v) => { const out=[]; let p=null; t.forEach((x,i)=>{ if(v[i]==null){ p=null; return; } if(!p) out.push(p=[]); p.push([x,v[i]]); }); return out; };
// Where the line has got to at time T: part-way along a joined stretch, or at the last reading.
const tip = (parts, T) => { let r=null; for(const p of parts) for(let i=0;i<p.length;i++){ const [t,v]=p[i]; if(t<=T) r=[t,v]; else if(i&&p[i-1][0]<T){ const [a,b]=p[i-1], k=(T-a)/(t-a); return [T,b+(v-b)*k]; } } return r; };
// The value to show for an hour: that hour's own reading, or the last one if it is recent enough to count. -> [value, hours old]
const heldAt = (t, v, T, hold) => { for(let i=t.length-1;i>=0;i--) if(t[i]<=T&&v[i]!=null) return T-t[i]<=hold?[v[i],T-t[i]]:[null,T-t[i]]; return [null,null]; };
/* pure:end */
const R = {cur:null, old:null, hour:12, T:12, open:null, bed:null, playing:false, timer:0, raf:0, want:null, busy:false, hover:null, seen:{}, view:{}, dir:1};
const pastTab = tab => tab==="patient"&&S.wardView==="now"&&!!R.cur;
const ease = p => 1-(1-p)**3;

/* ---------------- time: ask for an hour, then glide to it */
async function askHour(h){
  R.want=Math.max(1,Math.min(R.cur?.end||72,Math.round(h))); if(R.busy) return; R.busy=true;
  try{ while(R.want!=null){ const w=R.want; R.want=null; const j=await getJSON("/api/replay?hour="+w); if(j.unavailable) throw new Error(j.unavailable); setHour(j); } }
  finally{ R.busy=false; }
}
function setHour(j){
  R.old=R.cur; R.cur=j; R.hour=j.hour; const from=R.T, first=!R.old, t0=performance.now();
  $("#hour").value=j.hour; $("#hour").max=j.end; paintRange($("#hour")); $("#hourNow").textContent=`Hour ${j.hour}`; $("#hour").setAttribute("aria-valuetext",`Hour ${j.hour}. ${headline(j.beds)}`);
  for(const b of j.beds){ const v=R.view[b.bed]||(R.view[b.bed]={main:b.main,was:null}); v.was=v.main!==b.main?v.main:null; v.main=b.main; }
  paintRows(first); if(tabNow()==="patient") paintPast();
  cancelAnimationFrame(R.raf); if(calm()||first){ R.T=j.hour; R.p=1; drawAll(); return; }
  const f=now=>{ const p=Math.min(1,Math.max(0,(now-t0)/MOVE)); R.p=p; R.T=from+(j.hour-from)*ease(p); drawAll(); if(p<1) R.raf=requestAnimationFrame(f); }; R.p=0; R.raf=requestAnimationFrame(f);
}
function runPlay(on){
  R.playing=on; $("#go").classList.toggle("on",on); $("#go").setAttribute("aria-label",on?"Pause":"Play"); clearTimeout(R.timer); if(!on) return;
  const step=async()=>{ if(!R.playing) return; if(R.hour>=R.cur.end) return runPlay(false); await askHour(R.hour+1).catch(()=>runPlay(false)); if(R.playing) R.timer=setTimeout(step,+$("#pace").value); };
  if(R.hour>=R.cur.end) askHour(1).then(()=>{ R.timer=setTimeout(step,+$("#pace").value); }); else step();
}

/* ---------------- the board */
const phoneW = () => innerWidth/(+SET.zoom||1)<=880;
const rowH = b => { const p=phoneW(); return b.status==="URGENT" ? (p?214:132) : b.status==="CHECK" ? (p?180:100) : b.status==="SENSOR" ? (p?158:92) : p?126:66; };
const panelH = () => phoneW()?286:128;
const shown = (k,v) => v==null?"no reading":v.toFixed(PV[k].d)+PV[k].u;
const isOut = (k,v) => { const u=R.cur.usual[k]; return v!=null&&(v<u[0]||v>u[1]); };
function makeRow(b){
  const li=document.createElement("li"); li.className="prow"; li.dataset.bed=b.bed;
  li.innerHTML=`<div class="pmain"><button class="open" type="button" data-key="past-${b.bed}">${b.bed}</button><span class="pst"></span><p class="psay"></p><canvas aria-hidden="true"></canvas><div class="pnum"><b></b><span></span></div></div>
    <div class="pmore"><dl>${PKEYS.map(k=>`<div data-k="${k}"><dt style="color:${PV[k].c}">${PV[k].name}</dt><dd><b></b></dd><dd class="ag"></dd></div>`).join("")}</dl><p class="pwhy"></p></div>`;
  const btn=li.querySelector(".open"); let touch=false;
  li.addEventListener("pointermove",e=>{ if(e.pointerType==="mouse"&&(e.movementX||e.movementY)) openRow(b.bed); });
  li.addEventListener("pointerdown",e=>touch=e.pointerType!=="mouse");
  btn.addEventListener("focus",()=>{ if(btn.matches(":focus-visible")) openRow(b.bed,true); });
  li.addEventListener("click",()=>{ if(touch&&R.open!==b.bed){ touch=false; return openRow(b.bed,true); } openPast(b.bed); });
  return li;
}
function openRow(bed, show){
  if(R.open!==bed){ R.open=bed; layout(); } if(!bed||!show) return;                       // keyboard and touch: bring the whole open row above the controls
  const li=rowOf(bed), z=+SET.zoom||1, y=+li.style.transform.match(/[\d.]+/)[0], top=$("#rows").getBoundingClientRect().top/z+y, end=top+parseFloat(li.style.height), room=innerHeight/z-76, head=$("header").offsetHeight;
  const by=end>room?Math.min(end-room,top-head):top<head?top-head:0; if(by) scrollBy({top:by*z,behavior:calm()?"auto":"smooth"});
}
$("#rows").addEventListener("pointerleave",e=>{ if(e.pointerType==="mouse"&&!$("#rows").contains(document.activeElement)) openRow(null); });
document.addEventListener("focusin",e=>{ if(R.open&&!phoneW()&&!e.target.closest("#rows")&&!$("#rows").matches(":hover")) openRow(null); });
function layout(){                                             // every row is placed by hand, so it can glide to a new place and grow without moving the page
  if(!R.cur) return; let y=0; const D=panelH();
  for(const b of R.cur.beds){ const li=rowOf(b.bed), h=rowH(b), o=R.open===b.bed; li.style.transform=`translateY(${y}px)`; li.style.height=h+(o?D:0)+"px"; li.style.setProperty("--h",h+"px"); li.classList.toggle("opened",o); y+=h+(o?D:0); }
  $("#rows").style.height=y+"px"; settle();
}
const rowOf = bed => document.querySelector(`#rows [data-bed="${bed}"]`);
let settling=0;
function settle(){ const end=performance.now()+(calm()?0:340); cancelAnimationFrame(settling); const f=()=>{ drawAll(); if(performance.now()<end) settling=requestAnimationFrame(f); }; f(); }
function paintRows(first){
  const box=$("#rows"), j=R.cur, focus=document.activeElement?.dataset?.key; if(!box.querySelector(".prow")){ box.innerHTML=""; j.beds.forEach(b=>box.append(makeRow(b))); }
  $("#nowHead").textContent=headline(j.beds);
  const rows=[...box.children]; if(j.beds.some((b,i)=>rows[i].dataset.bed!==b.bed)){ j.beds.forEach(b=>box.append(rowOf(b.bed))); if(focus) document.querySelector(`[data-key="${CSS.escape(focus)}"]`)?.focus({preventScroll:true}); }   // reading order follows the rank
  for(const b of j.beds){ const li=rowOf(b.bed), v=b.now[b.main], tag=li.querySelector(".pst"), was=R.seen[b.bed];
    li.className="prow "+b.status+(R.open===b.bed?" opened":""); if(was!==b.status){ tag.innerHTML=TAGC[b.status]?`<span class="tag ${TAGC[b.status]}">${WORD[b.status]}</span>`:WORD[b.status]; if(was&&b.status==="URGENT") flash(tag.firstChild); } R.seen[b.bed]=b.status;
    li.querySelector(".psay").textContent=b.say; const n=li.querySelector(".pnum b"), m=PV[b.main]; if(n.dataset.k!==b.main){ n.dataset.k=b.main; n._v=undefined; n.textContent=""; }      // another reading: never roll from, or leave, the old one
     n.style.color=m.c; num(n,v,m.d,m.u,first);
    li.querySelector(".pnum span").textContent=m.name; li.querySelector(".pnum span").style.color=m.c;
    li.querySelectorAll(".pmore dl>div").forEach(e=>{ const k=e.dataset.k, x=b.now[k], q=e.querySelector("b"); num(q,x,PV[k].d,PV[k].u,first); q.classList.toggle("out",isOut(k,x)); e.hidden=k===b.main; e.querySelector(".ag").textContent=x==null?(b.age_h[k]==null?"none yet":"last "+ago(b.age_h[k])):ago(b.age_h[k]); });
    li.querySelector(".pwhy").textContent=[`${personOf(b)}.`,b.onset!=null?`Sepsis began at hour ${b.onset}.`:"",b.why].filter(Boolean).join(" "); }
  layout();
}
const personOf = b => `${b.sex?"Man":"Woman"}, ${b.age>=90?"90 or over":Math.round(b.age)}`;
function drawAll(){ if(!R.cur) return; if(tabNow()==="ward"&&S.wardView==="now") R.cur.beds.forEach(b=>drawRow(b)); else if(pastTab(tabNow())) drawPast(); }
const longer = bed => { const a=R.cur.beds.find(b=>b.bed===bed), o=R.old?.beds.find(b=>b.bed===bed); return o&&R.p<1&&o.t.length>a.t.length?o:a; };      // going back in time, the line shortens instead of vanishing
function scaleOf(k, b, t0, t1){ let {lo,hi}=PV[k]; b.t.forEach((t,i)=>{ const v=b.f[k][i]; if(v!=null&&t>=t0-1&&t<=t1+1){ lo=Math.min(lo,v); hi=Math.max(hi,v); } }); return [lo,hi]; }
function line(g, b, k, X, Y, T, {lw=2, r=2.5, big=5, alpha=1}={}){
  const parts=pieces(b.t,b.f[k]), c=PV[k].c, end=tip(parts,T); g.save(); g.globalAlpha=alpha; g.strokeStyle=g.fillStyle=c; g.lineWidth=lw; g.lineJoin=g.lineCap="round"; g.beginPath();
  for(const p of parts){ let on=false; for(let i=0;i<p.length;i++){ const [t,v]=p[i]; if(t>T){ if(on&&end&&end[0]===T) g.lineTo(X(T),Y(end[1])); break; } g[on?"lineTo":"moveTo"](X(t),Y(v)); on=true; } } g.stroke();
  g.beginPath(); for(const p of parts) for(const [t,v] of p) if(t<=T){ g.moveTo(X(t)+r,Y(v)); g.arc(X(t),Y(v),r,0,7); } g.fill();
  if(end&&big){ g.beginPath(); g.arc(X(end[0]),Y(end[1]),big,0,7); g.fill(); } g.restore();
}
function drawRow(b){
  const cv=rowOf(b.bed)?.querySelector("canvas"); if(!cv||!cv.clientWidth) return; const w=cv.clientWidth, h=cv.clientHeight, dpr=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d");
  if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){ cv.width=Math.round(w*dpr); cv.height=Math.round(h*dpr); } g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const d=longer(b.bed), T=Math.min(R.T,d.t.at(-1)), t0=T-SPAN, X=t=>8+(t-t0)/SPAN*(w-16), v=R.view[b.bed], loud=b.status==="URGENT"||b.status==="CHECK";
  g.save(); g.beginPath(); g.rect(0,0,w,h); g.clip();
  const one=(k,alpha)=>{ if(alpha<=0) return; const [lo,hi]=scaleOf(k,d,t0,T), Y=x=>h-8-(x-lo)/(hi-lo)*(h-16), u=R.cur.usual[k]; g.globalAlpha=alpha; g.fillStyle=loud?"#2b2b2b":"#1f1f1f"; const a=Math.max(0,Y(Math.min(hi,u[1]))), z=Math.min(h,Y(Math.max(lo,u[0]))); g.fillRect(0,a,w,z-a); g.globalAlpha=1;
    if(R.fly!==b.bed) line(g,d,k,X,Y,T,{lw:loud?3:2,r:loud?3:2,big:loud?6:4,alpha:alpha*(b.status==="ENDED"?.6:1)}); if(alpha===1||k===v.main) cv._map={X,Y,t0,T,k}; };
  if(v.was&&R.p<1) one(v.was,1-R.p); one(v.main,v.was&&R.p<1?R.p:1);
  if(b.onset!=null&&b.onset>=t0){ const x=X(b.onset); g.strokeStyle="#fff"; g.lineWidth=1.5; g.setLineDash([4,4]); g.beginPath(); g.moveTo(x,0); g.lineTo(x,h); g.stroke(); g.setLineDash([]); g.font=FONT(16); const s="Sepsis began", sw=g.measureText(s).width+10, left=x+sw>w; 
    const [lo,hi]=scaleOf(v.main,d,t0,T), near=d.f[v.main].filter((q,i)=>q!=null&&d.t[i]>=t0&&X(d.t[i])>=(left?x-sw-30:x-10)&&X(d.t[i])<=(left?x+10:x+sw+30)).map(q=>h-8-(q-lo)/(hi-lo)*(h-16)), top=near.length?Math.min(...near)>h-Math.max(...near)?0:h-22:0;      // on the side of the line with more room
    g.fillStyle="#fff"; g.fillText(s,left?x-sw+3:x+7,top+17); }
  g.restore();
}

/* ---------------- one patient's full chart */
const LANE = [...PKEYS,"score"];
function pastMap(){
  const cv=$("#pastCv"), w=cv.clientWidth, h=cv.clientHeight, b=longer(R.bed), T=Math.min(R.T,b.t.at(-1)), end=Math.max(24,R.T), L=phoneW()?16:8, side=phoneW()?0:176, W=w-side-2*L, X=t=>L+t/end*W, foot=30, gap=phoneW()?30:10, H=(h-foot)/LANE.length, lanes={};
  LANE.forEach((k,i)=>{ const top=i*H+gap, bot=(i+1)*H-8, [lo,hi]=k==="score"?[0,Math.max(12,...b.scores)]:scaleOf(k,b,0,T); lanes[k]={top,bot,mid:(top+bot)/2,y0:i*H,Y:v=>bot-3-(v-lo)/(hi-lo)*(bot-top-6),lo,hi}; });
  return {cv,w,h,b,T,end,W,X,lanes,side,L,foot};
}
function drawPast(others=1){
  if(!R.bed) return; const m=pastMap(), {cv,w,h,b,T,X,lanes,side,foot,W,L}=m; if(!w) return; const dpr=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d"); cv.width=Math.round(w*dpr); cv.height=Math.round(h*dpr); g.setTransform(dpr,0,0,dpr,0,0);
  const hv=R.hover==null?null:Math.max(1,Math.min(Math.floor(T),R.hover)), at=hv??Math.floor(T), i=at-1, main=R.view[R.bed].main; R.map=m; g.textBaseline="alphabetic";
  for(let t=0;t<=m.end;t+=6){ g.strokeStyle="#242424"; g.lineWidth=1; g.beginPath(); g.moveTo(X(t),0); g.lineTo(X(t),h-foot); g.stroke(); if(phoneW()&&m.end>40&&t%12) continue; g.font=FONT(16); g.fillStyle="#d0d0d0"; g.textAlign=t?"center":"left"; g.fillText(t?String(t):"Hour 0",X(t),h-8); } g.textAlign="left";
  LANE.forEach(k=>{ const l=lanes[k], c=k==="score"?"#f5f5f5":PV[k].c; if(l.y0){ g.strokeStyle="#3d3d3d"; g.beginPath(); g.moveTo(0,l.y0); g.lineTo(w,l.y0); g.stroke(); }
    if(k!=="score"){ const u=R.cur.usual[k], a=l.Y(Math.min(l.hi,u[1])), z=l.Y(Math.max(l.lo,u[0])); g.fillStyle="#262626"; g.fillRect(L,a,W,z-a); if(!(R.fly===R.bed&&k===main)) line(g,b,k,X,l.Y,T,{lw:2,r:2.5,big:5,alpha:R.fly===R.bed?others:1}); }
    else { g.strokeStyle="#6a6a6a"; g.setLineDash([4,4]); g.beginPath(); g.moveTo(L,l.Y(7)); g.lineTo(L+W,l.Y(7)); g.stroke(); g.setLineDash([]); g.globalAlpha=others; g.fillStyle=c; b.t.forEach((t,q)=>{ if(t<=T){ const x0=X(t-1)+1, x1=X(Math.min(t,T))-1, y=l.Y(b.scores[q]); g.fillRect(x0,y,Math.max(1,x1-x0),l.bot-3-y); } }); g.globalAlpha=1; }
    const [v,old]=k==="score"?[b.scores[i],0]:heldAt(b.t,b.f[k],at,R.cur.hold[k]), name=k==="score"?"NEWS2 score":PV[k].name, txt=v==null?"no reading":k==="score"?String(v):shown(k,v); g.fillStyle=c;
    if(phoneW()){ g.font=FONT(16); g.fillText(name,L,l.y0+20); g.textAlign="right"; g.font=`600 ${v==null?16:20}px "IBM Plex Sans", Arial, sans-serif`; g.fillText(txt,w-16,l.y0+21); g.textAlign="left"; }
    else { const x=w-side+16; g.font=FONT(16); g.fillText(name,x,l.mid-14); g.font=v==null?FONT(16):FONT(34); g.fillText(txt,x,l.mid+(v==null?12:22)); if(old){ g.font=FONT(16); g.fillText(v==null?"last "+ago(old):ago(old),x,l.mid+(v==null?34:44)); } } });
  if(b.onset!=null&&b.onset<=T){ const x=X(b.onset); g.strokeStyle="#fff"; g.lineWidth=2; g.setLineDash([6,5]); g.beginPath(); for(const l of Object.values(lanes)){ g.moveTo(x,l.top-4); g.lineTo(x,l.bot+4); } g.stroke(); g.setLineDash([]); g.font=`600 16px "IBM Plex Sans", Arial, sans-serif`; const s="Sepsis began", sw=g.measureText(s).width+12, left=x+sw>L+W, y=lanes.score.y0+(phoneW()?28:4); g.fillStyle="#000"; g.fillRect(left?x-sw-2:x+2,y,sw,24); g.fillStyle="#fff"; g.fillText(s,left?x-sw+4:x+8,y+18); }
  if(hv!=null){ g.strokeStyle="#fff"; g.lineWidth=1; g.beginPath(); g.moveTo(X(hv),0); g.lineTo(X(hv),h-foot); g.stroke(); }
  $("#pastAt").textContent=hv!=null&&hv!==Math.floor(T)?`Showing hour ${hv}`:"";
}
function paintPast(){
  const b=R.cur.beds.find(x=>x.bed===R.bed); if(!b) return; $("#pastName").textContent=b.bed; $("#pastTag").innerHTML=TAGC[b.status]?`<span class="tag ${TAGC[b.status]}">${WORD[b.status]}</span>`:WORD[b.status];
  $("#pastSay").textContent=b.say; $("#pastWho").textContent=personOf(b); $("#pastWhy").textContent=b.why; $("#pastOnset").textContent=b.onset!=null?`Sepsis began at hour ${b.onset}.`:"";
  $("#pastCv").setAttribute("aria-label",`${b.bed} at hour ${R.hour}. `+PKEYS.map(k=>`${PV[k].name} ${shown(k,b.now[k])}`).join(", ")+`. NEWS2 ${b.score}.`);
}
// The row's line leaves the board and becomes its lane in the chart; going back plays it the other way. The numbers are already in place.
function fly(bed, a, b, done){
  const cv=document.createElement("canvas"); cv.id="grow"; cv.setAttribute("aria-hidden","true"); document.querySelector("#grow")?.remove(); document.body.append(cv); const dpr=Math.min(2,devicePixelRatio||1), w=cv.clientWidth, h=cv.clientHeight, g=cv.getContext("2d"); cv.width=w*dpr; cv.height=h*dpr;
  const t0=performance.now(), d=R.cur.beds.find(x=>x.bed===bed), toChart=a.row; let over=false; const end=()=>{ if(over) return; over=true; R.fly=null; cv.remove(); done(); };
  const f=now=>{ if(over) return; const p=Math.min(1,Math.max(0,(now-t0)/320)), e=ease(p), m=(x,y)=>x+(y-x)*e; if(p>=1) return end(); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
    const lo=m(a.t0,b.t0), cut={...d,t:d.t.filter(t=>t>=lo-.01),f:{[a.k]:d.f[a.k].filter((_,i)=>d.t[i]>=lo-.01)}}; line(g,cut,a.k,t=>m(a.x(t),b.x(t)),v=>m(a.y(v),b.y(v)),Math.min(R.hour,d.t.at(-1)),{lw:2.5,r:2.5,big:5}); if(toChart) drawPast(e); requestAnimationFrame(f); };
  requestAnimationFrame(f); setTimeout(end,600);
}
function rowSpot(bed){ const cv=rowOf(bed)?.querySelector("canvas"), m=cv?._map; if(!m||!cv.clientWidth) return null; const r=place(cv); return {row:true,k:m.k,t0:m.t0,x:t=>r.x+m.X(t),y:v=>r.y+m.Y(v)}; }
function chartSpot(k){ const m=pastMap(); if(!m.w) return null; const r=place(m.cv); return {row:false,k,t0:0,x:t=>r.x+m.X(t),y:v=>r.y+m.lanes[k].Y(v)}; }
function openPast(bed){
  const a=!calm()&&R.p!==0?rowSpot(bed):null; R.top=scrollY; R.bed=bed; R.hover=null; if(a) R.fly=bed; showTab("patient"); const b=a&&chartSpot(a.k);
  if(b) fly(bed,a,b,()=>drawPast()); else { R.fly=null; drawPast(); } $("#pastBack").focus({preventScroll:true});
}
function backToWard(){
  const bed=R.bed, k=R.view[bed]?.main, a=!calm()&&k?chartSpot(k):null; if(a) R.fly=bed; showTab("ward"); scrollTo(0,R.top||0); const b=a&&rowSpot(bed);
  const done=()=>{ R.fly=null; drawAll(); }; if(b) fly(bed,a,{...b},done); else done(); document.querySelector(`[data-key="past-${bed}"]`)?.focus({preventScroll:true}); return true;
}
function showPast(){                                           // called by renderAll for the Patient page
  if(!R.bed) R.bed=R.cur.beds[0].bed; for(const id of ["noPatient","patientBody"]) $("#"+id).hidden=true; $("#pastBody").hidden=false; paintPast(); drawPast(R.fly?0:1);
}

/* ---------------- controls */
$("#go").onclick=()=>runPlay(!R.playing); $("#hour").oninput=e=>{ runPlay(false); askHour(+e.target.value); }; $("#pastBack").onclick=()=>go("ward");
$("#pastCv").onpointermove=e=>{ if(!R.map) return; const r=place($("#pastCv")), z=+SET.zoom||1, t=(e.clientX/z-r.x-R.map.L)/R.map.W*R.map.end; R.hover=t>R.map.T+.5?null:Math.round(t); drawPast(); }; $("#pastCv").onpointerdown=$("#pastCv").onpointermove; $("#pastCv").onpointerleave=()=>{ R.hover=null; drawPast(); };
addEventListener("keydown",e=>{
  if(!R.cur||S.wardView!=="now"||!["ward","patient"].includes(tabNow())||e.ctrlKey||e.metaKey||e.altKey||document.querySelector("dialog[open]")) return;
  if(["SELECT","TEXTAREA","INPUT"].includes(e.target.tagName)||e.target.dataset?.tab) return; const h={ArrowRight:R.hour+1,ArrowLeft:R.hour-1,Home:1,End:R.cur.end}[e.key];
  if(h!=null){ e.preventDefault(); e.stopPropagation(); runPlay(false); askHour(h); } else if(e.code==="Space"&&!e.target.closest("button:not(.prow .open)")){ e.preventDefault(); e.stopPropagation(); runPlay(!R.playing); }
  else if(e.key==="Escape"&&tabNow()==="patient") go("ward");
  else if((e.key==="ArrowDown"||e.key==="ArrowUp")&&e.target.closest(".prow")){ const a=$$("#rows .open"), i=a.indexOf(e.target)+(e.key==="ArrowDown"?1:-1); if(a[i]){ e.preventDefault(); a[i].focus({preventScroll:true}); } }
},true);
addEventListener("keyup",e=>{ if(e.code==="Space"&&e.target.matches?.(".prow .open")) e.preventDefault(); },true);      // on a bed, Space plays and Enter opens
addEventListener("resize",()=>{ layout(); drawAll(); });
// Starts the Ward. Without the dataset, the practice patients open instead and the page says why.
async function startWard(){
  try{ await askHour(12); renderAll(); $("#arrive")?.remove(); hideSplash(); }
  catch(err){ S.wardView="sim"; $("#noReal").hidden=false; $("#noReal").textContent=`Showing practice patients. ${err.message}`; markView(); renderAll(); loadWard(11); }
}
boot();
