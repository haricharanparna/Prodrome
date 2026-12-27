"use strict";
/* The Ward's board: one card per bed, always in the same place. It shows six real past ICU patients, replayed hour by hour
   (prodrome/past_ward.py, docs/REAL_WARD.md), or the live beds when a sensor kit is connected.
   The server sends one hour at a time and nothing later. One dot is one recorded value; lines only join neighbouring hours. */
const PV = {hr:{name:"Heart rate",get c(){return M.hr},d:0,u:"",lo:40,hi:140}, rr:{name:"Breathing",get c(){return M.breath},d:0,u:"",lo:6,hi:36}, spo2:{name:"Oxygen",get c(){return M.spo2},d:0,u:"%",lo:86,hi:100},
  temp:{name:"Temperature",get c(){return M.temp},d:1,u:"°",lo:35,hi:39.5}, sbp:{name:"Blood pressure",get c(){return M.sbp},d:0,u:"",lo:80,hi:180}}, PKEYS = Object.keys(PV);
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
// How much a reading has moved: the latest one against the last one at least `back` hours before it, if that isn't too old. -> [change, hours apart]
const moved = (t, v, T, back=4) => { const p=t.map((x,i)=>[x,v[i]]).filter(x=>x[1]!=null&&x[0]<=T), a=p.at(-1), b=a&&p.filter(x=>a[0]-x[0]>=back).at(-1); return b&&a[0]-b[0]<=back+2?[a[1]-b[1],a[0]-b[0]]:null; };
/* pure:end */
const board = (hour, keys) => ({cur:null, old:null, hour, T:hour, keys, open:false, pick:null, centre:[], at:{}, bed:null, playing:false, timer:0, raf:0, want:null, busy:false, hover:null, seen:{}, view:{}, urgent:{}});
const RR = {now:board(12,PKEYS), sim:board(0,["hr","rr","spo2","temp"])}; let R = RR[S.wardView==="sim"?"sim":"now"];
const isSim = () => R===RR.sim, headOf = beds => headline(beds,isSim());
function useBoard(){                                           // past patients or live beds: the same board, one at a time
  const to=RR[S.wardView==="sim"?"sim":"now"];
  $("#boardLabel").textContent=(to===RR.now?"Real ICU patients from past US hospital records, replayed hour by hour.":Object.values(S.lives||{}).some(j=>j.info.simulated)?"Demo live bed. These are not real sensor readings.":"Live beds: readings from the sensors.")+" Research prototype, not a medical device.";
  if(to===R&&$("#beds").dataset.src===S.wardView) return; if(R.playing) runPlay(false); R.glide=null; R=to; $("#beds").dataset.src=S.wardView; $("#beds").innerHTML=""; $("#focus").hidden=true; $("#fMon").innerHTML=""; R.seen={}; R.painted=null;
  $("#nowNote").textContent=statusNote(); if(R.cur){ R.T=R.hour; setHour(R.cur); } else $("#skip").hidden=true;      // nothing of the other group stays on screen while this one loads
}
// Where the status on this board comes from. Without the model file, NEWS2 stands in and the page says so.
const byAI = () => !isSim()&&R.cur?.source==="Prodrome";
const statusNote = () => isSim()?"Status from Prodrome.":!R.cur?"":byAI()?"This SI raises the ALERTs. It learned from 16,890 other ICU patients.":"Status from NEWS2, a score hospitals already use. Prodrome's own risk isn't on this computer.";
// The live beds, in the same shape as the server's replay.
function simState(){
  const hour=Math.max(0,...wardBeds().map(b=>b.trace.at(-1)?.t??0)), before=RR.sim.cur;
  return {hour, end:Math.max(1,hour), beds:wardBeds().map(b=>{ const k=nowKind(b.status,b.stale), sil=silent(k,b.vitals), late=lastGood(b.last_good,b.since||0)[1], low=lowOxygen(k,b.vitals.spo2,b.normal?.spo2,(b.conditions||[]).includes("copd"));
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
  let asked=null; try{ while(me.want!=null){ const w=asked=me.want; me.want=null; let j; if(me===RR.sim) j=simState(); else j=await getJSON("/api/replay?hour="+w);
    if(j.unavailable) throw new Error(j.unavailable); if(me===R) setHour(j); else { me.cur=j; me.hour=me.T=j.hour; } } }
  catch(e){ if(!me.cur||me!==R) throw e; lost(asked); }      // the first load has its own message
  finally{ me.busy=false; }
}
// No answer: the readings on screen are still the old hour's, so the clock goes back to it and the page says so.
function lost(h){
  runPlay(false); $("#hour").value=R.hour; paintRange($("#hour")); $("#lostSay").textContent=`Prodrome isn't answering. This is still ${hourText(R.hour).toLowerCase()}. Check that it's running, then try again.`;
  $("#lost").hidden=false; $("#lostTry").onclick=()=>askHour(h);
}
function setHour(j){
  $("#lost").hidden=true; R.old=R.cur; R.cur=j; R.hour=j.hour; if(!isSim()) LANE=[...(byAI()?["risk"]:[]),...PKEYS,"score"]; $("#nowNote").textContent=statusNote(); const first=!R.old;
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

/* ---------------- the board: a patient list, one row per bed, and the chosen patient's chart under it.
   Every bed keeps its place, so only its status and numbers change. */
const phoneW = () => innerWidth/FX.zoom()<=880;
const shown = (k,v) => v==null?"no reading":showT(k,v).toFixed(PV[k].d)+PV[k].u;
const CV = {hr:"chr",rr:"crr",spo2:"cox",temp:"ctp",sbp:"cbp"}, NICE = {URGENT:"Urgent",CHECK:"Check soon",SENSOR:"No recent reading"};
const SHAPE = {URGENT:'<path d="M12 1.5 23 21.5H1z" fill="#fff"/><path d="M10.9 8.2h2.2v7h-2.2zM10.9 16.8h2.2v2.2h-2.2z" fill="#c4161c"/>', CHECK:'<path d="M12 1 23 12 12 23 1 12z" fill="#0a0a0a"/>',
  NEWS2:'<circle cx="12" cy="12" r="11" fill="#0a0a0a"/><path d="M10.6 5h2.8v8.6h-2.8zM10.6 16h2.8v2.8h-2.8z" fill="#ffb000"/>', SEPSIS:'<path d="M2 2h20v20H2z" fill="#fff"/><path d="M10.4 5.5h3.2v13h-3.2z" fill="#000"/><path d="M5.5 10.4h13v3.2h-13z" fill="#000"/>',
  SENSOR:'<path d="M3 3h18v18H3z" fill="none" stroke="currentColor" stroke-width="3"/><path d="M7 10.5h10v3H7z" fill="currentColor"/>', OK:'<circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2.5"/>', WAITING:'<circle cx="12" cy="12" r="3" fill="currentColor"/>', ENDED:'<path d="M3 10.7h18v2.6H3z" fill="currentColor"/>'};
function makeBed(b){
  const li=document.createElement("li"); li.className="bt bgrid"; li.dataset.bed=b.bed;
  li.innerHTML=`<p class="bid"><button class="open" type="button" data-key="past-${b.bed}">${b.bed}</button></p><p class="bwho"></p><p class="pst"></p><div class="bmain"><p class="bsay"></p><p class="bwhen"></p></div>${R.keys.map(k=>`<p class="bv" data-k="${k}" aria-hidden="true"></p>`).join("")}<p class="bn"></p><p class="brisk"></p>`;
  // The row picks the patient. Its NEWS2 or SI number also opens the two scores, and a vital sign opens that line.
  li.onclick=e=>{ const v=e.target.closest(".bv"), s=e.target.closest(".bn,.brisk"); if(s) setView("scores"); else if(v) setView("vitals"); pickBed(b.bed); if(v) lightRow(v.dataset.k); };
  return li;
}
const rowOf = bed => document.querySelector(`#beds [data-bed="${CSS.escape(bed)}"]`);
// The bed in the large panel: the one you chose, or the most urgent one until you choose.
function focusOf(){ const has=x=>x&&R.cur.beds.some(b=>b.bed===x); if(has(R.sel)) return R.sel; if(has(R.foc)&&R.centre.includes(R.foc)) return R.foc; return R.foc=R.centre[0]||(has(R.foc)?R.foc:[...R.cur.beds].sort((a,b)=>a.bed<b.bed?-1:1)[0]?.bed); }
function pickBed(bed){ if(!rowOf(bed)) return; R.sel=R.foc=bed; if(!isSim()) R.bed=bed; paintFocus(); const f=$("#focus"); if(phoneW()&&f.getBoundingClientRect().top>innerHeight*.45) f.scrollIntoView({block:"start",behavior:calm()?"auto":"smooth"}); if(!calm()) f.animate([{opacity:.35},{opacity:1}],{duration:180,easing:"ease-out"}); }
function layout(){                                             // the board places itself; only the lines in the large panel are drawn
  drawAll();
}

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
// The order of the list: by bed, or highest NEWS2 or SI risk first. A bed with no score goes last. Rows slide to their new places.
const orderOf = (beds,by) => { const v=b=>by==="bed"||["SEPSIS","ENDED","WAITING"].includes(b.status)&&by==="risk"||b.status==="ENDED"?-1:(by==="risk"?b.risk:b.score)??-1; return [...beds].sort((a,b)=>v(b)-v(a)||(a.bed<b.bed?-1:1)).map(b=>b.bed); };
function sortRows(first){
  const box=$("#beds"), by=R.sort||"bed"; $$("#bhead [data-sort]").forEach(x=>x.setAttribute("aria-pressed",x.dataset.sort===by)); const want=orderOf(R.cur.beds,by), now=[...box.children]; if(now.every((e,i)=>e.dataset.bed===want[i])) return;
  const was=new Map(now.map(e=>[e,e.offsetTop])), f=document.activeElement; want.forEach(x=>{ const e=rowOf(x); if(e) box.append(e); }); if(f&&box.contains(f)) f.focus({preventScroll:true});
  if(!first&&!calm()) for(const [e,y] of was) if(y!==e.offsetTop) e.animate([{transform:`translateY(${y-e.offsetTop}px)`},{transform:"none"}],{duration:380,easing:"cubic-bezier(.2,0,0,1)"});
}
// The list has room for a few words. The chart below always gives the whole sentence.
const shortWhy = q => { const s=q.split(". ")[0].split(/, but |: /)[0].replace(/\.$/,"").replace(/^The risk comes mostly from (.+)$/,"Mostly $1").replace(/^(.+) raised the risk most$/,"Mostly $1"); return s?s.replace(/^Mostly (.)(?=[a-z])/,(m,c)=>"Mostly "+c.toLowerCase())+".":""; };
// When the warning on this row was raised, from the record itself.
const raisedOf = b => (b.status==="URGENT"?b.alerts:b.status==="NEWS2"?b.checks:null)?.filter(x=>x<=R.hour).at(-1)??null;
// "Seen" belongs to one warning: a new warning on the same bed has to be seen again. It never changes the warning itself, and it is kept only while this page is open.
const seenAt = b => { const a=R.ack?.[b.bed], t=raisedOf(b); return a&&t!=null&&a.t===t&&a.at<=R.hour?a.at:null; };
// Warnings nobody has marked as seen, ALERTs first. The button goes round them.
const unseen = () => R.cur.beds.filter(b=>raisedOf(b)!=null&&seenAt(b)==null).sort((a,b)=>(b.status==="URGENT")-(a.status==="URGENT")||(a.bed<b.bed?-1:1)).map(b=>b.bed);
function nextUnseen(){ const u=unseen(); if(u.length) pickBed(u[(u.indexOf(R.painted)+1)%u.length]); }
// The SI's risk next to its own alert line, in words.
const lineSay = b => { const x=b.risk/b.level; return x<1?"under alert line":x<1.05?"at alert line":`${x.toFixed(1)}× alert line`; };
// What Prodrome has said about this patient so far. When a check comes from NEWS2 and not from the SI, it says so.
function proSay(b,hour){ const al=(b.alerts||[]).filter(t=>t<=hour), ago=al.length?hour-al[0]:0; if(b.status==="NEWS2") return `${al.length?"No ALERT from the SI now":"No ALERT from the SI so far"}. This check comes from NEWS2, a hospital score.`;
  return al.length?`First ALERT at hour ${al[0]}${ago?`, ${ago} hour${ago===1?"":"s"} ago`:", now"}.${al.length>1?` ${al.length} ALERTs so far.`:""}`:"No ALERT so far. The SI checks again every hour."; }
function whenOf(b){ const t=raisedOf(b), s=seenAt(b); return t==null?"":s!=null?`Raised hour ${Math.round(t)}, seen hour ${Math.round(s)}`:`Raised at hour ${Math.round(t)}`; }
function markSeen(){ const b=R.cur.beds.find(x=>x.bed===R.painted), t=b&&raisedOf(b); if(t==null) return; R.ack??={}; const s=seenAt(b); if(s!=null) delete R.ack[b.bed]; else R.ack[b.bed]={t,at:R.hour}; paintRows(); $("#announce").textContent=s!=null?`${b.bed} is not marked as seen.`:`${b.bed}: warning marked as seen.`; }
// The SI's risk over the last 12 hours, with its alert line dashed: a small picture of what the number has been doing.
function riskLine(b){ const T=b.t.at(-1), p=b.t.map((t,i)=>[t,b.risks?.[i]]).filter(([t,v])=>v!=null&&t>=T-12); if(p.length<2) return ""; const top=Math.max(b.level*2,...p.map(q=>q[1]))*1.08, X=t=>(2+(t-T+12)/12*92).toFixed(1), Y=v=>(26-v/top*24).toFixed(1);
  return `<svg class="rl${b.risk>=b.level?" over":""}" viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true"><path class="lim" d="M0 ${Y(b.level)}H100"/><path d="M${p.map(([t,v])=>X(t)+" "+Y(v)).join("L")}"/></svg>`; }
function paintRows(first){
  const box=$("#beds"), j=R.cur; if(!j) return;
  for(const e of [...box.children]) if(!j.beds.some(b=>b.bed===e.dataset.bed)) e.remove();
  const seq=[...j.beds].sort((a,b)=>a.bed<b.bed?-1:1); seq.forEach(b=>{ if(!rowOf(b.bed)) box.append(makeBed(b)); });
  R.centre=centreOf(j.beds,2); const hd=$("#bhead"); if(hd.dataset.keys!==R.keys.join()){ hd.dataset.keys=R.keys.join(); $("#list").style.setProperty("--n",R.keys.length); hd.innerHTML=`<button type="button" class="bid" data-sort="bed" aria-label="Sort by bed">Bed</button><span class="bwho" aria-hidden="true">Patient</span><span class="pst" aria-hidden="true">Status</span><span class="bmain" aria-hidden="true">Main reason</span>${R.keys.map(k=>`<span class="bv" aria-hidden="true">${LHEAD[k][0]}<small>${LHEAD[k][1]}</small></span>`).join("")}<button type="button" class="bn" data-sort="news2" aria-label="Sort by NEWS2, highest first">NEWS2</button><button type="button" class="brisk" data-sort="risk" aria-label="Sort by SI sepsis risk, highest first"><b class="aimark">SI</b> <span><i class="wide">Prodrome </i>sepsis risk</span></button>`; hd.querySelectorAll("[data-sort]").forEach(x=>x.onclick=()=>{ R.sort=x.dataset.sort; sortRows(); }); }
  const h=$("#nowHead"), late=unseen().length, head=headOf(j.beds).replace(/Bed (\d)/g,"Bed\u00a0$1"); if(h.textContent!==head) h.textContent=head;
  $("#nextUnseen").hidden=!late; $("#nextUnseen").textContent=`Next unseen (${late})`;
  const over=j.beds.filter(b=>b.status==="ENDED").length; $("#skip").hidden=isSim()||!(over>3&&over<j.beds.length);
  const fresh=[];
  for(const b of seq){ const li=rowOf(b.bed), was=R.seen[b.bed], st=li.querySelector(".pst"), word=wordOf(b), r=reasonOf(b), q=r.text, quiet=["OK","WAITING","ENDED"].includes(b.status);
    R.at[b.bed]=r.at==null?null:r.last?R.hour-r.at:r.at; li.className=`bt bgrid ${b.status}${b.look?" look":""}`; if(li.dataset.word!==b.status+word){ li.dataset.word=b.status+word; st.innerHTML=markOf(b); }
    if(was&&was!==b.status&&worse(was,b.status)){ if(b.status==="URGENT"||b.status==="SEPSIS") fresh.push(b); if(b.status!=="SENSOR"&&!calm()) li.animate([{transform:"none"},{transform:"scale(1.012)",offset:.4},{transform:"none"}],{duration:420,easing:"ease-in-out"}); } R.seen[b.bed]=b.status;
    li.querySelector(".bwho").textContent=b.age==null?"":personOf(b); li.querySelector(".bsay").textContent=b.status==="ENDED"?"Record ended.":b.status==="SEPSIS"?shortWhy(b.say.slice(b.say.indexOf(". ")+2)||b.say):quiet?sayOf(b):(/^The last one/.test(q)?`${PV[b.main].name}: no reading.`:shortWhy(q))||sayOf(b); li.querySelector(".bsay").title=quiet?"":q;
    li.querySelector(".bwhen").textContent=whenOf(b);
    for(const e of li.querySelectorAll(".bv")){ const k=e.dataset.k, v=b.status==="ENDED"?null:b.now[k], out=v==null?0:outside(v,rangeOf(b,k),PV[k].d), age=b.age_h[k]; e.className="bv"+(out?" out":""); e.innerHTML=v==null?"–":`${showT(k,v).toFixed(PV[k].d)}${out?`<i>${out>0?"↑":"↓"}</i>`:""}${age>=1?`<small>${age} h</small>`:""}`; }
    const n=li.querySelector(".bn"), has=b.score!=null&&b.status!=="ENDED"; n.innerHTML=has?`<b>${b.score}</b><small>${newsBand(b)[0]}</small>`:"–"; n.classList.toggle("hi",has&&b.score>=5);
    const risk=b.risk!=null&&b.level&&!["SEPSIS","ENDED","WAITING"].includes(b.status); li.querySelector(".brisk").innerHTML=`<b class="aimark">SI</b>${risk?`<b>${pc1(b.risk)}</b>${aiMeter(b.risk,b.level)}${riskLine(b)}<small class="bx">${lineSay(b)}</small>`:"<span>–</span>"}`;
    li.querySelector(".open").setAttribute("aria-label",`${b.bed}. ${word}. ${b.say}`); }
  sortRows(first); paintFocus(first); window.aiWard?.(); tellWard(fresh,first); layout();
}
/* The large panel: what to do, the readings as a bedside monitor, and the SI's own risk. */
function paintFocus(first){
  const bed=focusOf(), b=R.cur.beds.find(x=>x.bed===bed), F=$("#focus"); F.hidden=!b; if(!b) return; const same=R.painted===bed; R.painted=bed;
  $$("#beds .bt").forEach(e=>{ const on=e.dataset.bed===bed; e.classList.toggle("sel",on); e.querySelector(".open").setAttribute("aria-pressed",on); });
  F.className=b.status; $("#fName").textContent=b.bed; $("#fWho").textContent=b.age==null?"":personOf(b); $("#fTag").innerHTML=markOf(b);
  $("#fSay").textContent=b.status==="ENDED"?"Record ended.":b.status==="NEWS2"?"Check this patient.":sayOf(b); $("#fWhy").textContent=reasonOf(b).text;
  const up=raisedOf(b), sn=seenAt(b), sb=$("#fSeen"); sb.hidden=up==null; sb.setAttribute("aria-pressed",sn!=null); sb.textContent=sn!=null?"Seen":"Mark as seen"; sb.title=sn!=null?"Press again to undo":"Shows that somebody has looked at this warning. It doesn't switch the warning off.";
  const mon=$("#fMon"); if(mon.dataset.keys!==R.keys.join()||!mon.children.length){ mon.dataset.keys=R.keys.join(); mon.innerHTML=R.keys.map(k=>`<div class="mrow" data-k="${k}" style="--c:var(--${CV[k]})"><p class="mn"><b>${PV[k].name}</b><small></small></p><canvas aria-hidden="true"></canvas><p class="mv"><b></b><small></small><small class="md"></small></p></div>`).join("")+`<p class="maxis"><span></span><span></span><span>Now</span></p>`; }
  for(const e of $$("#fMon .mrow")){ const k=e.dataset.k, v=b.now[k], r=rangeOf(b,k), out=v==null?0:outside(v,r,PV[k].d), age=b.age_h[k], n=e.querySelector(".mv b"); num(n,showT(k,v),PV[k].d,"",first||!same,"–"); e.className=`mrow${k===b.main&&b.status!=="OK"?" main":""}${out?" out":""}`;
    e.querySelector(".mn small").textContent=usualText(k,r); const mo=v==null||b.status==="ENDED"||isSim()?null:moved(b.t,b.f[k],R.hour), dv=mo&&+(k==="temp"?mo[0]*1.8:mo[0]).toFixed(PV[k].d); e.querySelector(".md").textContent=!mo?"":dv?`${dv>0?"+":"−"}${Math.abs(dv).toFixed(PV[k].d)} in ${Math.round(mo[1])} h`:`±0 in ${Math.round(mo[1])} h`; e.querySelector(".mv small").textContent=v==null?age==null?"no reading":`last ${age} h ago`:out?out>0?"High":"Low":age?`${age} h ago`:""; }
  paintScores(b); axisSay();
  const T=Math.min(R.hour,b.t.at(-1)??0); $$("#fMon .maxis span:first-child,#fCmp .maxis span:first-child").forEach(e=>e.textContent=`${Math.round(spanOf(b,T))} ${phoneW()?"h":"hours"} ago`);
  const on=byAI()&&b.risk!=null&&b.level&&!["SEPSIS","ENDED","WAITING"].includes(b.status), tr=on?trendOf(b.risks||[]):""; $("#aiBar").classList.toggle("over",!!on&&b.risk>=b.level); $("#fTrend").hidden=!on; $("#aiBar").hidden=isSim()&&b.risk==null;
  $("#fRisk").innerHTML=on?`<p class="fbig"><b>${pc1(b.risk)}</b></p><p class="flim">sepsis risk${tr?", "+tr:""}</p>`:`<p class="flim">${b.status==="SEPSIS"?"The SI predicts sepsis before it begins, so it gives no risk after that.":b.status==="ENDED"?"This patient's record has ended.":"No risk from the SI for this hour."}</p>`;
  const full=on&&b.ai&&aiOn(b), n=full?votesOver(b.ai.votes,b.level):0; $("#aiBar").classList.toggle("off",!on); $("#fWhySi").innerHTML=!on?"":`<b>${b.risk>=b.level?"Over":"Under"} the ${pc1(b.level)} alert line.</b>${full?justOver(b)?" ALERT if it stays there next hour.":" "+(verdictOf(b,aiName).split(". ")[1]||""):""}`;
  $("#fVotes").innerHTML=full?`<p class="dots" aria-hidden="true">${b.ai.votes.map(v=>`<i class="${v>=b.level?"yes":""}"></i>`).join("")}</p><p class="flim">${n} of ${b.ai.votes.length} models at the alert level</p>`:"";
  const al=byAI()?(b.alerts||[]).filter(t=>t<=R.hour):[]; $("#fAlerts").innerHTML=al.length?`<p class="flim">ALERTs so far</p><p>${al.map(t=>`<button type="button" data-t="${t}" title="Go to hour ${t}">Hour ${t}</button>`).join("")}</p>`:"";
  $("#fSpan").hidden=isSim()||b.status==="WAITING"; $$("#fSpan button").forEach(x=>x.setAttribute("aria-pressed",+x.dataset.h===(R.span||SPAN)));
  $("#stage").classList.toggle("led",byAI());
  const nw=$("#fNews"); if(byAI()){ nw.hidden=b.status==="ENDED"||b.status==="WAITING"; nw.className=""; nw.innerHTML=`<p class="ftitle"><b>Prodrome</b></p><p class="flim">${b.status==="SEPSIS"?esc(b.say):proSay(b,R.hour)}</p>`; return layout(); }
  const [name,todo]=b.score==null||b.status==="ENDED"?["",""]:newsBand(b); nw.hidden=!name; nw.className=b.score>=5?"hi":""; nw.innerHTML=name?`<p class="ftitle"><b>NEWS2</b><span>hospital score</span></p><p class="fbig"><b>${b.score}</b><span>${name}</span></p><p class="flim">${todo}</p>`:"";
  layout();
}
/* The two scores side by side: the SI's risk and NEWS2 over the same hours, and what is behind each one now. */
const viewNow = () => R.cur.beds[0]?.scores&&byAI()&&["scores","labs"].includes(R.view2)?R.view2:"vitals";
function setView(v){ R.view2=v; if(R.painted) paintFocus(); }
function lightRow(k){ const e=$(`#fMon .mrow[data-k="${k}"]`); if(e&&!calm()) e.animate([{background:"var(--soft)"},{background:"var(--tint)",offset:.3},{background:"transparent"}],{duration:900}); }
// NEWS2's points, one entry for each thing that scores. What the vital signs don't explain is extra oxygen, which is always 2.
const pointsOf = b => { const p=Object.entries(b.points||{}).filter(([,n])=>n>0).sort((a,c)=>c[1]-a[1]), rest=(b.score||0)-p.reduce((s,[,n])=>s+n,0); return rest===2?[...p,["o2",2]]:p; };
// One plain sentence that compares them, from the record up to this hour.
function compareSay(b, limit){ const i=b.scores.findIndex((s,q)=>s!=null&&s>=limit&&b.t[q]<=R.hour), a=b.alerts?.[0], n=i<0?null:b.t[i], si=a!=null&&a<=R.hour, over=b.risk!=null&&b.level!=null&&b.risk>=b.level, high=b.score!=null&&b.score>=limit;
  const live=!["SEPSIS","ENDED","WAITING"].includes(b.status), now=!live||b.risk==null||b.score==null?"":over&&high?"Both are over their lines now. ":over?"Only the SI is over its line now. ":high?"Only NEWS2 is over its line now. ":"Both are under their lines now. ";
  return now+(si&&n!=null?`The SI first raised an ALERT at hour ${a}. NEWS2 first reached ${limit} at hour ${n}.`:si?`The SI first raised an ALERT at hour ${a}. NEWS2 has not reached ${limit}.`:n!=null?`NEWS2 first reached ${limit} at hour ${n}. The SI has raised no ALERT.`:"Neither has called for help so far."); }
function paintScores(b){
  const v=viewNow(), can=!!b.scores&&byAI(); $("#fTabs").hidden=!can; $$("#fTabs button").forEach(x=>x.setAttribute("aria-pressed",x.dataset.v===v)); $("#fMon").hidden=v!=="vitals"; $("#fLabs").hidden=v!=="labs"; if(v==="labs") paintLabs(b); const box=$("#fCmp"); box.hidden=v!=="scores"; $("#focus").classList.toggle("cmp",v==="scores"); if(box.hidden) return;
  if(!box.children.length) box.innerHTML=`<div class="vsrow si"><div class="dlab"><p><b class="aimark">SI</b><b class="dval"></b></p><small></small></div><canvas aria-hidden="true"></canvas><div class="dwhy"><h3>Raising it now</h3><ul></ul></div></div><div class="vsrow nw"><div class="dlab"><p><span>NEWS2</span><b class="dval"></b></p><small></small></div><canvas aria-hidden="true"></canvas><div class="dwhy"><h3>Points now</h3><ul></ul></div></div><p class="maxis"><span></span><span></span><span>Now</span></p><p class="csay"></p>`;
  const L=NEWS_LIMIT(), on=aiOn(b), S=box.querySelector(".vsrow.si"), N=box.querySelector(".vsrow.nw"), chip=(k,name,t)=>`<li>${PV[k]&&R.keys.includes(k)?`<button type="button" data-k="${k}" title="See this line">`:"<span>"}${name} <b>${t}</b>${PV[k]&&R.keys.includes(k)?"</button>":"</span>"}</li>`;
  S.querySelector(".dval").textContent=on?pc1(b.risk):"–"; S.querySelector("small").textContent=on?`${b.risk>=b.level?"over":"under"} its ${pc1(b.level)} line`:"no risk now"; const up=on&&b.ai?movesOf(b).filter(m=>m.times>=1.05).sort((a,c)=>c.times-a.times).slice(0,3):[];
  S.querySelector("ul").innerHTML=up.map(m=>chip(m.k,aiName(m.k),"×"+m.times.toFixed(1))).join("")||`<li class="nil">${on?"Nothing stands out.":"The SI gives no risk here."}</li>`;
  const has=b.score!=null&&b.status!=="ENDED", pts=has?pointsOf(b):[]; N.querySelector(".dval").textContent=has?b.score:"–"; N.querySelector("small").textContent=has?`${newsBand(b)[0]}`:"no score now"; N.classList.toggle("hi",has&&b.score>=L);
  N.querySelector("ul").innerHTML=pts.map(([k,n])=>chip(k,k==="o2"?"Extra oxygen":PV[k].name,"+"+n)).join("")||`<li class="nil">${has?"No points.":"No score here."}</li>`;
  box.querySelector(".csay").textContent=compareSay(b,L); axisSay();
}
/* Blood tests on the Ward: the ones most linked to sepsis first, even when nobody took them, then the rest. */
const LABFIRST = ["lactate","wbc","creatinine","urea","bilirubin","platelets","ptt"];
function paintLabs(b){
  const T=b.status==="ENDED"?{}:b.tests||{}, rest=Object.keys(LAB).filter(k=>T[k]&&!LABFIRST.includes(k)), num=(k,v)=>(k==="fio2"&&v<=1?v*100:v).toFixed(LAB[k][2]);
  const cell=k=>{ const q=T[k]; if(!q) return `<div class="lb nil"><dt>${LAB[k][0]}</dt><dd>not taken<small>in the last 24 hours</small></dd></div>`; const [v,h,was]=q, r=labUsual(k,b), o=labOut(k,v,b), a=num(k,v), z=was==null?a:num(k,was);
    return `<div class="lb${o?" out":""}"><dt>${LAB[k][0]}<small>${r?`usual ${num(k,r[0])} to ${num(k,r[1])}`:LAB[k][1]}</small></dt><dd title="${LAB[k][1]}${r?`, usual ${num(k,r[0])} to ${num(k,r[1])}`:""}"><b>${a}${o?`<i aria-hidden="true">${o>0?"↑":"↓"}</i><span class="sr">${o>0?"high":"low"}</span>`:""}</b><small>${z!==a?`was ${z}, `:""}${h?`${h} h ago`:"this hour"}</small></dd></div>`; };
  $("#fLabs").innerHTML=b.status==="ENDED"?`<p class="hint">This patient's record has ended.</p>`:`<h3>Most linked to sepsis</h3><dl>${LABFIRST.map(cell).join("")}</dl>${rest.length?`<h3>Other results</h3><dl class="more">${rest.map(cell).join("")}</dl>`:""}<p class="hint">Ranges are typical for adults. Each hospital's lab has its own.</p>`;
}
function drawScores(b, t0, T, span){
  const si=$("#fCmp .si canvas"), nw=$("#fCmp .nw canvas"), L=NEWS_LIMIT(), ink=getComputedStyle($("#fCmp .si .aimark")).color, X=w=>t=>6+(t-t0)/span*(w-14), i=peekAt(b,t0,T), seen=b.t.map((t,q)=>q).filter(q=>b.t[q]>=t0-1&&b.t[q]<=T);
  const rule=(g,w,y)=>{ g.save(); g.strokeStyle=M.ink; g.globalAlpha=.6; g.lineWidth=1.25; g.setLineDash([5,4]); g.beginPath(); g.moveTo(0,y); g.lineTo(w,y); g.stroke(); g.restore(); }, grid=(g,x,h)=>{ g.save(); g.fillStyle=M.ink; g.globalAlpha=.13; for(let t=Math.ceil(t0/4)*4;t<T;t+=4) g.fillRect(Math.round(x(t)),0,1,h); g.restore(); };
  let q=sheet(si); if(q){ const [g,w,h]=q, x=X(w), r=b.risks||[], lv=b.level||.01, top=Math.max(lv*2,...seen.map(j=>r[j]??0))*1.12, y=v=>h-6-v/top*(h-12); grid(g,x,h); rule(g,w,y(lv)); line(g,{...b,f:{x:r}},"x",x,y,T,{lw:3.5,r:0,big:6.5,c:ink}); if(i>=0) mark(g,x(b.t[i]),r[i]==null?null:y(r[i]),r[i]==null?"no risk":pc1(r[i]),w,h); }
  q=sheet(nw); if(q){ const [g,w,h]=q, x=X(w), s=b.scores, top=Math.max(L+3,...seen.map(j=>s[j]??0))+.6, y=v=>h-6-v/top*(h-12); grid(g,x,h); g.fillStyle=M.band; for(const j of seen) if(s[j]!=null){ const a=x(Math.max(t0,b.t[j]-.42)), z=x(Math.min(T+.1,b.t[j]+.42)); g.fillStyle=s[j]>=L?M.ink:M.mute; g.globalAlpha=s[j]>=L?.95:.45; g.fillRect(a,y(s[j]),Math.max(2,z-a),y(0)-y(s[j])+1); } g.globalAlpha=1; rule(g,w,y(L)); if(i>=0) mark(g,x(b.t[i]),s[i]==null?null:y(s[i]),s[i]==null?"no score":String(s[i]),w,h); }
}
const VSHORT = {hr:["Heart rate","a minute"],rr:["Breathing","a minute"],spo2:["Oxygen","%"],temp:["Temperature","°F"],sbp:["Blood pressure","mmHg"]};
const LHEAD = {hr:["Heart rate","/min"],rr:["Breathing","/min"],spo2:["Oxygen","%"],temp:["Temp","°F"],sbp:["Systolic BP","mmHg"]};
const usualText = (k,r0) => { const r=r0&&r0.map(v=>showT(k,v)); if(!r) return MUNIT[k]; const d=PV[k].d, u=k==="spo2"?"%":k==="temp"?" °F":""; return k==="spo2"&&r[1]>=100?`usual ${r[0].toFixed(d)}% or more`:`usual ${r[0].toFixed(d)} to ${r[1].toFixed(d)}${u}`; };
const MUNIT = {hr:"beats a minute",rr:"breaths a minute",spo2:"%",temp:"°F",sbp:"mmHg"}, spanOf = (b, T) => Math.max(4,Math.min(R.span||SPAN,T-(isSim()?b.t[0]??0:1)));
// What the Royal College of Physicians' NEWS2 chart asks for at each score. -> [short name, what to do]
function newsBand(b){ const n=b.score, three=Object.values(b.points||{}).some(p=>p>=3); return n>=7?["High","Emergency assessment. Watch the vital signs all the time."]:n>=5?["Medium","Urgent review. Check at least every hour."]:three?["Low-med","One reading scores 3: urgent ward review. Check at least every hour."]:n>=1?["Low","Nurse review. Check at least every 4 to 6 hours."]:["Low","Routine checks, at least every 12 hours."]; }
// A newly urgent patient is always announced, also for screen readers.
function tellWard(fresh, first){
  if(!fresh.length||first) return; const text=fresh.map(b=>b.status==="SEPSIS"?`${b.bed}: ${b.say}`:`${b.bed} needs help now.`).join(" "); $("#announce").textContent=text; if(!fresh.some(b=>b.status==="URGENT")) return; if(SET.sound) beep("ALERT"); if(SET.speak) say(text);
}
const personOf = b => `${b.sex?"Man":"Woman"}, ${b.age>=90?"90 or over":Math.round(b.age)}`;
function drawAll(){
  if(!R.cur) return; if(tabNow()==="ward"&&S.wardView!=="real") drawFocus();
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
  g.beginPath(); if(r) for(const p of parts) for(const [t,v] of p) if(t<=T){ g.moveTo(X(t)+r,Y(v)); g.arc(X(t),Y(v),r,0,7); } if(hollow){ g.fillStyle=M.bg; g.fill(); g.lineWidth=Math.max(1.5,lw*.4); g.stroke(); g.fillStyle=c; } else g.fill();
  if(end&&big){ g.beginPath(); g.arc(X(end[0]),Y(end[1]),big,0,7); g.fill(); if(hollow){ g.fillStyle=M.ink; g.beginPath(); g.arc(X(end[0]),Y(end[1]),big*.42,0,7); g.fill(); } } g.restore(); return end;
}
// The shaded range: one band for everyone (NEWS2), or this patient's own normal as it was learned.
function band(g, b, k, X, Y, x0, x1, y0, y1, lo, hi){
  if(!b.bands){ const u=R.cur.usual[k], a=Math.max(y0,Y(Math.min(hi,u[1]))), z=Math.min(y1,Y(Math.max(lo,u[0]))); return z>a&&g.fillRect(x0,a,x1-x0,z-a); }
  const n=b.bands[k], idx=n.map((r,i)=>r?i:-1).filter(i=>i>=0); g.beginPath(); idx.forEach((i,q)=>g[q?"lineTo":"moveTo"](X(b.t[i]),Y(n[i][1]))); for(const i of idx.reverse()) g.lineTo(X(b.t[i]),Y(n[i][0])); g.fill();
}
// From the end of a sentence (or from under it) straight to one point: along the clear strip beside the text, then down.
function pointTo(g, e, box, tx, ty){
  const rg=document.createRange(); rg.selectNodeContents(e); const z=+SET.zoom||1, rr=[...rg.getClientRects()].at(-1), s0=box.getBoundingClientRect(); if(!rr) return false;
  const ex=(rr.right-s0.left)/z+10, ey=(rr.top+rr.height/2-s0.top)/z, below=(rr.bottom-s0.top)/z+4; if(ty<below+4) return false; g.strokeStyle="#fff"; g.lineWidth=1.5; g.beginPath();
  if(tx>ex+6){ g.moveTo(ex,ey); g.lineTo(tx,ey); } else g.moveTo(tx,below); g.lineTo(tx,ty); g.stroke(); g.fillStyle="#fff"; g.beginPath(); g.arc(tx,ty,4,0,7); g.fill(); return true;
}
const sheet = cv => { const w=cv.clientWidth, h=cv.clientHeight; if(!w) return null; const d=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d"), a=Math.round(w*d), b=Math.round(h*d); if(cv.width!==a||cv.height!==b){ cv.width=a; cv.height=b; } g.setTransform(d,0,0,d,0,0); g.clearRect(0,0,w,h); return [g,w,h]; };
// Point at the chart: one line through every vital sign, with what each one was at that hour.
const peekAt = (b, t0, T) => { if(R.peek==null) return -1; const at=t0+R.peek*(T-t0); let i=-1; b.t.forEach((t,q)=>{ if(t>=t0-1e-6&&t<=T+1e-6&&(i<0||Math.abs(t-at)<Math.abs(b.t[i]-at))) i=q; }); if(i>=0) R.peekAt=b.t[i]; return i; };
function mark(g, x, y, s, w, h){ g.save(); g.globalAlpha=1; g.fillStyle=M.ink; g.fillRect(Math.round(x),0,1,h); if(y!=null){ g.beginPath(); g.arc(x,y,4,0,7); g.fill(); }
  g.font='600 14px "IBM Plex Sans",Arial,sans-serif'; const q=g.measureText(s).width+10, l=Math.max(0,x+8+q>w?x-8-q:x+8); g.fillRect(l,h/2-10,q,20); g.fillStyle=M.bg; g.textBaseline="middle"; g.fillText(s,l+5,h/2+1); g.restore(); }
function peek(g, b, k, X, Y, w, h, t0, T){ const i=peekAt(b,t0,T); if(i<0) return; const v=b.f[k][i]; mark(g,X(b.t[i]),v==null?null:Y(v),v==null?"no reading":showT(k,v).toFixed(PV[k].d),w,h); }
let PEEKOFF=0;
function peekTo(e){ clearTimeout(PEEKOFF); const cv=[...$$("#fMon canvas,#fCmp canvas")].find(c=>c.offsetWidth), r=cv?.getBoundingClientRect(), was=R.peek; R.peek=e&&r?.width&&e.clientX>=r.left&&e.clientX<=r.right?Math.min(1,Math.max(0,(e.clientX-r.left-6)/(r.width-14))):null; if(R.peek===was) return; drawFocus(); axisSay(); }
const axisSay = () => { for(const [id,t] of [["#fMon","Shaded: usual range. Red line: ALERT raised"],["#fCmp","Dashed: each one's alert line"]]){ const m=$(id+" .maxis span:nth-child(2)"); if(m) m.textContent=R.peek==null?t:hourText(R.peekAt); } };
// With a finger, the values stay for a moment after you let go.
for(const id of ["#fMon","#fCmp"]){ const e=$(id); e.addEventListener("pointerdown",peekTo); e.addEventListener("pointermove",peekTo); e.addEventListener("pointerleave",x=>{ if(x.pointerType==="touch") PEEKOFF=setTimeout(()=>peekTo(null),2500); else peekTo(null); }); }
$$("#fTabs button").forEach(x=>x.onclick=()=>setView(x.dataset.v)); $("#fCmp").addEventListener("click",e=>{ const x=e.target.closest("button[data-k]"); if(x){ setView("vitals"); lightRow(x.dataset.k); $("#fTabs button").focus({preventScroll:true}); } });
function drawFocus(){
  const bed=R.painted, b=R.cur.beds.find(x=>x.bed===bed); if(!b||$("#focus").hidden||!b.t.length) return; const d=longer(bed), T=Math.min(R.T,d.t.at(-1)), span=spanOf(d,T), t0=T-span, onset=(g,X,h)=>{ if(b.onset==null||b.onset<t0||b.onset>T) return; g.save(); g.strokeStyle=M.ink; g.lineWidth=1.5; g.setLineDash([4,4]); g.beginPath(); g.moveTo(X(b.onset),0); g.lineTo(X(b.onset),h); g.stroke(); g.restore(); };
  if(!$("#fCmp").hidden) drawScores(d,t0,T,span);
  for(const e of $$("#fMon .mrow")){ const k=e.dataset.k, cv=e.querySelector("canvas"), q=sheet(cv); if(!q) continue; const [g,w,h]=q, [lo,hi]=closeScale(k,d,t0,T), X=t=>6+(t-t0)/span*(w-14), Y=v=>h-7-(v-lo)/(hi-lo)*(h-14), main=k===b.main;
    g.save(); g.beginPath(); g.rect(0,0,w,h); g.clip(); g.fillStyle=M.band; band(g,d,k,X,Y,0,w,0,h,lo,hi); g.fillStyle=M.ink; g.globalAlpha=.13; const ev=span>30?12:4; for(let t=Math.ceil(t0/ev)*ev;t<T;t+=ev) g.fillRect(Math.round(X(t)),0,1,h); g.globalAlpha=1; if(byAI()){ g.fillStyle=M.alert; for(const t of b.alerts||[]) if(t>=t0&&t<=T){ const x=X(t); g.fillRect(x-.75,0,1.5,h); if(k===R.keys[0]){ g.beginPath(); g.moveTo(x-6,0); g.lineTo(x+6,0); g.lineTo(x,8); g.fill(); } } } if(!main||R.fly!==bed) line(g,d,k,X,Y,T,{lw:main?3.5:2.5,r:isSim()?0:main?3:2.2,big:main?6.5:5,alpha:b.status==="ENDED"?.55:1}); onset(g,X,h); peek(g,d,k,X,Y,w,h,t0,T); g.restore(); cv._map={X,Y,k,t0,span}; }
  const cv=$("#fTrend"), q=!cv.hidden&&sheet(cv); if(!q) return; const [g,w,h]=q, ink=getComputedStyle($("#aiBar")).color, r=d.risks||[], top=Math.max(b.level*2,...r.filter((v,i)=>v!=null&&d.t[i]>=t0-1&&d.t[i]<=T))*1.1, X=t=>3+(t-t0)/span*(w-10), Y=v=>h-5-v/top*(h-10);
  g.strokeStyle=g.fillStyle=ink; g.globalAlpha=.7; g.lineWidth=1.5; g.setLineDash([5,4]); g.beginPath(); g.moveTo(0,Y(b.level)); g.lineTo(w,Y(b.level)); g.stroke(); g.setLineDash([]); g.globalAlpha=1; const f={...d,f:{x:r}}; line(g,f,"x",X,Y,T,{lw:2.5,r:0,big:5,c:ink});
}
// Where a bed's main line is now, for the flights to and from the full chart.
const wardLine = bed => { const cv=R.painted===bed&&$("#fMon .mrow[data-k='"+(R.cur?.beds.find(b=>b.bed===bed)?.main)+"'] canvas"); return cv&&cv._map?{el:cv,_map:cv._map}:null; };

/* ---------------- one patient's full chart: every vital sign over one time scale, with one "now" line through them all.
   The reading that matters most is on top and taller; when that changes, the lanes glide to their new places. */
let LANE = [...PKEYS,"score"]; const NAMEH = 26, ODD = {score:{name:"NEWS2 score",get c(){return M.ink}}, risk:{name:"SI sepsis risk",get c(){return M.ink}}}, NEWS_LIMIT = () => byAI()?5:7;      // 5 or more is the usual rule Prodrome was compared with
const oddV = (b, k) => k==="score"?b.scores:b.risks.map(x=>x==null?null:x*100), oddT = (k, v) => k==="score"?String(v):v.toFixed(1)+"%";
function laneGoal(b){
  const p=phoneW(), top=$("#pastHead").offsetHeight+(p?4:0), foot=34, main=R.view[b.bed]?.main||b.main, h=$("#pastCv").clientHeight, rest=LANE.filter(k=>k!==main), out={}; let y=top;
  const mh=p?150:Math.max(108,(h-top-foot)*.29), rh=(h-top-foot-mh)/rest.length; for(const k of [main,...rest]){ const q=k===main?mh:rh; out[k]=[y,y+q]; y+=q; } return out;
}
function pastMap(){
  const cv=$("#pastCv"), w=cv.clientWidth, h=cv.clientHeight, b=longer(R.bed), T=Math.min(R.T,b.t.at(-1)), p=phoneW(), pad=p?16:parseFloat(getComputedStyle($("#pastHead")).paddingLeft), side=p?0:196+pad, W=w-side-pad-(p?16:22);
  const first=b.t[0], end=Math.max(first+4,R.T), X=t=>pad+(t-first)/(end-first)*W, main=R.view[R.bed].main, goal=laneGoal(b), key=main+w+"/"+h+"/"+goal[main][0], now=performance.now(), L=R.lanes&&R.lanes.bed===R.bed?R.lanes:null, lanes={};
  if(!L) R.lanes={bed:R.bed,key,main,goal,from:goal,t0:-1e9}; else if(L.key!==key) R.lanes={bed:R.bed,key,main,goal,from:L.main!==main&&!calm()&&!R.fly?laneNow(L,now):goal,t0:L.main!==main?now:-1e9};
  const at=laneNow(R.lanes,now);
  for(const k of LANE){ const [y0,y1]=at[k], top=y0+(p?NAMEH+4:8), bot=y1-6, [lo,hi]=k==="score"?[0,Math.max(12,...b.scores)]:k==="risk"?[0,Math.max(b.level*200,...oddV(b,"risk"))]:k===main?closeScale(k,b,0,T):scaleOf(k,b,0,T); lanes[k]={top,bot,mid:(y0+y1)/2,y0,y1,Y:v=>bot-3-(v-lo)/(hi-lo)*(bot-top-6),lo,hi}; }
  return {cv,w,h,b,T,end,first,W,X,lanes,side,L:pad,foot:34,main,moving:now-R.lanes.t0<MOVE};
}
function laneNow(L, now){ const e=ease(Math.min(1,Math.max(0,(now-L.t0)/MOVE))), o={}; for(const k of LANE) o[k]=L.goal[k].map((v,i)=>L.from[k][i]+(v-L.from[k][i])*e); return o; }
const wideFont = px => `600 ${px}px "IBM Plex Sans", Arial, sans-serif`;
function drawPast(others=1){
  if(!R.bed) return; const p=phoneW(), cv0=$("#pastCv"), head=$("#pastHead").offsetHeight, z=+SET.zoom||1, need=p?head+34+150+(LANE.length-1)*82:Math.max(innerHeight/z-$("header").offsetHeight-68-34,innerWidth/z>1100?$(".rail").offsetHeight-2:0,head+34+112+(LANE.length-1)*54); if(cv0.clientHeight!==Math.round(need)) cv0.style.height=Math.round(need)+"px";
  const m=pastMap(), {cv,w,h,b,T,X,lanes,side,foot,W,L,main,first}=m; if(!w) return; const dpr=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d"), cw=Math.round(w*dpr), ch=Math.round(h*dpr); if(cv.width!==cw||cv.height!==ch){ cv.width=cw; cv.height=ch; } g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const hv=R.hover==null?null:Math.max(first,Math.min(Math.floor(T),R.hover)), at=hv??Math.floor(T), i=b.t.indexOf(at), end=Math.max(...LANE.map(k=>lanes[k].y1)); R.map=m; g.textBaseline="alphabetic";
  LANE.forEach(k=>{ const l=lanes[k], big=k===main, c=(PV[k]||ODD[k]).c;
    if(k==="risk"){ const y=l.Y(b.level*100), v=oddV(b,k); g.strokeStyle=M.rule; g.lineWidth=1; g.setLineDash([4,4]); g.beginPath(); g.moveTo(L,y); g.lineTo(X(m.end),y); g.stroke(); g.setLineDash([]); g.globalAlpha=others; g.lineWidth=2.5; g.lineJoin="round";
      for(const hot of [false,true]){ g.strokeStyle=hot?M.hot:c; g.save(); g.beginPath(); g.rect(L-4,hot?l.top-4:y,X(m.end)-L+8,hot?y-l.top+4:l.bot-y+4); g.clip(); g.beginPath(); let on=false; b.t.forEach((t,q)=>{ if(t>T||v[q]==null){ on=false; return; } g[on?"lineTo":"moveTo"](X(t),l.Y(v[q])); on=true; }); g.stroke(); g.restore(); } g.globalAlpha=1; }
    else if(k!=="score"){ const u=R.cur.usual[k], a=l.Y(Math.min(l.hi,u[1])), q=l.Y(Math.max(l.lo,u[0])); g.fillStyle=M.soft; g.fillRect(p?0:L,a,p?w:X(m.end)-L,q-a);
      if(!(R.fly===R.bed&&big)) line(g,b,k,X,l.Y,T,{lw:big?p?5:7:2.5,r:big?p?4:5.5:2.5,big:big?p?9:12:5,alpha:(R.fly===R.bed?others:1)*(b.status==="ENDED"?.7:1),hollow:big}); }
    else { g.strokeStyle=M.rule; g.lineWidth=1; g.setLineDash([4,4]); g.beginPath(); g.moveTo(L,l.Y(NEWS_LIMIT())); g.lineTo(X(m.end),l.Y(NEWS_LIMIT())); g.stroke(); g.setLineDash([]); g.globalAlpha=others; b.t.forEach((t,q)=>{ if(t<=T){ const x=X(t), y=l.Y(b.scores[q]), bw=Math.min(14,Math.max(3,W/(m.end-first)*.55)); g.fillStyle=b.scores[q]>=NEWS_LIMIT()?M.hot:c; g.fillRect(Math.max(L,Math.min(x-bw/2,X(m.end)-bw)),y,bw,l.bot-3-y); } }); g.globalAlpha=1; } });
  // one line for now, and one for the moment being pointed at
  const nx=X(T), tag=(x,s,on)=>{ g.font=`${on?"600 ":""}16px "IBM Plex Sans", Arial, sans-serif`; const sw=g.measureText(s).width, tx=Math.max(L,Math.min(x-sw/2,p?w-16-sw:X(m.end)+14-sw)); return [tx,sw]; };
  g.strokeStyle=M.ink; g.lineWidth=hv==null||hv===Math.floor(T)?2:1; g.beginPath(); const over=lanes[main].top-4; if(p) for(const l of Object.values(lanes)){ g.moveTo(nx,l.top-2); g.lineTo(nx,l.bot+2); } else { g.moveTo(nx,over); g.lineTo(nx,end); } g.stroke();
  if(b.onset!=null&&b.onset<=T){ const x=X(b.onset); g.lineWidth=2; g.setLineDash([6,5]); g.beginPath(); for(const l of Object.values(lanes)){ g.moveTo(x,l.top-2); g.lineTo(x,l.bot+2); } g.stroke(); g.setLineDash([]); }
  const same=hv==null||hv===Math.floor(T); if(!same){ const x=X(hv); g.lineWidth=2; g.beginPath(); for(const l of Object.values(lanes)){ g.moveTo(x,l.top-2); g.lineTo(x,l.bot+2); } g.stroke(); for(const k of PKEYS){ const v=b.f[k][i]; if(v==null) continue; g.fillStyle=M.bg; g.strokeStyle=PV[k].c; g.lineWidth=2.5; g.beginPath(); g.arc(x,lanes[k].Y(v),6,0,7); g.fill(); g.stroke(); } g.strokeStyle=M.ink; }
  // the time scale under everything: labels only where they fit
  const ty=end+24, busy=[], put=(x,s,on)=>{ const [tx,sw]=tag(x,s,on); if(busy.some(([a,c])=>tx<c+12&&tx+sw>a-12)) return; busy.push([tx,tx+sw]); g.fillStyle=on?M.ink:M.dim; g.fillText(s,tx,ty); };
  if(!same) put(X(hv),`Hour ${hv}`,true); put(nx,b.status==="ENDED"?`Left, hour ${Math.floor(T)}`:"Now",true); if(b.onset!=null&&b.onset<=T) put(X(b.onset),"Sepsis began",true); put(X(first),`Hour ${first}`); const span=m.end-first, st=span>48?12:span>20?6:span>9?3:1; for(let t=Math.ceil(first/st)*st;t<=T;t+=st) put(X(t),String(t));
  LANE.forEach(k=>{ const l=lanes[k], big=k===main, odd=ODD[k], c=(PV[k]||odd).c, [v,old]=odd?[oddV(b,k)[i],0]:heldAt(b.t,b.f[k],at,R.cur.hold[k]), u=R.cur.usual[k], name=(PV[k]||odd).name, lim=k==="score"?`urgent from ${NEWS_LIMIT()}`:k==="risk"?`alerts from ${(b.level*100).toFixed(1)}%`:"", txt=v==null?odd?b.status==="SEPSIS"?"none":"none yet":"no reading":odd?oddT(k,v):shown(k,v), age=old?v==null?"last "+ago(old):ago(old):"";
    g.fillStyle=c; if(p){ const y=l.y0+20; g.font=FONT(16); g.fillText(name+(v==null&&old?", "+age:old?", "+age:big?`, usual ${u[0]} to ${u[1]}`:lim?", "+lim:""),16,y); g.textAlign="right"; g.font=`600 ${v==null?16:big?26:20}px "IBM Plex Sans", Arial, sans-serif`; g.fillText(txt,w-16,y+1); g.textAlign="left"; return; }
    const x=w-side+2, half=(l.y1-l.y0)/2; if(big&&v!=null){ const px=Math.min(48,(l.y1-l.y0)*.42); g.save(); g.font=wideFont(px); g.fillText(txt,x-1,l.mid+px*.2); g.restore(); g.fillStyle=c; g.font=FONT(16); g.fillText(`${name}. ${age?age[0].toUpperCase()+age.slice(1):`Usual: ${u[0]} to ${u[1]}`}`,x,l.mid+px*.2+24); }
    else { g.font=v==null?`600 16px "IBM Plex Sans", Arial, sans-serif`:`600 24px "IBM Plex Sans", Arial, sans-serif`; const note=age||lim, y=l.mid+(note&&half>24?0:10); g.fillText(txt,x,y); const tw=g.measureText(txt).width; g.font=FONT(16); g.fillText(name,x+Math.max(64,tw+10),y-1); if(note){ g.fillStyle=M.dim; g.fillText(note,x,y+21); } } });
  // the reason points at the reading it is about
  const spot=R.at[R.bed], val=spot==null||R.fly||others<1?null:tip(pieces(b.t,b.f[main]),spot); R.ptr2=null; if(same&&val&&val[0]===spot&&!m.moving&&R.p===1&&!(p&&X(spot)>w-110)&&pointTo(g,$("#pastReason"),cv,X(spot),lanes[main].Y(val[1])-(p?7:10))) R.ptr2={t:spot,v:val[1]};
  $("#pastAt").textContent=same?"":`Showing hour ${hv}`; if(m.moving&&!R.laneRaf) R.laneRaf=requestAnimationFrame(()=>{ R.laneRaf=0; drawPast(); });
}
// Beside the chart: how the NEWS2 score adds up, and what has happened so far.
function paintRail(b){
  const over=b.status==="ENDED", [name,act]=newsBand(b), o2=/extra oxygen 2/.test(b.why); $("#nwScore").textContent=b.score??"–"; $("#nwScore").className=b.score>=5?"up":""; $("#nwDo").innerHTML=`<b>${name}</b>${act}`;
  $("#nwRows").innerHTML=PKEYS.map(k=>{ const v=b.now[k], n=b.points?.[k]; return `<tr><th scope="row">${PV[k].name}</th><td>${v==null?"no recent reading":showT(k,v).toFixed(PV[k].d)+" "+VSHORT[k][1]}</td><td class="${n>=3?"up":""}">${v==null?"–":n||0}</td></tr>`; }).join("")+(o2?"<tr><th scope='row'>Extra oxygen</th><td>yes</td><td>2</td></tr>":"");
  $("#nwNote").textContent="Consciousness isn't in this record, so the score may read low."+(b.missing?.length?" Missing readings count as 0.":"");
  const ev=eventsOf(R.cur).filter(e=>e.bed===b.bed).reverse(), h=ev.slice(0,8).map(e=>`<li class="${e.kind}"><button type="button" data-t="${Math.ceil(e.t)}">Hour ${Math.ceil(e.t)}</button><span>${e.kind==="ALERT"?"SI raised an ALERT":e.kind==="SEPSIS"?"Sepsis began":"NEWS2 asked for a check"}</span></li>`).join("")||"<li class='nil'>No warnings so far.</li>", box=$("#pastEvents");
  if(box.dataset.h!==h){ box.dataset.h=h; box.innerHTML=h; box.querySelectorAll("button").forEach(e=>e.onclick=()=>{ runPlay(false); askHour(+e.dataset.t); }); }
  const more=b.why.slice(Math.max(0,b.why.indexOf("NEWS2 score"))).replace(/^NEWS2 score [^.]*\.\s*/,"").replace(/ ?Not counted, no recent reading: [^.]*\.$/,""); $("#pastWhy").textContent=over?"This patient's record has ended.":byAI()?"":more;
}
// The six beds across the top of the Patient and Care pages, so changing patient never means going back.
function paintPick(id="bedPick"){ const box=$("#"+id), beds=[...R.cur.beds].sort((a,b)=>a.bed<b.bed?-1:1), h=beds.map(b=>`<button type="button" class="${b.status}${b.bed===R.bed?" on":""}" aria-pressed="${b.bed===R.bed}" data-bed="${b.bed}" title="${wordOf(b)}"><i aria-hidden="true"></i>${b.bed}<span class="sr">, ${wordOf(b)}</span></button>`).join("");
  if(box.dataset.h===h) return; const at=document.activeElement?.closest?.(".bedpick button")?.dataset.bed; box.dataset.h=h; box.innerHTML=h; box.querySelectorAll("button").forEach(e=>e.onclick=()=>{ if(R.bed===e.dataset.bed) return; R.bed=e.dataset.bed; R.hover=null; id==="carePick"?showCare():showPast(); }); if(at) box.querySelector(`[data-bed="${at}"]`)?.focus({preventScroll:true}); }
function paintPast(){
  paintPick();
  const b=R.cur.beds.find(x=>x.bed===R.bed); if(!b) return; window.aiPatient?.(b); $("#pastName").textContent=b.bed; const h=markOf(b), tg=$("#pastTag"); if(tg.dataset.h!==h){ tg.dataset.h=h; tg.innerHTML=h; } $("#pastBody").className=b.status;
  $("#pastSay").textContent=sayOf(b); $("#pastReason").textContent=reasonOf(b).text; $("#pastWho").textContent=personOf(b); paintRail(b);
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
function rowSpot(bed){ const q=wardLine(bed), m=q?._map; if(!m||!q.el.clientWidth) return null; const r=place(q.el), Y=m.Y; return {k:m.k,t0:m.t0,lw:3.5,x:t=>r.x+m.X(t),y:v=>r.y+Y(v)}; }
function chartSpot(k){ const m=pastMap(); if(!m.w) return null; const r=place(m.cv); return {k,t0:0,lw:k===m.main?6:2.5,x:t=>r.x+m.X(t),y:v=>r.y+m.lanes[k].Y(v)}; }
// One small line of the chosen patient: across the Care page, and beside the menu on Evidence and Settings.
function strip(cv, b, mini){
  const w=cv.clientWidth, h=cv.clientHeight, dpr=Math.min(2,devicePixelRatio||1); if(!w||!b?.t.length) return cv._map=null; const g=cv.getContext("2d"), W=Math.round(w*dpr), H=Math.round(h*dpr); if(cv.width!==W||cv.height!==H){ cv.width=W; cv.height=H; } g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const k=b.main, T=Math.min(R.T,b.t.at(-1)), span=Math.max(4,Math.min(SPAN,T-b.t[0])), t0=T-span, side=mini?0:phoneW()?0:300, pad=mini?6:phoneW()?16:24, X=t=>(mini?pad:0)+(t-t0)/span*(w-side-pad*(mini?2:1)), [lo,hi]=closeScale(k,b,t0,T), top=mini?5:phoneW()?34:16, Y=v=>h-(mini?5:14)-(v-lo)/(hi-lo)*(h-top-(mini?5:14)), lw=mini?2:phoneW()?4:5;
  g.fillStyle=M.soft; if(!mini) band(g,b,k,X,Y,0,X(T),0,h,lo,hi); if(R.fly!==b.bed) line(g,b,k,X,Y,T,{lw,r:mini||isSim()?0:4,big:mini?4:9,hollow:!mini,c:PV[k].c}); cv._map={k,t0,X,Y,lw,cv};
  if(!mini){ const v=b.now[k], txt=v==null?"no reading":shown(k,v); g.fillStyle=PV[k].c; if(phoneW()){ g.font=FONT(16); g.fillText(`${PV[k].name} ${txt}`,16,18); } else { const x=w-side+18; g.save(); g.font=v==null?FONT(20):wideFont(44); g.fillText(txt,x,h/2+16); g.restore(); g.fillStyle=PV[k].c; g.font=FONT(16); g.fillText(PV[k].name,x+2,h/2+42); } }
  return cv._map;
}
const boardBed = () => R.cur?.beds.find(b=>b.bed===(isSim()?S.name:R.bed));                 // the open patient, if they are on the board
function chosen(){ const a=R.cur.beds.map(b=>b.bed); return (a.includes(R.bed)&&R.centre.includes(R.bed)?R.bed:null)||R.centre[0]||(a.includes(R.bed)?R.bed:a[0]); }
function drawCare(){ const b=S.wardView==="real"?null:boardBed(), cv=$("#careCv"); cv.hidden=!b; if(b) strip(cv,b); }
function showCare(){ if(!R.cur.beds.some(b=>b.bed===R.bed)) R.bed=chosen(); $("#noCare").hidden=true; $("#careBody").hidden=false; paintPick("carePick"); renderCare(); renderScores(); }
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
  const done=()=>{ R.fly=null; drawAll(); }; if(b) fly(bed,a,{...b},done); else done(); document.querySelector(`#beds [data-key="past-${bed}"]`)?.focus({preventScroll:true}); return true;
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
  if(h!=null){ e.preventDefault(); e.stopPropagation(); runPlay(false); askHour(h); } else if(e.code==="Space"&&!e.target.closest("button:not(.bt .open)")){ e.preventDefault(); e.stopPropagation(); runPlay(!R.playing); }
  else if(e.key==="Escape"&&PATIENT_TABS.includes(tabNow())) go("ward");
  else if((e.key==="ArrowDown"||e.key==="ArrowUp")&&e.target.closest(".bt")){ const a=$$("#beds .bt .open"), i=a.indexOf(e.target)+(e.key==="ArrowDown"?1:-1); if(a[i]){ e.preventDefault(); a[i].focus({preventScroll:true}); } }
},true);
addEventListener("keyup",e=>{ if(e.code==="Space"&&e.target.matches?.(".bt .open")) e.preventDefault(); },true);      // on a bed, Space plays and Enter opens
$("#pastCare").onclick=()=>go("care");
$("#fSeen").onclick=markSeen; $("#nextUnseen").onclick=nextUnseen; $("#fAlerts").onclick=e=>{ const x=e.target.closest("button"); if(x){ runPlay(false); askHour(+x.dataset.t); } };
$$("#fSpan button").forEach(x=>x.onclick=()=>{ R.span=+x.dataset.h; paintFocus(); }); $("#fOpen").onclick=()=>isSim()?openBed(R.painted):openPast(R.painted); $("#fCare").onclick=()=>{ if(isSim()) return openBed(R.painted,{tab:"care"}); R.bed=R.painted; go("care"); };
$("#skip").onclick=()=>{ runPlay(false); askHour(R.hour+6); };
addEventListener("resize",layout);
// Starts the Ward. Without the records on this computer it says so. It never fills the beds with invented patients.
async function startWard(){
  try{ if(PLACE) RR.now.bed=PLACE.bed; await askHour(PLACE?.t??12); S.wardMsg=""; $("#noReal").hidden=true; renderAll(); }
  catch(err){ S.wardMsg="No patient records on this computer"; $("#toolsBtn").hidden=true; $("#noReal").hidden=false; $("#noWhy").textContent=err.message; renderAll(); }
  hideSplash();
}
addEventListener("DOMContentLoaded",boot);      // after live.js and ask.js too: on a busy computer the ward could start before them and stay blank
