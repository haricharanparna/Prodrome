"use strict";
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const S = {wardView:"now", data:null, meta:null, now:0, hover:null, playing:false, timer:null, vsel:["hr","resp_rate","spo2","t_core"], vmode:"raw", filter:"all"};
const KEY = ["hr","resp_rate","spo2","t_core"];                // the four vital signs most people know; the rest are in the charts
const GROUP_OF = {hr:"pulse",rmssd:"pulse",sdnn:"pulse",spo2:"pulse",perf_index:"pulse",pulse_amp_var:"pulse",t_core:"temp",t_periph:"temp",t_gradient:"temp",resp_rate:"breath",activity:"breath",temp_trend:"derived",rr_var:"derived",rel_tachy:"derived"};
// Every graph is a black monitor panel, the same in light and dark mode. Trace colours name the vital sign and never mean good or bad.
const M = {bg:"#000000", ink:"#f5f5f5", dim:"#b8b8b8", grid:"#262626", band:"#333333", idle:"#5e5e5e", hr:"#4be07a", spo2:"#45d6ee", breath:"#f5e663", temp:"#ff93be", get alert(){return css("--alertline")}, get review(){return css("--review")}};
const GCOL = {pulse:M.hr, temp:M.temp, breath:M.breath, derived:M.ink}, VCOL = f => f==="spo2"?M.spo2:GCOL[GROUP_OF[f]]||M.ink;
const FONT = px => `${px}px "IBM Plex Sans", Arial, sans-serif`;
const phone = () => matchMedia("(max-width:880px)").matches;
const GNAME = {pulse:"Pulse board",temp:"Temperature",breath:"Breathing (camera)",derived:"Trends over time"};
const VNAME = {hr:"Heart rate",resp_rate:"Breathing rate",spo2:"Oxygen (SpO₂)",t_core:"Temperature"};
const CONDN = {copd:"COPD",diabetes:"Diabetes",immunosuppressed:"Weak immunity",recent_surgery:"Recent surgery",beta_blocker:"Beta blocker",antipyretic:"Paracetamol",steroids:"Steroids"};
const SKIN = ["#f6dcc7","#eac3a0","#d3a27a","#a87650","#7a4f31","#4a2f1f"];
const fmt = (v,d=1) => v==null||!isFinite(v) ? "–" : (+v).toFixed(d);


const setHH=()=>document.documentElement.style.setProperty("--hh",$("header").offsetHeight+"px");
setHH(); addEventListener("resize",setHH);

/* ---------------- opening screen: gone as soon as the ward is ready */
function hideSplash(){ const sp=$("#splash"); if(!sp||sp.classList.contains("gone")) return; sp.classList.add("gone"); setTimeout(()=>sp.remove(),400); }
setTimeout(hideSplash,8000);                                 // never block the app for long

/* ================= Scores calculator: tap-to-select, live results (NEWS2 Scale 1, qSOFA, SIRS) */
const SCORE_DEF = {
  news2:{name:"NEWS2", items:[
    {id:"rr",  label:"Breathing rate (/min)", opts:[["≤8",3],["9–11",1],["12–20",0],["21–24",2],["≥25",3]]},
    {id:"spo2",label:"SpO₂ (%), Scale 1",     opts:[["≤91",3],["92–93",2],["94–95",1],["≥96",0]]},
    {id:"o2",  label:"Air or oxygen",         opts:[["Air",0],["Oxygen",2]]},
    {id:"sbp", label:"Systolic BP (mmHg)",    opts:[["≤90",3],["91–100",2],["101–110",1],["111–219",0],["≥220",3]]},
    {id:"hr",  label:"Pulse (/min)",          opts:[["≤40",3],["41–50",1],["51–90",0],["91–110",1],["111–130",2],["≥131",3]]},
    {id:"acvpu",label:"Consciousness",        opts:[["Alert",0],["New confusion, V, P or U",3]]},
    {id:"temp",label:"Temperature (°C)",      opts:[["≤35.0",3],["35.1–36.0",1],["36.1–38.0",0],["38.1–39.0",1],["≥39.1",2]]},
  ]},
  qsofa:{name:"qSOFA", items:[
    {id:"rr",  label:"Breathing rate ≥ 22/min",     opts:[["No",0],["Yes",1]]},
    {id:"ment",label:"Altered mental state",        opts:[["No",0],["Yes",1]]},
    {id:"sbp", label:"Systolic BP ≤ 100 mmHg",      opts:[["No",0],["Yes",1]]},
  ]},
  sirs:{name:"SIRS", items:[
    {id:"temp",label:"Temperature > 38 °C or < 36 °C", opts:[["No",0],["Yes",1]]},
    {id:"hr",  label:"Heart rate > 90/min",            opts:[["No",0],["Yes",1]]},
    {id:"rr",  label:"Breathing > 20/min or PaCO₂ < 32 mmHg", opts:[["No",0],["Yes",1]]},
    {id:"wbc", label:"WBC > 12 or < 4 ×10⁹/L (or > 10% bands)", opts:[["No",0],["Yes",1]]},
  ]},
};
let SC = {news2:{}, qsofa:{}, sirs:{}};
function scoreOf(k){ const d=SCORE_DEF[k], v=SC[k]; const picked=d.items.filter(i=>v[i.id]!=null);
  return {total:picked.reduce((a,i)=>a+i.opts[v[i.id]][1],0), n:picked.length, of:d.items.length,
          any3:k==="news2"&&picked.some(i=>i.opts[v[i.id]][1]===3)}; }
function scoreMeaning(k,r){
  if(k==="news2") return r.total>=7?["High risk: urgent clinical response",1]:r.total>=5?["Medium risk: urgent ward review",1]:r.any3?["Low–medium: a single 3, urgent ward review",1]:["Low risk: continue routine monitoring",0];
  return r.total>=2 ? [k==="qsofa"?"Positive: higher risk of poor outcome, assess for sepsis":"Positive: meets SIRS, consider infection",1] : ["Negative (does not rule sepsis out)",0];
}
function renderScores(){
  const box=$("#scoreCards");
  if(!box.dataset.built){ box.dataset.built=1;
    box.innerHTML=Object.entries(SCORE_DEF).map(([k,d])=>`<div class="card"><h2>${d.name}</h2>${d.items.map(i=>`<div class="sitem"><div class="lab">${i.label}<span class="pts" data-pts="${k}-${i.id}"></span></div>
      <div class="sseg" role="group" aria-label="${d.name}: ${i.label}">${i.opts.map((o,j)=>`<button type="button" data-k="${k}" data-i="${i.id}" data-j="${j}" aria-pressed="false">${o[0]}</button>`).join("")}</div></div>`).join("")}</div>`).join("");
    box.addEventListener("click",e=>{ const b=e.target.closest(".sseg button"); if(!b) return; const {k,i,j}=b.dataset;
      SC[k][i] = SC[k][i]===+j ? null : +j; renderScores(); });
  }
  $$("#scoreCards .sseg button").forEach(b=>b.setAttribute("aria-pressed", SC[b.dataset.k][b.dataset.i]===+b.dataset.j));
  $$("#scoreCards [data-pts]").forEach(e=>{ const [k,i]=e.dataset.pts.split("-"), it=SCORE_DEF[k].items.find(x=>x.id===i), j=SC[k][i];
    e.textContent = j==null ? "" : `+${it.opts[j][1]}`; });
  $("#scoreBar").innerHTML=Object.keys(SCORE_DEF).map(k=>{ const r=scoreOf(k), [m,c]=scoreMeaning(k,r), full=r.n===r.of;
    return `<div class="sr1 ${r.n&&c?"hot":""}"><div class="n">${SCORE_DEF[k].name}</div><div class="v">${r.n?r.total:"–"}<small> / ${k==="news2"?20:r.of}</small></div>
      <div class="m">${r.n?(full?m:"Provisional: "+m):"Not started"}</div>${full?"":`<div class="todo">${r.of-r.n} item${r.of-r.n===1?"":"s"} left</div>`}</div>`; }).join("");
  $("#scFill").disabled=!S.data&&!pastCare();
  $("#scFill").title=S.data||pastCare()?"Copy the open patient's latest readings":"Open a patient first";
}
function bucket(v,cuts){ if(v==null||!isFinite(v)) return null; for(let i=0;i<cuts.length;i++) if(v<=cuts[i]) return i; return cuts.length; }
$("#scFill").onclick=()=>{
  const past=pastCare(); if(!S.data&&!past) return; const o=latestObs(), f=past?{}:S.data.records[S.now].f;
  const hr=o.hr??f.hr, rr=o.rr??f.resp_rate, t=o.temp??f.t_core, sbp=o.sbp, spo2=o.spo2??f.spo2, avpu=o.avpu||(past?null:"A"), o2=past?null:!!o.o2, wbc=o.wbc;
  SC.news2={rr:bucket(rr,[8,11,20,24]), spo2:bucket(spo2,[91,93,95]), o2:o2==null?null:o2?1:0, sbp:bucket(sbp,[90,100,110,219]),
            hr:bucket(hr,[40,50,90,110,130]), acvpu:avpu==null?null:avpu==="A"?0:1, temp:bucket(t==null?null:Math.round(t*10)/10,[35.0,36.0,38.0,39.0])};
  SC.qsofa={rr:rr==null?null:+(rr>=22), ment:avpu==null?null:avpu==="A"?0:1, sbp:sbp==null?null:+(sbp<=100)};
  SC.sirs={temp:t==null?null:+(t>38||t<36), hr:hr==null?null:+(hr>90), rr:rr==null?null:+(rr>20), wbc:wbc==null?null:+(wbc>12||wbc<4)};
  renderScores();
};
$("#scClear").onclick=()=>{ SC={news2:{},qsofa:{},sirs:{}}; renderScores(); };

/* ================= Sticky hour-1 bundle bar (shown on every patient page once an ALERT has fired) */
const PATIENT_TABS=["patient","care"];
function renderBundleBar(tab){
  const bar=$("#bundleBar"); let fa=null, B=[]; paintClock();
  try{ B=BUNDLE; fa=S.data?firstAlertT():null; }catch{ bar.hidden=true; return; }
  if(fa==null || !PATIENT_TABS.includes(tab)){ bar.hidden=true; return; }
  const since=bundleSince(fa), done=B.filter(b=>S.care.done[b.id]!=null).length, late=done<B.length&&since>1;
  const key=S.runId+"-late"; if(late&&!S[key]){ S[key]=1; if(SET.nLate) notify("ALERT","The sepsis checklist is not finished after one hour."); }
  const alert=nowKind(S.data.records[S.now].status,stale())==="ALERT"; bar.hidden=tab!=="patient"||(alert&&!done);      // on ALERT the button above opens it
  const html=`Checklist: ${done} of ${B.length} done.${alert?"":` <button class="lk" data-key="openlist" onclick="go('care')">Open the checklist</button>`}`;
  if(bar.dataset.h!==html){ bar.dataset.h=html; bar.innerHTML=html; }
}

/* ---------------- Patient tab: quick-start presets and a live plain-language summary */
const PRESETS = {
  typical:{age:45,sex:"F",skin_tone:3,scenario:"sepsis",onset_hour:20,severity:0.8,source:"",hypothermic:false,checks:[]},
  older:{age:82,sex:"M",skin_tone:2,scenario:"sepsis",onset_hour:18,severity:1.0,source:"urinary",hypothermic:true,checks:[]},
  beta:{age:63,sex:"M",skin_tone:3,scenario:"sepsis",onset_hour:20,severity:0.85,source:"",hypothermic:false,checks:["beta_blocker"]},
  copd:{age:71,sex:"F",skin_tone:2,scenario:"sepsis",onset_hour:22,severity:0.85,source:"chest",hypothermic:false,checks:["copd"]},
  dark:{age:38,sex:"F",skin_tone:6,scenario:"sepsis",onset_hour:20,severity:0.8,source:"",hypothermic:false,checks:[]},
  well:{age:52,sex:"M",skin_tone:4,scenario:"control",onset_hour:20,severity:0.8,source:"",hypothermic:false,checks:[]},
};
const CHECK_NAMES=["copd","diabetes","immunosuppressed","recent_surgery","beta_blocker","antipyretic","steroids"];
function applyPreset(k){
  const p=PRESETS[k], f=$("#form"), fire=(el,ev="input")=>el&&el.dispatchEvent(new Event(ev,{bubbles:true}));
  f.age.value=p.age; fire(f.age);
  $(`[name=sex][value=${p.sex}]`).checked=true;
  const st=$(`[name=skin_tone][value="${p.skin_tone}"]`); if(st){ st.checked=true; fire(st,"change"); }
  const sc=$(`[name=scenario][value=${p.scenario}]`); sc.checked=true; fire(sc,"change");
  f.onset_hour.value=p.onset_hour; fire(f.onset_hour); f.severity.value=p.severity; fire(f.severity);
  f.source.value=p.source; f.hypothermic.checked=p.hypothermic;
  CHECK_NAMES.forEach(n=>{ const c=f[n]; if(c){ c.checked=p.checks.includes(n); fire(c,"change"); } });
  if(p.checks.length) $("#history").open=true;
  $$("#presets .preset").forEach(b=>b.classList.toggle("on",b.dataset.p===k));
  formSummary(); try{ drawPreview(); }catch{}
}
$$("#presets .preset").forEach(b=>b.onclick=()=>applyPreset(b.dataset.p));
function formSummary(){
  const f=$("#form"); if(!f) return; const fd=new FormData(f);
  const roman=["I","II","III","IV","V","VI"][(+fd.get("skin_tone")||3)-1], sex=fd.get("sex")==="M"?"man":"woman";
  const cond=CHECK_NAMES.filter(n=>fd.has(n)).map(n=>(typeof CONDN!=="undefined"&&CONDN[n])||n);
  const sep=fd.get("scenario")==="sepsis", sev=+fd.get("severity"), sevW=sev<0.65?"mild":sev<0.9?"moderate":"severe";
  const src={chest:"a chest",urinary:"a urinary",abdominal:"an abdominal",skin:"a skin"}[fd.get("source")]||"an";
  $("#formSum").innerHTML = `${fd.get("name")?`<b>${fd.get("name").replace(/[<>&]/g,"")}</b>, a`:"A"} <b>${fd.get("age")||"?"}-year-old ${sex}</b>, skin type ${roman}${cond.length?`, with ${cond.join(", ").toLowerCase()}`:""}.<br>`
    + (sep ? `Develops <b>${sevW} sepsis</b> from ${src} infection at <b>hour ${fd.get("onset_hour")}</b>${f.hypothermic.checked?", with a falling temperature":""}.`
           : `<b>Stays well</b> for the whole stay.`)
    + ` Monitored for ${fd.get("hours")||36} h.`;
}
$("#form").addEventListener("input",()=>{ formSummary(); $$("#presets .preset").forEach(b=>b.classList.remove("on")); });
$("#form").addEventListener("change",formSummary);
setTimeout(formSummary);

/* ---------------- tabs */
// Every old page name still works: it opens the right tab and scrolls to that part.
const PART_OF = {monitor:["patient"], vitals:["patient","vitals"], records:["patient","records"], why:["patient","why"], compare:["patient","compare"], alerts:["patient","alerts"],
  medlog:["care","medlog"], handover:["care","handover"], scores:["care","scores"],
  model:["evidence","model"], fairness:["evidence","fairness"], limits:["evidence","limits"], about:["evidence","about"]};
const TABS = ["ward","patient","care","evidence","settings"];
const tabNow = () => $$("main>section").find(x=>!x.hidden)?.id;
function showTab(id){
  if(id==="details") return openDemo();
  const [tab,part]=PART_OF[id]||[id];
  $$("nav button[data-tab]").forEach(b=>b.setAttribute("aria-selected", b.dataset.tab===tab));
  $$("main>section").forEach(s=>s.hidden = s.id!==tab); document.documentElement.classList.toggle("screen",["ward","patient","care"].includes(tab));
  const fold=part&&document.getElementById(part); if(fold?.tagName==="DETAILS") fold.open=true; const more=fold?.querySelector(":scope>div>details.more"); if(more&&part==="why") more.open=true;
  history.replaceState(null,"","#"+id); PAINTED.clear();
  scrollTo(0,0); renderAll(); if(tab==="patient") reveal();
  const el=part&&document.getElementById(part); if(el&&el.offsetParent) el.scrollIntoView();
}
// Same as showTab, with a short slide between pages. Pages further down the menu come from below, earlier ones from above.
const calm = () => document.documentElement.dataset.motion==="reduce"||document.hidden;
function swap(change, dir=1){
  if(calm()||!document.startViewTransition) return change();
  document.documentElement.style.setProperty("--dir",dir); const t=document.startViewTransition(change);
  t.ready.catch(()=>{}); t.finished.catch(()=>{});            // a quick second click skips the first slide
}
// Opening a folded part draws it.
document.addEventListener("toggle",e=>{ if(e.target.tagName!=="DETAILS") return; if(e.target.id==="demoMore"){ syncSliders(); drawPreview(); } else if(e.target.open){ PAINTED.clear(); renderAll(); } },true);
function go(id){
  const to=(PART_OF[id]||[id])[0], from=tabNow();
  if(id==="details"||to===from) return showTab(id);
  if(id==="ward"&&from==="patient"&&(pastTab(from)?backToWard():growBack())) return;
  if(from==="ward"&&PATIENT_TABS.includes(to)&&S.wardView!=="real"&&R.cur){                    // always the patient chosen in the Ward
    const bed=chosen(); if(!isSim()){ if(id==="patient") return openPast(bed); R.bed=bed; }
    else if(bed!==S.name&&(R.pick||!S.data||S.ward.beds.some(b=>b.bed===S.name))) return openBed(bed,{tab:to});
    else if(S.data&&bed===S.name&&!S.isLive){ const i=S.data.records.filter(r=>r.t<=R.hour+1e-6).length-1; if(i>=0) setNow(i); if(id==="patient") return growOpen(bed,()=>showTab(id)); }
  }
  if(from==="ward"&&S.wardView==="now"&&R.cur) R.bed=chosen();                                  // Evidence and Settings bring the line along too
  travel(()=>showTab(id),to);
}
$$("nav button[data-tab]").forEach(b=>b.onclick=()=>go(b.dataset.tab));
addEventListener("hashchange",()=>{ const h=location.hash.slice(1); if(S.meta&&(TABS.includes(h)||PART_OF[h])) go(h); });      // a link or a typed address
function openDemo(){ const d=$("#demo"); if(!d.open) d.showModal(); formSummary(); syncSliders(); }
$$(".demoBtn").forEach(b=>b.onclick=openDemo); $("#demoClose").onclick=()=>$("#demo").close();

/* ---------------- form */
$("#swatches").innerHTML = SKIN.map((c,i)=>`<label title="Type ${i+1}"><input type="radio" name="skin_tone" value="${i+1}" ${i==2?"checked":""}><span style="background:${c};color:${i>2?"#fff":"#111412"}">${["I","II","III","IV","V","VI"][i]}</span></label>`).join("");
const sevName = v => v<0.65?"mild":v<0.9?"moderate":"severe";
$("#onset_hour").oninput = e=>{$("#onsetV").textContent=e.target.value; paintRange(e.target);};
$("#severity").oninput = e=>{$("#sevV").textContent=sevName(+e.target.value); paintRange(e.target);};
setTimeout(()=>{ paintRange($("#onset_hour")); $("#severity").dispatchEvent(new Event("input")); });
$("#hours").oninput = e=>{const h=+e.target.value||36; $("#onset_hour").max=Math.max(10,h-2); $("#onsetV").textContent=$("#onset_hour").value;};
$$("input[name=scenario]").forEach(r=>r.onchange=()=>$("#sepsisOpts").style.display = r.value==="sepsis"&&r.checked||$("input[name=scenario]:checked").value==="sepsis"?"":"none");
try{const saved=JSON.parse(sessionStorage.getItem("prodrome-form")||"{}");for(const[k,v]of Object.entries(saved)){const el=$(`[name=${k}]`);if(!el)continue;if(el.type==="radio")$(`[name=${k}][value="${v}"]`)?.click();else if(el.type==="checkbox")el.checked=!!v;else el.value=v;}}catch{}

$("#form").onsubmit = async e=>{
  e.preventDefault();
  const fd = new FormData(e.target), body = Object.fromEntries(fd.entries());
  for(const k of ["beta_blocker","hypothermic","copd","diabetes","immunosuppressed","recent_surgery","antipyretic","steroids"]) body[k]=fd.has(k);
  sessionStorage.setItem("prodrome-form", JSON.stringify(body));   // this browser tab only
  const btn=$("#run"); btn.disabled=true; btn.innerHTML='<span class="spin"></span>Starting…';
  $("#runMsg").textContent = body.mode==="raw" ? "Full signal path takes about 25 seconds." : "";
  try{
    const r = await fetch("/api/simulate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const j = await r.json(); if(!r.ok) throw new Error(j.error||r.status);
    $("#demo").close(); swap(()=>openRun(j, body.name.trim(), body.scenario));
  }catch(err){ $("#runMsg").textContent = "Couldn't run the simulation: "+err.message; }
  finally{ btn.disabled=false; btn.textContent="Start"; }
};
// What has been ticked, given or typed in for each patient. It stays in this tab only, and opening another page or patient doesn't lose it.
const newCare = () => ({done:{}, meds:[], bp:[], skip:{}, opened:null}), CARES = {};
function openRun(j, name, scenario, at, tab){
    if(scenario!=="live") S.isLive=false;
    S.data = j; S.name = name||""; S.now = 0; S.runId = Date.now().toString(36); S.care = (at!=null&&CARES[S.seed+S.name]) || newCare(); if(at!=null) CARES[S.seed+S.name]=S.care; S.bpAnyway=false; $("#check1").dataset.key0=""; S.lastKind = null;
    $("#scrub").max = j.records.length-1;
    const i = j.info; if((tab||"monitor")!=="care"){ S.wardView="sim"; markView(); }
    S.reveal=!S.grow; S.hover=null;
    // Open at the moment the ward shows, so the page says the same as the bed's strip. Without one, at the latest reading.
    play(false); setNow(at==null?j.records.length-1:j.records.filter(r=>r.t<=at+1e-6).length-1); showTab(tab||"monitor");
}

/* ---------------- time / replay */
function paintRange(el){ const p=((+el.value-(+el.min||0))/((+el.max||100)-(+el.min||0)||1))*100; el.style.setProperty("--pct",p+"%"); }
function paintScrub(){                                          // the bar under the monitor: hard blocks of status colour over the whole stay
  const recs=S.data.records, n=Math.max(2,recs.length), col=k=>k==="ALERT"?M.alert:k==="REVIEW"?M.review:k==="LOST"||k==="UNKNOWN"?M.dim:M.idle, stops=[]; let k0=kind(recs[0].status), i0=0;
  for(let i=1;i<=n;i++){ const k=i<n?kind((recs[i]||recs[0]).status):null; if(k!==k0){ stops.push(`${col(k0)} ${i0/(n-1)*100}% ${Math.min(100,i/(n-1)*100)}%`); k0=k; i0=i; } }
  $("#scrub").style.setProperty("--track",`linear-gradient(90deg,${stops.join(",")})`);
}
function setNow(i){
  if(!S.data) return; const n=S.data.records.length;
  S.now = Math.max(0,Math.min(n-1,i|0)); $("#scrub").value=S.now;
  const t=S.data.records[S.now].t; $("#clock").textContent=`${t.toFixed(1)} h`;
  paintScrub();
  if(["patient","care"].includes(tabNow())) renderAll(); else paintPill();      // the other tabs don't follow the replay
  announce(); $("#scrub").setAttribute("aria-valuetext",`${t.toFixed(1)} hours, ${KTEXT[kind(S.data.records[S.now].status)]}`);
}
function play(on){
  S.playing = on ?? !S.playing; $("#play").textContent = S.playing?"Pause":"Play"; $("#play").classList.toggle("on",S.playing); $("#play").setAttribute("aria-label",S.playing?"Pause replay":"Play replay");
  clearInterval(S.timer);
  if(S.playing){ if(S.now>=S.data.records.length-1) setNow(0);
    S.timer=setInterval(()=>{ if(S.now>=S.data.records.length-1) return play(false); setNow(S.now + +$("#speed").value); }, 60); } else if(S.data&&tabNow()==="patient") drawMon();
}
$("#play").onclick=()=>play(); $("#toEnd").onclick=()=>{play(false);setNow(1e9)};
$("#scrub").oninput=e=>{play(false);setNow(+e.target.value)};


/* ---------------- chart engine */
function setup(cv){
  const dpr=devicePixelRatio||1, w=cv.clientWidth, h=+(cv.dataset.h||(cv.dataset.h=cv.getAttribute("height")));   // keep the wanted height: setting cv.height changes the attribute
  const W=Math.round(w*dpr), H=Math.round(h*dpr); if(cv.width!==W||cv.height!==H){cv.width=W; cv.height=H; cv.style.height=h+"px";}
  const g=cv.getContext("2d"); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h); return {g,w,h};
}
function rgba(c,a){ // hex or css var value -> rgba string
  c=c.trim(); if(c.startsWith("#")){ let h=c.slice(1); if(h.length===3) h=[...h].map(x=>x+x).join(""); h=h.slice(0,6);
    const n=parseInt(h,16); return `rgba(${n>>16&255},${n>>8&255},${n&255},${a})`; } return c; }
function chart(cv, {series, ymin, ymax, tmax, vlines=[], hlines=[], yfmt=v=>fmt(v,1), pad, upto, axes=true}){
  if(!cv.clientWidth) return;                                 // folded away
  tmax=Math.max(tmax,1/12); const named=series.some(s=>s.name), {g,w,h}=setup(cv); pad=pad||{l:50,r:named?(w<500?82:130):18,t:26,b:32};
  const X=t=>pad.l+t/tmax*(w-pad.l-pad.r), Y=v=>h-pad.b-(Math.max(ymin,Math.min(ymax,v))-ymin)/(ymax-ymin||1)*(h-pad.t-pad.b), top=pad.t, bot=h-pad.b, dots=[], names=[];
  g.fillStyle=M.bg; g.fillRect(0,0,w,h); g.lineJoin="round"; g.font=FONT(14); g.fillStyle=M.dim; g.strokeStyle=M.grid; g.lineWidth=1;
  if(axes){ for(let k=0;k<=2;k++){ const v=ymin+(ymax-ymin)*k/2, y=Math.round(Y(v))+.5; g.beginPath(); g.moveTo(pad.l,y); g.lineTo(w-pad.r,y); g.stroke(); g.textAlign="right"; g.fillText(yfmt(v),pad.l-8,y+5); }
    g.textAlign="center"; const step=tmax>48||w<500?12:6; for(let t=0;t<=tmax;t+=step) g.fillText(t+" h",X(t),h-9); }
  for(const l of hlines){ const y=Math.round(Y(l.v))+.5; g.strokeStyle=M.dim; g.setLineDash([2,5]); g.beginPath(); g.moveTo(pad.l,y); g.lineTo(w-pad.r,y); g.stroke(); g.setLineDash([]);
    if(l.label){ g.textAlign="left"; g.fillStyle=M.bg; g.fillRect(pad.l+2,y-20,g.measureText(l.label).width+8,18); g.fillStyle=M.dim; g.fillText(l.label,pad.l+6,y-6); } }
  for(const s of series){ const pts=s.pts.filter(p=>upto==null||p[0]<=upto); let on=false, last=-1, end=null; g.beginPath();
    for(const p of pts){ if(p[1]==null||!isFinite(p[1])){ on=false; continue; } if(s.gap&&p[0]-last>s.gap) on=false;
      const x=X(p[0]), y=Y(p[1]); if(on&&s.step) g.lineTo(x,end[1]); g[on?"lineTo":"moveTo"](x,y); if(!on) g.lineTo(x+.01,y); on=true; last=p[0]; end=[x,y]; }
    g.strokeStyle=s.color; g.lineWidth=s.width||2; g.lineCap="round"; g.setLineDash(s.dash||[]); g.stroke(); g.setLineDash([]); g.lineCap="butt";
    if(s.name&&end) names.push([s.name,end[1],s.color]);
    if(S.hover!=null){ let b=null; for(const p of pts) if(p[1]!=null&&isFinite(p[1])&&(!b||Math.abs(p[0]-S.hover)<Math.abs(b[0]-S.hover))) b=p; if(b) dots.push([X(b[0]),Y(b[1]),s.color]); } }
  names.sort((a,b)=>a[1]-b[1]).forEach((n,i,a)=>{ if(i) n[1]=Math.max(n[1],a[i-1][1]+17); }); const over=names.length?Math.max(0,names.at(-1)[1]-bot):0;
  g.font=FONT(15); g.textAlign="left"; for(const [n,y,c] of names){ g.fillStyle=c; g.fillText(n,w-pad.r+8,y-over+5); }
  for(const l of vlines){ const x=X(l.t); g.strokeStyle=l.color||M.ink; g.lineWidth=l.width||1.5; g.setLineDash(l.dash||[]); g.beginPath(); g.moveTo(x,l.label?8:top); g.lineTo(x,bot); g.stroke(); g.setLineDash([]);
    if(l.label){ g.font=FONT(14); g.fillStyle=M.ink; const right=x+g.measureText(l.label).width+8<w; g.textAlign=right?"left":"right"; g.fillText(l.label,x+(right?6:-6),18); } }
  if(S.hover!=null&&dots.length){ const x=X(S.hover); g.strokeStyle=M.ink; g.lineWidth=1; g.beginPath(); g.moveTo(x,top); g.lineTo(x,bot); g.stroke();
    for(const [a,b,c] of dots){ g.fillStyle=M.bg; g.strokeStyle=c; g.lineWidth=2.5; g.beginPath(); g.arc(a,b,5,0,7); g.fill(); g.stroke(); } }
  cv._x2t = x => (x-pad.l)/(w-pad.l-pad.r)*tmax;
}
function hookHover(cv, tipFn){
  if(cv._hooked) return; cv._hooked=true;
  cv.addEventListener("mousemove",e=>{ if(!S.data)return; const r=cv.getBoundingClientRect(); const t=cv._x2t(e.clientX-r.left);
    const recs=S.data.records; if(t<0||t>recs.at(-1).t){S.hover=null;$("#tip").style.display="none";renderAll();return;}
    const i=Math.min(recs.length-1,Math.max(0,Math.round(t/stepH(recs)))); S.hover=recs[i].t; renderAll();
    const tip=$("#tip"); tip.innerHTML=tipFn(recs[i],i); tip.style.display="block";
    tip.style.left=Math.min(e.clientX+14, innerWidth-tip.offsetWidth-8)+"px"; tip.style.top=(e.clientY+14)+"px"; });
  cv.addEventListener("mouseleave",()=>{S.hover=null;$("#tip").style.display="none";renderAll();});
  cv.addEventListener("click",()=>{ if(S.hover!=null){ play(false); setNow(Math.round(S.hover/stepH(S.data.records))); }});
}
/* pure:start (tests/test_ui_logic.py runs this block in Node, so keep it free of page access) */
// This patient's normal range comes from the server as [low, high] (bedside.py, normal_range), the one definition for sentence, box and band.
// -1 below it, 1 above, 0 inside or unknown. Judged on the number as it is shown.
const outside = (v, r, d=0) => { if(v==null||!Number.isFinite(+v)||!r) return 0; const x=+(+v).toFixed(d); return x<r[0]?-1:x>r[1]?1:0; };
// A low oxygen reading on a bed that is OK. Low = under this patient's normal, or at a level NEWS2 scores as 3 (91 or less; 83 or less with COPD).
const lowOxygen = (k, v, n, copd) => { if(k!=="ok"||v==null||!Number.isFinite(+v)) return null; const x=+(+v).toFixed(0), below=outside(v,n)<0;
  if(!below&&x>(copd?83:91)) return null; const by=below?n[0]-x:0;
  return `Check the oxygen reading. ${x}% is ${below?`${by} point${by===1?"":"s"} below this patient's normal`:"low"}.`; };
// Prodrome has no ALERT, but NEWS2 (5 or more, or one reading that scores 3) says to look at the patient. With COPD, low oxygen has its own rule above.
const newsFlag = (f, news2, copd) => { const three={hr:v=>v<=40||v>=131, resp_rate:v=>v<=8||v>=25, spo2:v=>!copd&&v<=91, t_core:v=>v<=35}, key={hr:"hr",resp_rate:"rr",spo2:"spo2",t_core:"temp"}, name={hr:"Heart rate",resp_rate:"Breathing",spo2:"Oxygen",t_core:"Temperature"};
  const k=Object.keys(three).find(k=>f[k]!=null&&three[k](+(+f[k]).toFixed(k==="t_core"?1:0))); if(!(news2>=5)&&!k) return null;
  return {key:k&&key[k], say:`Prodrome: no sepsis alert. ${news2>=5?`NEWS2 is ${news2}`:`${name[k]} alone scores 3 in NEWS2`}: check this patient.`}; };
// Places event labels beside their lines, on up to three levels, so that no label covers another label or a line.
// items: [{x, w}]; returns [{level, side}] with side 1 = right of the line, -1 = left.
const placeLabels = (items, width, gap=7) => { let best=null; const n=items.length, opts=[]; for(let l=0;l<3;l++) for(const s of [1,-1]) opts.push([l,s]);
  const go=(i,picked,cost)=>{ if(best&&cost>=best.cost) return; if(i===n){ best={cost,picked}; return; }
    for(const [level,side] of opts){ const a=side>0?items[i].x+gap:items[i].x-gap-items[i].w, b=a+items[i].w; if(a<0||b>width) continue;
      const over=(x,k,s,a,b)=>s>0?x>items[k].x&&x<b+3:x<items[k].x&&x>a-3;      // a line under a label, or between it and its own line
      const clash=picked.some((p,j)=>(p.level===level&&a<p.b+gap&&p.a<b+gap)||(p.level<=level&&over(items[j].x,i,side,a,b))||(level<=p.level&&over(items[i].x,j,p.side,p.a,p.b)));
      if(!clash) go(i+1,[...picked,{level,side,a,b}],cost+level*4+(side<0?1:0)); } };
  go(0,[],0); return best&&best.picked; };      // null when there is no room: the caller tries shorter labels
// Only the exact status "ok" is OK. Anything this page doesn't recognise is a warning, never reassurance.
const kind = s => { s=String(s??""); return s.startsWith("ALERT")?"ALERT":s.startsWith("REVIEW")?"REVIEW":s.startsWith("NO SIGNAL")?"LOST":s==="warming up"?"warm":s==="ok"?"ok":"UNKNOWN"; };
// A vital with no usable reading says so: never a number, and never "0.0 SD".
const reading = (v, d=1) => v==null||!Number.isFinite(+v) ? "no reading" : (+v).toFixed(d);
const sdText = (v, z) => v==null||!Number.isFinite(+v)||z==null ? "no reading" : `${z>=0?"▲":"▼"} ${Math.abs(z).toFixed(1)} SD`;
const pct = v => v==null||!Number.isFinite(+v) ? "–" : Math.round(v*100)+"%";
// Where a reading sits, in words. Vital signs with a range (o = outside(...)) use it; the others count standard deviations, with the same limit of 2.
const vsNormal = (v, z, o) => { if(v==null||!Number.isFinite(+v)||z==null) return "no reading"; const a=Math.abs(z), s=o==null?(a>2?Math.sign(z):0):o; return s?(a>=4?"well ":"")+(s>0?"above":"below")+" normal":"within normal"; };
// "low" only ever describes a risk under the alert level.
const riskText = (risk, level, why) => risk==null ? "There is no risk estimate yet." : `The risk is ${risk>=level?"raised":"below the alert level"}.`+(risk<level?"":why.length?` It comes mostly from ${why.join(" and ")}.`:" No single sensor explains it.");
// An OK bed whose sensor gives no reading now: which sensor to check. OK alone would sound like everything had been measured.
const SILENT = {pulse:["Check the pulse sensor","heart rate or oxygen",["hr","spo2"]], breath:["Check the camera","breathing",["resp_rate"]], temp:["Check the temperature sensors","temperature",["t_core"]]};
// f.none lists the vital signs a live bed has no sensor for: those are "not fitted", never a sensor to check.
const fitted = (f, x) => !(f&&f.none||[]).includes(x);
const missing = (f, x) => fitted(f,x) ? "no reading" : f.how||"not fitted";
const silent = (k, f) => { if(k!=="ok"||!f) return null; const s=Object.values(SILENT).find(([,,fs])=>fs.some(x=>fitted(f,x)&&(f[x]==null||!Number.isFinite(+f[x]))));
  return !s?null : s===SILENT.pulse&&!fitted(f,"spo2") ? ["Check the camera","heart rate",["hr"]] : s; };
const face = (k, f) => silent(k,f)?"GONE":k;                                          // what the label says; the status itself stays the server's
const KTEXT = {GONE:"CHECK SENSOR", ALERT:"ALERT", REVIEW:"REVIEW", LOST:"NO SIGNAL", UNKNOWN:"CHECK STATUS", warm:"learning baseline", ok:"OK"};
const tag = (k, more="") => k==="ok"||k==="warm" ? `<span class="tag ${k}">${k==="ok"?"OK":"LEARNING"}</span>` : `<span class="tag ${k}">${KTEXT[k]}${more}</span>`;
const kcls = k => k==="LOST"||k==="UNKNOWN"?"REVIEW":k==="warm"?"":k;              // colour class: warnings share the review colour
const nowKind = (status, stale) => { const k=kind(status); return stale&&k!=="ALERT"?"LOST":k; };   // a stopped feed is never "ok"
const stepH = recs => { const d=recs.length>1?recs[1].t-recs[0].t:0; return d>0?d:1/12; };          // hours between records; a new live bed has one
// The label at the foot of the page: what the numbers on this page are.
const dataLabel = ({patientTab, isLive, liveSimulated, wardTab, hasLive, trainedOnReal, realRecords}) => {
  if(wardTab&&realRecords) return "Research prototype · real, de-identified ICU records of past patients, not live · Prodrome's own risk is not shown · not for clinical use";
  const model=trainedOnReal?"":" · model trained on simulated patients";
  const what = patientTab&&isLive&&!liveSimulated ? "live sensor readings"+model
    : wardTab&&hasLive&&!liveSimulated ? "live bed: sensor readings"+model+" · other beds: simulated data" : "simulated data";
  return "Research prototype · "+(what==="simulated data"?"simulated patients and simulated data":what)+" · not a medical device · not tested on real sensors · not for clinical use"; };
// The badge beside the name in the header: same rule, shorter.
const dataBadge = ({patientTab, isLive, liveSimulated, wardTab, hasLive, realRecords}) =>
  wardTab&&realRecords ? ["real ICU records","De-identified records of past ICU patients, from open research datasets"] :
  patientTab&&isLive&&!liveSimulated ? ["live sensors","Readings from the sensors on this bed"]
  : wardTab&&hasLive&&!liveSimulated ? ["live bed + simulated data","The live bed shows sensor readings; the other beds are simulated"]
  : ["simulated data","All numbers come from simulated patients, not real people"];
// "Check one thing": the published qSOFA cutoff (systolic 100 or below). A suggestion only: it never changes a status or a risk.
const bpAdvice = v => { const n=v===""||v==null?NaN:Number(v);
  return !(n>=40&&n<=300) ? {level:"bad", text:"Type the top number, between 40 and 300"}
    : n<=100 ? {level:"now", text:"Get a clinician now"} : {level:"watch", text:"Keep watching, recheck in 30 minutes"}; };
// Advice to show for the latest blood pressure at time `now` (hours). Nothing during an ALERT, which already says more.
const bpNow = (k, list, now, lastAlert) => { const b=(list||[]).filter(x=>x.t<=now+1e-9).sort((a,b)=>a.t-b.t).pop();
  if(!b||k==="ALERT") return null;
  const a={...bpAdvice(b.v), v:b.v, t:b.t};
  if(a.level==="now") return a;                                                 // stays until a newer reading is above 100
  if(k!=="REVIEW") return null;
  if(lastAlert!=null&&now-lastAlert<4) return {...a, level:"now", recent:true, text:`Still get a clinician: there was an ALERT at ${lastAlert.toFixed(1)} h`};
  return now-b.t>=0.5-1e-6 ? {...a, level:"due", text:"30 minutes are up: take the blood pressure again"} : a; };
// Ward list: who needs attention first. Ties go to the higher risk.
const wardRank = b => { const k=nowKind(b.status,!!b.stale); return k==="ALERT"?0:k==="REVIEW"?1:k==="UNKNOWN"?2:k==="LOST"?3:silent(k,b.vitals)?4:k==="ok"?(b.first_alert!=null?5:6):7; };
const wardOrder = beds => [...beds].sort((a,b)=>wardRank(a)-wardRank(b)||(b.risk||0)-(a.risk||0));
// [time since any sensor's last good reading, sensors that have been silent for 15 minutes or more]
const lastGood = (m, seconds) => { const N={pulse:"Pulse",temp:"Temperature",breath:"Breathing (camera)"}, extra=(seconds||0)/60;
  const ago=x=>{ x+=extra; return x<10?"just now":x<90?`${Math.round(x)} min ago`:`${(x/60).toFixed(1)} h ago`; }, v=Object.values(m||{}).filter(x=>x!=null);
  if(!v.length) return ["none yet",[]];
  const best=Math.min(...v); return [ago(best), Object.keys(N).filter(g=>g in m&&(m[g]==null||m[g]-best>=15)).map(g=>`${N[g]}: ${m[g]==null?"none yet":ago(m[g])}`)]; };
// The one line on a bed's strip: eight words at most.
const ASK = {pulse:"Check the pulse sensor", temp:"Check the temperature sensors", breath:"Check the camera", motion:"Check the motion sensor"};
const stripLine = (b, k, low, late) => k==="ALERT"?(b.stale?"No new readings: check the sensors":b.short==="Readings within normal"?"High risk, readings normal":b.short)
  : k==="REVIEW"?(b.check&&b.check.kind==="sensor"?ASK[b.check.sensor]:"Take a blood pressure") : k==="LOST"?"Check the sensors and the patient" : k==="UNKNOWN"?"Check the patient"
  : silent(k,b.vitals)?`${silent(k,b.vitals)[0]}: no reading` : low?`Oxygen ${Math.round(b.vitals.spo2)}% is low: check it` : late&&late.length?late[0] : k==="ok"&&b.first_alert!=null?`Had an alert at ${b.first_alert.toFixed(1)} h` : b.short;
// The same line as a full sentence that starts with what to do, for the Ward's rows.
const rowLine = (b, k, low, late) => { const s=stripLine(b,k,low,late), lc=s.charAt(0).toLowerCase()+s.slice(1), calmOk=k==="ok"&&!silent(k,b.vitals)&&!low&&!(late&&late.length);
  return (k==="ALERT"&&!b.stale?`Get a clinician now: ${lc}`:k==="REVIEW"?`Not sure. ${s}`:calmOk?(b.lacks?.length?`Keep watching: ${low1(b.lacks.join(" and ")).replace(" not measured and T"," and t")}`:s==="Readings within normal"?"Keep watching":`Keep watching: ${lc}`):s)+"."; };
// The handover note's outlook. Once a patient has been alerting for an hour, a forecast is out of date: say how long it has lasted.
// Only what was known at that moment decides this, never the simulated onset time.
const hoursOf = (recs, i, k) => { let a=i; while(a>0&&kind(recs[a-1].status)===k) a--; return recs[i].t-recs[a].t; };
const outlook = (recs, i, k) => { const r=recs[i], first=recs.slice(0,i+1).find(x=>kind(x.status)==="ALERT"), h=hoursOf(recs,i,"ALERT");
  if(k==="ALERT"&&h>=1) return `It has been alerting for ${h.toFixed(1)} h without a break.`;
  if(first&&r.t-first.t>=1) return k==="ALERT"?`This alert started ${h<1/12?"just now":Math.round(h*60)+" min ago"}. The first was ${(r.t-first.t).toFixed(1)} h ago.`:`The first alert was ${(r.t-first.t).toFixed(1)} h ago.`;
  return r.prog&&r.prog.summary?r.prog.summary.charAt(0).toUpperCase()+r.prog.summary.slice(1)+".":""; };
// Alert history at a moment: only the records up to then. An event still going on has lasted "so far".
const pastEvents = (recs, i) => { const seen=recs.slice(0,i+1), out=[], dt=stepH(recs);
  for(const k of ["ALERT","REVIEW","LOST","UNKNOWN"]){ let a=null; seen.forEach((r,j)=>{ const on=kind(r.status)===k; if(on&&a==null) a=j; const last=j===seen.length-1;
    if(a!=null&&(!on||last)){ const b=on?j:j-1, going=on&&last; out.push({k,i0:a,i1:b,t0:seen[a].t,t1:going?seen[b].t:seen[b].t+dt,going}); a=null; } }); }
  return out.sort((x,y)=>x.t0-y.t0); };
/* pure:end */
const stale = () => !!(S.isLive&&S.data&&S.data.info.stale);
function spans(recs, k){ const out=[]; let s=null; const dt=stepH(recs);
  recs.forEach((r,i)=>{ const on=kind(r.status)===k; if(on&&!s) s={i0:i,t0:r.t}; if(!on&&s){out.push({...s,i1:i-1,t1:recs[i-1].t+dt}); s=null;} });
  if(s) out.push({...s,i1:recs.length-1,t1:recs.at(-1).t+dt}); return out; }

/* ---------------- renderers */
const PAINTED = new Set(), DIRTY = new Set(); let HOLD=false;
const PARTS = {ward:{ward:()=>renderWard()}, evidence:{model:()=>renderModel(), fairness:()=>renderFairness()}, settings:{sysCard:()=>renderSystem()},
  patient:{monitor:()=>renderMonitor(), records:()=>{ if($("#vitals").open) renderVitals(); }, why:()=>renderWhy(), compare:()=>renderCompare(), alerts:()=>renderAlerts()},
  care:{careBody:()=>renderCare(), scores:()=>renderScores()}};
// The status beside the bed's name on Patient and Care: the same shape and word as in the Ward.
const bigMark = (k, more="") => { const s={ALERT:"URGENT",REVIEW:"CHECK",ok:"OK",warm:"WAITING"}[k]||"SENSOR"; return `<span class="${s}"><span class="pst"><svg viewBox="0 0 24 24" aria-hidden="true">${SHAPE[s]}</svg><span>${KTEXT[k]||k}${more}</span></span></span>`; };
function paintPill(){
  if(!S.data) return; const r=S.data.records[S.now], k=nowKind(r.status,stale()), html=bigMark(face(k,r.f),k==="ALERT"&&stale()?", no signal":"");
  for(const p of [$("#pill"),$("#carePill")]){ if(p.dataset.h===html) continue; const was=p.dataset.k; p.dataset.h=html; p.dataset.k=k; p.innerHTML=html; if(was&&was!==k&&k==="ALERT") flash(p.firstChild); }
}
// ALERT gets one clear pulse when it starts, then stays still. The word itself never fades.
const flash = el => { const c=css("--alertline"); if(!calm()) el.animate([{boxShadow:`0 0 0 0 ${c}`},{boxShadow:`0 0 0 9px ${c}`,offset:.45},{boxShadow:`0 0 0 0 ${c}`}],{duration:400,easing:"ease-in-out"}); };
// A number that changes counts to its new value. While playing or pointing it is set at once, so it is never behind the traces.
function num(el, v, d, unit="", now, none="no reading"){
  const to=v==null||!isFinite(v)?null:+v, from=el._v; if(from===to&&el.textContent&&!now&&(to!=null||el.textContent===none)) return;      // already there, or on its way: a redraw must not stop it halfway
  el._v=to; cancelAnimationFrame(el._f); clearTimeout(el._g);
  if(to==null){ el.textContent=none; el.classList.add("nil"); return; } el.classList.remove("nil");
  const put=x=>{ el.textContent=x.toFixed(d)+unit; }; if(now||calm()||from==null||from===to) return put(to); put(from);      // never empty, so rows keep their height
  const t0=performance.now(), step=t=>{ const p=Math.min(1,(t-t0)/320), e=1-(1-p)**3; put(from+(to-from)*e); if(p<1) el._f=requestAnimationFrame(step); }; el._f=requestAnimationFrame(step);
  el._g=setTimeout(()=>{ cancelAnimationFrame(el._f); put(to); },380);      // the true number, even if the browser stops drawing frames
}
function renderAll(){
  const tab=tabNow(); if(!tab) return; const past=tab==="ward"&&S.wardView!=="real"||PATIENT_TABS.includes(tab)&&S.wardView==="now"; if(past) useBoard(); paintCarry(tab); document.documentElement.classList.toggle("past",past); $("#replay").hidden=!past||!R.cur;
  if(past){ paintDataLabel(tab); if(tab==="ward") renderWard(); else if(!R.cur) return; else if(tab==="care") showCare(); else showPast(); return; } $("#pastBody").hidden=true; if(R.playing) runPlay(false);
  paintDataLabel(tab); renderBundleBar(tab); paintPill();
  const has=!!S.data; autoOpen(tab); $("#noPatient").hidden=$("#noCare").hidden=has; $("#patientBody").hidden=$("#careBody").hidden=!has;
  DIRTY.clear(); for(const id of Object.keys(PARTS[tab]||{})) if(has||(tab!=="patient"&&id!=="careBody")) DIRTY.add(id);
  paintParts();
}
// Patient and Care open the most urgent bed when none is open yet.
function autoOpen(tab){
  if(S.data||!["patient","care"].includes(tab)) return; if(!S.ward&&!S.wardAsked) firstWard(); const b=S.ward&&(wardBeds().find(x=>x.bed===PLACE?.bed)||wardBeds()[0]), wait=!!b||!S.wardFailed;
  for(const e of [$("#noPatient"),$("#noCare")]){ e.classList.toggle("wait",wait); e.querySelector("h1").textContent=wait?"Opening the most urgent bed…":"No patient open"; }
  if(b&&!S.opening){ S.opening=true; openBed(b.bed,{tab,auto:true}).finally(()=>S.opening=false); }
}
// Draws the parts on screen now and the rest when they scroll into view, so one long page stays quick.
function paintParts(all){
  if(HOLD&&!all) return;                                     // mid-click: redrawing would swallow the click
  const tab=tabNow(), a=document.activeElement, key=a&&a.dataset&&a.dataset.key, id=a&&a.id;
  for(const p of [...DIRTY]){ const part=document.getElementById(p), r=part.getBoundingClientRect(); if(part.tagName==="DETAILS"&&!part.open) continue;
    if(!all&&PAINTED.has(p)&&(r.top>innerHeight+300||r.bottom<-300)) continue;
    DIRTY.delete(p); PAINTED.add(p); PARTS[tab][p](); }
  if((key||id)&&document.activeElement!==a){ const e=key?document.querySelector(`[data-key="${CSS.escape(key)}"]`):document.getElementById(id); if(e) e.focus({preventScroll:true}); }
}
addEventListener("scroll",()=>paintParts(),{passive:true}); addEventListener("beforeprint",()=>paintParts(true));
addEventListener("pointerdown",e=>{ HOLD=e.target.type!=="range"; },true);
for(const ev of ["pointerup","pointercancel","blur"]) addEventListener(ev,()=>setTimeout(()=>{ if(HOLD){ HOLD=false; paintParts(); } }),true);
function paintDataLabel(tab){
  const j=S.liveData, live=S.isLive&&S.data?S.data:j;
  const st={patientTab:PATIENT_TABS.includes(tab), isLive:!!S.isLive, wardTab:tab==="ward", realRecords:S.wardView==="real",
    hasLive:!!(j&&j.records.length), liveSimulated:!!live?.info?.simulated, trainedOnReal:!!S.meta?.results.config.data};
  $("#dataLabel").textContent=$("#ptLabel").textContent=dataLabel(st); const [b,why]=dataBadge(st), short=b==="simulated data"?"simulated":b;
  const past=st.wardTab&&st.realRecords, el=st.wardTab?$("#dataBadge"):$("#ptBadge"); el.textContent=short; el.title=why; $("#baseReset").hidden=!S.isLive||!!S.data?.info?.usual; $("#ptBadge").hidden=short==="simulated"&&!st.isLive;      // said in the small print; beside the bed only for live sensors
   $("#ptName").textContent=S.name||"Your patient";
}
// The left side: what to do, then why.
const NOW = {
  warm:["Wait for the first hour of readings","Prodrome is still learning this patient's normal."],
  ALERT:["Get a clinician now",""],
  REVIEW:["Do one quick check","Prodrome isn't sure about this patient."],
  LOST:["Check the sensors and the patient","There are no usable readings. The risk shown is old."],
  UNKNOWN:["Check the patient","Status not recognised. Don't treat this as OK."],
  ok:["Carry on with routine checks","No warning right now."]};
const list = a => a.length<2?a.join(""):a.slice(0,-1).join(", ")+" and "+a.at(-1), low1 = x => /^[A-Z]{2}/.test(x)?x:x.charAt(0).toLowerCase()+x.slice(1);
const flagNow = () => { const c=S.data?.records[S.now]; return c&&nowKind(c.status,stale())==="ok"?newsFlag(c.f,latestObs()?.news2,(S.data.info.conditions||[]).includes("copd")||S.data.info.copd):null; };
function renderNow(cur,k,thr,recs){
  const i=S.data.info, old=stale()&&S.now>=recs.length-1, fa=recs.slice(0,S.now+1).filter(r=>kind(r.status)==="ALERT").at(-1), o2=lowOxygen(k,cur.f.spo2,cur.normal?.spo2,i.copd), flag=flagNow();
  let [head,why]=NOW[k]; const usual=i.usual, within=usual?"in the usual range":"within this patient's normal";
  if(usual&&k==="LOST") [head,why]=["No recent reading: check the sensors and the patient","Without a recent heart rate and breathing rate there is no risk estimate."];
  if(usual&&k==="warm") why="Prodrome needs an hour of readings before it can estimate a risk.";
  const c=k==="REVIEW"?cur.check:null;
  const sil=silent(k,cur.f);
  if(sil){ head=sil[0]; why=`${cur.stuck||`No ${sil[1]} reading right now.`}${outside4(cur)?" "+cur.changed:` The rest are ${within}.`}`+(fa?` There was an ALERT at ${fa.t.toFixed(1)} h.`:""); }
  else if(flag){ head="Check this patient"; why=flag.say.replace(": check this patient","")+(fa?` There was an ALERT at ${fa.t.toFixed(1)} h.`:"")+(outside4(cur)?" "+cur.changed:""); }
  else if(o2){ [head,why]=o2.split(". "); }
  else if(c){ head=(c.kind==="bp"||S.bpAnyway?"Take a blood pressure":c.ask.split(":")[0]).replace(/\.$/,""); why=c.why; }
  else if(k==="ALERT") why=old?"There has been no signal since the alert. Check the sensors too.":outside4(cur)?cur.changed:`The risk is high, though each reading is ${within}.`+(usual?" "+cur.changed.split(". ").slice(1).join(". "):"");
  else if(k==="ok") why=fa?`No warning right now, but there was an ALERT at ${fa.t.toFixed(1)} h.`:"No warning right now."+(outside4(cur)||cur.lacks?.length?" "+cur.changed:"");
  const has=(i.conditions||[]).map(x=>low1(CONDN[x]||x)), takes=(i.medications||[]).map(x=>x==="beta_blocker"?"a beta blocker":low1(CONDN[x]||x));
  $("#ptWho").textContent=[i.age!=null?`${Math.round(i.age)}-year-old ${i.sex?"man":"woman"}.`:i.usual?`Live sensors on this bed. Model: ${i.model||"none, because heart rate or breathing is missing"}. ${i.label}`:"Live sensors on this bed.",has.length?`Has ${list(has)}.`:"",takes.length?`Takes ${list(takes)}.`:""].filter(Boolean).join(" ");
  $("#nowText").textContent=/[.!?]$/.test(head)?head:head+"."; $("#nowWhy").textContent=why; $("#openList").hidden=k!=="ALERT"; renderTyped();
}
// Oxygen and temperature measured by staff, for a live bed whose sensors don't give them. The server checks and expires them.
function renderTyped(){
  const i=S.data.info, el=$("#typedPart"); el.hidden=!(S.isLive&&i.usual); if(el.hidden) return;
  const said=(i.typed||[]).map(x=>`${x.vital==="spo2"?"Oxygen":"Temperature"} ${x.value}${x.vital==="spo2"?"%":" °C"}, ${x.minutes_ago<1?"just now":x.minutes_ago+" min ago"}`).join(". ");
  $("#typedNow").textContent=(said?`Typed in: ${said}. `:"")+"Oxygen counts for 2 hours and temperature for 8."+(i.skin!=null&&!i.skin_corrected?` Chest skin reads ${i.skin} °C, which isn't body temperature. Type a thermometer reading to use it.`:"");
}
$("#typed").onsubmit=async e=>{ e.preventDefault(); const say=$("#typedSay"), v=$("#typedValue").value.trim(); say.textContent="";
  if(!v){ say.textContent="Type a number."; return $("#typedValue").focus(); }
  try{ const r=await fetch("/api/typed",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({vital:$("#typedVital").value,value:+v,minutes_ago:+$("#typedAgo").value})}), j=await r.json(); if(!r.ok) throw new Error(j.error);
    $("#typedValue").value=""; S.liveData=j; (S.lives=S.lives||{})[""]=j; if(S.isLive&&!S.liveKey) refreshLive(j); say.textContent="Saved."; }
  catch(err){ say.textContent=err.message; } };
const outside4 = r => LANES.some(([f,,,d])=>outside(r.f[f],r.normal?.[f],d));
function renderCheck(k){
  const cur=S.data.records[S.now], el=$("#check1"), c=k==="REVIEW"?cur.check:null, la=S.data.records.slice(0,S.now+1).filter(r=>kind(r.status)==="ALERT").at(-1)?.t, a=bpNow(k,S.care.bp,cur.t,la);
  const askBp=!!c&&(c.kind==="bp"||S.bpAnyway)||a?.level==="now", key=JSON.stringify([c,a,askBp]);
  el.hidden=!c&&!a; if(el.dataset.key0===key) return;                             // unchanged: leave what is being typed alone
  el.dataset.key0=key; el.className="check1";
  el.innerHTML=`${c?.kind==="sensor"&&!askBp?`<p>${esc(c.ask)}</p>`:""}
    ${c&&c.kind==="sensor"&&!askBp?`<button class="lk" type="button" id="bpAnyway">Can't fix it? Take a blood pressure</button>`:""}
    ${askBp?`<form id="bpForm" novalidate><label for="bpIn">Top number (systolic)</label><div class="row"><input type="number" id="bpIn" inputmode="numeric" min="40" max="300" autocomplete="off" aria-describedby="bpMsg"><span class="unit">mmHg</span><button class="b primary" type="submit">Check</button></div></form>`:""}
    <div id="bpMsg" role="status">${a?`<b class="${a.level}">${a.text}</b><span class="hint">${a.v} mmHg at ${a.t.toFixed(1)} h. ${a.recent?"A normal blood pressure doesn't cancel an ALERT.":a.level==="now"?"100 or below is a qSOFA warning sign.":"Above the qSOFA cutoff of 100. This doesn't rule sepsis out."}</span>`:""}</div>
    <p class="hint">Prototype rule, not yet tested. If you're worried, get help whatever this says.</p>`;
  if($("#bpAnyway")) $("#bpAnyway").onclick=()=>{ S.bpAnyway=true; renderAll(); $("#bpIn").focus(); };
  const f=$("#bpForm"); if(!f) return;
  $("#bpIn").onfocus=()=>play(false);
  f.onsubmit=e=>{ e.preventDefault(); const v=$("#bpIn").value, r=bpAdvice(v);
    if(r.level==="bad"){ $("#bpMsg").innerHTML=`<b class="due">${r.text}</b>`; $("#bpIn").focus(); return; }
    S.care.bp.push({t:careNow(),v:+v}); renderAll(); };
}
/* check:end */
function renderMonitor(){
  const recs=S.data.records, cur=recs[S.now], k=nowKind(cur.status,stale()); renderNow(cur,k,S.data.policy.threshold,recs); renderCheck(k); drawMon();
}
const LANES = [["hr","Heart rate","/min",0,M.hr],["spo2","Oxygen","%",0,M.spo2],["resp_rate","Breathing","/min",0,M.breath],["t_core","Temperature","°C",1,M.temp]];
let MON = null;                                               // where the lanes are now, for the pointer
function monIndex(){ const recs=S.data.records; return S.hover==null?S.now:Math.max(0,Math.min(recs.length-1,Math.round((S.hover-recs[0].t)/stepH(recs)))); }
function reveal(){                                             // opening a patient draws the traces once, left to right
  if(!S.reveal||!S.data||!MON) return; S.reveal=false; if(calm()) return; const t0=performance.now(), id=S.runId;
  const step=t=>{ if(S.runId!==id) return; const p=Math.min(1,(t-t0)/380); S.wipe=p<1?p:null; if(tabNow()==="patient") drawMon(); if(p<1&&tabNow()==="patient") requestAnimationFrame(step); else S.wipe=null; }; S.wipe=0; requestAnimationFrame(step);
}
// The cursor glides to the chosen moment instead of jumping between readings. The numbers beside it change at once.
function glide(ci){
  const n=S.data.records.length, to=S.hover==null?ci:Math.max(0,Math.min(n-1,(S.hover-S.data.records[0].t)/stepH(S.data.records)));
  if(S.at==null||S.atRun!==S.runId||calm()||S.grow||S.wipe!=null||tabNow()!=="patient"){ S.at=to; S.atRun=S.runId; return to; }
  const now=performance.now(), dt=Math.min(50,now-(S.atT||0)); S.atT=now; S.at+=(to-S.at)*(1-Math.exp(-dt/45)); if(Math.abs(to-S.at)<.03) S.at=to;
  else if(!S.atF) S.atF=requestAnimationFrame(()=>{ S.atF=0; drawMon(); });
  return S.at;
}
function drawMon(){
  const cv=$("#monCv"); if(!S.data||!cv.clientWidth) return;
  const recs=S.data.records, n=recs.length, tmax=Math.max(recs[n-1].t,1/12), ci=monIndex(), thr=S.data.policy.threshold, on=S.data.info.onset_hours, small=phone();
  const lane=small?74:Math.max(50,Math.min(130,(innerHeight/(+SET.zoom||1)-$("header").offsetHeight-$("#monitor .now").offsetHeight-78-38-44)/5-12)), head=small?50:12, top=small?66:78, H=Math.round(top+5*(lane+head)+(small?34:38));
  if(+cv.dataset.h!==H){ cv.dataset.h=H; } const {g,w}=setup(cv), L=small?16:28, R=small?16:$("#rd").clientWidth+44, X=t=>L+t/tmax*(w-L-R), Yt=i=>top+i*(lane+head)+(small?head:0), bot=Yt(4)+lane;
  g.fillStyle=M.bg; g.fillRect(0,0,w,H); g.lineJoin="round";
  g.strokeStyle=M.grid; g.lineWidth=1; const step=tmax>48?12:6; for(let t=step;t<tmax;t+=step){ g.beginPath(); g.moveTo(Math.round(X(t))+.5,top); g.lineTo(Math.round(X(t))+.5,bot); g.stroke(); }
  const evx=[spans(recs,"ALERT")[0]?.t0,spans(recs,"REVIEW")[0]?.t0,on].filter(t=>t!=null).map(X), clear=(a,b)=>a>=L&&b<=w-R&&!evx.some(x=>x>a-4&&x<b+4);      // small labels keep off the event lines
  const live=S.now, xs=recs.map(r=>X(r.t)), wipe=S.wipe==null?w:L+(xs[n-1]-L)*S.wipe, Y=[];
  g.save(); g.beginPath(); g.rect(0,0,Math.min(w,wipe+.5),H); g.clip();
  LANES.forEach(([f,name,u,d,c],li)=>{
    const y0=Yt(li), v=recs.map(r=>r.f[f]), B=recs.map(r=>r.normal?.[f]||null);
    const all=[...v.filter(x=>x!=null&&isFinite(x)),...B.filter(Boolean).flat()], lo=Math.min(...all), hi=Math.max(...all), m=(hi-lo)*.06||1, y=Y[li]=x=>y0+lane-4-(x-lo+m)/(hi-lo+2*m)*(lane-8);
    if(!all.length) return;
    const idx=B.map((b,i)=>b?i:-1).filter(i=>i>=0&&(!S.playing||i<=live));
    if(idx.length>1){ g.fillStyle=M.band; g.beginPath(); idx.forEach((i,j)=>g[j?"lineTo":"moveTo"](xs[i],y(B[i][1]))); for(const i of [...idx].reverse()) g.lineTo(xs[i],y(B[i][0])); g.fill(); }
    const trace=(a,b,al)=>{ g.globalAlpha=al; g.strokeStyle=c; g.lineCap="round"; for(const thick of [0,1]){ g.lineWidth=thick?4.5:2; g.beginPath(); let up=true;
        for(let i=a;i<=b;i++){ if(v[i]==null){ up=true; continue; } const o=outside(v[i],B[i],d); if(!thick){ g[up?"moveTo":"lineTo"](xs[i],y(v[i])); if(up) g.lineTo(xs[i]+.01,y(v[i])); up=false; }
          else if(o){ g.moveTo(xs[i],y(v[i])); g.lineTo(i<b&&v[i+1]!=null?xs[i+1]:xs[i]+.01,i<b&&v[i+1]!=null?y(v[i+1]):y(v[i])); } } g.stroke(); } g.globalAlpha=1; g.lineCap="butt"; };
    if(!S.grow){ trace(0,live,1); if(!S.playing&&live<n-1) trace(live,n-1,.45); }
    let s0=null, lastText=-99; g.font=FONT(small?13:14); for(let i=0;i<=n;i++){ if(i<n&&v[i]==null&&fitted(recs[i].f,f)&&(!S.playing||i<=live)){ if(s0==null) s0=i; continue; }      // a gap of 15 minutes or more says why
      if(s0!=null&&i-s0>=Math.max(1,Math.round(.25/stepH(recs)))){ const a=xs[s0], b=Math.max(a+4,xs[Math.min(n,i)-1]), yb=y0+lane+(small?6:7); g.fillStyle=M.ink;
        for(const t of small?["lost"]:["signal lost","lost"]){ const tw=g.measureText(t).width, tx=[b+5,a-tw-5].find(x=>clear(x,x+tw)&&x>lastText+8); if(tx!=null){ g.fillRect(a,yb-3,b-a,3); g.fillText(t,tx,yb+2); lastText=tx+tw; break; } } } s0=null; } });
  const ry=Yt(4), top1=S.data.info.usual?Math.max(3*thr,...recs.map(r=>r.risk||0)):1, yr=Y[4]=v=>ry+lane-3-Math.min(1,v/top1)*(lane-6); g.strokeStyle=M.dim; g.lineWidth=1; g.setLineDash([2,5]); g.beginPath(); g.moveTo(L,yr(thr)); g.lineTo(xs[n-1],yr(thr)); g.stroke(); g.setLineDash([]);
  for(const [a,b,al] of [[0,live,1],[live,S.playing?-1:n-1,.5]]){ g.globalAlpha=al; g.strokeStyle=M.ink; g.lineWidth=2; g.beginPath(); let up=true; for(let i=a;i<=b;i++){ if(recs[i].risk==null){ up=true; continue; } g[up?"moveTo":"lineTo"](xs[i],yr(recs[i].risk)); up=false; } g.stroke(); } g.globalAlpha=1;
  const stripY=top-11; for(const [k,c] of [["ALERT",M.alert],["REVIEW",M.review]]) for(const s of spans(recs,k)){ if(S.playing&&s.i0>live) continue; const a=xs[s.i0], b=xs[Math.min(n-1,(S.playing?Math.min(s.i1,live):s.i1)+1)]; g.fillStyle=c; g.fillRect(a,stripY,Math.max(2,b-a),7); }
  const ev=[]; for(const [k,c] of [["ALERT",M.alert],["REVIEW",M.review]]){ const s=spans(recs,k)[0]; if(s&&(!S.playing||s.i0<=live)) ev.push({t:s.t0,label:`${k} ${s.t0.toFixed(1)} h`,c,lw:3}); }
  if(on!=null&&on<=tmax&&(!S.playing||on<=recs[live].t)) ev.push({t:on,label:`${small?"Sepsis":"Sepsis starts"} ${on.toFixed(1)} h`,c:M.ink,lw:2,dash:[5,4]});
  g.font=FONT(small?14:16); const lv=small?17:21, fit=()=>ev.map(e=>({x:X(e.t),w:g.measureText(e.label).width})); let it=fit(), at=placeLabels(it,small?w:w-20);
  if(!at){ ev.forEach(e=>e.label=e.label.split(" ")[0]); it=fit(); at=placeLabels(it,w)||it.map((_,i)=>({level:i%3,side:it[i].x+it[i].w+7>w?-1:1})); }      // a narrow phone: the word without the time
  const labels=[]; ev.forEach((e,i)=>{ const p=at[i], y=(small?14:18)+p.level*lv; g.strokeStyle=e.c; g.lineWidth=e.lw; g.setLineDash(e.dash||[]); g.beginPath(); g.moveTo(it[i].x,y-12); if(small){ g.lineTo(it[i].x,top); for(let l=0;l<5;l++){ g.moveTo(it[i].x,Yt(l)); g.lineTo(it[i].x,Yt(l)+lane); } } else g.lineTo(it[i].x,bot); g.stroke(); g.setLineDash([]); g.fillStyle=M.ink; g.textAlign=p.side>0?"left":"right"; g.fillText(e.label,it[i].x+p.side*7,y); g.textAlign="left"; labels.push([p.side>0?it[i].x+3:it[i].x-7-it[i].w-4,y-17,it[i].w+8,22]); });
  g.restore();
  const c=recs[ci], ca=glide(ci), i0=Math.min(n-1,Math.floor(ca)), i1=Math.min(n-1,i0+1), q=ca-i0, mix=(a,b)=>a==null||b==null?(q<.5?a:b):a+(b-a)*q, cx=mix(xs[i0],xs[i1]); if(S.wipe==null){ g.strokeStyle=M.ink; g.lineWidth=2; g.beginPath(); if(small) for(let l=0;l<5;l++){ g.moveTo(cx,Yt(l)); g.lineTo(cx,Yt(l)+lane+(l>3?4:0)); } else { g.moveTo(cx,stripY); g.lineTo(cx,bot+4); } g.stroke();
    [...LANES.map(([f,,,,col],i)=>[mix(recs[i0].f[f],recs[i1].f[f]),col,Y[i]]),[mix(recs[i0].risk,recs[i1].risk),M.ink,yr]].forEach(([v,col,y],i)=>{ if(v==null||(S.grow&&i<4)) return; g.fillStyle=M.bg; g.strokeStyle=col; g.lineWidth=2.5; g.beginPath(); g.arc(cx,y(v),5,0,7); g.fill(); g.stroke(); }); }
  g.font=FONT(15); const chip=(ci===n-1&&!small?"now, ":"")+c.t.toFixed(1)+" h", tw=g.measureText(chip).width+16, bx=Math.max(4,Math.min(w-tw-4,cx-tw/2));
  g.font=FONT(15); g.fillStyle=M.ink; for(let t=0;t<=tmax;t+=step){ const s=t+" h", q=g.measureText(s).width, x=t?X(t)-q/2:L; if(x+q<bx-6||x>bx+tw+6) g.fillText(s,x,bot+20); }
  g.fillRect(bx,bot+4,tw,23); g.fillStyle=M.bg; g.font=FONT(15); g.fillText(chip,bx+8,bot+21);
  MON={X2t:x=>(x-L)/(w-L-R)*tmax, X, Y:Object.fromEntries(LANES.map(([f],i)=>[f,Y[i]])), L, labels};
  // the numbers beside (computer) or above (phone) each lane, always for the moment under the cursor
  const rd=$("#rd"); if(!rd.children.length) rd.innerHTML=[...LANES,["risk","Sepsis risk","",0,M.ink]].map(([f,nm,u,,col])=>`<div class="rd" style="color:${col}"><span class="nm">${nm}</span><span class="v"><b></b><small>${u}</small></span><span class="nr"></span></div>`).join("");
  const inst=S.playing||S.hover!=null;
  [...rd.children].forEach((e,i)=>{ e.style.top=(small?Yt(i)-head+2:Yt(i)+(lane-62)/2)+"px"; const b=e.querySelector("b"), nr=e.querySelector(".nr"); let t;
    if(i<4){ const [f,,,d]=LANES[i], r=c.normal?.[f], o=outside(c.f[f],r,d); num(b,c.f[f],d,"",inst,missing(c.f,f)); e.querySelector("small").hidden=c.f[f]==null; t=!fitted(c.f,f)?S.data.info.usual?"type one in, or add a sensor":"no sensor on this bed":r?`${S.data.info.usual?"usual":"normal"} ${r[0].toFixed(d)}–${r[1].toFixed(d)}`:"learning normal"; b.classList.toggle("out",!!o); if(c.risk==null&&fitted(c.f,f)&&!S.data.info.usual) t="learning normal"; }
    else { num(b,c.risk==null?null:c.risk*100,S.data.info.usual?1:0,"%",inst); if(c.risk==null) b.textContent="–"; t=`alerts from ${pctOf(c.level||thr)}`; } if(nr.dataset.h!==t){ nr.dataset.h=t; nr.innerHTML=t; } });
  cv.setAttribute("aria-label",monText(c)); pointNow(Y,cx,ci);
}
// The reason points at the reading it names, at the moment shown. Only when that reading is outside this patient's normal.
function pointNow(Y, x, ci){
  const p=$("#ptrCv"), box=$("#monitor"), w=box.clientWidth, h=box.clientHeight, dpr=Math.min(2,devicePixelRatio||1), g=p.getContext("2d"), W=Math.round(w*dpr), H=Math.round(h*dpr); if(p.width!==W||p.height!==H){ p.width=W; p.height=H; } g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h); S.ptr=null;
  const text=$("#nowWhy").textContent.toLowerCase(), r=S.data.records[S.now], li=LANES.map(([f,nm,,d],i)=>[text.indexOf(nm.toLowerCase()),i,outside(r.f[f],r.normal?.[f],d)]).filter(q=>q[0]>=0&&q[2]).sort((a,b)=>a[0]-b[0])[0]; if(!li||ci!==S.now||S.at!==ci||S.grow||S.wipe!=null) return;
  const a=place($("#monCv")), b=place(box), f=LANES[li[1]][0]; if(pointTo(g,$("#nowWhy"),box,a.x-b.x+x,a.y-b.y+Y[li[1]](r.f[f])-9)){ S.ptr={f,t:r.t,v:r.f[f]}; for(const [lx,ly,lw,lh] of MON.labels) g.clearRect(a.x-b.x+lx,a.y-b.y+ly,lw,lh); }
}
const pctOf = v => S.data?.info.usual&&v!=null ? (100*v).toFixed(1)+"%" : pct(v);        // the real-record models work with small risks
const monText = c => `At ${c.t.toFixed(1)} hours: status ${KTEXT[face(kind(c.status),c.f)]}, risk ${pctOf(c.risk)}. `+LANES.map(([f,nm,u,d])=>{ const o=outside(c.f[f],c.normal?.[f],d); return `${nm} ${c.f[f]==null?missing(c.f,f):reading(c.f[f],d)+" "+u}${o?(o>0?", above":", below")+" normal":""}`; }).join(". ")+".";
{ const cv=$("#monCv"), at=e=>{ const r=cv.getBoundingClientRect(), z=r.width/cv.clientWidth||1, recs=S.data.records; return Math.max(recs[0].t,Math.min(recs.at(-1).t,MON.X2t((e.clientX-r.left)/z))); };
  const point=e=>{ if(!S.data||!MON||S.playing) return; S.hover=at(e); drawMon(); };
  cv.addEventListener("pointermove",point); cv.addEventListener("pointerdown",point);
  cv.addEventListener("pointerleave",()=>{ if(S.hover!=null){ S.hover=null; drawMon(); } });
  cv.addEventListener("click",e=>{ if(!S.data||!MON) return; S.hover=at(e); const i=monIndex(); S.hover=null; play(false); setNow(i); });
  cv.addEventListener("keydown",e=>{ if(!S.data||!["ArrowLeft","ArrowRight"].includes(e.key)||e.shiftKey) return; e.preventDefault(); e.stopPropagation(); play(false); setNow(S.now+(e.key==="ArrowRight"?1:-1)); $("#monSay").textContent=monText(S.data.records[S.now]); }); }
function renderVitals(){
  const recs=S.data.records, tmax=recs.at(-1).t, L=S.meta.labels, U=S.meta.units, feats=S.meta.features.filter(f=>recs.some(r=>r.f[f]!=null));      // a sensor this bed doesn't have isn't listed
  $("#vchips").innerHTML = feats.map(f=>`<span class="chip ${S.vsel.includes(f)?"on":""}" role="button" tabindex="0" aria-pressed="${S.vsel.includes(f)}" data-key="chip-${f}" data-f="${f}" >${L[f]}</span>`).join("");
  $$("#vchips .chip").forEach(c=>c.onclick=()=>{const f=c.dataset.f; S.vsel=S.vsel.includes(f)?S.vsel.filter(x=>x!==f):[...S.vsel,f]; renderVitals();});
  const box=$("#vcharts"), want=S.vsel.join(",");
  if(box.dataset.sel!==want){ box.dataset.sel=want; box.innerHTML=S.vsel.map(f=>`<div class="vcard"><div class="vh"><span class="nm">${L[f]}<small>${GNAME[GROUP_OF[f]]||""}</small></span><span class="now" data-now="${f}"></span></div><canvas data-f="${f}" height="150"></canvas></div>`).join("")||'<div class="empty">Pick signals above.</div>'; }
  const on=S.data.info.onset_hours, curR=recs[S.now];
  $$("#vcharts [data-now]").forEach(e=>{ const f=e.dataset.now, z=curR.z[f]; e.innerHTML=curR.f[f]==null?`<small>${missing(curR.f,f)}</small>`:S.vmode==="z"?`${z>=0?"+":""}${fmt(z,1)}<small>SD</small>`:`${fmt(curR.f[f],{t_core:1,t_periph:1,t_gradient:1,perf_index:1,temp_trend:2,rr_var:1}[f]??0)}<small>${U[f]}</small>`; });
  $$("#vcharts canvas").forEach(cv=>{ const f=cv.dataset.f, z=S.vmode==="z";
    const pts=recs.map(r=>[r.t, z?(r.f[f]!=null?r.z[f]:null):r.f[f]]); const vals=pts.map(p=>p[1]).filter(v=>v!=null&&isFinite(v));
    let lo=Math.min(...vals), hi=Math.max(...vals); if(z){lo=Math.min(lo,-3);hi=Math.max(hi,3);} const m=(hi-lo)*.08||1;
    chart(cv,{tmax,ymin:lo-m,ymax:hi+m,series:[{pts,color:VCOL(f),gap:0.2}],
      hlines:z?[{v:0,label:"their normal"}]:[], vlines:[{t:recs[S.now].t,width:1}, ...(on!=null?[{t:on,dash:[5,4],label:"Sepsis starts"}]:[])],
      yfmt:v=>z?v.toFixed(0):f==="t_core"||Math.abs(v)<10?v.toFixed(1):v.toFixed(0)});
    hookHover(cv, r=>`<b>${r.t.toFixed(1)} h</b><br>`+S.vsel.map(g=>`${L[g]}: ${r.f[g]==null?missing(r.f,g):`${fmt(r.f[g],1)} ${U[g]} (${rel(r,g)})`}`).join("<br>")); });
  const sq=recs.map(r=>r.sqi), names=["pulse","temp","breath"];
  chart($("#sqiChart"),{tmax,ymin:0,ymax:1,yfmt:v=>v.toFixed(1),hlines:[{v:0.5,label:"not used below this"}],
    series:names.map(n=>({pts:recs.map((r,i)=>[r.t, avg(sq,i,n)]),color:GCOL[n],name:{pulse:"Pulse",temp:"Temp",breath:"Camera"}[n]}))});
  hookHover($("#sqiChart"), r=>`<b>${r.t.toFixed(1)} h</b><br>`+names.map(n=>`${GNAME[n]} ${fmt(r.sqi[n],2)}`).join("<br>"));
}
function avg(sq,i,n){ let s=0,c=0; for(let k=Math.max(0,i-5);k<=Math.min(sq.length-1,i+5);k++){ if(sq[k][n]!=null){s+=sq[k][n];c++;} } return c?s/c:null; }
$$("input[name=vmode]").forEach(r=>r.onchange=()=>{S.vmode=r.value; renderVitals();});

$$("#alerts [data-f]").forEach(b=>b.onclick=()=>{S.filter=b.dataset.f; $$("#alerts [data-f]").forEach(x=>x.classList.toggle("on",x===b)); renderAlerts();});

function bars(el, rows, {max, sign=true, d=2}){
  el.innerHTML = rows.map(([l,v])=>{ const w=Math.min(100,Math.abs(v)/max*100);
    return `<div class="bar"><span class="l">${l}</span><span class="track"><span class="fill" style="width:${w}%"></span></span><span class="num">${sign&&v>0?"+":""}${(+v).toFixed(d)}</span></div>`;}).join(""); }
const rel = (r,f) => vsNormal(r.f[f],r.z[f],r.normal?.[f]?outside(r.f[f],r.normal[f],f==="t_core"?1:0):undefined);
function renderWhy(){
  renderProg();
  const recs=S.data.records, L=S.meta.labels;
  let i=S.now; while(i>0&&!recs[i].why) i--; const r=recs[i];
  if(r&&r.why){ const c=Object.entries(r.why.sensor_contribution).sort((a,b)=>b[1]-a[1]);
    bars($("#contrib"),c.map(([g,v])=>[GNAME[g]||g,v*100]),{max:Math.max(5,...c.map(x=>Math.abs(x[1])*100)),d:0});
    $("#contrib").insertAdjacentHTML("beforeend",`<p class="hint">How many points the risk (out of 100) would drop without that sensor. A minus means the sensor was holding the risk down. Measured at ${r.t.toFixed(1)} h, when the risk was ${pct(r.risk)}.</p>`);
  } else $("#contrib").innerHTML='<div class="empty">The risk hasn\'t gone up yet.</div>';
  const cur=recs[S.now], zs=Object.entries(cur.z).filter(([f])=>cur.f[f]!=null).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1])).slice(0,7);
  $("#zbars").innerHTML=nowKind(cur.status,stale())==="LOST"||cur.risk==null?"":zs.slice(0,3).map(([f])=>[f,rel(cur,f)]).filter(x=>x[1]!=="within normal").map(([f,w])=>`<div><dt>${L[f]}</dt><dd>${w}</dd></div>`).join("");
  $("#sureText").textContent=cur.spread==null?"No estimate yet.":`Prodrome is several AI models. Their risk estimates agree to within about ${Math.round(200*cur.spread)} points.`;
  const top=r&&r.why?Object.entries(r.why.sensor_contribution).filter(x=>x[1]>0.005).sort((a,b)=>b[1]-a[1]).slice(0,2).map(([g])=>GNAME[g]||g):[];
  const kk=nowKind(cur.status,stale()), big=zs.slice(0,3).filter(([f])=>rel(cur,f)!=="within normal");
  $("#whyText").innerHTML=(kk==="LOST"?"No sensor is giving a usable reading, so there is nothing current to compare.":kk==="UNKNOWN"?"The status wasn't recognised. Check the patient."
    :kk==="warm"?"Still learning this patient's normal, so nothing is compared yet."
    :riskText(cur.risk,S.data.policy.threshold,top.map(x=>`<b>${x.toLowerCase()}</b>`)))
    +(kk==="LOST"||kk==="UNKNOWN"||kk==="warm"?"":big.length?" Furthest from this patient's normal:":" No reading stands out.");
  $("#why details").hidden=!!S.data.info.usual; if(S.data.info.usual) $("#whyText").textContent=cur.changed+(cur.stuck?" "+cur.stuck:"");      // the live bed's models have no baseline, drift or timing
  const tmax=recs.at(-1).t, on=S.data.info.onset_hours, cs=recs.map(r=>[r.t,r.cusum]);
  // CUSUM keeps accumulating while drift persists, so cap the axis at 3x the alarm level;
  // what matters clinically is the climb toward and across the line, not how far beyond it.
  const DRIFT=8, CAP=3*DRIFT, maxV=Math.max(...cs.map(p=>p[1]));
  chart($("#cusumChart"),{tmax,ymin:0,ymax:Math.min(CAP,Math.max(DRIFT*1.5,maxV)),yfmt:v=>v.toFixed(0),series:[{pts:cs,color:M.ink}],
    hlines:[{v:DRIFT,label:"sustained drift"}], vlines:[{t:cur.t,width:1},...(on!=null?[{t:on,dash:[5,4],label:"Sepsis starts"}]:[])]});
  hookHover($("#cusumChart"),r=>`<b>${r.t.toFixed(1)} h</b><br>Drift ${fmt(r.cusum,1)}${r.cusum>CAP?" (off scale)":""}`);
}
function renderAlerts(){
  if(document.activeElement&&document.activeElement.matches("#events input.note")) return;       // someone is typing a note
  const recs=S.data.records, now=recs[S.now].t, began=S.data.info.onset_hours, on=began!=null&&began<=now?began:null, all=pastEvents(recs,S.now);      // nothing after the moment on screen
  const firstA=all.find(e=>e.k==="ALERT"); $("#ctAll").textContent=all.length; $("#ctA").textContent=all.filter(e=>e.k==="ALERT").length; $("#ctR").textContent=all.filter(e=>e.k==="REVIEW").length;
  $$("#fbar button").forEach(b=>b.classList.toggle("on",b.dataset.f===S.filter));
  const ev=all.filter(e=>S.filter==="all"||e.k===S.filter), notes=JSON.parse(sessionStorage.getItem("notes:"+S.runId)||"{}");
  $("#events").innerHTML = ev.length? ev.map(e=>{ const seg=recs.slice(e.i0,e.i1+1), peak=seg.reduce((a,r)=>r.risk>a.risk?r:a,seg[0]);
      const drv=peak.why?Object.entries(peak.why.sensor_contribution).sort((a,b)=>b[1]-a[1])[0]:null, note=(notes[e.i0]||"").replace(/"/g,"&quot;");
      const bo=on==null?"":on-e.t0>0?`, ${(on-e.t0).toFixed(1)} h before sepsis starts`:", after sepsis starts", st=String(recs[e.i0].status), why=st.slice(st.lastIndexOf("(")+1).replace(")","");
      const what=e.k==="ALERT"?(e===firstA?"First alert":"Alert again"):e.k==="REVIEW"?({"ensemble members disagree":"The models disagreed","poor signal quality":"The signal was poor","model uncertain":"The readings were unclear"}[why]||"Prodrome wasn't sure"):e.k==="LOST"?"No usable readings":"Status not recognised";
      return `<li data-i="${e.i0}"><button class="lk t" type="button" data-key="ev-${e.i0}" aria-label="Go to ${e.t0.toFixed(1)} h">${e.t0.toFixed(1)} h</button>${tag(e.k)}
        <div class="em"><b>${what}${bo}.</b> ${e.going&&e.t1-e.t0<1/12?"Just started":(e.going?"Has lasted ":"Lasted ")+((e.t1-e.t0)>=2?(e.t1-e.t0).toFixed(1)+" h":((e.t1-e.t0)*60).toFixed(0)+" min")+(e.going?" so far":"")}. Highest risk ${pct(peak.risk)}${drv?`, mostly from ${low1(GNAME[drv[0]]||drv[0])}`:""}.
        <button class="lk nb" type="button" ${note?"hidden":""}>Add a note</button><input class="note" ${note?"":"hidden"} data-i="${e.i0}" placeholder="e.g. checked, patient in pain" value="${note}" aria-label="Note for event at ${e.t0.toFixed(1)} h"></div></li>`;}).join("")
    : `<li class="nil">No ${S.filter==="all"?"alerts or reviews":S.filter.toLowerCase()+"s"} up to ${now.toFixed(1)} h.</li>`;
  $$("#events .nb").forEach(b=>b.onclick=()=>{ b.hidden=true; b.nextElementSibling.hidden=false; b.nextElementSibling.focus(); });
  $$("#events li[data-i] .t").forEach(b=>b.onclick=()=>{ play(false); setNow(+b.closest("li").dataset.i); showTab("monitor");});
  $$("#events input.note").forEach(inp=>inp.oninput=()=>{ const n=JSON.parse(sessionStorage.getItem("notes:"+S.runId)||"{}"); n[inp.dataset.i]=inp.value; sessionStorage.setItem("notes:"+S.runId,JSON.stringify(n)); });
}
$$("#fbar button").forEach(b=>b.onclick=()=>{ S.filter=b.dataset.f; renderAlerts(); });

/* ---------------- clinical */
function bandScore(x,edges,pts){ for(let i=0;i<edges.length;i++) if(x<=edges[i]) return pts[i]; return pts[pts.length-1]; }
function news2js(o, copd){
  const rr=bandScore(o.rr,[8,11,20,24],[3,1,0,2,3]);
  let sp; if(copd){ sp = o.spo2<=92 ? bandScore(o.spo2,[83,85,87],[3,2,1,0]) : (o.o2?bandScore(o.spo2,[92,94,96],[0,1,2,3]):0); }
  else sp=bandScore(o.spo2,[91,93,95],[3,2,1,0]);
  return rr+sp+(o.o2?2:0)+bandScore(o.sbp,[90,100,110,219],[3,2,1,0,3])+bandScore(o.hr,[40,50,90,110,130],[3,1,0,1,2,3])
    +bandScore(o.temp,[35,36,38,39],[3,1,0,1,2])+(o.avpu!=="A"?3:0);
}
function qsofajs(o){ return (o.rr>=22)+(o.sbp<=100)+(o.avpu!=="A"); }
function sirsjs(o){ return ((o.temp>38)||(o.temp<36))+(o.hr>90)+(o.rr>20)+(o.wbc!=null&&(o.wbc>12||o.wbc<4)); }
function renderCompare(){
  const recs=S.data.records, inf=S.data.info, tmax=recs.at(-1).t, on=inf.onset_hours, thr=S.data.policy.threshold;
  const nw=recs.map((r,i)=>[r.t,inf.news2[i]]), qs=recs.map((r,i)=>[r.t,inf.qsofa[i]]), sr=recs.map((r,i)=>[r.t,inf.sirs[i]]);
  chart($("#cmpChart"),{tmax,ymin:0,ymax:Math.max(10,...inf.news2),yfmt:v=>v.toFixed(0),
    series:[{pts:recs.map(r=>[r.t,r.risk==null?null:r.risk*10]),color:M.ink,width:2.5,name:"Prodrome"},{pts:nw,color:M.spo2,step:true,name:"NEWS2"},{pts:sr,color:M.temp,step:true,dash:[2,3],name:"SIRS"},{pts:qs,color:M.breath,step:true,dash:[6,4],name:"qSOFA"}],
    hlines:[{v:5,label:"NEWS2 urgent level"}], vlines:on!=null?[{t:on,dash:[5,4],label:"Sepsis starts"}]:[]});
  hookHover($("#cmpChart"),(r,i)=>`<b>${r.t.toFixed(1)} h</b><br>Prodrome ${fmt(r.risk,2)}<br>NEWS2 ${inf.news2[i]} · qSOFA ${inf.qsofa[i]} · SIRS ${inf.sirs[i]}`);
  const firstT = f => { const i=recs.findIndex(f); return i<0?null:recs[i].t; };
  const sT=firstT(r=>kind(r.status)==="ALERT"), nT=firstT((r,i)=>inf.news2[i]>=5), qT=firstT((r,i)=>inf.qsofa[i]>=2);
  const i=S.now, upto=recs[i].t, say=(t,never)=>t==null||t>upto?never:`${t.toFixed(1)} h${on==null||on>upto?"":t<on?`, ${(on-t).toFixed(1)} h before sepsis starts`:`, ${(t-on).toFixed(1)} h after sepsis starts`}`, row=(n,now,verb,t,never)=>`<div><dt>${n}</dt><dd>${now} ${t==null||t>upto?never:verb+" "+say(t)}.</dd></div>`;
  const sT2=firstT((r,j)=>inf.sirs[j]>=2), have=inf.news2.length;
  $("#cmpStats").innerHTML=row("Prodrome","","First alert at",sT,"No alert so far")+(have?row("NEWS2",`${inf.news2[i]} now.`,"First reached 5, its urgent level, at",nT,"It has not reached 5, its urgent level")+row("qSOFA",`${inf.qsofa[i]} now.`,"First reached 2 at",qT,"It has not reached 2")+row("SIRS",`${inf.sirs[i]} now.`,"First reached 2 at",sT2,"It has not reached 2"):"<div><dt>Hospital scores</dt><dd>Not available for a live bed. Add a reading to work them out.</dd></div>");
  // observation table (simulated nurse checks + readings entered here)
  const added=JSON.parse(sessionStorage.getItem("obs:"+S.runId)||"[]");
  const rows=[...inf.observations.map(o=>({...o})),...added.map(o=>({...o,entered:true}))].sort((a,b)=>a.t-b.t);
  const hi={hr:v=>v>90||v<50,rr:v=>v>20||v<10,sbp:v=>v<=100,spo2:v=>v<(inf.copd?88:94),temp:v=>v>38||v<36,shock_index:v=>v>0.9,lactate:v=>v>2,wbc:v=>v>12||v<4,news2:v=>v>=5,qsofa:v=>v>=2,sirs:v=>v>=2};
  const cell=(k,v,d=0)=>`<td class="${v!=null&&hi[k]&&hi[k](v)?"hi":""}">${v==null?"–":(+v).toFixed(d)}</td>`;
  $("#obsTable").innerHTML=`<thead><tr><th>Hour</th><th>HR</th><th>RR</th><th>SBP</th><th>SpO₂</th><th>Temp</th><th>AVPU</th><th>Shock index</th><th>Lactate</th><th>WBC</th><th>NEWS2</th><th>qSOFA</th><th>SIRS</th></tr></thead><tbody>${
    rows.map(o=>`<tr class="${o.entered?"entered":""}"><td>${o.t.toFixed(1)}${o.entered?' <span class="hint">entered</span>':""}</td>${cell("hr",o.hr)}${cell("rr",o.rr)}${cell("sbp",o.sbp)}<td class="${hi.spo2(o.spo2)?"hi":""}">${fmt(o.spo2,0)}${o.o2?" (O₂)":""}</td>${cell("temp",o.temp,1)}<td class="${o.avpu!=="A"?"hi":""}">${o.avpu}</td>${cell("shock_index",o.shock_index,2)}${cell("lactate",o.lactate,1)}${cell("wbc",o.wbc,1)}<td><span class="sc ${o.news2>=7?"h":o.news2>=5?"m":""}">${o.news2}</span></td><td><span class="sc ${o.qsofa>=2?"h":o.qsofa>=1?"m":""}">${o.qsofa}</span></td><td><span class="sc ${o.sirs>=2?"h":o.sirs>=1?"m":""}">${o.sirs}</span></td></tr>`).join("")}</tbody>`;
}
function addObs(){ if(!S.data) return; const f=$("#obsForm"); $("#obs").open=true; f.hidden=false; f.t.value=S.data.records[S.now].t.toFixed(1); f.scrollIntoView({block:"center"}); f.hr.focus({preventScroll:true}); }
$("#addObsBtn").onclick=addObs;
$("#obsForm").onsubmit=e=>{ e.preventDefault(); const fd=new FormData(e.target), o={};
  for(const k of ["t","hr","rr","sbp","spo2","temp","lactate","wbc"]){ const v=fd.get(k); o[k]=v===""||v==null?null:+v; }
  o.avpu=fd.get("avpu"); o.o2=fd.has("o2"); o.shock_index=o.hr/o.sbp;
  o.news2=news2js(o,S.data.info.copd); o.qsofa=qsofajs(o); o.sirs=sirsjs(o);
  const a=JSON.parse(sessionStorage.getItem("obs:"+S.runId)||"[]"); a.push(o); sessionStorage.setItem("obs:"+S.runId,JSON.stringify(a));
  e.target.reset(); e.target.hidden=true; renderCompare(); };

/* ---------------- export */
$("#csv").onclick=()=>{ if(!S.data) return;
  const F=S.meta.features, head=["hour","status","risk","uncertainty",...F,...F.map(f=>"z_"+f)];
  const esc=v=>v==null?"":String(v).includes(",")?`"${v}"`:v;
  const lines=[head.join(",")].concat(S.data.records.map(r=>[r.t.toFixed(3),r.status,r.risk==null?"":r.risk.toFixed(4),r.spread==null?"":(2*r.spread).toFixed(4),
    ...F.map(f=>r.f[f]==null?"":(+r.f[f]).toFixed(3)),...F.map(f=>r.z[f]==null?"":(+r.z[f]).toFixed(2))].map(esc).join(",")));
  const blob=new Blob([lines.join("\n")],{type:"text/csv"}), a=document.createElement("a");
  a.href=URL.createObjectURL(blob); a.download=`prodrome-${(S.name||"patient").replace(/\W+/g,"_")}.csv`; a.click(); URL.revokeObjectURL(a.href); };

/* ---------------- ward */
const DEMO_H = 25.84;                                          // the demo opens here, where ALERT, REVIEW and OK all show
// Coming from the home page: its last line is Bed 4's heart rate. Show the same line in the same place, then move it into Bed 4's strip.
const ARRIVE = (()=>{ try{ const j=JSON.parse(sessionStorage.getItem("prodrome-line")); sessionStorage.removeItem("prodrome-line"); return Array.isArray(j?.v)&&j.v.length>1&&j.v.every(isFinite)&&!location.hash?j:null; }catch{ return null; } })();
function drawArrive(p, to){
  const cv=$("#arrive"), dpr=devicePixelRatio||1, w=cv.clientWidth, h=cv.clientHeight, g=cv.getContext("2d"), j=ARRIVE, e=1-(1-p)**3, m=(a,b)=>a+(b-a)*e; cv.width=w*dpr; cv.height=h*dpr; g.scale(dpr,dpr);
  const n=j.v.length, a=j.v.map((v,i)=>[(j.left+(j.right-j.left)*i/(n-1))*w,(j.y-j.tall*v)*h]); g.strokeStyle=M.hr; g.lineWidth=m(phone()?2:3,1.75); g.lineJoin=g.lineCap="round"; g.globalAlpha=1; g.beginPath();
  if(!to){ g.moveTo(-4,j.y*h); a.forEach(q=>g.lineTo(...q)); } else a.forEach((q,i)=>{ const z=to[i]||q; g[i?"lineTo":"moveTo"](m(q[0],z[0]),m(q[1],z[1])); }); g.stroke();
}
function arrive(){
  const cv=$("#arrive"), end=()=>{ cv?.remove(); landed(); }; if(!ARRIVE||!cv||ARRIVE.done) return end(); ARRIVE.done=true;
  const el=wardLine("Bed 4"), b=wardBeds().find(x=>x.bed==="Bed 4"), k=el?._map; if(calm()||!k||!b||b.trace.length<ARRIVE.v.length) return end();
  const r=place(el.el), hr=b.trace.slice(-ARRIVE.v.length); let last=null; const to=hr.map(x=>{ if(x.f.hr!=null) last=r.y+k.Y.hr(x.f.hr); return [r.x+k.X(x.t),last??r.y]; });
  cv.style.background="none"; let over=false; const stop=()=>{ if(!over){ over=true; end(); } }, t0=performance.now(), f=t=>{ if(over) return; const p=Math.min(1,Math.max(0,(t-t0)/380)); if(p>=1) return stop(); drawArrive(p,to); requestAnimationFrame(f); }; drawArrive(0,to); requestAnimationFrame(f); setTimeout(stop,700);
}
if(ARRIVE&&!calm()){ const cv=document.createElement("canvas"); cv.id="arrive"; cv.setAttribute("aria-hidden","true"); document.body.append(cv); $("#splash")?.classList.add("quiet"); drawArrive(0); }
async function wardAt(seed, at){ const r=await fetch("/api/ward",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({seed,at})}), j=await r.json(); if(!r.ok) throw new Error(j.error); return j; }
// Where this tab last was in the Ward: which patients, which hour and who was open. Bed names and an hour only, no readings.
const PLACE = (()=>{ try{ const p=JSON.parse(sessionStorage.getItem("prodrome-place")); return !ARRIVE&&p&&["sim","now"].includes(p.v)&&Number.isInteger(p.seed)&&p.t>=1&&p.t<=72?p:null; }catch{ return null; } })();
addEventListener("pagehide",()=>{ if(S.wardView==="real"||!R.cur&&!(isSim()&&S.wardAsked)) return; const bed=!R.cur?"":isSim()&&PATIENT_TABS.includes(tabNow())&&S.name||chosen();
  try{ sessionStorage.setItem("prodrome-place",JSON.stringify({v:S.wardView,seed:S.seed??11,t:+R.hour.toFixed(4),pick:R.pick,bed,why:$("#noReal").hidden?"":$("#noReal").textContent})); }catch{ /* it opens at the start instead */ } });
const firstWard = () => PLACE?.v==="sim"?(RR.sim.pick=PLACE.pick,loadWard(PLACE.seed,PLACE.t+.01))      /* the hour is rounded: just short of a reading would open the one before */:loadWard(11);
async function loadWard(seed, at=DEMO_H){                    // six practice patients
  S.wardAsked=true; S.wardFailed=false; if(S.seed!==seed){ S.ward=null; RR.sim.cur=null; RR.sim.seen={}; } S.seed=seed; if(S.wardView==="sim") renderWard();
  try{ S.ward=await wardAt(seed,at); RR.sim.T=RR.sim.hour=at; }catch(err){ S.wardFailed=true; S.wardMsg="Couldn't load the practice patients: "+err.message; }
  if(S.wardView==="sim"){ if(S.ward) setHour(simState()); renderAll(); } if(ARRIVE&&!ARRIVE.done) $("#splash")?.remove(); arrive(); hideSplash(); if(["patient","care"].includes(tabNow())&&!S.data) renderAll();
}
function wardBeds(){                                          // simulated beds plus the live one, in one shape
  const beds=(S.ward?.beds||[]).slice();
  for(const [key,j] of Object.entries(S.lives||{})) if(j.records.length){ const c=j.records.at(-1);
    beds.push({bed:liveName(key,j), live:true, key, stale:!!j.info.stale, status:c.status, risk:c.risk, changed:c.changed, short:c.short, check:c.check,
      last_good:j.info.last_good, status_hours:j.info.status_hours, since:j.info.seconds_since_update, first_alert:j.records.find(r=>r.status==="ALERT")?.t??null, lacks:c.lacks,
      vitals:c.f, normal:c.normal, conditions:[], trace:j.records.filter(r=>r.t>=c.t-12)}); }
  return wardOrder(beds);
}
function renderWard(){
  const real=S.wardView==="real"; $("#ward").classList.toggle("nowmode",!real); $("#board").hidden=real; $("#recView").hidden=!real; if(real) return renderRecords(); useBoard();
  if(R.cur){ layout(); drawAll(); } else $("#nowHead").textContent=S.wardFailed&&R===RR.sim?S.wardMsg:"Loading the patients…";
}
// Opening a practice bed: the line leaves its row, splits into four and grows into the monitor. Going back plays it the other way.
// The page underneath is already complete, numbers and status included, so nothing waits for the third of a second this takes.
const place = cv => { const r=cv.getBoundingClientRect(), z=r.width/cv.clientWidth||1; return {x:r.left/z, y:r.top/z, w:r.width/z, h:r.height/z}; };
function stripPlace(cv){ const m=cv?._map; if(!m) return null; const r=place(cv.el); return {x:t=>r.x+m.X(t), y:(f,v,rec)=>{ const s=m.main, q=rec.f[s]; return m.Y[s]&&q!=null?r.y+m.Y[s](q):null; }, left:r.x+m.L, lw:1.75}; }
function monPlace(){ const cv=$("#monCv"), m=MON; if(!m||!cv.clientWidth) return null; const r=place(cv); return {x:t=>r.x+m.X(t), y:(f,v)=>m.Y[f]?r.y+m.Y[f](v):null, left:r.x+m.L, lw:2}; }
function grow(a, b, recs, t1, done){
  document.querySelector("#grow")?.remove(); const cv=document.createElement("canvas"); cv.id="grow"; cv.setAttribute("aria-hidden","true"); document.body.append(cv);
  const w=cv.clientWidth, h=cv.clientHeight, dpr=devicePixelRatio||1, g=cv.getContext("2d"); cv.width=w*dpr; cv.height=h*dpr; g.scale(dpr,dpr); g.lineJoin=g.lineCap="round";
  const seen=recs.filter(r=>r.t<=t1+1e-6), lines=LANES.map(([f,,,,c])=>({c, pts:seen.map(r=>{ const v=r.f[f]; if(v==null) return null; const y0=a.y(f,v,r), y1=b.y(f,v,r); return y0==null||y1==null?null:[a.x(r.t),y0,b.x(r.t),y1]; })}));
  const t0=performance.now(); let over=false; const end=()=>{ if(over) return; over=true; cv.remove(); done(); };
  const frame=now=>{ if(over) return; const p=Math.min(1,Math.max(0,(now-t0)/280)), e=1-(1-p)**3, m=(x,y)=>x+(y-x)*e; if(p>=1) return end();
    g.clearRect(0,0,w,h); g.save(); g.beginPath(); g.rect(m(a.left,b.left)-2,0,w,h); g.clip(); g.lineWidth=m(a.lw,b.lw);
    for(const {c,pts} of [...lines].reverse()){ g.strokeStyle=c; g.beginPath(); let up=true, last=null; for(const q of pts){ if(!q){ up=true; continue; } const x=m(q[0],q[2]), y=m(q[1],q[3]); g[up?"moveTo":"lineTo"](x,y); if(up) g.lineTo(x+.01,y); up=false; last=[x,y]; } g.stroke();
      if(last){ g.fillStyle=c; g.beginPath(); g.arc(last[0],last[1],4,0,7); g.fill(); } }
    g.restore(); requestAnimationFrame(frame); };
  frame(t0); requestAnimationFrame(frame); setTimeout(end,600);                 // even if frames stop, the real traces come back
}
function growOpen(id, change){
  const el=wardLine(id), a=!calm()&&stripPlace(el), t1=el?._map?.t1; S.wardTop=scrollY; if(!a) return change();
  S.grow=true; change(); const b=tabNow()==="patient"&&S.reveal===false&&monPlace(), run=S.runId; if(!b){ S.grow=false; drawMon(); return; }
  grow(a,b,S.data.records,t1,()=>{ S.grow=false; if(S.runId===run&&tabNow()==="patient") drawMon(); });
}
function growBack(){
  if(calm()||S.isLive||!S.data||!S.ward?.beds.some(b=>b.bed===S.name)||S.wardView==="real") return false; const a=monPlace(); if(!a) return false; play(false);
  const recs=S.data.records, id=S.name; S.growBed=id; showTab("ward"); scrollTo(0,S.wardTop||0); const el=wardLine(id), b=stripPlace(el), t1=el?._map?.t1;
  const done=()=>{ if(S.growBed===id) S.growBed=null; drawAll(); };
  if(b) grow(a,b,recs,t1,done); else done(); document.querySelector(`[data-key="${CSS.escape("past-"+id)}"]`)?.focus({preventScroll:true}); return true;
}
async function openBed(id, o={}){
  const b=wardBeds().find(x=>x.bed===id), el=document.querySelector(`#rows [data-bed="${CSS.escape(id)}"]`), move=f=>o.auto?f():(o.tab||"patient")==="patient"&&!b?.live?growOpen(id,f):travel(f,o.tab||"patient",id); if(!b) return;
  if(b.live){ move(()=>openLive(o.tab,b.key)); return; }
  el?.classList.add("busy");
  try{ const r=await fetch("/api/simulate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b.params)});
    const j=await r.json(); if(!r.ok) throw new Error(j.error); if(o.auto&&(S.data||tabNow()!==o.tab)) return; move(()=>openRun(j,b.bed,b.params.scenario,b.t,o.tab)); }
  catch(err){ alert("Couldn't open "+b.bed+": "+err.message); } finally{ el?.classList.remove("busy"); }
}
$("#wardNew").onclick=()=>loadWard(Math.floor(Math.random()*1e6));

/* ---------------- real ICU records (open datasets on this computer; the server refuses final-test patients) */
const REC = {source:"c2019", outcome:"septic", hospital:"", page:0, list:null, one:null, key:""};
const OUTCOME = {septic:"Sepsis", late:"Sepsis after 72 h", never:"No sepsis"};
const RVIT = [["hr","Heart rate","/min","hr",0],["rr","Breathing rate","/min","breath",0],["spo2","SpO₂","%","spo2",0],["temp","Temperature","°C","temp",1],["sbp","Systolic blood pressure","mmHg","ink",0]];
const RLAB = {lactate:"Lactate (mmol/L)", wbc:"White cells (×10⁹/L)", platelets:"Platelets (×10⁹/L)", creatinine:"Creatinine (mg/dL)", bilirubin:"Bilirubin (mg/dL)"};
const recAge = r => `${r.age>=90?"90 or over":Math.round(r.age)+" years old"}, ${r.sex?"man":"woman"}`;
async function getJSON(url){ const r=await fetch(url), j=await r.json(); if(!r.ok) throw new Error(j.error||r.status); return j; }
async function loadRecords(){
  const q=new URLSearchParams({source:REC.source,outcome:REC.outcome,hospital:REC.hospital,page:REC.page}).toString();
  if(REC.key===q) return; REC.key=q; REC.list=null; paintRecords();
  try{ const j=await getJSON("/api/records?"+q); if(REC.key!==q) return; REC.list=j; REC.page=j.page??0; }
  catch(e){ if(REC.key!==q) return; REC.list={unavailable:"Couldn't load the records: "+e.message,records:[]}; }
  paintRecords();
}
function renderRecords(){ if(REC.one) drawRecord(); else loadRecords(); }
function paintRecords(){
  const j=REC.list, box=$("#recList"); $("#recOne").hidden=!REC.one; $("#recBrowse").hidden=!!REC.one;
  if(!j){ box.innerHTML='<div class="empty"><span class="spin"></span> Reading the records. The first time can take up to 30 seconds.</div>'; $("#recPage").textContent=""; return; }
  if(j.unavailable){ box.innerHTML=`<div class="card empty"><p>${esc(j.unavailable)}</p><p class="hint">docs/MANUAL.md says how to download the open datasets and where to put them.</p></div>`; $("#recPage").textContent=""; return; }
  const c=j.counts; $$("#recOutcome button").forEach(b=>b.querySelector(".ct").textContent=(b.dataset.v?c[b.dataset.v]:c.septic+c.late+c.never).toLocaleString());
  $("#recLate").textContent=c.late?`The other ${c.late.toLocaleString()} got sepsis after the hours shown here, so they are only under Everyone.`:"";
  box.innerHTML=j.records.map((r,i)=>{ const v=r.hr, lo=Math.min(...v), hi=Math.max(...v), p=v.map((x,k)=>`${k?"L":"M"}${(k/Math.max(1,v.length-1)*200).toFixed(1)} ${(34-(x-lo)/(hi-lo||1)*30).toFixed(1)}`).join("");
    return `<button class="rec" type="button" data-id="${esc(r.id)}" data-key="rec-${esc(r.id)}" style="--i:${i}"><span class="rl"><b>${recAge(r)}</b><span class="hint">${r.hospital?"Hospital "+esc(r.hospital):esc(j.name)}</span></span>
      <svg viewBox="0 0 200 38" preserveAspectRatio="none" aria-hidden="true"><path d="${p}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>
      <span class="rl hint"><span>${v.length?`Heart rate ${Math.round(lo)} to ${Math.round(hi)}`:"No heart rate"}</span><span>${Math.round(Math.min(r.hours,72))} h</span></span>
      <span class="rl hint"><span>${OUTCOME[r.outcome]}${r.outcome==="septic"?` at ${r.onset.toFixed(0)} h`:""}</span><span>${r.readings.toLocaleString()} readings</span></span></button>`; }).join("")||'<div class="empty">No records match.</div>';
  $("#recPage").textContent=`Page ${j.page+1} of ${j.pages.toLocaleString()}`; $("#recPrev").disabled=j.page<1; $("#recNext").disabled=j.page>=j.pages-1;
  $$("#recList .rec").forEach(b=>b.onclick=()=>openRecord(b.dataset.id));
}
async function openRecord(id){
  try{ const j=await getJSON("/api/record?"+new URLSearchParams({source:REC.source,id})); swap(()=>{ REC.one=j; paintRecords(); drawRecord(); scrollTo(0,0); }); $("#recBack").focus({preventScroll:true}); }
  catch(e){ $("#recPage").textContent="Couldn't open this record: "+e.message; }
}
function recSentence(r){
  const f=r.first_news2, news=f==null?"NEWS2 stayed below 5, its urgent level.":`NEWS2 first reached 5, its urgent level, at ${f.toFixed(0)} h.`;
  return (r.onset!=null?`Sepsis began at ${r.onset.toFixed(0)} h. `:r.outcome==="late"?"Sepsis began after the 72 hours shown. ":"This patient did not develop sepsis. ")+news;
}
function drawRecord(){
  const r=REC.one, box=$("#recOne"); $("#recBrowse").hidden=true; box.hidden=false;
  if(box.dataset.id!==r.source+r.id){ box.dataset.id=r.source+r.id;
    const has=RVIT.filter(v=>r.series[v[0]]), labs=Object.keys(RLAB).filter(k=>r.series[k]);
    $("#recTitle").textContent=recAge(r); $("#recSay").textContent=recSentence(r);
    $("#recFacts").innerHTML=[["Record",r.id],["From",r.name+(r.hospital?", hospital "+r.hospital:"")],["Shown",Math.round(r.hours)+" h"],["Sepsis onset",r.onset==null?(r.outcome==="late"?"after 72 h":"none"):r.onset.toFixed(1)+" h"],["Highest NEWS2",r.scores.length?Math.max(...r.scores.map(s=>s.news2)):"–"]].map(([a,b])=>`<div><span>${a}</span><b>${esc(b)}</b></div>`).join("");
    $("#recVit").innerHTML=has.map(([k,n,u])=>`<div class="vcard"><div class="vh"><span class="nm">${n}</span><span class="now">${r.series[k].at(-1)[1].toFixed(k==="temp"?1:0)}<small>${u}, last</small></span></div><canvas data-k="${k}" height="130"></canvas></div>`).join("");
    $("#recLabs").innerHTML=labs.length?`<table><thead><tr><th>Blood test</th><th>First</th><th>Lowest</th><th>Highest</th><th>Last</th><th>Times taken</th></tr></thead><tbody>${labs.map(k=>{ const v=r.series[k].map(x=>x[1]), f=x=>x.toFixed(k==="platelets"?0:1); return `<tr><td>${RLAB[k]}</td><td>${f(v[0])}</td><td>${f(Math.min(...v))}</td><td>${f(Math.max(...v))}</td><td>${f(v.at(-1))}</td><td>${v.length}</td></tr>`; }).join("")}</tbody></table>`:'<p class="hint">No blood tests were recorded in this window.</p>';
  }
  const keep=S.hover, onset=r.onset!=null?[{t:r.onset,dash:[5,4],label:`Sepsis starts ${r.onset.toFixed(0)} h`}]:[], tmax=r.hours; S.hover=null;
  $$("#recVit canvas").forEach(cv=>{ if(!cv.clientWidth) return; const v=RVIT.find(x=>x[0]===cv.dataset.k), pts=r.series[v[0]], y=pts.map(p=>p[1]), lo=Math.min(...y), hi=Math.max(...y), m=(hi-lo)*.1||1;
    chart(cv,{tmax,ymin:Math.max(0,lo-m),ymax:v[0]==="spo2"?Math.max(100,hi):hi+m,yfmt:x=>x.toFixed(v[4]),series:[{pts,color:M[v[3]],gap:4}],vlines:onset}); recHover(cv,()=>r.series[v[0]],v[1],v[2],v[4]); });
  const cv=$("#recScore"); if(cv.clientWidth){ chart(cv,{tmax,ymin:0,ymax:Math.ceil((Math.max(7,...r.scores.map(s=>s.news2))+1)/4)*4,yfmt:x=>x.toFixed(0),series:[{pts:r.scores.map(s=>[s.t,s.news2]),color:M.ink,step:true,gap:1.5}],hlines:[{v:5,label:"urgent review at 5"}],vlines:onset});
    recHover(cv,()=>r.scores.map(s=>[s.t,s.news2]),"NEWS2","",0); }
  S.hover=keep;
}
function recHover(cv,pts,name,unit,d){
  cv.onmousemove=e=>{ const b=cv.getBoundingClientRect(), t=cv._x2t(e.clientX-b.left); let p=null; for(const q of pts()) if(!p||Math.abs(q[0]-t)<Math.abs(p[0]-t)) p=q; if(!p) return;
    const tip=$("#tip"); tip.textContent=`${p[0].toFixed(1)} h: ${name} ${p[1].toFixed(d)} ${unit}`; tip.style.display="block"; tip.style.left=Math.min(e.clientX+14,innerWidth-tip.offsetWidth-8)+"px"; tip.style.top=(e.clientY+14)+"px"; };
  cv.onmouseleave=()=>$("#tip").style.display="none";
}
const pick=(box,key)=>$$(`#${box} button`).forEach(b=>b.onclick=()=>{ REC[key]=b.dataset.v; REC.page=0; $$("#recBrowse .fbar").forEach(f=>f.querySelectorAll("button").forEach(x=>{ const on=x.dataset.v===REC[f.dataset.k]; x.classList.toggle("on",on); x.setAttribute("aria-pressed",on); })); loadRecords(); });
pick("recOutcome","outcome"); $("#recSource").onchange=e=>{ REC.source=e.target.value; REC.page=0; loadRecords(); };
$("#recPrev").onclick=()=>{ REC.page--; loadRecords(); }; $("#recNext").onclick=()=>{ REC.page++; loadRecords(); };
$("#recBack").onclick=()=>swap(()=>{ REC.one=null; $("#recOne").dataset.id=""; paintRecords(); loadRecords(); },-1);
const markView=()=>$$("#wardView button").forEach(x=>{ const on=x.dataset.v===S.wardView; x.classList.toggle("on",on); x.setAttribute("aria-pressed",on); });
$$("#wardView button").forEach(b=>b.onclick=()=>swap(()=>{ S.wardView=b.dataset.v; markView(); if(S.wardView==="sim"&&!S.wardAsked) loadWard(11); if(S.wardView==="now"&&!RR.now.cur) startWard(); renderAll(); }));

/* ---------------- system status (Settings) */
const SNAME = {camera:"camera", t_core:"chest temperature", t_periph:"finger temperature", imu:"motion", ppg:"pulse and oxygen", ecg:"ECG"};
async function renderSystem(){
  const el=$("#sysRows"); let j; try{ j=await getJSON("/api/status"); }catch(e){ el.innerHTML="<dt>Server</dt><dd>Not answering. Start it with prodrome-app.</dd>"; return; }
  getJSON("/api/lab/security").then(s=>{ $("#signOut").hidden=!s.me; if(s.me) $("#signOut").textContent=`Sign out ${s.me.name} (${s.me.role})`; }).catch(()=>{});
  const m=j.uptime_s/60, rec=k=>j.records[k]?"On this computer":"Not found";
  el.innerHTML=[["Server",`Running for ${m<1?"less than a minute":m<90?Math.round(m)+" min":(m/60).toFixed(1)+" h"}${j.network?", open to other devices with the key":", this computer only"}`],["AI model",`${j.members} networks, trained on ${j.trained_on}`],
    ...(j.sensors?[["Connected",list(j.sensors.map(s=>SNAME[s]||s))]]:[]),["Live sensors",j.live==="locked"?"Encrypted: start with the passphrase":j.live==="none"?"Not connected":j.live==="on"?"Receiving readings":"No new readings"],["Challenge 2019",rec("c2019")],["eICU demo",rec("eicu")]].map(([a,b])=>`<dt>${a}</dt><dd>${esc(b)}</dd>`).join("");
}

/* ---------------- form helpers */
function updateHistory(){
  const h=+$("#height_cm").value, w=+$("#weight_kg").value; $("#bmi").textContent = h&&w ? (w/(h/100)**2).toFixed(1) : "–";
  const n=$$("#history input[type=checkbox]").filter(c=>c.checked).length; $("#histCount").textContent = n? `${n} selected` : "optional";
}
$$("#history input").forEach(i=>i.addEventListener("input",updateHistory)); setTimeout(updateHistory,0);

/* evidence:start (tests/test_ui_logic.py runs this in Node) */
// One mark per tested patient. Until a result is approved every mark is hollow and nothing is claimed.
const FINAL_N = 14933, EV = [["caught","Caught","Sepsis, and Prodrome raised a flag in time"],["missed","Missed","Sepsis, and no flag in time"],["false_alarm","False alarm","No sepsis, but Prodrome raised a flag"],["quiet","Left alone","No sepsis and no flag"]];
function evidenceView(E){
  if(!E) return {head:`${FINAL_N.toLocaleString("en")} real patients, not opened yet.`, sub:"Each square is one past ICU patient kept for the final test. They stay closed until our plan is final. Then each one is sorted into caught, missed or false alarm.",
    groups:[{k:"wait",name:"Waiting",n:FINAL_N,range:"",note:"No result yet"}], source:"Counts from the locked patient split in PHASE3_PLAN.md. Challenge 2019 records from two hospitals."};
  const sick=E.caught.n+E.missed.n;
  return {head:`Prodrome caught ${E.caught.n.toLocaleString("en")} of ${sick.toLocaleString("en")} sepsis patients.`, sub:E.compare, groups:EV.map(([k,name,note])=>({k,name,note,n:E[k].n,range:E[k].range||""})), source:E.source};
}
// Square cells, the same size for every group, so the areas can be compared.
const markCell = (n,w) => n>4000?(w<500?4:6):n>800?(w<500?6:9):(w<500?9:13);
/* evidence:end */
function renderEvidence(){
  const V=evidenceView(S.meta.evidence), box=$("#evMarks"); $("#evHead").textContent=V.head; $("#evSub").textContent=V.sub; $("#evSource").textContent=V.source;
  const key=JSON.stringify(V.groups); if(box.dataset.k!==key){ box.dataset.k=key; box.innerHTML=V.groups.map(g=>`<div class="evg"><canvas role="img" aria-label="${g.n} marks: ${g.name}"></canvas><div class="evn">${g.k==="wait"?EV.slice(0,3).map(([,name])=>`<div class="evw"><b class="num">–</b><span>${name}</span></div>`).join("")+`<span class="hint">${g.note}</span>`:`<b class="num">${g.n.toLocaleString("en")}</b><span>${g.name}</span>${g.range?`<span class="hint">${esc(g.range)}</span>`:""}<span class="hint">${g.note}</span>`}</div></div>`).join(""); }
  drawMarks(V);
}
function drawMarks(V){
  const total=V.groups.reduce((a,g)=>a+g.n,0), css=getComputedStyle(document.documentElement), ink=css.getPropertyValue("--ink").trim(), mute=css.getPropertyValue("--mute").trim();
  $$("#evMarks canvas").forEach((cv,i)=>{ const g=V.groups[i], w=cv.clientWidth; if(!w) return; const c=markCell(total,w), per=Math.floor(w/c), h=Math.max(c,Math.ceil(g.n/per)*c), d=Math.min(2,devicePixelRatio||1), s=c-Math.max(1.5,c*.3);
    cv.style.height=h+"px"; cv.width=Math.round(w*d); cv.height=Math.round(h*d); const x=cv.getContext("2d"); x.scale(d,d); x.fillStyle=x.strokeStyle=g.k==="wait"||g.k==="quiet"?mute:ink; x.lineWidth=c>6?1.5:g.k==="wait"?.6:1; x.beginPath();
    for(let n=0;n<g.n;n++){ const X=n%per*c, Y=Math.floor(n/per)*c;
      if(g.k==="caught") x.rect(X,Y,s,s); else if(g.k==="false_alarm"){ x.moveTo(X,Y+s); x.lineTo(X+s,Y+s); x.lineTo(X,Y); x.closePath(); } else if(g.k==="quiet") x.rect(X+s*.35,Y+s*.35,s*.3,s*.3); else x.rect(X+.5,Y+.5,s-1,s-1); }
    if(g.k==="wait"||g.k==="missed") x.stroke(); else x.fill(); });
}
addEventListener("resize",()=>{ if(S.meta&&tabNow()==="evidence") drawMarks(evidenceView(S.meta.evidence)); });
function renderModel(){
  if(!S.meta) return; const R=S.meta.results, p=R.policy;
  // The saved real-data runs broke the data rules (docs/DETAILS.md), so their accuracy is never shown.
  renderEvidence(); $("#simTest").classList.toggle("invalid",!!R.config.data); $("#modelInvalid").hidden=!R.config.data; $("#modelMore").hidden=!!R.config.data; if(R.config.data) return;
  const P0=R.test_siteA.Prodrome, N0=R.test_siteA.NEWS2||{}, d2=v=>v.toFixed(2), hr=v=>v.toFixed(1)+" h";
  $("#kpis").innerHTML=[["Septic patients caught","","patients_detected",pct,1],["Typical warning before sepsis","","median_hours_warning",hr,1],
    ["False alarms","per patient per day, lower is better","false_alarms_per_patient_day",d2,0],["Extra checks asked for","REVIEWs per patient per day, lower is better","reviews_per_patient_day",d2,0]].map(([n,sub,key,f,up])=>{
      const a=P0[key]||0, b=N0[key]||0, top=key==="patients_detected"?1:Math.max(a,b)||1, bar=(who,v,c)=>`<div class="vsb ${c}"><span>${who}</span><span><i style="width:${v/top*82}%"></i>${f(v)}</span></div>`;
      return `<div class="vsr"><div>${n}<span class="hint">${sub}</span></div><div class="bars">${bar("Prodrome",a,"")}${bar("NEWS2",b,"nw")}</div><div>${a===b?"Same":(a>b)===!!up?"Prodrome better":"NEWS2 better"}</div></div>`; }).join("");
  $("#policy").innerHTML=`<div class="pchips"><div class="pchip"><span>Alert level</span><b>${pct(p.threshold)}</b></div><div class="pchip"><span>Must last</span><b>${p.sustain*5} min</b></div><div class="pchip"><span>Max disagreement</span><b>${p.max_spread==null?"∞":p.max_spread.toFixed(3)}</b></div><div class="pchip"><span>Quiet time after</span><b>${(p.refractory*5/60).toFixed(0)} h</b></div></div><p class="hint" style="margin-top:10px">Prodrome alerts when the risk reaches <b>${pct(p.threshold)}</b> for <b>${p.sustain*5}</b> minutes. It says REVIEW instead when its models disagree too much or the signal is poor. After an alert, it stays quiet for <b>${(p.refractory*5/60).toFixed(0)} h</b> before alerting again. These settings were chosen on separate simulated patients.</p>`;
  const site=$("#modelMore [data-site].on").dataset.site, T=R[site];
  const cols=[["AUROC","AUROC",3],["patients_detected","Detected",2],["median_hours_warning","Warning (h)",1],["false_alarms_per_patient_day","False alarms/day",2],["reviews_per_patient_day","Reviews/day",2],["alert_precision","Alert precision",2]];
  const lowGood=new Set(["false_alarms_per_patient_day","reviews_per_patient_day"]), best={};
  cols.forEach(c=>{ const v=Object.values(T).map(r=>r[c[0]]).filter(x=>x!=null&&isFinite(x)); if(v.length&&c[0]!=="reviews_per_patient_day") best[c[0]]=lowGood.has(c[0])?Math.min(...v):Math.max(...v); });
  $("#perf").innerHTML=`<div style="overflow-x:auto"><table><thead><tr><th></th>${cols.map(c=>`<th>${c[1]}</th>`).join("")}</tr></thead><tbody>${Object.entries(T).map(([k,r])=>`<tr class="${k==="Prodrome"?"me":""}"><td><b>${k}</b></td>${cols.map(c=>`<td class="${r[c[0]]!=null&&r[c[0]]===best[c[0]]?"best":""}">${fmt(r[c[0]],c[2])}</td>`).join("")}</tr>`).join("")}</tbody></table></div><p class="hint">A box marks the best in each column.</p>`;
  const A=R.ablations_AUROC;
  bars($("#abl"),Object.entries(A),{max:1,sign:false,d:3}); $("#abl").insertAdjacentHTML("beforeend",'<p class="hint">From simulated patients. On real hourly records, the personal baseline didn\'t help.</p>');
  const e=R.edge; $("#edge").innerHTML=`<div class="grid g2 edgecmp"><div class="tile"><div class="n">Ensemble</div><div class="v">${e.ensemble_params.toLocaleString()} <small>params</small></div><div class="d flat">AUROC ${fmt(e.ensemble_AUROC,3)} · ${fmt(e.ensemble_latency_ms_cpu,1)} ms</div></div><div class="tile"><div class="n">Distilled student (for Jetson)</div><div class="v">${e.student_params.toLocaleString()} <small>params</small></div><div class="d flat">AUROC ${fmt(e.student_AUROC,3)} · ${fmt(e.student_latency_ms_cpu,1)} ms</div><div class="hint">${(e.ensemble_params/e.student_params).toFixed(0)}× smaller than the ensemble</div></div></div><p class="hint">${e.note}</p>`;
}
$$("#modelMore [data-site]").forEach(b=>b.onclick=()=>{$$("#modelMore [data-site]").forEach(x=>x.classList.toggle("on",x===b));renderModel();});

/* ---------------- fairness */
const FLAB={detection:"Septic patients detected",flagged:"Alerted or reviewed",hours_warning:"Hours of warning",false_alarms_day:"False alarms / patient-day",
  reviews_day:"Reviews / patient-day",abstain_rate:"\"I don't know\" rate",ppg_rejected:"PPG rejected",spo2_bias:"SpO₂ bias (measured − true)",auroc:"AUROC",ece:"Calibration error"};
const FPCT=new Set(["detection","flagged","abstain_rate","ppg_rejected"]);
const ffmt=(m,v,sign=false)=>v==null?"–":FPCT.has(m)?`${sign&&v>0?"+":""}${(100*v).toFixed(0)}${sign?" pts":"%"}`:`${sign&&v>0?"+":""}${v.toFixed(m==="auroc"||m==="ece"?3:2)}`;
S.fg="skin tone"; S.fm="detection"; S.fs="full";
function fairData(){ const F=S.meta&&S.meta.fairness; if(!F) return null;
  if(S.fg==="skin tone"&&S.fs==="noppg") return F.without_ppg["skin tone"];
  if(S.fg==="skin tone"&&S.fs==="cam"&&F.camera_only) return F.camera_only["skin tone"];
  return F.full[S.fg]; }
function renderFairness(){
  const F=S.meta&&S.meta.fairness;
  if(!F){ $("#fairNote").className="banner"; $("#fairNote").innerHTML="<b>No fairness audit yet.</b> Run <code>python run_fairness.py</code>, then reload this page."; return; }
  $("#fairNote").className="banner"; $("#fairNote").innerHTML=`<b>Simulated data.</b> ${F.config.patients} new simulated patients (half skin type V–VI), ${F.config.hours} h each, with 95% intervals from ${F.config.boot} bootstrap resamples. The simulator <i>builds in</i> known optical-sensor effects on darker skin, so this checks that the audit catches them. Real gap sizes need measurements on real people.`;
  $("#fGroup").innerHTML=Object.keys(F.full).map(g=>`<label><input type="radio" name="fgrp" value="${g}" ${g===S.fg?"checked":""}><span>${g[0].toUpperCase()+g.slice(1)}</span></label>`).join("");
  $$("input[name=fgrp]").forEach(r=>r.onchange=()=>{S.fg=r.value; if(S.fg!=="skin tone"){S.fs="full"; $("input[name=fsens][value=full]").checked=true;} renderFairness();});
  $("#fSensor").style.opacity=S.fg==="skin tone"?1:.5; $$("input[name=fsens]").forEach(r=>{r.disabled=S.fg!=="skin tone"; r.onchange=()=>{S.fs=r.value; renderFairness();};});
  $("#fMetrics").innerHTML=Object.keys(FLAB).map(m=>`<span class="chip ${m===S.fm?"on":""}" role="button" tabindex="0" aria-pressed="${m===S.fm}" data-key="fm-${m}" data-m="${m}">${FLAB[m]}</span>`).join("");
  $$("#fMetrics .chip").forEach(c=>c.onclick=()=>{S.fm=c.dataset.m; renderFairness();});
  const A=fairData(), m=S.fm, groups=Object.entries(A.groups), ref=A.reference, gaps=A.gaps;
  // forest plot
  const cv=$("#forest"); cv.dataset.h=40+groups.length*44; const {g,w,h}=setup(cv);
  const vals=groups.flatMap(([,v])=>[v[m].lo,v[m].hi,v[m].est]).filter(v=>v!=null);
  let lo=Math.min(...vals), hi=Math.max(...vals); if(m==="spo2_bias"){lo=Math.min(lo,0);hi=Math.max(hi,0);} const padv=(hi-lo)*.12||.05; lo-=padv; hi+=padv;
  if(FPCT.has(m)||m==="auroc"){lo=Math.max(0,lo); hi=Math.min(1,hi);}
  const L=190,R=96,X=v=>L+(v-lo)/(hi-lo)*(w-L-R);
  g.font=FONT(14); g.textAlign="center"; g.fillStyle=css("--mute"); g.strokeStyle=css("--line");
  for(let k=0;k<=4;k++){ const v=lo+(hi-lo)*k/4, x=Math.round(X(v))+.5; g.setLineDash([2,4]); g.beginPath(); g.moveTo(x,10); g.lineTo(x,h-24); g.stroke(); g.fillText(ffmt(m,v),x,h-8); }
  g.setLineDash([]);
  const refEst=A.groups[ref][m].est;
  if(refEst!=null){ g.strokeStyle=css("--mute"); g.setLineDash([5,4]); g.beginPath(); g.moveTo(X(refEst),10); g.lineTo(X(refEst),h-24); g.stroke(); g.setLineDash([]); }
  if(m==="spo2_bias"){ g.strokeStyle=css("--ink"); g.beginPath(); g.moveTo(X(0),10); g.lineTo(X(0),h-24); g.stroke(); }
  groups.forEach(([name,v],i)=>{ const y=30+i*44, e=v[m], gp=gaps[name]&&gaps[name][m];
    const col=css("--ink"), sure=name!==ref&&gp&&gp.significant;
    g.textAlign="right"; g.fillStyle=css("--ink"); g.font=FONT(16); g.fillText(name,L-14,y+4);
    g.font=FONT(14); g.fillStyle=css("--mute"); g.fillText(`n=${v.n_patients} (${v.n_septic} septic)${name===ref?" · ref":""}`,L-14,y+18);
    if(e.lo!=null){ g.strokeStyle=rgba(col,.9); g.lineWidth=3; g.lineCap="round"; g.beginPath(); g.moveTo(X(e.lo),y); g.lineTo(X(e.hi),y); g.stroke();
      [e.lo,e.hi].forEach(v2=>{ g.beginPath(); g.moveTo(X(v2),y-6); g.lineTo(X(v2),y+6); g.lineWidth=2; g.stroke(); }); }
    if(e.est!=null){ g.fillStyle=sure?col:css("--bg"); g.strokeStyle=col; g.lineWidth=2.5; g.beginPath(); g.arc(X(e.est),y,6,0,7); g.fill(); g.stroke();
      g.textAlign="left"; g.font=FONT(15); g.fillStyle=css("--ink"); const lbl=ffmt(m,e.est)+(sure?gp.worse===false?" better":gp.worse?" worse":" differs":""); const xl=Math.min(X(e.hi??e.est)+10,w-4-g.measureText(lbl).width); g.fillText(lbl,xl,y+4); } });
  const sig=Object.entries(gaps).filter(([,gm])=>gm[m]&&gm[m].significant);
  $("#fHint").textContent = sig.length ? `${sig.length} group(s) differ significantly from ${ref} on this metric.` : `No group differs significantly from ${ref} on this metric (all 95% intervals of the difference include zero).`;
  // findings list
  const allF=S.fg!=="skin tone"?F.findings:S.fs==="noppg"?F.findings_without_ppg:(S.fs==="cam"&&F.findings_camera_only)?F.findings_camera_only:F.findings;
  const fl=allF.filter(f=>f.grouping===S.fg);
  $("#fFindings").innerHTML = fl.length ? `<table><thead><tr><th>Group</th><th>vs</th><th>Metric</th><th>Difference (95% CI)</th><th></th></tr></thead><tbody>${fl.map(f=>`<tr class="click" data-m="${f.metric}"><td><b>${f.group}</b></td><td>${f.reference}</td><td>${FLAB[f.metric]}</td><td>${ffmt(f.metric,f.diff,true)} <span class="hint">(${ffmt(f.metric,f.lo,true)} to ${ffmt(f.metric,f.hi,true)})</span></td><td><b>${f.worse===true?"worse":f.worse===false?"better":"differs"}</b></td></tr>`).join("")}</tbody></table>`
    : `<div class="empty" style="padding:20px">No significant gaps by ${S.fg}${S.fs==="noppg"?" with the pulse board off":S.fs==="cam"?" with camera heart rate only":""}.</div>`;
  // optical sensors measured on raw signals
  const SN=F.sensor; $("#fSensorCard").hidden=!SN;
  if(SN){ const pc=m=>m.est==null?"–":`${(100*m.est).toFixed(0)}%<br><span class="hint">${(100*m.lo).toFixed(0)}–${(100*m.hi).toFixed(0)}%</span>`;
    const nm=(m,d=1)=>m.est==null?"–":`${m.est.toFixed(d)}<br><span class="hint">${m.lo.toFixed(d)}–${m.hi.toFixed(d)}</span>`;
    const bad=(g,k)=>(F.findings_sensor||[]).some(f=>f.group===g&&f.metric===k&&f.worse!==false)?' class="hi"':"";
    $("#fSensorTable").innerHTML=`<thead><tr><th>Skin tone</th><th>Camera HR kept</th><th>Kept within 5 bpm</th><th>Error when kept</th><th>Wrong but kept</th><th>Pulse board kept</th><th>SpO₂ bias</th></tr></thead><tbody>${
      Object.entries(SN.by_skin).map(([g,b])=>`<tr><td><b>${g}</b></td><td${bad(g,"camera_kept")}>${pc(b.camera_kept)}</td><td${bad(g,"camera_within5_when_kept")}>${pc(b.camera_within5_when_kept)}</td><td${bad(g,"camera_mae_when_kept")}>${nm(b.camera_mae_when_kept)} bpm</td><td${bad(g,"camera_wrong_but_kept")}>${pc(b.camera_wrong_but_kept)}</td><td${bad(g,"pulse_kept")}>${pc(b.pulse_kept)}</td><td${bad(g,"spo2_bias")}>${nm(b.spo2_bias,2)}</td></tr>`).join("")}</tbody>`;
    $("#fSensorHint").textContent=`Measured on simulated raw signals: 6 skin types × heart rates ${SN.config.hrs.join(", ")} bpm × movement levels ${SN.config.motions.join(", ")} × ${SN.config.seeds} repeats. "Kept" = passed the quality check. A box means clearly worse than skin type I–II.`; }
  $$("#fFindings tr.click").forEach(tr=>tr.onclick=()=>{S.fm=tr.dataset.m; renderFairness(); $("#forest").scrollIntoView({behavior:"smooth",block:"center"});});
  // table
  const ms=Object.keys(FLAB);
  $("#fTable").innerHTML=`<thead><tr><th>Group</th>${ms.map(k=>`<th>${FLAB[k]}</th>`).join("")}</tr></thead><tbody>${groups.map(([n,v])=>`<tr><td><b>${n}</b>${n===ref?' <span class="hint">ref</span>':""}</td>${ms.map(k=>{const gp=gaps[n]&&gaps[n][k]; return `<td class="${gp&&gp.significant?"hi":""}">${ffmt(k,v[k].est)}${gp&&gp.significant?gp.worse===false?" better":gp.worse?" worse":"":""}<br><span class="hint">${v[k].lo==null?"":ffmt(k,v[k].lo)+"–"+ffmt(k,v[k].hi)}</span></td>`;}).join("")}</tr>`).join("")}</tbody>`;
}

/* ---------------- when sepsis might start (Why) */
function renderProg(){
  const p=S.data.records[S.now].prog, fa=firstAlertT(), t=S.data.records[S.now].t;
  $("#progCard").innerHTML=fa!=null&&t-fa>=1?`<p class="bigline">${outlook(S.data.records,S.now,kind(S.data.records[S.now].status))}</p><p class="hint">The guess about timing stops one hour after the first alert.</p>`:!p||p.if_onset_median_h==null?'<p class="empty">No estimate yet.</p>'
    :`<p class="bigline">In about ${Math.round(p.if_onset_median_h)} hour${Math.round(p.if_onset_median_h)===1?"":"s"}</p><p class="hint">A rough guess, and only if sepsis develops at all. It comes from a separate part of the model, so it can disagree with the risk above.</p>`;
}

/* ---------------- live bed (Jetson recordings) */
const liveName=(key,j)=>(j.info.simulated?"Simulated live bed":"Live bed")+(key?" "+key:"");
async function checkLive(){
  try{ const get=async k=>{ const r=await fetch("/api/live"+(k?"?bed="+encodeURIComponent(k):"")); if(r.status===401){ location.href="/login"; throw 0; } if(!r.ok) throw 0; return r.json(); };
    const first=await get(""), L={"":first}, more=(first.beds||[]).filter(Boolean), got=await Promise.allSettled(more.map(get)); more.forEach((k,i)=>{ const v=got[i].value||S.lives?.[k]; if(v) L[k]=v; });
    S.lives=L; S.liveData=first.records.length?first:Object.values(L).find(j=>j.records.length)||first;
    for(const [k,j] of Object.entries(L)) if(j.records.length){ const now=nowKind(j.records.at(-1).status,!!j.info.stale), was=(S.liveKind=S.liveKind||{})[k]; S.liveKind[k]=now; if(was!=null&&was!==now&&!(S.isLive&&S.liveKey===k)) tell(liveName(k,j),now); }      // a live bed that isn't open still speaks up
    if(tabNow()==="ward"&&S.wardView==="sim"&&S.ward&&S.liveData.records.length&&!R.playing) setHour(simState()); const j=L[S.liveKey||""]; if(S.isLive&&j&&j.records.length) refreshLive(j); }catch{}
}
function openLive(tab,key=""){ const j=S.lives[key]; S.isLive=true; S.liveKey=key; openRun(j,liveName(key,j),"live",null,tab); }
$("#baseReset").onclick=async()=>{ if(!confirm("Prodrome will forget what is normal for this patient and learn it again. There is no risk for the next hour. Restart?")) return;
  try{ const r=await fetch("/api/lab/baseline_reset",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({bed:S.liveKey||""})}), j=await r.json(); if(!r.ok) throw new Error(j.error); alert("The baseline restarts with the next reading."); }catch(e){ alert(e.message); } };
function refreshLive(j){
  const atEnd=S.now>=S.data.records.length-1;
  S.data=j; $("#scrub").max=j.records.length-1;
  if(atEnd) setNow(j.records.length-1); else renderAll();
}
setInterval(checkLive,15000); setTimeout(checkLive,500);
addEventListener("resize",()=>renderAll());
matchMedia("(prefers-color-scheme: dark)").addEventListener("change",()=>{ if(S.data) paintScrub(); renderAll(); });

/* ---------------- settings + accessibility */
const SET_DEF = {v:3, theme:"dark", zoom:"1", contrast:false, cb:false, font:false, motion:false, sound:false, speak:false, nAlert:true, nReview:true, nLost:true, nLate:true, nDesk:false};
const SWITCHES = [["setContrast","contrast"],["setCb","cb"],["setFont","font"],["setMotion","motion"],["setSound","sound"],["setSpeak","speak"],["setNAlert","nAlert"],["setNReview","nReview"],["setNLost","nLost"],["setNLate","nLate"],["setNDesk","nDesk"]];
let SET = {...SET_DEF};
// Before version 3 the starting theme was saved without being chosen, so everyone starts on black once. Light stays a choice.
try{ const old=JSON.parse(localStorage.getItem("prodrome-settings")||"{}"); SET = {...SET_DEF, ...old, v:3}; if((old.v||0)<3) SET.theme="dark"; }catch{}
function applySettings(){
  const r = document.documentElement;
  r.dataset.theme = SET.theme==="auto" ? "" : SET.theme;
  if(SET.theme==="auto") delete r.dataset.theme;
  r.style.setProperty("--zoom", SET.zoom);
  r.dataset.contrast = SET.contrast ? "high" : "";
  r.dataset.cb = SET.cb ? "on" : "";
  r.dataset.font = SET.font ? "readable" : "";
  r.dataset.motion = SET.motion || matchMedia("(prefers-reduced-motion: reduce)").matches ? "reduce" : "";
  $("#setTheme").value=SET.theme; $("#setZoom").value=SET.zoom;
  $$("#themeChoices button").forEach(b=>b.setAttribute("aria-checked",b.dataset.v===SET.theme));
  $$("#zoomChoices button").forEach(b=>b.setAttribute("aria-checked",b.dataset.v===String(SET.zoom)));
  for(const [id,k] of SWITCHES) $("#"+id).checked=!!SET[k];
  try{ localStorage.setItem("prodrome-settings", JSON.stringify(SET)); }catch{}
  setHH(); setTimeout(()=>{ if(S.data) paintScrub(); renderAll(); });
}
$("#setTheme").onchange=e=>{SET.theme=e.target.value; applySettings();};
$("#setZoom").onchange=e=>{SET.zoom=e.target.value; applySettings();};
for(const [id,k] of SWITCHES)
  $("#"+id).onchange=async e=>{ let on=e.target.checked; if(k==="nDesk"&&on&&(!("Notification" in window)||await Notification.requestPermission()!=="granted")){ on=false; $("#resetMsg").textContent="Your browser is blocking notifications."; } SET[k]=on; applySettings(); };
$("#setSave").onclick=()=>{ const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([JSON.stringify(SET,null,1)],{type:"application/json"})); a.download="prodrome-settings.json"; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),2000); };
$("#setLoadBox").onkeydown=e=>{ if(e.key==="Enter"||e.key===" "){ e.preventDefault(); $("#setLoad").click(); } };
$("#setLoad").onchange=async e=>{ const f=e.target.files[0]; if(!f) return; try{ const o=JSON.parse(await f.text()), ok={}; for(const k in SET_DEF) if(typeof o[k]===typeof SET_DEF[k]) ok[k]=o[k];
  if(!Object.keys(ok).length) throw 0; if(!["light","dark","auto"].includes(ok.theme)) delete ok.theme; if(ok.zoom!=null&&!(ok.zoom>=.8&&ok.zoom<=2)) delete ok.zoom; SET={...SET_DEF,...ok}; applySettings(); $("#resetMsg").textContent="Settings loaded."; }catch{ $("#resetMsg").textContent="That isn't a Prodrome settings file."; } e.target.value=""; };
$("#setReset").onclick=()=>{SET={...SET_DEF}; applySettings();
  $("#resetMsg").textContent="Settings reset."; setTimeout(()=>$("#resetMsg").textContent="",2500);};
$$("#themeChoices button").forEach(b=>b.onclick=()=>{ SET.theme=b.dataset.v; applySettings(); });
$$("#zoomChoices button").forEach(b=>b.onclick=()=>{ SET.zoom=b.dataset.v; applySettings(); });
$("#setTest").onclick=()=>{ beep("ALERT"); say("Test. Bed one is now on alert."); };
applySettings();

let AC=null;
function beep(k){
  try{ AC = AC || new (window.AudioContext||window.webkitAudioContext)();
    const tones = k==="ALERT" ? [880,660,880] : [660];
    tones.forEach((f,i)=>{ const o=AC.createOscillator(), g=AC.createGain(), t=AC.currentTime+i*0.22;
      o.frequency.value=f; o.type="sine"; g.gain.setValueAtTime(0.0001,t); g.gain.exponentialRampToValueAtTime(0.25,t+0.02);
      g.gain.exponentialRampToValueAtTime(0.0001,t+0.18); o.connect(g).connect(AC.destination); o.start(t); o.stop(t+0.2); });
  }catch{}
}
function say(text){ try{ if(!("speechSynthesis" in window)) return; speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(text)); }catch{} }
function announce(){
  if(!S.data) return;
  const k = nowKind(S.data.records[S.now].status,stale());
  if(S.lastKind!=null && k!==S.lastKind) tell(S.name||"This patient",k);
  S.lastKind = k;
}
function notify(k,msg){ if(SET.sound) beep(k); if(SET.speak) say(msg); if(SET.nDesk&&"Notification" in window&&Notification.permission==="granted") try{ new Notification("Prodrome",{body:msg}); }catch{} }
function tell(who,k){
  if(k==="ALERT"||kcls(k)==="REVIEW"){
    const msg = k==="ALERT" ? `${who} is now on alert. Sepsis risk is high.` : k==="REVIEW" ? `${who} needs review. The system is not sure.`
      : k==="LOST" ? `${who}: no signal from the sensors. Check the sensors and the patient.` : `${who}: status not recognised. Check the patient.`;
    $("#announce").textContent = msg;
    if(SET[k==="ALERT"?"nAlert":k==="REVIEW"?"nReview":"nLost"]) notify(k,msg);
  }
}

/* ---------------- help + keyboard */
$("#helpBtn").onclick=()=>$("#help").showModal();
$("#helpClose").onclick=()=>$("#help").close();
document.addEventListener("keydown",e=>{
  if(e.ctrlKey||e.metaKey||e.altKey) return;
  if(["INPUT","SELECT","TEXTAREA"].includes(e.target.tagName)||document.querySelector("dialog[open]")&&!($("#help").open&&e.key==="?")) return;
  if(e.target.matches("[role=button]")&&(e.key==="Enter"||e.code==="Space")){ e.preventDefault(); e.target.click(); return; }
  const tabs=$$("nav button[data-tab]");
  if(/^[1-9]$/.test(e.key)){ const b=tabs[+e.key-1]; if(b){ go(b.dataset.tab); b.focus(); } return; }
  if(e.key==="?"){ e.preventDefault(); const d=$("#help"); d.open?d.close():d.showModal(); return; }
  if(e.key==="s"||e.key==="S"){ go("settings"); return; }
  if(!S.data) return;
  const perH = Math.round(1/stepH(S.data.records));
  if(e.code==="Space" && e.target.tagName!=="BUTTON"){ e.preventDefault(); play(); }
  else if(e.key==="ArrowRight"){ play(false); setNow(S.now + (e.shiftKey?6:1)*perH); }
  else if(e.key==="ArrowLeft"){ play(false); setNow(S.now - (e.shiftKey?6:1)*perH); }
  else if(e.key==="Home"){ play(false); setNow(0); }
  else if(e.key==="End"){ play(false); setNow(1e9); }
});
// arrow keys move between tabs when the tab bar has focus (ARIA tabs pattern)
$("#tabs").addEventListener("keydown",e=>{
  if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key) || !e.target.dataset.tab) return;
  e.stopPropagation(); e.preventDefault();
  const tabs=$$("nav button[data-tab]").filter(b=>!b.disabled), i=tabs.indexOf(e.target);
  const b=tabs[(i+(["ArrowRight","ArrowDown"].includes(e.key)?1:-1)+tabs.length)%tabs.length]; b.focus(); showTab(b.dataset.tab);
},true);

/* ---------------- care: hour-1 bundle, triggers, medicines, handover */
const BUNDLE = [
  {id:"lactate", what:"Measure lactate", why:"Repeat within 2–4 h if above 2 mmol/L."},
  {id:"cultures", what:"Take blood cultures", why:"Before antibiotics, if that causes no delay."},
  {id:"abx", what:"Give broad-spectrum antibiotics", why:"Follow the local guideline for choice and dose."},
  {id:"fluids", what:"Give fluids: 30 mL/kg crystalloid", why:"For low blood pressure, or lactate of 4 or more.", cond:"fluids"},
  {id:"pressors", what:"Start vasopressors", why:"For blood pressure that stays low. Aim for MAP 65 or more.", cond:"pressors"},
];
const MED_EFFECTS = {
  beta_blocker:"<b>Beta blocker:</b> the heart rate may not rise during sepsis. Prodrome watches <i>relative</i> tachycardia (heart rate against this person's own baseline) rather than a fixed threshold, so look at the trend, not the number.",
  antipyretic:"<b>Paracetamol:</b> can hide a fever for 4–6 hours after each dose. The temperature <i>trend</i> is more useful than a single reading.",
  steroids:"<b>Steroids:</b> can blunt fever and raise the white cell count on their own, which makes SIRS less reliable.",
  immunosuppressed:"<b>Weak immunity:</b> may not mount a fever or a high white count at all. Breathing rate and heart rate changes matter more.",
};
const tH = h => h==null ? "–" : `${Math.floor(h)}:${String(Math.round((h%1)*60)).padStart(2,"0")}`;
// Care works for whichever patient is chosen in the Ward: a real past patient (practice only), a simulated one or a live bed.
const pastCare = () => S.wardView==="now"&&!!R.cur&&!!R.bed, CARE = () => pastCare()?(CARES["now"+R.bed]??=newCare()):S.care;
const hourAt = t => pastCare()?`hour ${Math.floor(t)}`:`${t.toFixed(1)} h`, pastBed = () => R.cur.beds.find(b=>b.bed===R.bed)||R.cur.beds[0];
// The one-hour clock. On a live bed it runs from the first ALERT. Otherwise it starts when someone opens the checklist, in real time.
function bundleSince(fa){ return fa==null?null:S.isLive&&!pastCare()?careNow()-fa:CARE().opened?(Date.now()-CARE().opened)/3.6e6:null; }
function paintClock(){ const el=$("#bundleClock"); if(!S.data&&!pastCare()||!el) return; const fa=firstAlertT(), h=bundleSince(fa), s=Math.floor((h||0)*3600);
  el.textContent=h==null?"":S.isLive&&!pastCare()?`${tH(h)} since the first alert`:`${Math.floor(s/60)}:${String(s%60).padStart(2,"0")} since you opened it`; }
setInterval(()=>{ if(tabNow()==="care") paintClock(); },1000);
function careNow(){ return pastCare()?R.hour:S.data.records[S.now].t; }
function firstAlertT(){ if(pastCare()) return R.urgent[R.bed]??null; const r=S.data.records.slice(0,S.now+1).find(r=>kind(r.status)==="ALERT"); return r?r.t:null; }
function latestObs(){ if(pastCare()){ const b=pastBed(), n=b.now; return {hr:n.hr,rr:n.rr,spo2:n.spo2,temp:n.temp,sbp:n.sbp,news2:b.status==="ENDED"?null:b.score,shock_index:n.hr!=null&&n.sbp?n.hr/n.sbp:null,past:true}; }
  const t=careNow(), obs=(S.data.info.observations||[]).filter(o=>o.t<=t+1e-9);
  const last=obs.at(-1)||{}, lab=[...obs].reverse().find(o=>o.lactate!=null)||{}; return {...last, lactate:lab.lactate, wbc:lab.wbc, labT:lab.t}; }
function weightKg(){ return pastCare()?null:+(S.data.info.weight_kg || $("#weight_kg").value) || 70; }
/* step:start (tests/test_ui_logic.py runs this in Node) */
// The one step to do now: the first that is needed and neither done nor skipped.
const nextStep = (list, st, need) => list.find(b=>st.done[b.id]==null&&!st.skip[b.id]&&(!b.cond||need[b.cond]))||null;
/* step:end */
function renderCare(){
  const past=pastCare(), st=CARE(), t=careNow(), fa=firstAlertT(), o=latestObs(), k=past?null:nowKind(S.data.records[S.now].status,stale()), pb=past?pastBed():null, info=past?{}:S.data.info;
  const hypot=o.sbp!=null&&o.sbp<90, lac4=o.lactate!=null&&o.lactate>=4, need={fluids:hypot||lac4, pressors:hypot&&st.done.fluids!=null};
  const urgent=past?pb.status==="URGENT"||pb.status==="SEPSIS":k==="ALERT", on=urgent||fa!=null||st.go||Object.keys(st.done).length>0, name=past?R.bed:S.name||"Your patient"; if(on&&!st.opened) st.opened=Date.now();
  $("#careName").textContent=name; $("#careLabel").textContent=past?"For practice only. This is a past patient, so nothing you do here changes their care.":S.isLive&&!info.simulated?"Live bed. Research prototype, not a medical device.":"For practice only. This patient is simulated. Research prototype, not a medical device.";
  if(past){ const h=`<span class="${pb.status}"><span class="pst">${markOf(pb)}</span></span>`, p=$("#carePill"); if(p.dataset.h!==h){ p.dataset.h=h; p.innerHTML=h; } } else paintPill();
  const warn=k==="LOST"||k==="UNKNOWN"; $("#careBanner").hidden=!warn; $("#careBanner").textContent=warn?`${KTEXT[k]}: check the sensors and the patient.`:"";
  const next=nextStep(BUNDLE,st,need), done=BUNDLE.filter(b=>st.done[b.id]!=null).length, left=BUNDLE.filter(b=>st.done[b.id]==null&&!st.skip[b.id]&&(!b.cond||need[b.cond])).length;
  paintClock(); $("#bundlePct").textContent=!on?"First-hour sepsis checklist":next?`Step ${done+1} of ${done+left}`:`${done} of ${BUNDLE.length} steps done`; $("#bundleClock").hidden=!on||!next;
  const flag=past?pb.status==="NEWS2"&&pb.say:flagNow()?.say;
  const what=!on?flag?"Check this patient.":"No checklist needed now.":next?next.what+".":"Checklist finished.", h2=$("#stepWhat"); if(h2.textContent!==what){ h2.textContent=what; if(st.moved&&!calm()) h2.animate([{transform:"translateX(28px)",opacity:.2},{transform:"none",opacity:1}],{duration:220,easing:"cubic-bezier(.215,.61,.355,1)"}); } st.moved=false;
  $("#stepWhy").textContent=!on?flag?`${flag.replace(": check this patient","")} The sepsis checklist is only for an ALERT, but you can practise it.`:`${name} has no urgent warning. You can still practise the steps.`:next?next.why:Object.keys(st.skip).length?"Some steps were skipped. They are listed below.":"Keep watching, and check the vital signs again.";
  $("#evCsv").parentElement.hidden=past;                          // a real patient's readings are never saved to a file from here
  const btns=!on?'<button class="b primary" data-key="st-go">Practise the checklist</button>':next?`<button class="b primary" data-key="st-done">Done</button><button class="lk" data-key="st-skip">Skip</button>`:"", bx=$("#stepBtns"), wasIn=bx.contains(document.activeElement);
  if(bx.dataset.h!==btns){ bx.dataset.h=btns; bx.innerHTML=btns; }
  const act=(key,f)=>{ const e=bx.querySelector(`[data-key=${key}]`); if(e) e.onclick=()=>{ f(); st.moved=true; renderCare(); (bx.querySelector("button")||h2).focus({preventScroll:true}); }; };
  act("st-go",()=>{ st.go=true; }); act("st-done",()=>{ st.done[next.id]=t; }); act("st-skip",()=>{ st.skip[next.id]=true; });
  $("#bundle").hidden=!on; const rest=BUNDLE.filter(b=>b!==next), undo=b=>`<button class="lk" type="button" data-key="un-${b.id}" data-undo="${b.id}" aria-label="Undo: ${b.what}">Undo</button>`;
  $("#bundle").innerHTML=rest.map(b=>{ const d=st.done[b.id], sk=st.skip[b.id]; return `<li class="${d!=null?"done":sk?"skipped":"later"}"><span class="what">${b.what}</span><span class="when">${d!=null?`Done at ${hourAt(d)}`:sk?"Skipped":b.cond&&!need[b.cond]?"Not needed now":"Later"}</span>${d!=null||sk?undo(b):"<span></span>"}</li>`; }).join("");
  $$("#bundle [data-undo]").forEach(b=>b.onclick=()=>{ delete st.done[b.dataset.undo]; delete st.skip[b.dataset.undo]; st.go=true; renderCare(); (bx.querySelector("button")||h2).focus({preventScroll:true}); });
  drawCare();
  // triggers
  const row=(l,v,bad,note="")=>`<div class="bar"><span class="l">${l}</span><b class="${bad?"out":""}">${v}</b><span class="hint">${note}</span></div>`, kg=weightKg();
  $("#triggers").innerHTML =
    row("Systolic BP", o.sbp!=null?`${fmt(o.sbp,0)} mmHg`:past?"no reading":"–", hypot, hypot?"below 90: low":"") +
    row("Lactate", o.lactate!=null?`${fmt(o.lactate,1)} mmol/L`:past?"not in this replay":"not measured yet", o.lactate>=2, o.labT!=null?`at ${o.labT.toFixed(0)} h`:"") +
    row("Shock index", fmt(o.shock_index,2), o.shock_index>=1, o.shock_index>=1?"1 or more: concerning":"") +
    (past?row("NEWS2",o.news2??"–",o.news2>=5):row("qSOFA / NEWS2", o.qsofa!=null?`${o.qsofa} / ${o.news2}`:"–", o.qsofa>=2||o.news2>=5)) +
    `<div class="medeff">${kg?`<b>Fluid volume for ${fmt(kg,0)} kg:</b> 30 mL/kg = <b>${Math.round(30*kg/10)*10} mL</b>.`:"<b>Fluid volume:</b> 30 mL/kg. This dataset doesn't give the patient's weight."} ${need.fluids?"<b>Needed now</b>":"Not needed by the current readings"}. Give in boluses and reassess after each; be cautious with heart or kidney failure.</div>`;
  // medicine effects
  const keys=[...(info.medications||[]),...(info.conditions||[])].filter(k=>MED_EFFECTS[k]);
  $("#medEffects").innerHTML = keys.length ? keys.map(k=>`<div class="medeff">${MED_EFFECTS[k]}</div>`).join("")
    : `<p class="hint">${past?"This dataset doesn't list the patient's medicines or conditions.":"None of this patient's medicines or conditions are known to mask sepsis signs."} Beta blockers, paracetamol, steroids and weak immunity would show a note here.</p>`;
  // med log
  $("#medTable").hidden=$("#medCsv").hidden=!st.meds.length;
  $("#medRows").innerHTML = st.meds.map((m,i)=>`<tr><td>${past?"Hour "+Math.floor(m.t):m.t.toFixed(1)+" h"}</td><td>${esc(m.name)}</td><td>${esc(m.dose)||"–"}</td><td>${m.route}</td><td><button class="lk" data-del="${i}" aria-label="Remove ${esc(m.name)}">Remove</button></td></tr>`).join("");
  $$("#medRows [data-del]").forEach(b=>b.onclick=()=>{ st.meds.splice(+b.dataset.del,1); renderCare(); });
  const abx = st.meds.find(m=>/antibiotic|cillin|cef|penem|vanco|genta|tazo|mycin|floxacin/i.test(m.name));
  $("#abxNote").textContent = !abx||fa==null ? "" : !S.isLive||past ? `First antibiotic at ${hourAt(abx.t)}.` : `First antibiotic ${abx.t>=fa?tH(abx.t-fa)+" after the first alert":"before the first alert"}${abx.t-fa>1?" (later than the 1-hour target)":""}.`;
  const note=sbar(); $("#sbar").textContent = note;
  $("#sbarv").innerHTML=note.split("\n").filter(l=>l.trim()).map(l=>{ const m=l.match(/^([SBAR])  (.*)$/);
    return m?`<div><b class="L">${m[1]}</b><span>${esc(m[2])}</span></div>`:l.startsWith("   ")?`<div><b class="L"></b><span>${esc(l.trim())}</span></div>`:`<div class="foot">${esc(l)}</div>`; }).join("");
}
function esc(s){ return String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]); }
$("#medForm").onsubmit=e=>{ e.preventDefault(); if(!S.data&&!pastCare()) return; const st=CARE();
  st.meds.push({t:careNow(), name:$("#medName").value.trim(), dose:$("#medDose").value.trim(), route:$("#medRoute").value});
  st.meds.sort((a,b)=>a.t-b.t);
  if(/antibiotic|cillin|cef|penem|vanco|genta|tazo|mycin|floxacin/i.test($("#medName").value) && st.done.abx==null) st.done.abx=careNow();
  if(/bolus|crystalloid|chloride|hartmann|plasma-?lyte/i.test($("#medName").value) && st.done.fluids==null) st.done.fluids=careNow();
  if(/noradrenaline|norepinephrine|vasopressin/i.test($("#medName").value) && st.done.pressors==null) st.done.pressors=careNow();
  e.target.reset(); renderCare(); $("#medName").focus(); };
const csvSave=(name,rows)=>{ const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(v=>{ let s=v==null?"":String(v); if(typeof v==="string"&&/^[=+\-@]/.test(s)) s="'"+s; return `"${s.replace(/"/g,'""')}"`; }).join(",")).join("\n")],{type:"text/csv"})); a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),2000); };
$("#evCsv").onclick=()=>{ if(!S.data) return; csvSave("prodrome_alert_history.csv",[["bed","status","from_h","to_h","still_going","highest_risk"],...pastEvents(S.data.records,S.now).map(e=>[S.name,e.k,+e.t0.toFixed(2),+e.t1.toFixed(2),e.going?"yes":"no",Math.max(...S.data.records.slice(e.i0,e.i1+1).map(r=>r.risk??0)).toFixed(3)])]); };
$("#rdCsv").onclick=()=>{ if(!S.data) return; csvSave("prodrome_readings.csv",[["bed","hour","status","risk","heart_rate","breathing","oxygen","temperature"],...S.data.records.slice(0,S.now+1).map(r=>[S.name,+r.t.toFixed(3),r.status,r.risk,r.f.hr,r.f.resp_rate,r.f.spo2,r.f.t_core])]); };
$("#signOut").onclick=async()=>{ await fetch("/api/logout",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"}); location.href="/login"; };
$("#medCsv").onclick=()=>{ if(!S.data&&!pastCare()) return; const st=CARE();
  csvSave("prodrome_medications.csv",[["time_h","medicine","dose","route"],...st.meds.map(m=>[m.t.toFixed(2),m.name,m.dose,m.route])]); };
function sbar(){
  const st=CARE(), doneL=BUNDLE.filter(b=>st.done[b.id]!=null).map(b=>`${b.what.toLowerCase()} (${hourAt(st.done[b.id])})`), log=`   Checklist: ${doneL.length?doneL.join("; "):"nothing ticked yet"}. Medicines logged: ${st.meds.length?st.meds.map(m=>`${m.name}${m.dose?" "+m.dose:""} ${m.route} (${hourAt(m.t)})`).join("; "):"none"}.`;
  if(pastCare()){ const b=pastBed(), rd=PKEYS.map(k=>`${PV[k].name.toLowerCase()} ${shown(k,b.now[k])}${b.now[k]!=null&&b.age_h?.[k]?` (${ago(b.age_h[k])})`:""}`).join(", ");
    return [`S  ${b.bed}: ${wordOf(b).toLowerCase()} at hour ${Math.floor(R.hour)}. ${sayOf(b)}`,`B  ${personOf(b)}. A past ICU patient. This dataset doesn't list conditions or medicines.${b.onset!=null?` Sepsis began at hour ${b.onset}.`:""}`,
      `A  ${rd[0].toUpperCase()+rd.slice(1)}. ${b.why}`,log,`R  ${b.status==="URGENT"?"Urgent review by a clinician now. Screen for sepsis.":b.status==="SEPSIS"?"Sepsis has begun. Urgent review by a clinician now.":b.status==="CHECK"||b.status==="NEWS2"?"Ask a clinician to review soon, and repeat a full set of readings.":b.status==="SENSOR"?"Take a full set of readings now.":b.status==="ENDED"?"The record has ended.":`Continue routine monitoring. ${byAI()?"Prodrome":"NEWS2"} can miss sepsis, so check again if you are worried.`}`,``,
      `Practice only: a real past patient, replayed. ${byAI()?"Status from Prodrome, trained on past ICU records.":"Status from NEWS2, not from Prodrome."} Made with Prodrome, a research prototype. Not for clinical decisions.`].join("\n"); }
  const i=S.data.info, cur=S.data.records[S.now], k=nowKind(cur.status,stale()), o=latestObs(), fa=firstAlertT(), f=cur.f, bp=st.bp.filter(b=>b.t<=cur.t+1e-9).sort((a,b)=>a.t-b.t).at(-1);
  const ctx=[...(i.conditions||[]),...(i.medications||[])].map(c=>CONDN[c]||c).join(", ")||"none recorded";
  const rec = k==="ALERT" ? "Urgent review by a clinician now. Screen for sepsis and complete the hour-1 bundle. Escalate if blood pressure is low."
    : k==="REVIEW" ? "The system is not sure. Please review within the hour and repeat a full set of observations."
    : k==="LOST" ? "No current sensor readings: Prodrome cannot judge this patient. Check the sensors and take a full set of observations now."
    : k==="UNKNOWN" ? "Prodrome's status was not recognised. Take a full set of observations now."
    : k==="warm" ? "Still learning this person's baseline. Continue routine observations."
    : silent(k,f) ? `${silent(k,f)[0]}: there is no ${silent(k,f)[1]} reading. Until it works, check by hand.`
    : "Continue routine monitoring. Re-check if the trend changes.";
  return [
`S  ${S.name||"Patient"}: Prodrome status ${KTEXT[face(k,f)]}${k==="ALERT"&&stale()?" (no signal since)":""} at ${cur.t.toFixed(1)} h, ${k==="LOST"?"last ":""}risk ${pctOf(cur.risk)}.${fa!=null?` First alert at ${fa.toFixed(1)} h.`:""}`,
`B  ${i.age!=null?Math.round(i.age)+" y, "+(i.sex?"male":"female"):i.simulated?"A pretend Jetson with a simulated patient":"Live sensors"}. Conditions and medicines: ${ctx}.${i.source?` Suspected source: ${i.source}.`:""}`,
`A  HR ${reading(f.hr,0)}, RR ${reading(f.resp_rate,0)}, SpO2 ${f.spo2==null?(fitted(f,"spo2")?"no reading":"not measured: no sensor, check by hand"):reading(f.spo2,0)+"%"}, temp ${f.t_core==null?missing(f,"t_core"):reading(f.t_core,1)+" °C"}. Last ward obs: BP ${fmt(o.sbp,0)}, NEWS2 ${o.news2??"–"}, qSOFA ${o.qsofa??"–"}, lactate ${o.lactate!=null?fmt(o.lactate,1):"not measured"}.${bp?` Blood pressure typed in: systolic ${bp.v} at ${bp.t.toFixed(1)} h.`:""}${(x=>x?" "+x:"")(k==="LOST"||k==="UNKNOWN"?"":outlook(S.data.records,S.now,k))}`,
log,
`R  ${rec}`,
``,
`Generated by Prodrome, a research prototype${S.isLive&&!i.simulated?"":" using simulated data"}. Not for clinical decisions.`].join("\n");
}
$("#sbarCopy").onclick=async()=>{ try{ await navigator.clipboard.writeText($("#sbar").textContent); $("#sbarCopy").textContent="Copied"; setTimeout(()=>$("#sbarCopy").textContent="Copy",1500);}catch{} };
$("#sbarPrint").onclick=()=>{ document.body.classList.add("print-sbar"); print(); document.body.classList.remove("print-sbar"); };


/* ---------------- slider bubbles + scenario preview */
function bubble(el,b,text){ const p=((+el.value-(+el.min))/((+el.max)-(+el.min)||1)); b.parentElement.style.setProperty("--p",p); b.textContent=text; }
function drawPreview(){
  const cv=$("#pv"); if(!cv||!cv.clientWidth) return;
  const H=+$("#hours").value||36, on=+$("#onset_hour").value, sev=+$("#severity").value, sep=$("input[name=scenario]:checked").value==="sepsis";
  const warn=Math.max(1,on-(2+3*(sev-0.5)/0.6)), pts=[];
  for(let t=0;t<=H;t+=H/120){ let r=0.03+0.015*Math.sin(t*1.7);
    if(sep){ const x=(t-warn)/(1.2+1.5*(1.1-sev)); r+= (0.55+0.4*(sev-0.5)/0.6)/(1+Math.exp(-x*2.2)); }
    pts.push([t,Math.min(.99,Math.max(0,r))]); }
  const keep=S.hover; S.hover=null;
  chart(cv,{series:[{pts,color:M.ink}],ymin:0,ymax:1,tmax:H,pad:{l:12,r:12,t:44,b:26},axes:false,
    vlines:sep?[{t:on,dash:[5,4],label:"Sepsis starts "+on+" h"}]:[]});
  S.hover=keep;
  const g=cv.getContext("2d"); g.fillStyle=M.dim; g.font=FONT(14); g.textAlign="left"; g.fillText("0 h",12,132); g.textAlign="right"; g.fillText(H+" h",cv.clientWidth-12,132);
  $("#pvCap").innerHTML = sep ? `about <b>${(on-warn).toFixed(0)} h</b> of warning before onset` : `<b>stays low</b>: no alert expected`;
}
function syncSliders(){
  const o=$("#onset_hour"), v=$("#severity");
  $("#onsetMin").textContent=o.min+" h"; $("#onsetMax").textContent=o.max+" h";
  bubble(o,$("#onsetB"),"hour "+o.value); bubble(v,$("#sevB"),sevName(+v.value)); drawPreview();
}
for(const id of ["onset_hour","severity","hours"]) $("#"+id).addEventListener("input",syncSliders);
$$("input[name=scenario]").forEach(r=>r.addEventListener("change",syncSliders));
addEventListener("resize",()=>drawPreview());
setTimeout(syncSliders,50);

// Graphs are drawn with the page's font, so draw them again once it has loaded.
document.fonts?.ready.then(()=>renderAll());
Promise.all([document.fonts?.load(FONT(16))]).then(()=>renderAll()).catch(()=>{});
const boot = () => fetch("/api/meta").then(r=>r.json())      // called at the end of replay.js, once both scripts are here
  .then(m=>{S.meta=m; const h=location.hash.slice(1); showTab(TABS.includes(h)||PART_OF[h]||h==="details"?h:"ward"); if(!tabNow()) showTab("ward"); startWard(); if(location.search==="?help"){ history.replaceState(null,"",location.pathname+location.hash); $("#help").showModal(); }})
  .catch(()=>{ hideSplash(); showTab("ward"); $("#nowHead").textContent="Can't reach the Prodrome server. Start it, then reload this page."; });
