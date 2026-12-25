"use strict";
/* The Ward's board. It shows six real past ICU patients, replayed hour by hour (prodrome/past_ward.py, docs/REAL_WARD.md), or the simulated practice patients.
   The server sends one hour at a time and nothing later. One dot is one recorded value; lines only join neighbouring hours. */
const PV = {hr:{name:"Heart rate",c:"#4be07a",d:0,u:"",lo:40,hi:140}, rr:{name:"Breathing",c:"#f5e663",d:0,u:"",lo:6,hi:36}, spo2:{name:"Oxygen",c:"#45d6ee",d:0,u:"%",lo:86,hi:100},
  temp:{name:"Temperature",c:"#ff93be",d:1,u:"°",lo:35,hi:39.5}, sbp:{name:"Blood pressure",c:"#f5f5f5",d:0,u:"",lo:80,hi:180}}, PKEYS = Object.keys(PV);
const WORD = {URGENT:"URGENT", CHECK:"CHECK SOON", SENSOR:"NO RECENT READING", OK:"No warning", WAITING:"Waiting", ENDED:"Left", NEWS2:"CHECK PATIENT", SEPSIS:"SEPSIS BEGAN"};
const SIMKEY = {hr:"hr", rr:"resp_rate", spo2:"spo2", temp:"t_core"}, SIMWORD = {ALERT:"ALERT", REVIEW:"REVIEW", ok:"OK", warm:"Learning"};
const SPAN = 12, MOVE = 400;
/* pure:start (tests/test_past_ward.py runs this block in Node) */
const low = s => s.charAt(0).toLowerCase()+s.slice(1);
const count = (n, one, many) => `${n} ${n===1?one:many}`;
const headline = (beds, sim) => { const n=s=>beds.filter(b=>b.status===s).length, u=n("URGENT"), c=n("CHECK"), g=n("SENSOR");
  if(!beds.length) return "";
  if(beds.every(b=>b.status==="ENDED")) return "The replay is over.";
  if(beds.every(b=>b.status==="WAITING")) return "Waiting for the first readings.";
  const s=beds.filter(b=>b.status==="SEPSIS"), h=n("NEWS2"), out=[];
  if(u) out.push(`${count(u,"patient needs","patients need")} help now.`);
  for(const b of s) out.push(`Sepsis began in ${b.bed}, ${/missed/.test(b.say)?"missed by Prodrome":"after an ALERT"}.`);
  if(h) out.push(u||s.length?`${h} more ${h===1?"needs":"need"} a check.`:`${count(h,"patient needs","patients need")} a check.`);
  if(c&&!u) out.push(`${count(c,"patient needs","patients need")} a check soon.`);
  if(out.length) return out.join(" ");
  return g?(sim?`${count(g,"sensor needs","sensors need")} a check.`:`${count(g,"patient has","patients have")} no recent reading.`):"No warnings right now."; };
const ago = h => h==null?"":h<1?"":h===1?"1 hour ago":`${h} hours ago`;
// Pieces of line: only readings from neighbouring hours are joined, so a missed hour stays a gap.
const pieces = (t, v) => { const out=[]; let p=null; t.forEach((x,i)=>{ if(v[i]==null){ p=null; return; } if(!p) out.push(p=[]); p.push([x,v[i]]); }); return out; };
// Where the line has got to at time T: part-way along a joined stretch, or at the last reading.
const tip = (parts, T) => { let r=null; for(const p of parts) for(let i=0;i<p.length;i++){ const [t,v]=p[i]; if(t<=T) r=[t,v]; else if(i&&p[i-1][0]<T){ const [a,b]=p[i-1], k=(T-a)/(t-a); return [T,b+(v-b)*k]; } } return r; };
// The value to show for an hour: that hour's own reading, or the last one if it is recent enough to count. -> [value, hours old]
const heldAt = (t, v, T, hold) => { for(let i=t.length-1;i>=0;i--) if(t[i]<=T&&v[i]!=null) return T-t[i]<=hold?[v[i],T-t[i]]:[null,T-t[i]]; return [null,null]; };
// Who fills the screen: up to `most` urgent patients, or else the first one who needs a check or has no recent reading. Nobody when all is calm.
const centreOf = (beds, most) => { const u=beds.filter(b=>b.status==="URGENT"), s=beds.filter(b=>b.status==="SEPSIS"); if(u.length+s.length) return [...u,...s].slice(0,most).map(b=>b.bed); const b=beds.find(b=>b.status==="NEWS2")||beds.find(b=>b.status==="CHECK")||beds.find(b=>b.status==="SENSOR")||beds.find(b=>b.look); return b?[b.bed]:[]; };
const worse = (a, b) => { const n={SEPSIS:4,URGENT:3,NEWS2:2,CHECK:2,SENSOR:1}; return (n[b]||0)>(n[a]||0); };
// How a reading got outside its range: the clearest move in that direction over the last 6 hours. Null unless it is now further out than at any time in them. dir: 1 too high, -1 too low.
const climb = (t, v, dir, least) => { const p=t.map((x,i)=>[x,v[i]]).filter(x=>x[1]!=null); if(!dir||p.length<2) return null; const [t1,v1]=p.at(-1), d=p.slice(0,-1).filter(x=>t1-x[0]<=6).map(([a,b])=>[a,b,(v1-b)*dir]), top=Math.max(...d.map(x=>x[2])); if(!d.length||top<least||Math.min(...d.map(x=>x[2]))<=0) return null;
  const q=d.filter(x=>x[2]>=top*.8).at(-1); return {from:q[1], t0:q[0], t1, hours:t1-q[0], up:dir>0}; };
/* pure:end */
const board = (hour, keys) => ({cur:null, old:null, hour, T:hour, keys, open:false, pick:null, centre:[], at:{}, bed:null, playing:false, timer:0, raf:0, want:null, busy:false, hover:null, seen:{}, view:{}, urgent:{}});
const RR = {now:board(12,PKEYS), sim:board(DEMO_H,["hr","rr","spo2","temp"])}; let R = RR[S.wardView==="sim"?"sim":"now"];
const isSim = () => R===RR.sim, headOf = beds => headline(beds,isSim());
function useBoard(){                                           // real past patients or practice patients: the same board, one at a time
  const to=RR[S.wardView==="sim"?"sim":"now"], live=S.liveData?.records.length&&!S.liveData.info.simulated;
  $("#boardLabel").textContent=to===RR.now?"Real past ICU patients, replayed. Research prototype, not a medical device.":(live?"Live bed: sensor readings. Other beds: simulated.":"Practice patients, all simulated.")+" Research prototype, not a medical device.";
  if(to===R&&$("#rows").dataset.src===S.wardView) return; if(R.playing) runPlay(false); R.glide=null; R=to; $("#rows").dataset.src=S.wardView; $("#rows").innerHTML=""; for(const k in STAGE) delete STAGE[k]; R.seen={}; $("#simTools").hidden=!isSim();
  $("#nowNote").textContent=statusNote(); if(R.cur){ R.T=R.hour; setHour(R.cur); } else { const cv=$("#stageCv"); cv.getContext("2d").clearRect(0,0,cv.width,cv.height); $("#skip").hidden=$("#backTop").hidden=true; }      // nothing of the other group stays on screen while this one loads
}
// Where the status on this board comes from. Without the model file, NEWS2 stands in and the page says so.
const byAI = () => !isSim()&&R.cur?.source==="Prodrome";
const statusNote = () => isSim()?"Status from Prodrome, trained on simulated patients."+(S.liveData?.info?.usual?" The live bed's model learned from past ICU records.":""):!R.cur?"":byAI()?"Status from Prodrome, trained on past ICU records. NEWS2 is beside it in the full chart.":"Status from NEWS2. Prodrome's risk isn't on this computer.";
// The practice ward (and a live bed, if there is one) in the same shape as the server's replay.
function simState(){
  const hour=S.ward.beds[0].t, before=RR.sim.cur;
  return {hour, end:30, beds:wardBeds().map(b=>{ const k=nowKind(b.status,b.stale), sil=silent(k,b.vitals), late=lastGood(b.last_good,b.since||0)[1], low=lowOxygen(k,b.vitals.spo2,b.normal?.spo2,(b.conditions||[]).includes("copd"));
    const flag=k==="ok"?newsFlag(b.vitals,b.news2,(b.conditions||[]).includes("copd")):null;
    const shift=hour-(b.trace.at(-1)?.t??hour), old=before?.beds.find(x=>x.bed===b.bed), t=b.trace.map(r=>r.t+shift), f={}, bands={}, now={}, range={}, keep=(old?.t||[]).map((x,i)=>i).filter(i=>old.t[i]<t[0]-1e-6&&old.t[i]>=t[0]-1.5&&!b.live);
    for(const [k2,s] of Object.entries(SIMKEY)){ f[k2]=[...keep.map(i=>old.f[k2][i]),...b.trace.map(r=>r.f[s]??null)]; bands[k2]=[...keep.map(i=>old.bands[k2][i]),...b.trace.map(r=>r.normal?.[s]??null)]; now[k2]=b.vitals[s]??null; range[k2]=b.normal?.[s]??null; }
    const off=q=>{ const r=range[q]; return now[q]==null||!r?-1:Math.abs(now[q]-(r[0]+r[1])/2)/((r[1]-r[0])/2||1); }, named={heart:"hr",breathing:"rr",oxygen:"spo2",temperature:"temp"}[String(b.short||"").split(" ")[0].toLowerCase()];
    const main=sil?Object.keys(SIMKEY).find(q=>now[q]==null&&sil[2].includes(SIMKEY[q])):low?"spo2":named&&now[named]!=null?named:Object.keys(SIMKEY).reduce((a,q)=>off(q)>off(a)?q:a);
    return {bed:b.bed, live:b.live, age:b.age, sex:b.sex==="M"||b.sex===1, status:k==="ALERT"?"URGENT":k==="REVIEW"?"CHECK":flag?"NEWS2":k==="LOST"||k==="UNKNOWN"||sil||late.length?"SENSOR":k==="warm"?"WAITING":"OK", word:flag?WORD.NEWS2:k==="LOST"||k==="UNKNOWN"?KTEXT[k]:sil||k==="ok"&&late.length?"CHECK SENSOR":SIMWORD[k], look:!!low&&!flag, score:b.news2, alerts:b.first_alert!=null?[b.first_alert]:[],
      main:flag?.key&&now[flag.key]!=null?flag.key:main, odd:null, say:flag?flag.say:rowLine(b,k,low,late), why:[b.changed,b.risk==null?"":`Prodrome risk ${pct(b.risk)}.`,b.news2==null?"":`NEWS2 score ${b.news2}.`].filter(Boolean).join(" "), now, range, bands, age_h:{}, onset:null, t:[...keep.map(i=>old.t[i]),...t], f}; })};
}
const rangeOf = (b, k) => b.range?b.range[k]:R.cur.usual[k];
const hourText = h => `Hour ${Number.isInteger(h)?h:h.toFixed(1)}`;
const pastTab = tab => tab==="patient"&&S.wardView==="now"&&!!R.cur;
const ease = p => 1-(1-p)**3;

/* ---------------- time: ask for an hour, then glide to it */
async function askHour(h){
  const me=R; me.want=Math.max(1,Math.min(me.cur?.end||72,Math.round(h))); if(me.busy) return; me.busy=true;
  try{ while(me.want!=null){ const w=me.want; me.want=null; let j; if(me===RR.sim){ S.ward=await wardAt(S.seed,w); j=simState(); } else j=await getJSON("/api/replay?hour="+w);
    if(j.unavailable) throw new Error(j.unavailable); if(me===R) setHour(j); else { me.cur=j; me.hour=me.T=j.hour; } } }
  finally{ me.busy=false; }
}
function setHour(j){
  R.old=R.cur; R.cur=j; R.hour=j.hour; if(!isSim()) LANE=[...PKEYS,"score",...(byAI()?["risk"]:[])]; $("#nowNote").textContent=statusNote(); const first=!R.old;
  $("#hour").max=j.end; $("#hour").value=j.hour; paintRange($("#hour")); $("#hourNow").textContent=hourText(j.hour); $("#hour").setAttribute("aria-valuetext",`${hourText(j.hour)}. ${headOf(j.beds)}`);
  for(const b of j.beds){ const v=R.view[b.bed]||(R.view[b.bed]={main:b.main,was:null}); v.was=v.main!==b.main?v.main:null; v.main=b.main; if(b.status==="URGENT") R.urgent[b.bed]=Math.min(R.urgent[b.bed]??1e9,j.hour); else if(R.urgent[b.bed]>j.hour) delete R.urgent[b.bed]; }
  paintRows(first); if(pastTab(tabNow())) paintPast(); else if(tabNow()==="care"&&!isSim()) renderCare();
  paintMarks(); window.toolsPaint?.(); if(calm()||first){ R.glide=null; R.T=j.hour; R.p=1; drawAll(); return; }
  // Numbers and statuses above are already the new hour's. The lines follow: while playing, time itself runs evenly from hour to hour.
  const t0=performance.now(), on=R.playing&&j.hour===Math.floor(R.T)+1; R.p=0; R.glide={from:R.T,to:j.hour,t0,dur:on?+$("#pace").value+90:MOVE,even:on}; move(t0+R.glide.dur);
}
// Everything that moves is drawn from here, once per screen frame.
let MOVING=0, UNTIL=0;
function move(until){ UNTIL=Math.max(UNTIL,until); if(MOVING) return;
  const f=now=>{ const g=R.glide; if(g){ const q=Math.min(1,Math.max(0,(now-g.t0)/g.dur)); R.p=Math.min(1,Math.max(0,(now-g.t0)/MOVE)); R.T=g.from+(g.to-g.from)*(g.even?q:ease(q)); if(q>=1) R.glide=null; } drawAll(); MOVING=now<UNTIL||R.glide?requestAnimationFrame(f):0; };
  MOVING=requestAnimationFrame(f); }
// ALERTs, NEWS2 checks and sepsis on the time slider. The page only holds hours up to now, so nothing later can be marked.
function eventsOf(j){ return j.beds.flatMap(b=>[...(b.alerts||[]).map(t=>({t,kind:"ALERT",bed:b.bed})),...(b.onset!=null?[{t:b.onset,kind:"SEPSIS",bed:b.bed,text:b.status==="SEPSIS"?b.say:"Sepsis began."}]:[]),...(b.checks||[]).map(t=>({t,kind:"NEWS2",bed:b.bed}))]).filter(e=>e.t<=j.hour+1e-6).sort((a,b)=>a.t-b.t||(a.bed<b.bed?-1:1)); }
function paintMarks(){ const j=R.cur, box=$("#marks"), ev=eventsOf(j).filter(e=>e.kind!=="NEWS2"), h=ev.map(e=>`<i class="${e.kind}" style="left:calc(5px + ${(e.t-1)/(j.end-1)} * (100% - 10px))" title="${e.kind==="ALERT"?"ALERT":"Sepsis began"}, ${e.bed}, ${hourText(e.t).toLowerCase()}"></i>`).join(""); if(box.dataset.h!==h){ box.dataset.h=h; box.innerHTML=h; [...box.children].forEach((e,i)=>e.onclick=()=>{ runPlay(false); askHour(Math.ceil(ev[i].t)); }); }
  const every=j.end>36?12:6, tk=Array.from({length:Math.floor(j.end/every)},(_,i)=>(i+1)*every).map(t=>`<i style="left:calc(5px + ${(t-1)/(j.end-1)} * (100% - 10px))">${t} h</i>`).join(""); if($("#ticks").dataset.h!==tk){ $("#ticks").dataset.h=tk; $("#ticks").innerHTML=tk; }
  $("#marksSay").textContent=ev.map(e=>`${e.bed}: ${e.kind==="ALERT"?"ALERT":"sepsis began"}, ${hourText(e.t).toLowerCase()}.`).join(" "); }
function runPlay(on){
  R.playing=on; $("#go").classList.toggle("on",on); $("#go").setAttribute("aria-label",on?"Pause":"Play"); clearTimeout(R.timer); if(!on) return;
  const step=async()=>{ if(!R.playing) return; if(R.hour>=R.cur.end||R.cur.beds.every(b=>b.status==="ENDED")) return runPlay(false); await askHour(Math.floor(R.hour)+1).catch(()=>runPlay(false)); if(R.playing) R.timer=setTimeout(step,+$("#pace").value); };
  if(R.hour>=R.cur.end||R.cur.beds.every(b=>b.status==="ENDED")) askHour(1).then(()=>{ R.timer=setTimeout(step,+$("#pace").value); }); else step();
}

/* ---------------- the stage: whoever needs help most fills it, the others wait along the bottom edge as live lines.
   Every bed is one list item placed by hand and one line on one canvas, so a patient can glide between the edge and the centre. */
const PHONE = matchMedia("(max-width:880px)"), phoneW = () => PHONE.matches;
const shown = (k,v) => v==null?"no reading":v.toFixed(PV[k].d)+PV[k].u;
const isOut = (b,k) => !!outside(b.now[k],rangeOf(b,k),PV[k].d);
const PADX = 24, UNIT = {hr:"beats a minute", rr:"breaths a minute", spo2:"% oxygen", temp:"°C, temperature", sbp:"mmHg, blood pressure"}, STAGE = {}, LOUD = {URGENT:1,CHECK:1,SENSOR:1,NEWS2:1,SEPSIS:1}, NICE = {URGENT:"Urgent",CHECK:"Check soon",SENSOR:"No recent reading"}, TINY = {SENSOR:"No reading",ENDED:"Left",NEWS2:"Check",SEPSIS:"Sepsis"};
const SHAPE = {URGENT:'<path d="M12 1.5 23 21.5H1z" fill="var(--alertline)"/><path d="M10.9 8.2h2.2v7h-2.2zM10.9 16.8h2.2v2.2h-2.2z" fill="#000"/>', CHECK:'<path d="M12 1 23 12 12 23 1 12z" fill="var(--review)"/>',
  NEWS2:'<circle cx="12" cy="12" r="11" fill="#fff"/><path d="M10.6 5h2.8v8.6h-2.8zM10.6 16h2.8v2.8h-2.8z" fill="#000"/>', SEPSIS:'<path d="M2 2h20v20H2z" fill="#fff"/><path d="M10.4 5.5h3.2v13h-3.2z" fill="#000"/><path d="M5.5 10.4h13v3.2h-13z" fill="#000"/>',
  SENSOR:'<path d="M3 3h18v18H3z" fill="none" stroke="#fff" stroke-width="3"/><path d="M7 10.5h10v3H7z" fill="#fff"/>', OK:'<circle cx="12" cy="12" r="8.5" fill="none" stroke="#bdbdbd" stroke-width="2.5"/>', WAITING:'<circle cx="12" cy="12" r="3" fill="#bdbdbd"/>', ENDED:'<path d="M3 10.7h18v2.6H3z" fill="#9a9a9a"/>'};
const CHARTING = () => R.fly||S.growBed;
function makeBed(b){
  const li=document.createElement("li"); li.className="prow"; li.dataset.bed=b.bed;
  li.innerHTML=`<div class="bhead"><button class="open" type="button" data-key="past-${b.bed}">${b.bed}</button><span class="pst"></span></div><p class="psay"></p><p class="preason"></p><div class="ln"></div>
    <div class="pnum"><b></b><span class="pu"></span><span class="pn"></span><span class="pr"></span><span class="pa"></span></div>
    <div class="pmore"><dl>${R.keys.map(k=>`<div data-k="${k}"><dt style="color:${PV[k].c}">${PV[k].name}</dt><dd><b></b></dd><dd class="ag"></dd></div>`).join("")}</dl><p class="pwhy"></p></div>
    <div class="pdo"><button class="lk moreBtn" type="button" aria-expanded="false"></button><button class="lk chartBtn" type="button">Full chart</button></div>`;
  const chart=()=>isSim()?openBed(b.bed):openPast(b.bed);
  li.querySelector(".moreBtn").onclick=e=>{ e.stopPropagation(); R.open=!R.open; paintRows(); };
  li.querySelector(".chartBtn").onclick=e=>{ e.stopPropagation(); chart(); };
  li.onclick=()=>li.classList.contains("centre")?chart():pickBed(b.bed);
  return li;
}
const rowOf = bed => document.querySelector(`#rows [data-bed="${CSS.escape(bed)}"]`);
// Someone chosen by hand stays in the centre until "Back to most urgent". New urgent patients are still announced.
function pickBed(bed){ R.pick=bed; paintRows(); rowOf(bed)?.querySelector(".open").focus({preventScroll:true}); if(phoneW()) scrollTo({top:0,behavior:calm()?"auto":"smooth"}); }
function unpick(){ R.pick=null; paintRows(); const c=R.centre?.[0]; if(c) rowOf(c).querySelector(".open").focus({preventScroll:true}); }
$("#backTop").onclick=unpick; $("#wshow").onclick=()=>pickBed($("#wshow").dataset.bed);

function layout(){                                             // where everyone goes. CSS shapes the inside of a bed; its empty .ln box says where the line is drawn
  if(!R.cur||$("#ward").hidden||S.wardView==="real") return; const st=$("#stage"), z=+SET.zoom||1, p=phoneW(), W=st.clientWidth, c=R.centre||[], edge=[...R.cur.beds].sort((a,b)=>a.bed<b.bed?-1:1).filter(b=>!c.includes(b.bed)), n=edge.length, m=p?16:24, gap=p?16:30;
  const top=st.getBoundingClientRect().top/z+scrollY/z, room=innerHeight/z-top-(p?$("#replay").offsetHeight:72), cols=c.length?(p?(n>4?3:2):n):p?2:n>6?4:3, lines=Math.ceil(n/(cols||1)), two=p&&c.length>1, need=two?R.cur.beds.some(b=>c.includes(b.bed)&&whole(b))?336:330:0, th=c.length?(two?Math.max(62,Math.min(92,(room-need)/lines)):p?100:176):0;
  const H=Math.max(room,p?(c.length?lines*th+(two?need:R.cur.beds.some(b=>c[0]===b.bed&&whole(b))?310:285):lines*150):c.length?500:400), eh=c.length?th*lines:H, ch=H-eh; st.style.height=H+"px"; st.classList.toggle("two",c.length>1); st.classList.toggle("tight",two&&th<84);
  const put=(b,role,x,y,w,h)=>{ const li=rowOf(b); li.classList.remove("centre","edge","calmly"); li.classList.add(role); Object.assign(li.style,{left:x+"px",top:y+"px",width:w+"px",height:h+"px"}); li.style.zIndex=role==="centre"?2:1; return {role,x,y,w,h}; };
  const to={}; c.forEach((b,i)=>{ const k=c.length; unfit(rowOf(b)); to[b]=p?put(b,"centre",0,ch/k*i,W,ch/k):put(b,"centre",W/k*i,0,W/k,ch); });
  edge.forEach((b,i)=>{ const q=i%cols, r=Math.floor(i/cols), last=r===lines-1&&n%cols&&p?n%cols:cols, w=(W-2*m-(last-1)*gap)/last, h=eh/lines; to[b.bed]=put(b.bed,c.length?"edge":"calmly",m+q*(w+gap),ch+r*h,w,h); });
  for(const b of edge) fit(rowOf(b.bed),b,to[b.bed].w);
  const names=edge.map(b=>rowOf(b.bed).querySelector(".open")), least=Math.min(...names.map(e=>parseFloat(getComputedStyle(e).fontSize)));      // one size for all of them
  names.forEach(e=>e.style.fontSize=least+"px");
  const now=performance.now();
  for(const b of R.cur.beds){ const li=rowOf(b.bed), ln=li.querySelector(".ln"), a=to[b.bed], box={x:a.x+ln.offsetLeft,y:a.y+ln.offsetTop,w:ln.offsetWidth,h:ln.offsetHeight,big:a.role==="centre"?1:0}, was=STAGE[b.bed], moved=was&&(Math.abs(was.a.x-a.x)+Math.abs(was.a.y-a.y)>2||was.a.role!==a.role), grew=was&&Math.abs(was.box.h-box.h)+Math.abs(was.box.w-box.w)>1;
    const from=was?boxAt(was,now):box; STAGE[b.bed]={a,box,from,t0:(moved||grew)&&!calm()?now:-1e9};
    if(moved&&!calm()){ const s=was.a.role===a.role?1:a.role==="centre"?.4:1.7; li.animate([{transform:`translate(${was.a.x-a.x}px,${was.a.y-a.y}px) scale(${s})`},{transform:"none"}],{duration:MOVE,easing:"cubic-bezier(.22,1,.36,1)"}); clearTimeout(li._t); li._t=setTimeout(()=>{ li.getAnimations().forEach(x=>x.finish()); drawAll(); },MOVE+60); } }
  settle();
}
// The small labels at the edge must fit whatever the width: first shorter words, then the reading's name on its own line, and only then without it.
function unfit(li){                                            // the big bed never keeps the small sizes it had at the edge
  const st=li.querySelector(".pst span"), say=li.querySelector(".psay"), name=li.querySelector(".pn"); li.querySelector(".open").style.fontSize=""; name.hidden=li.querySelector(".pa").hidden=false; name.classList.remove("low");
  if(st?.dataset.long) st.textContent=st.dataset.long; if(say.dataset.full!=null) say.textContent=say.dataset.full; const age=li.querySelector(".pa"); age.textContent=age.dataset.full||""; age.classList.remove("both");
}
function fit(li, b, w){
  const one=s=>li.querySelector(s), open=one(".open"), n=one(".pnum b"), st=one(".pst span"), say=one(".psay"), name=one(".pn"), age=one(".pa"), wide=e=>e.textContent?e.offsetWidth:0, stw=()=>st.parentElement.offsetWidth;
  st.textContent=st.dataset.long; say.textContent=say.dataset.full; age.textContent=age.dataset.full||"";
  open.style.fontSize=""; name.hidden=age.hidden=false; name.classList.remove("low"); const nw=n.classList.contains("nil")?0:n.offsetWidth+10; if(open.offsetWidth+nw>w) open.style.fontSize=Math.max(16,parseFloat(getComputedStyle(open).fontSize)*(w-nw)/open.offsetWidth-.5)+"px";
  if(stw()>w&&TINY[b.status]){ st.textContent=b.word&&b.status==="SENSOR"?"Sensor":TINY[b.status]; if(b.status==="ENDED"&&!say.textContent) say.textContent=`at hour ${b.t.at(-1)}`; }
  if(wide(say)>w) say.textContent=b.status==="NEWS2"?"":b.onset!=null?`Sepsis, hour ${b.onset}`:b.look?"Oxygen low":say.textContent;
  if(b.onset!=null&&wide(say)>w) say.textContent=`Hour ${b.onset}`;
  if(wide(age)&&wide(age)+wide(say)+10>w) age.hidden=true;
  if(wide(name)+stw()+10>w){ if(wide(say)||!age.hidden&&wide(age)||wide(name)>w) name.hidden=true; else if(phoneW()&&R.centre?.length>1) name.hidden=true; else name.classList.add("low"); }
  age.classList.toggle("both",name.hidden&&!wide(say)&&!!age.textContent&&!age.hidden); if(age.classList.contains("both")) age.textContent=`${name.textContent}, ${age.textContent.replace(/hours? ago/,"h ago")}`; if(age.classList.contains("both")&&wide(age)>w) age.textContent=age.dataset.full;      // an old value always keeps its name
}
function boxAt(s, now){ const e=ease(Math.min(1,Math.max(0,(now-s.t0)/MOVE))); if(e>=1) return s.box; const o={}; for(const k in s.box) o[k]=s.from[k]+(s.box[k]-s.from[k])*e; return o; }
function settle(){ if(calm()) drawAll(); else move(performance.now()+MOVE+30); }

const RISE = {hr:10, rr:4, spo2:2, temp:.5, sbp:10};
function reasonOf(b){                                          // the second line: how the reading got here, and which part of the line shows it
  if(b.status==="ENDED"||b.status==="WAITING") return {text:""}; const k=b.main, v=b.now[k], i=b.say.indexOf(": "), own=whole(b)?b.odd||"":i>0?b.say.slice(i+2).replace(/\.$/,""):"", plain=byAI()&&b.status==="URGENT"&&!b.named?.length;
  if(plain) return {text:own?own[0].toUpperCase()+own.slice(1)+".":"The risk is high."};                  // no reason to give, so nothing is pointed at
  if(v==null){ const q=heldAt(b.t,b.f[k],R.hour,1e9)[1], last=q==null?null:heldAt(b.t,b.f[k],R.hour,1e9); return {text:last?.[0]!=null?`The last one was ${shown(k,last[0])}.`:""}; }
  const c=climb(b.t,b.f[k],outside(v,rangeOf(b,k),PV[k].d),RISE[k]), odd=own&&own[0].toUpperCase()+own.slice(1);
  const say=c?`${c.up?"Up":"Down"} from ${shown(k,c.from)}${c.hours<=1?isSim()&&c.hours<1?" in the last hour":" an hour ago":` in ${Math.round(c.hours)} hours`}`:"";
  return {text:[odd,say].filter(Boolean).join(". ")+(odd||say?".":""), at:c?c.t0:outside(v,rangeOf(b,k),PV[k].d)?heldAt(b.t,b.f[k],R.hour,1e9)[1]:null, from:c?.from, last:!c};
}
const wordOf = b => b.status==="ENDED"?`Left at hour ${b.t.at(-1)}`:b.word||NICE[b.status]||WORD[b.status], whole = b => b.status==="NEWS2"||b.status==="SEPSIS", sayOf = b => { if(whole(b)) return b.say; const i=b.say.indexOf(": "); return i>0?b.say.slice(0,i)+".":b.say; };
const markOf = b => `<svg viewBox="0 0 24 24" aria-hidden="true">${SHAPE[b.status]}</svg><span>${wordOf(b)}</span>`;
function paintRows(first){
  const box=$("#rows"), j=R.cur, focus=document.activeElement?.dataset?.key; if(!j) return;
  for(const e of [...box.children]) if(!j.beds.some(b=>b.bed===e.dataset.bed)){ e.remove(); delete STAGE[e.dataset.bed]; }
  j.beds.forEach(b=>{ if(!rowOf(b.bed)) box.append(makeBed(b)); }); if(R.pick&&!j.beds.some(b=>b.bed===R.pick)) R.pick=null;
  const auto=centreOf(j.beds,2), c=R.centre=R.pick?[R.pick]:auto, seq=[...c,...j.beds.map(b=>b.bed).filter(b=>!c.includes(b)).sort()];
  if(seq.some((b,i)=>box.children[i].dataset.bed!==b)){ seq.forEach(b=>box.append(rowOf(b))); if(focus) document.querySelector(`#rows [data-key="${CSS.escape(focus)}"]`)?.focus({preventScroll:true}); }      // the reading order follows the screen
  const h=$("#nowHead"), head=headOf(j.beds).replace(/Bed (\d)/g,"Bed\u00a0$1"); if(h.textContent!==head) h.textContent=head; h.classList.toggle("top",!!c.length);
  const over=j.beds.filter(b=>b.status==="ENDED").length; $("#skip").hidden=!(over>3&&over<j.beds.length); $("#backTop").hidden=!R.pick||auto.length===1&&auto[0]===R.pick; $("#backTop").textContent=auto.length?"Back to most urgent":"Back to everyone";
  const fresh=[];
  for(const b of j.beds){ const li=rowOf(b.bed), mid=c.includes(b.bed), v=b.now[b.main], m=PV[b.main], was=R.seen[b.bed], st=li.querySelector(".pst"), rng=rangeOf(b,b.main), q=reasonOf(b), gone=b.status==="ENDED";
    li.className=`prow ${b.status}${mid?" centre":" edge"}${R.open?" opened":""}${b.look?" look":""}`; const word=wordOf(b), tag=li.dataset.word;
    if(tag!==b.status+word){ li.dataset.word=b.status+word; st.innerHTML=markOf(b); }
    if(was&&was!==b.status&&worse(was,b.status)){ if(b.status==="URGENT"||b.status==="SEPSIS") fresh.push(b); if(b.status!=="SENSOR"&&!calm()) st.animate([{filter:"none",transform:"none"},{transform:"scale(1.16)",offset:.4},{transform:"none"}],{duration:400,easing:"ease-in-out"}); } R.seen[b.bed]=b.status;
    const sy=li.querySelector(".psay"); sy.textContent=mid?sayOf(b):b.status==="NEWS2"?/NEWS2 is/.test(b.say)?`NEWS2 is ${b.score}`:"One reading scores 3":b.onset!=null?`Sepsis hour ${b.onset}, ${/missed/.test(b.say)?"missed":"alerted"}`:b.status==="SENSOR"?`No ${m.name.toLowerCase()}`:b.look?b.say:"";
    sy.dataset.full=sy.textContent; li.querySelector(".pst span").dataset.long=word; li.querySelector(".preason").textContent=q.text; R.at[b.bed]=q.at==null?null:q.last?R.hour-q.at:q.at;
    const n=li.querySelector(".pnum b"); if(n.dataset.k!==b.main){ n.dataset.k=b.main; n._v=undefined; n.textContent=""; } num(n,v,m.d,"",first); li.style.setProperty("--c",m.c); n.dataset.len=v==null?"":String(v.toFixed(m.d)).length;
    const age=v==null?"":gone?b.age_h[b.main]?`at hour ${b.t.at(-1)-b.age_h[b.main]}`:"":ago(b.age_h[b.main]); li.querySelector(".pn").textContent=v==null?m.name:mid?"":b.main==="sbp"?"Pressure":m.name; li.querySelector(".pu").textContent=v==null||!mid?"":b.main==="sbp"&&phoneW()?"mmHg pressure":UNIT[b.main]; li.querySelector(".pa").textContent=li.querySelector(".pa").dataset.full=age;
    li.querySelector(".pr").textContent=!mid||!rng?"":`${isSim()?"Normal":"Usual"}: ${rng.map(x=>+x.toFixed(m.d)).join(" to ")}`;
    li.querySelector(".open").setAttribute("aria-label",`${b.bed}. ${word}. ${b.say}${mid?" Open the full chart.":" Bring to the centre."}`); const mb=li.querySelector(".moreBtn"); mb.textContent=R.open?"Hide the other readings":"Other readings and why"; mb.setAttribute("aria-expanded",!!R.open);
    li.querySelectorAll(".pmore dl>div").forEach(e=>{ const k=e.dataset.k, x=b.now[k], s=e.querySelector("b"); num(s,x,PV[k].d,PV[k].u,first); s.classList.toggle("out",isOut(b,k)); e.hidden=k===b.main; e.querySelector(".ag").textContent=isSim()?"":x==null?(b.age_h[k]==null?"none yet":"last "+ago(b.age_h[k])):ago(b.age_h[k]); });
    li.querySelector(".pwhy").textContent=[b.age==null?"":`${personOf(b)}.`,b.onset!=null&&b.status!=="SEPSIS"?`Sepsis began at hour ${b.onset}.`:"",b.why].filter(Boolean).join(" "); }
  tellWard(fresh,c,first); layout();
}
// A newly urgent patient is always announced: read out for screen readers, and as a red line across the top while they are not in the centre.
function tellWard(fresh, centre, first){
  const away=R.cur.beds.filter(b=>b.status==="URGENT"&&!centre.includes(b.bed)), bar=$("#wtell"); bar.hidden=!away.length;
  if(away.length){ const b=away[0], i=b.say.indexOf(": "); $("#wtell span").textContent=away.length>1?`${away.map(x=>x.bed).join(" and ")} need help now.`:`${b.bed} needs help now${i>0?": "+b.say.slice(i+2):"."}`; $("#wshow").textContent=`Show ${b.bed}`; $("#wshow").dataset.bed=b.bed; if(fresh.some(x=>x.bed===b.bed)) flash(bar); }
  if(!fresh.length||first) return; const text=fresh.map(b=>b.status==="SEPSIS"?`${b.bed}: ${b.say}`:`${b.bed} needs help now.`).join(" "); $("#announce").textContent=text; if(!fresh.some(b=>b.status==="URGENT")) return; if(SET.sound) beep("ALERT"); if(SET.speak) say(text);
}
const personOf = b => `${b.sex?"Man":"Woman"}, ${b.age>=90?"90 or over":Math.round(b.age)}`;
function drawAll(){
  if(!R.cur) return; if(tabNow()==="ward"&&S.wardView!=="real"){ const cv=$("#stageCv"), w=cv.clientWidth, h=cv.clientHeight; if(!w) return; const dpr=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d"), a=Math.round(w*dpr), b=Math.round(h*dpr); if(cv.width!==a||cv.height!==b){ cv.width=a; cv.height=b; }
    g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h); const now=performance.now(); R.cur.beds.forEach(x=>drawBed(g,x,now)); }
  else if(pastTab(tabNow())) drawPast(); else if(tabNow()==="care") drawCare(); else paintCarry(tabNow());
}
const longer = bed => { const a=R.cur.beds.find(b=>b.bed===bed), o=R.old?.beds.find(b=>b.bed===bed); return o&&R.p<1&&o.t.at(-1)>a.t.at(-1)?o:a; };      // going back in time, the line shortens instead of vanishing
function scaleOf(k, b, t0, t1){ let {lo,hi}=PV[k]; b.t.forEach((t,i)=>{ const v=b.f[k][i]; if(v!=null&&t>=t0-1&&t<=t1+1){ lo=Math.min(lo,v); hi=Math.max(hi,v); } }); return [lo,hi]; }
// Up close the scale follows this patient's own line and always includes the usual range, so a change is easy to see.
function closeScale(k, b, t0, t1){ const r=rangeOf(b,k)||[PV[k].lo,PV[k].hi]; let lo=r[0], hi=Math.min(r[1],PV[k].hi); b.t.forEach((t,i)=>{ const v=b.f[k][i]; if(v!=null&&t>=t0-1&&t<=t1+1){ lo=Math.min(lo,v); hi=Math.max(hi,v); } }); const m=(hi-lo)*.12||1; return [lo-m,hi+m]; }
function line(g, b, k, X, Y, T, {lw=2, r=2.5, big=5, alpha=1, hollow=false, c=PV[k].c}={}){
  const parts=pieces(b.t,b.f[k]), end=tip(parts,T); g.save(); g.globalAlpha=alpha; g.strokeStyle=g.fillStyle=c; g.lineJoin=g.lineCap="round"; g.beginPath();
  for(const p of parts){ let on=false; for(let i=0;i<p.length;i++){ const [t,v]=p[i]; if(t>T){ if(on&&end&&end[0]===T) g.lineTo(X(T),Y(end[1])); break; } g[on?"lineTo":"moveTo"](X(t),Y(v)); on=true; } }
  if(hollow){ g.lineWidth=lw+14; g.globalAlpha=alpha*.1; g.stroke(); g.globalAlpha=alpha; } g.lineWidth=lw; g.stroke();
  g.beginPath(); if(r) for(const p of parts) for(const [t,v] of p) if(t<=T){ g.moveTo(X(t)+r,Y(v)); g.arc(X(t),Y(v),r,0,7); } if(hollow){ g.fillStyle="#000"; g.fill(); g.lineWidth=Math.max(1.5,lw*.4); g.stroke(); g.fillStyle=c; } else g.fill();
  if(end&&big){ g.beginPath(); g.arc(X(end[0]),Y(end[1]),big,0,7); g.fill(); if(hollow){ g.fillStyle="#fff"; g.beginPath(); g.arc(X(end[0]),Y(end[1]),big*.42,0,7); g.fill(); } } g.restore(); return end;
}
// The shaded range: one band for everyone (NEWS2), or this patient's own normal as it was learned.
function band(g, b, k, X, Y, x0, x1, y0, y1, lo, hi){
  if(!b.bands){ const u=R.cur.usual[k], a=Math.max(y0,Y(Math.min(hi,u[1]))), z=Math.min(y1,Y(Math.max(lo,u[0]))); return z>a&&g.fillRect(x0,a,x1-x0,z-a); }
  const n=b.bands[k], idx=n.map((r,i)=>r?i:-1).filter(i=>i>=0); g.beginPath(); idx.forEach((i,q)=>g[q?"lineTo":"moveTo"](X(b.t[i]),Y(n[i][1]))); for(const i of idx.reverse()) g.lineTo(X(b.t[i]),Y(n[i][0])); g.fill();
}
let LAND=null;                                                // the home page's line is on its way into Bed 4: show its heart rate until it lands
function landed(){ if(!LAND) return; const v=R.view[LAND]; LAND=null; if(!v||!R.cur) return; v.was=v.main==="hr"?null:"hr"; const t0=performance.now(); R.p=0; R.glide={from:R.T,to:R.hour,t0,dur:MOVE}; move(t0+MOVE); setTimeout(()=>{ R.p=1; drawAll(); },MOVE+60); }
function drawBed(g, b, now){
  const st=STAGE[b.bed]; if(!st||st.box.h<14) return; const B=boxAt(st,now), k0=B.big, d=longer(b.bed), T=Math.min(R.T,d.t.at(-1)), seen=k0>.5&&T>=R.T-.01?heldAt(d.t,d.f[b.main],T,1e9)[1]:0, span=Math.max(4,Math.min(seen>SPAN-2?seen+4:SPAN,T-1)), t0=T-span, pad=8+(phoneW()?8:16)*k0, foot=(phoneW()?0:24)*k0, x0=B.x, x1=B.x+B.w, y0=B.y, y1=B.y+B.h-foot, v=R.view[b.bed], small=phoneW(), left=3+((x0<4?(small?22:PADX+8):10)-3)*k0, X=t=>x0+left+(t-t0)/span*(B.w-left-pad), loud=!!LOUD[b.status];
  const one=(k,alpha)=>{ if(alpha<=0) return; const A=scaleOf(k,d,t0,T), C=closeScale(k,d,t0,T), want=[A[0]+(C[0]-A[0])*k0,A[1]+(C[1]-A[1])*k0], s=v.sc?.k===k?v.sc:v.sc={k,at:want,t:now};
    const q=calm()?1:Math.min(1,(now-s.t)/140); s.t=now; s.at=s.at.map((x,i)=>Math.abs(want[i]-x)<.02?want[i]:x+(want[i]-x)*q); const [lo,hi]=R.p<1||now-st.t0<MOVE?s.at:s.at=want, Y=x=>y1-pad-(x-lo)/(hi-lo)*(y1-y0-2*pad);
    g.save(); g.beginPath(); g.rect(x0,y0-2,B.w,y1-y0+4); g.clip(); const cut=()=>{ g.beginPath(); g.rect(x0+(left-12)*k0,y0-2,B.w,y1-y0+4); g.clip(); }; g.globalAlpha=alpha; g.fillStyle=k0>.5?"#2c2c2c":"#222"; band(g,d,k,X,Y,x0,x1,y0,y1,lo,hi); g.globalAlpha=1; cut();
    if(R.fly!==b.bed&&S.growBed!==b.bed&&LAND!==b.bed){ const lw=(loud?5:3)*(1-k0)+(small?6:9)*k0, sim=isSim(); line(g,d,k,X,Y,T,{lw:sim?lw*(1-.45*k0):lw,r:sim?0:(loud?3.5:2.5)*(1-k0)+(small?5:7.5)*k0,big:(loud?7:5)*(1-k0)+(small?11:16)*k0,alpha:alpha*(b.status==="ENDED"?.55:1),hollow:k0>.6}); }
    if(b.onset!=null&&b.onset>=t0){ g.strokeStyle="#fff"; g.lineWidth=1.5; g.setLineDash([4,4]); g.beginPath(); g.moveTo(X(b.onset),y0); g.lineTo(X(b.onset),y1); g.stroke(); g.setLineDash([]); } g.restore();
    if(alpha===1||k===v.main||LAND) v.map={X,Y:isSim()?{[SIMKEY[k]]:Y}:Y,t0,T,t1:T,k,main:SIMKEY[k],L:x0,y0,y1}; };
  if(LAND===b.bed) one("hr",1); else if(v.was&&R.p<1) { const s=v.sc; one(v.was,1-R.p); v.sc=null; one(v.main,R.p); } else one(v.main,1);
  if(k0<1||CHARTING()) return; const m=v.map, F=FONT(16); g.font=F; g.fillStyle="#d0d0d0";
  if(foot){ const y=y1+20, n="Now", nx=x1-pad-14, items=[]; g.textBaseline="alphabetic"; if(!d.t||T>=R.T-.01){ g.fillText(n,Math.min(nx,x1-34),y); items.push([nx-8,x1]); }
    if(b.onset!=null&&b.onset>=t0){ const s="Sepsis began", w=g.measureText(s).width; let x=Math.max(x0+4,X(b.onset)-w/2); if(items.length) x=Math.min(x,items[0][0]-w-6); g.fillStyle="#fff"; g.fillText(s,x,y); items.push([x-10,x+w+10]); g.fillStyle="#d0d0d0"; }
    const s=`${Math.round(span)} hours ago`, w=g.measureText(s).width, sx=x0<4?x0+PADX:x0; if(!items.some(([a])=>a<sx+w)) g.fillText(s,sx,y); }
  if(b.now[b.main]==null&&R.p>=1&&!isSim()){ const e=tip(pieces(d.t,d.f[v.main]),T), s=e&&`Hour ${e[0]}`; if(e&&X(e[0])+24+g.measureText(s).width<x1){ g.fillStyle="#fff"; g.textBaseline="middle"; g.fillText(s,X(e[0])+24,m.Y(e[1])); g.textBaseline="alphabetic"; } }      // the last reading says when it was
  // the reason points at the exact stretch of line it is about: along the clear strip above the line, then straight down
  const li=rowOf(b.bed), e=li.querySelector(".preason"), at=R.at[b.bed]; R.ptr=null; if(at==null||!e.textContent||R.p<1||at<t0) return; const val=tip(pieces(d.t,d.f[v.main]),at); if(!val||val[0]!==at) return;
  const tx=X(at), ty=(isSim()?m.Y[m.main]:m.Y)(val[1])-(small?7:11);
  if(pointTo(g,e,$("#stage"),tx,ty)) R.ptr={bed:b.bed,t:at,v:val[1],x:tx,y:ty};
}
// From the end of a sentence (or from under it) straight to one point: along the clear strip beside the text, then down.
function pointTo(g, e, box, tx, ty){
  const rg=document.createRange(); rg.selectNodeContents(e); const z=+SET.zoom||1, rr=[...rg.getClientRects()].at(-1), s0=box.getBoundingClientRect(); if(!rr) return false;
  const ex=(rr.right-s0.left)/z+10, ey=(rr.top+rr.height/2-s0.top)/z, below=(rr.bottom-s0.top)/z+4; if(ty<below+4) return false; g.strokeStyle="#fff"; g.lineWidth=1.5; g.beginPath();
  if(tx>ex+6){ g.moveTo(ex,ey); g.lineTo(tx,ey); } else g.moveTo(tx,below); g.lineTo(tx,ty); g.stroke(); g.fillStyle="#fff"; g.beginPath(); g.arc(tx,ty,4,0,7); g.fill(); return true;
}
// Where a bed's line is now, for the flights to and from the full chart and the home page.
const wardLine = bed => { const m=R.view[bed]?.map; return m&&{el:$("#stageCv"), _map:m}; };

/* ---------------- one patient's full chart: every vital sign over one time scale, with one "now" line through them all.
   The reading that matters most is on top and taller; when that changes, the lanes glide to their new places. */
let LANE = [...PKEYS,"score"]; const NAMEH = 26, ODD = {score:{name:"NEWS2 score",c:"#f5f5f5"}, risk:{name:"Prodrome risk",c:"#f5f5f5"}}, NEWS_LIMIT = () => byAI()?5:7;      // 5 or more is the usual rule Prodrome was compared with
const oddV = (b, k) => k==="score"?b.scores:b.risks.map(x=>x==null?null:x*100), oddT = (k, v) => k==="score"?String(v):v.toFixed(1)+"%";
function laneGoal(b){
  const p=phoneW(), top=$("#pastHead").offsetHeight+(p?4:0), foot=34, main=R.view[b.bed]?.main||b.main, h=$("#pastCv").clientHeight, rest=LANE.filter(k=>k!==main), out={}; let y=top;
  const mh=p?150:Math.max(108,(h-top-foot)*.29), rh=(h-top-foot-mh)/rest.length; for(const k of [main,...rest]){ const q=k===main?mh:rh; out[k]=[y,y+q]; y+=q; } return out;
}
function pastMap(){
  const cv=$("#pastCv"), w=cv.clientWidth, h=cv.clientHeight, b=longer(R.bed), T=Math.min(R.T,b.t.at(-1)), p=phoneW(), pad=p?16:parseFloat(getComputedStyle($("#pastHead")).paddingLeft), side=p?0:$("#pastAside").offsetWidth+pad, W=w-side-pad-(p?16:22);
  const first=b.t[0], end=Math.max(first+4,R.T), X=t=>pad+(t-first)/(end-first)*W, main=R.view[R.bed].main, goal=laneGoal(b), key=main+w+"/"+h+"/"+goal[main][0], now=performance.now(), L=R.lanes&&R.lanes.bed===R.bed?R.lanes:null, lanes={};
  if(!L) R.lanes={bed:R.bed,key,main,goal,from:goal,t0:-1e9}; else if(L.key!==key) R.lanes={bed:R.bed,key,main,goal,from:L.main!==main&&!calm()&&!R.fly?laneNow(L,now):goal,t0:L.main!==main?now:-1e9};
  const at=laneNow(R.lanes,now);
  for(const k of LANE){ const [y0,y1]=at[k], top=y0+(p?NAMEH+4:8), bot=y1-6, [lo,hi]=k==="score"?[0,Math.max(12,...b.scores)]:k==="risk"?[0,Math.max(b.level*200,...oddV(b,"risk"))]:k===main?closeScale(k,b,0,T):scaleOf(k,b,0,T); lanes[k]={top,bot,mid:(y0+y1)/2,y0,y1,Y:v=>bot-3-(v-lo)/(hi-lo)*(bot-top-6),lo,hi}; }
  return {cv,w,h,b,T,end,first,W,X,lanes,side,L:pad,foot:34,main,moving:now-R.lanes.t0<MOVE};
}
function laneNow(L, now){ const e=ease(Math.min(1,Math.max(0,(now-L.t0)/MOVE))), o={}; for(const k of LANE) o[k]=L.goal[k].map((v,i)=>L.from[k][i]+(v-L.from[k][i])*e); return o; }
const wideFont = px => `800 ${px}px "Archivo", "Arial Black", Arial, sans-serif`;
function drawPast(others=1){
  if(!R.bed) return; const p=phoneW(), cv0=$("#pastCv"), head=$("#pastHead").offsetHeight, z=+SET.zoom||1, need=p?head+34+150+(LANE.length-1)*82:Math.max(innerHeight/z-$("header").offsetHeight-68,head+34+112+(LANE.length-1)*52); if(cv0.clientHeight!==Math.round(need)) cv0.style.height=Math.round(need)+"px";
  const m=pastMap(), {cv,w,h,b,T,X,lanes,side,foot,W,L,main,first}=m; if(!w) return; const dpr=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d"), cw=Math.round(w*dpr), ch=Math.round(h*dpr); if(cv.width!==cw||cv.height!==ch){ cv.width=cw; cv.height=ch; } g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const hv=R.hover==null?null:Math.max(first,Math.min(Math.floor(T),R.hover)), at=hv??Math.floor(T), i=b.t.indexOf(at), end=Math.max(...LANE.map(k=>lanes[k].y1)); R.map=m; g.textBaseline="alphabetic";
  LANE.forEach(k=>{ const l=lanes[k], big=k===main, c=(PV[k]||ODD[k]).c;
    if(k==="risk"){ const y=l.Y(b.level*100), v=oddV(b,k); g.strokeStyle="#8a8a8a"; g.lineWidth=1; g.setLineDash([4,4]); g.beginPath(); g.moveTo(L,y); g.lineTo(X(m.end),y); g.stroke(); g.setLineDash([]); g.globalAlpha=others; g.lineWidth=2.5; g.lineJoin="round";
      for(const hot of [false,true]){ g.strokeStyle=hot?"#ff6a5e":c; g.save(); g.beginPath(); g.rect(L-4,hot?l.top-4:y,X(m.end)-L+8,hot?y-l.top+4:l.bot-y+4); g.clip(); g.beginPath(); let on=false; b.t.forEach((t,q)=>{ if(t>T||v[q]==null){ on=false; return; } g[on?"lineTo":"moveTo"](X(t),l.Y(v[q])); on=true; }); g.stroke(); g.restore(); } g.globalAlpha=1; }
    else if(k!=="score"){ const u=R.cur.usual[k], a=l.Y(Math.min(l.hi,u[1])), q=l.Y(Math.max(l.lo,u[0])); g.fillStyle="#1f1f1f"; g.fillRect(p?0:L,a,p?w:X(m.end)-L,q-a);
      if(!(R.fly===R.bed&&big)) line(g,b,k,X,l.Y,T,{lw:big?p?5:7:2.5,r:big?p?4:5.5:2.5,big:big?p?9:12:5,alpha:(R.fly===R.bed?others:1)*(b.status==="ENDED"?.7:1),hollow:big}); }
    else { g.strokeStyle="#8a8a8a"; g.lineWidth=1; g.setLineDash([4,4]); g.beginPath(); g.moveTo(L,l.Y(NEWS_LIMIT())); g.lineTo(X(m.end),l.Y(NEWS_LIMIT())); g.stroke(); g.setLineDash([]); g.globalAlpha=others; b.t.forEach((t,q)=>{ if(t<=T){ const x=X(t), y=l.Y(b.scores[q]), bw=Math.min(14,Math.max(3,W/(m.end-first)*.55)); g.fillStyle=b.scores[q]>=NEWS_LIMIT()?"#ff6a5e":c; g.fillRect(Math.max(L,Math.min(x-bw/2,X(m.end)-bw)),y,bw,l.bot-3-y); } }); g.globalAlpha=1; } });
  // one line for now, and one for the moment being pointed at
  const nx=X(T), tag=(x,s,on)=>{ g.font=`${on?"600 ":""}16px "IBM Plex Sans", Arial, sans-serif`; const sw=g.measureText(s).width, tx=Math.max(L,Math.min(x-sw/2,p?w-16-sw:X(m.end)+14-sw)); return [tx,sw]; };
  g.strokeStyle="#fff"; g.lineWidth=hv==null||hv===Math.floor(T)?2:1; g.beginPath(); const over=lanes[main].top-4; if(p) for(const l of Object.values(lanes)){ g.moveTo(nx,l.top-2); g.lineTo(nx,l.bot+2); } else { g.moveTo(nx,over); g.lineTo(nx,end); } g.stroke();
  if(b.onset!=null&&b.onset<=T){ const x=X(b.onset); g.lineWidth=2; g.setLineDash([6,5]); g.beginPath(); for(const l of Object.values(lanes)){ g.moveTo(x,l.top-2); g.lineTo(x,l.bot+2); } g.stroke(); g.setLineDash([]); }
  const same=hv==null||hv===Math.floor(T); if(!same){ const x=X(hv); g.lineWidth=2; g.beginPath(); for(const l of Object.values(lanes)){ g.moveTo(x,l.top-2); g.lineTo(x,l.bot+2); } g.stroke(); for(const k of PKEYS){ const v=b.f[k][i]; if(v==null) continue; g.fillStyle="#000"; g.strokeStyle=PV[k].c; g.lineWidth=2.5; g.beginPath(); g.arc(x,lanes[k].Y(v),6,0,7); g.fill(); g.stroke(); } g.strokeStyle="#fff"; }
  // the time scale under everything: labels only where they fit
  const ty=end+24, busy=[], put=(x,s,on)=>{ const [tx,sw]=tag(x,s,on); if(busy.some(([a,c])=>tx<c+12&&tx+sw>a-12)) return; busy.push([tx,tx+sw]); g.fillStyle=on?"#fff":"#d0d0d0"; g.fillText(s,tx,ty); };
  if(!same) put(X(hv),`Hour ${hv}`,true); put(nx,b.status==="ENDED"?`Left, hour ${Math.floor(T)}`:"Now",true); if(b.onset!=null&&b.onset<=T) put(X(b.onset),"Sepsis began",true); put(X(first),`Hour ${first}`); const span=m.end-first, st=span>48?12:span>20?6:span>9?3:1; for(let t=Math.ceil(first/st)*st;t<=T;t+=st) put(X(t),String(t));
  LANE.forEach(k=>{ const l=lanes[k], big=k===main, odd=ODD[k], c=(PV[k]||odd).c, [v,old]=odd?[oddV(b,k)[i],0]:heldAt(b.t,b.f[k],at,R.cur.hold[k]), u=R.cur.usual[k], name=(PV[k]||odd).name, lim=k==="score"?`urgent from ${NEWS_LIMIT()}`:k==="risk"?`alerts from ${(b.level*100).toFixed(1)}%`:"", txt=v==null?odd?b.status==="SEPSIS"?"none":"none yet":"no reading":odd?oddT(k,v):shown(k,v), age=old?v==null?"last "+ago(old):ago(old):"";
    g.fillStyle=c; if(p){ const y=l.y0+20; g.font=FONT(16); g.fillText(name+(v==null&&old?", "+age:old?", "+age:big?`, usual ${u[0]} to ${u[1]}`:lim?", "+lim:""),16,y); g.textAlign="right"; g.font=`600 ${v==null?16:big?26:20}px "IBM Plex Sans", Arial, sans-serif`; g.fillText(txt,w-16,y+1); g.textAlign="left"; return; }
    const x=w-side+2, half=(l.y1-l.y0)/2; if(big&&v!=null){ const px=Math.min(92,(l.y1-l.y0)*.62); g.save(); g.font=wideFont(px); if("fontStretch" in g) g.fontStretch="expanded"; if("letterSpacing" in g) g.letterSpacing="-3px"; g.fillText(txt,x-3,l.mid+px*.2); g.restore(); g.fillStyle=c; g.font=FONT(16); g.fillText(`${name}. ${age?age[0].toUpperCase()+age.slice(1):`Usual: ${u[0]} to ${u[1]}`}`,x,l.mid+px*.2+24); }
    else { g.font=v==null?`600 18px "IBM Plex Sans", Arial, sans-serif`:`600 30px "IBM Plex Sans", Arial, sans-serif`; const note=age||lim, y=l.mid+(note&&half>24?0:10); g.fillText(txt,x,y); const tw=g.measureText(txt).width; g.font=FONT(16); g.fillText(name,x+Math.max(76,tw+14),y-1); if(note){ g.fillStyle="#d0d0d0"; g.fillText(note,x,y+21); } } });
  // the reason points at the reading it is about
  const spot=R.at[R.bed], val=spot==null||R.fly||others<1?null:tip(pieces(b.t,b.f[main]),spot); R.ptr2=null; if(same&&val&&val[0]===spot&&!m.moving&&R.p===1&&!(p&&X(spot)>w-110)&&pointTo(g,$("#pastReason"),cv,X(spot),lanes[main].Y(val[1])-(p?7:10))) R.ptr2={t:spot,v:val[1]};
  $("#pastAt").textContent=same?"":`Showing hour ${hv}`; if(m.moving&&!R.laneRaf) R.laneRaf=requestAnimationFrame(()=>{ R.laneRaf=0; drawPast(); });
}
function paintPast(){
  const b=R.cur.beds.find(x=>x.bed===R.bed); if(!b) return; $("#pastName").textContent=b.bed; const h=markOf(b), tg=$("#pastTag"); if(tg.dataset.h!==h){ tg.dataset.h=h; tg.innerHTML=h; } $("#pastBody").className=b.status;
  $("#pastSay").textContent=sayOf(b); $("#pastReason").textContent=reasonOf(b).text; $("#pastWho").textContent=personOf(b); $("#pastWhy").textContent=b.why.replace(/ Not counted, no recent reading: [^.]*\.$/,"");      // the lanes already say "no reading"
  $("#pastOnset").textContent=b.onset!=null?`Sepsis began at hour ${b.onset}.`:"";
  $("#pastCv").setAttribute("aria-label",`${b.bed} at hour ${R.hour}. `+PKEYS.map(k=>`${PV[k].name} ${shown(k,b.now[k])}`).join(", ")+`. NEWS2 ${b.score}.`+(b.risk==null?"":` Prodrome risk ${oddT("risk",b.risk*100)}, alerts from ${(b.level*100).toFixed(1)}%.`));
}
// The row's line leaves the board and becomes its lane in the chart; going back plays it the other way. The numbers are already in place.
function fly(bed, a, b, done){
  const cv=document.createElement("canvas"); cv.id="grow"; cv.setAttribute("aria-hidden","true"); document.querySelector("#grow")?.remove(); document.body.append(cv); const dpr=Math.min(2,devicePixelRatio||1), w=cv.clientWidth, h=cv.clientHeight, g=cv.getContext("2d"); cv.width=w*dpr; cv.height=h*dpr;
  const t0=performance.now(), d=R.cur.beds.find(x=>x.bed===bed); let over=false; const end=()=>{ if(over) return; over=true; R.fly=null; cv.remove(); done(); };
  const f=now=>{ if(over) return; const p=Math.min(1,Math.max(0,(now-t0)/320)), e=ease(p), m=(x,y)=>x+(y-x)*e; if(p>=1) return end(); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
    const lo=m(a.t0,b.t0), cut={...d,t:d.t.filter(t=>t>=lo-.01),f:{[a.k]:d.f[a.k].filter((_,i)=>d.t[i]>=lo-.01)}}; line(g,cut,a.k,t=>m(a.x(t),b.x(t)),v=>m(a.y(v),b.y(v)),Math.min(R.hour,d.t.at(-1)),{lw:m(a.lw,b.lw),r:isSim()?0:m(a.lw,b.lw)*.8,big:m(a.lw,b.lw)*1.5+2}); if(pastTab(tabNow())) drawPast(e); requestAnimationFrame(f); };
  requestAnimationFrame(f); setTimeout(end,600);
}
function rowSpot(bed){ const q=wardLine(bed), m=q?._map; if(!m||!q.el.clientWidth) return null; const r=place(q.el), Y=m.Y[m.main]||m.Y; return {k:m.k,t0:m.t0,lw:STAGE[bed]?.box.big?isSim()?5:8:3,x:t=>r.x+m.X(t),y:v=>r.y+Y(v)}; }
function chartSpot(k){ const m=pastMap(); if(!m.w) return null; const r=place(m.cv); return {k,t0:0,lw:k===m.main?6:2.5,x:t=>r.x+m.X(t),y:v=>r.y+m.lanes[k].Y(v)}; }
// One small line of the chosen patient: across the Care page, and beside the menu on Evidence and Settings.
function strip(cv, b, mini){
  const w=cv.clientWidth, h=cv.clientHeight, dpr=Math.min(2,devicePixelRatio||1); if(!w||!b?.t.length) return cv._map=null; const g=cv.getContext("2d"), W=Math.round(w*dpr), H=Math.round(h*dpr); if(cv.width!==W||cv.height!==H){ cv.width=W; cv.height=H; } g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const k=b.main, T=Math.min(R.T,b.t.at(-1)), span=Math.max(4,Math.min(SPAN,T-b.t[0])), t0=T-span, side=mini?0:phoneW()?0:300, pad=mini?6:phoneW()?16:24, X=t=>(mini?pad:0)+(t-t0)/span*(w-side-pad*(mini?2:1)), [lo,hi]=closeScale(k,b,t0,T), top=mini?5:phoneW()?34:16, Y=v=>h-(mini?5:14)-(v-lo)/(hi-lo)*(h-top-(mini?5:14)), lw=mini?2:phoneW()?4:5;
  g.fillStyle="#1f1f1f"; if(!mini) band(g,b,k,X,Y,0,X(T),0,h,lo,hi); if(R.fly!==b.bed) line(g,b,k,X,Y,T,{lw,r:mini||isSim()?0:4,big:mini?4:9,hollow:!mini,c:mini&&!darkNow()?DAY[k]:PV[k].c}); cv._map={k,t0,X,Y,lw,cv};
  if(!mini){ const v=b.now[k], txt=v==null?"no reading":shown(k,v); g.fillStyle=PV[k].c; if(phoneW()){ g.font=FONT(16); g.fillText(`${PV[k].name} ${txt}`,16,18); } else { const x=w-side+18; g.save(); g.font=v==null?FONT(20):wideFont(60); if("fontStretch" in g) g.fontStretch="expanded"; if("letterSpacing" in g&&v!=null) g.letterSpacing="-2px"; g.fillText(txt,x,h/2+16); g.restore(); g.fillStyle=PV[k].c; g.font=FONT(16); g.fillText(PV[k].name,x+2,h/2+42); } }
  return cv._map;
}
const DAY = {hr:"#0f7a35", rr:"#7a6500", spo2:"#0b6f86", temp:"#b02a68", sbp:"#111412"}, darkNow = () => getComputedStyle(document.documentElement).colorScheme.includes("dark");      // readable on the light pages
const boardBed = () => R.cur?.beds.find(b=>b.bed===(isSim()?S.name:R.bed));                 // the open patient, if they are on the board
function chosen(){ const a=R.cur.beds.map(b=>b.bed); return R.pick||(a.includes(R.bed)&&R.centre.includes(R.bed)?R.bed:null)||R.centre[0]||(a.includes(R.bed)?R.bed:a[0]); }
function drawCare(){ const b=S.wardView==="real"?null:boardBed(), cv=$("#careCv"); cv.hidden=!b; if(b) strip(cv,b); }
function showCare(){ if(!R.cur.beds.some(b=>b.bed===R.bed)) R.bed=chosen(); $("#noCare").hidden=true; $("#careBody").hidden=false; renderCare(); renderScores(); }
function paintCarry(tab){ const b=["evidence","settings"].includes(tab)&&S.wardView!=="real"?boardBed():null, e=$("#carry"); e.hidden=!b; if(!b) return; e.querySelector("span").textContent=b.bed; e.title=`Back to ${b.bed}`; e.setAttribute("aria-label",`Back to ${b.bed}`); strip(e.querySelector("canvas"),b,true); }
$("#carry").onclick=()=>go("patient");
// Where the chosen patient's line is on each page, so it can travel from one page to the next.
function spot(tab, bed){
  const from=cv=>{ const m=cv._map, r=place(cv); return m&&cv.clientWidth?{...m,x:t=>r.x+m.X(t),y:v=>r.y+m.Y(v)}:null; }, b=R.cur?.beds.find(x=>x.bed===bed); if(!b||S.wardView==="real") return null;
  if(tab==="ward") return rowSpot(bed); if(tab==="care") return from($("#careCv")); if(tab!=="patient") return from($("#carry canvas")); if(!isSim()) return chartSpot(b.main);
  const cv=$("#monCv"), Y=MON?.Y[SIMKEY[b.main]], m=MON, r=place(cv); return cv.clientWidth&&Y&&S.name===bed?{k:b.main,t0:b.t[0],lw:3,x:t=>r.x+m.X(t),y:v=>r.y+Y(v)}:null;
}
function travel(change, to, bed){
  bed=bed||(isSim()?S.name:R.bed); const from=tabNow(), a=!calm()&&R.cur&&spot(from,bed); if(a) R.fly=bed; change(); if(!calm()&&tabNow()!==from) $("#"+tabNow())?.animate([{opacity:.3},{opacity:1}],{duration:200,easing:"ease-out"});
  const b=a&&spot(tabNow(),bed), again=()=>{ R.fly=null; const t=tabNow(); if(t==="ward") drawAll(); else if(pastTab(t)) drawPast(); else if(t==="care") drawCare(); else paintCarry(t); };
  if(b&&a.k===b.k) fly(bed,a,b,again); else if(a) again();
}
function openPast(bed){ const from=tabNow(); if(from!=="ward"){ R.bed=bed; return travel(()=>showTab("patient"),"patient",bed); }
  const a=!calm()&&R.p!==0?rowSpot(bed):null; R.top=scrollY; R.bed=bed; R.hover=null; if(a) R.fly=bed; showTab("patient"); const b=a&&chartSpot(a.k);
  if(b) fly(bed,a,b,()=>drawPast()); else { R.fly=null; drawPast(); } $("#pastBack").focus({preventScroll:true});
}
function backToWard(){
  const bed=R.bed, k=R.view[bed]?.main, a=!calm()&&k?chartSpot(k):null; if(a) R.fly=bed; showTab("ward"); scrollTo(0,R.top||0); const b=a&&rowSpot(bed);
  const done=()=>{ R.fly=null; drawAll(); }; if(b) fly(bed,a,{...b},done); else done(); document.querySelector(`#rows [data-key="past-${bed}"]`)?.focus({preventScroll:true}); return true;
}
function showPast(){                                           // called by renderAll for the Patient page
  if(!R.cur.beds.some(b=>b.bed===R.bed)) R.bed=chosen(); for(const id of ["noPatient","patientBody"]) $("#"+id).hidden=true; $("#pastBody").hidden=false; paintPast(); drawPast(R.fly?0:1);
}

/* ---------------- controls */
$("#go").onclick=()=>runPlay(!R.playing); $("#hour").oninput=e=>{ runPlay(false); askHour(+e.target.value); }; $("#pastBack").onclick=()=>go("ward"); addEventListener("resize",()=>{ const t=tabNow(); if(R.bed&&pastTab(t)) drawPast(); else if(t==="care") drawCare(); else paintCarry(t); });
$("#pastCv").onpointermove=e=>{ if(!R.map) return; const r=place($("#pastCv")), z=+SET.zoom||1, t=R.map.first+(e.clientX/z-r.x-R.map.L)/R.map.W*(R.map.end-R.map.first); R.hover=t>R.map.T+.5?null:Math.round(t); drawPast(); }; $("#pastCv").onpointerdown=$("#pastCv").onpointermove; $("#pastCv").onpointerleave=()=>{ R.hover=null; drawPast(); };
addEventListener("keydown",e=>{
  if(!R.cur||$("#replay").hidden||e.ctrlKey||e.metaKey||e.altKey||document.querySelector("dialog[open]")) return;
  if(["SELECT","TEXTAREA"].includes(e.target.tagName)||e.target.tagName==="INPUT"&&e.target.id!=="hour"||e.target.dataset?.tab) return; const h={ArrowRight:Math.floor(R.hour)+1,ArrowLeft:Math.ceil(R.hour)-1,Home:1,End:R.cur.end}[e.key];
  if(h!=null){ e.preventDefault(); e.stopPropagation(); runPlay(false); askHour(h); } else if(e.code==="Space"&&!e.target.closest("button:not(.prow .open)")){ e.preventDefault(); e.stopPropagation(); runPlay(!R.playing); }
  else if(e.key==="Escape"&&PATIENT_TABS.includes(tabNow())) go("ward"); else if(e.key==="Escape"&&R.pick) unpick();
  else if((e.key==="ArrowDown"||e.key==="ArrowUp")&&e.target.closest(".prow")){ const a=$$("#rows .prow .open"), i=a.indexOf(e.target)+(e.key==="ArrowDown"?1:-1); if(a[i]){ e.preventDefault(); a[i].focus({preventScroll:true}); } }
},true);
addEventListener("keyup",e=>{ if(e.code==="Space"&&e.target.matches?.(".prow .open")) e.preventDefault(); },true);      // on a bed, Space plays and Enter opens
$("#skip").onclick=()=>{ runPlay(false); askHour(R.hour+6); };
addEventListener("resize",()=>{ layout(); drawAll(); }); PHONE.addEventListener("change",()=>paintRows());
// Starts the Ward. Without the dataset, the practice patients open instead and the page says why.
async function startWard(){
  if(ARRIVE){ S.wardView="sim"; LAND=calm()?null:"Bed 4"; markView(); renderAll(); return loadWard(11); }      // the home page tells practice Bed 4's story
  try{ await askHour(12); renderAll(); $("#arrive")?.remove(); hideSplash(); }
  catch(err){ S.wardView="sim"; $("#noReal").hidden=false; $("#noReal").textContent=`Showing practice patients. ${err.message}`; markView(); renderAll(); if(!S.wardAsked) loadWard(11); }
}
boot();
