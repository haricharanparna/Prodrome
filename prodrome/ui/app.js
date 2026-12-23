"use strict";
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const S = {data:null, meta:null, now:0, hover:null, playing:false, timer:null, vsel:["hr","resp_rate","t_gradient","perf_index"], vmode:"raw", filter:"all"};
const KEY = ["hr","resp_rate","spo2","t_core","t_gradient","perf_index","rel_tachy","temp_trend"];
const GROUP_OF = {hr:"pulse",rmssd:"pulse",sdnn:"pulse",spo2:"pulse",perf_index:"pulse",pulse_amp_var:"pulse",t_core:"temp",t_periph:"temp",t_gradient:"temp",resp_rate:"breath",activity:"breath",temp_trend:"derived",rr_var:"derived",rel_tachy:"derived"};
const GCOL = {get pulse(){return css("--d1")},get temp(){return css("--d2")},get breath(){return css("--d3")},get derived(){return css("--d4")}};   // sensors: never red, amber or green
const GNAME = {pulse:"Pulse board",temp:"Temperature",breath:"Breathing (camera)",derived:"Derived"};
const CONDN = {copd:"COPD",diabetes:"Diabetes",immunosuppressed:"Weak immunity",recent_surgery:"Recent surgery",beta_blocker:"Beta blocker",antipyretic:"Paracetamol",steroids:"Steroids"};
const SKIN = ["#f6dcc7","#eac3a0","#d3a27a","#a87650","#7a4f31","#4a2f1f"];
const fmt = (v,d=1) => v==null||!isFinite(v) ? "–" : (+v).toFixed(d);


/* ---------------- page headers: say which page you are on */
const PAGES = {
  ward:["Ward","Every bed at the same moment, most urgent first."],
  patient:["Patient","Status, risk, vitals and why, on one page. Score comparison and alert history are below."],
  care:["Care","Sepsis checklist, medication log, handover and score calculator."],
  evidence:["Evidence","How Prodrome was tested, whether it is fair, and what it can't do."],
  settings:["Settings","Theme, text size, contrast, sound and keyboard."],
};
for(const [id,[title,desc]] of Object.entries(PAGES)){
  const sec=document.getElementById(id); if(!sec) continue;
  const ico=$(`nav button[data-tab="${id}"] svg`);
  const h=document.createElement("div"); h.className="phead";
  h.innerHTML=`<div class="pico">${ico?ico.outerHTML:""}</div><div><h1>${title}</h1><p>${desc}</p></div>`;
  sec.prepend(h);
}
const setHH=()=>document.documentElement.style.setProperty("--hh",$("header").offsetHeight+"px");
setHH(); addEventListener("resize",setHH);

/* ---------------- collapsible sidebar (remembered in this browser) */
$$("nav.side button[data-tab]").forEach(b=>b.title=b.querySelector("span")?.firstChild?.textContent||"");
function setNavMin(on){
  document.documentElement.classList.toggle("navmin",on);
  const t=$("#navToggle"); t.setAttribute("aria-expanded",!on);
  t.title=on?"Expand sidebar ([)":"Collapse sidebar ([)"; t.querySelector("span").textContent=on?"Expand":"Collapse";
  try{localStorage.setItem("prodrome-navmin",on?"1":"0")}catch{}
  const sw=document.getElementById("setNav"); if(sw) sw.checked=on;
}
$("#navToggle").onclick=()=>setNavMin(!document.documentElement.classList.contains("navmin"));
try{ if(localStorage.getItem("prodrome-navmin")==="1") setNavMin(true); }catch{}
document.addEventListener("keydown",e=>{
  if(e.key!=="["||e.ctrlKey||e.metaKey||e.altKey||["INPUT","SELECT","TEXTAREA"].includes(e.target.tagName)) return;
  $("#navToggle").click();
});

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
  if(k==="news2"){ if(r.total>=7) return ["High risk: urgent clinical response",css("--alert")];
    if(r.total>=5) return ["Medium risk: urgent ward review",css("--review")];
    if(r.any3) return ["Low–medium: a single 3, urgent ward review",css("--review")];
    return ["Low risk: continue routine monitoring",css("--ok")]; }
  const lim=2, pos=r.total>=lim;
  return [pos? (k==="qsofa"?"Positive: higher risk of poor outcome, assess for sepsis":"Positive: meets SIRS, consider infection")
             : "Negative (does not rule sepsis out)", pos?css("--alert"):css("--ok")];
}
function renderScores(){
  const box=$("#scoreCards");
  if(!box.dataset.built){ box.dataset.built=1;
    box.innerHTML=Object.entries(SCORE_DEF).map(([k,d])=>`<div class="card"><h2>${d.name}</h2>${d.items.map(i=>`<div class="sitem"><div class="lab">${i.label}<span class="pts" data-pts="${k}-${i.id}"></span></div>
      <div class="sseg" role="group" aria-label="${d.name}: ${i.label}">${i.opts.map((o,j)=>`<button type="button" data-k="${k}" data-i="${i.id}" data-j="${j}" class="${o[1]>=3?"p3":o[1]===2&&k==="news2"?"p2":""}" aria-pressed="false">${o[0]}</button>`).join("")}</div></div>`).join("")}</div>`).join("");
    box.addEventListener("click",e=>{ const b=e.target.closest(".sseg button"); if(!b) return; const {k,i,j}=b.dataset;
      SC[k][i] = SC[k][i]===+j ? null : +j; renderScores(); });
  }
  $$("#scoreCards .sseg button").forEach(b=>b.setAttribute("aria-pressed", SC[b.dataset.k][b.dataset.i]===+b.dataset.j));
  $$("#scoreCards [data-pts]").forEach(e=>{ const [k,i]=e.dataset.pts.split("-"), it=SCORE_DEF[k].items.find(x=>x.id===i), j=SC[k][i];
    e.textContent = j==null ? "" : `+${it.opts[j][1]}`; });
  $("#scoreBar").innerHTML=Object.keys(SCORE_DEF).map(k=>{ const r=scoreOf(k), [m,c]=scoreMeaning(k,r), full=r.n===r.of;
    return `<div class="sr1" style="--sc:${r.n?c:"var(--mute)"}"><div class="n">${SCORE_DEF[k].name}</div><div class="v">${r.n?r.total:"–"}<small> / ${k==="news2"?20:r.of}</small></div>
      <div class="m">${r.n?(full?m:"Provisional: "+m):"Not started"}</div>${full?"":`<div class="todo">${r.of-r.n} item${r.of-r.n===1?"":"s"} left</div>`}</div>`; }).join("");
  $("#scFill").disabled=!S.data;
  $("#scFill").title=S.data?"Copy the open patient's latest readings":"Open a patient first";
}
function bucket(v,cuts){ if(v==null||!isFinite(v)) return null; for(let i=0;i<cuts.length;i++) if(v<=cuts[i]) return i; return cuts.length; }
$("#scFill").onclick=()=>{
  if(!S.data) return; const o=latestObs(), f=S.data.records[S.now].f;
  const hr=o.hr??f.hr, rr=o.rr??f.resp_rate, t=o.temp??f.t_core, sbp=o.sbp, spo2=o.spo2??f.spo2, avpu=o.avpu||"A", o2=!!o.o2, wbc=o.wbc;
  SC.news2={rr:bucket(rr,[8,11,20,24]), spo2:bucket(spo2,[91,93,95]), o2:o2?1:0, sbp:bucket(sbp,[90,100,110,219]),
            hr:bucket(hr,[40,50,90,110,130]), acvpu:avpu==="A"?0:1, temp:bucket(t==null?null:Math.round(t*10)/10,[35.0,36.0,38.0,39.0])};
  SC.qsofa={rr:rr==null?null:+(rr>=22), ment:avpu==="A"?0:1, sbp:sbp==null?null:+(sbp<=100)};
  SC.sirs={temp:t==null?null:+(t>38||t<36), hr:hr==null?null:+(hr>90), rr:rr==null?null:+(rr>20), wbc:wbc==null?null:+(wbc>12||wbc<4)};
  renderScores();
};
$("#scClear").onclick=()=>{ SC={news2:{},qsofa:{},sirs:{}}; renderScores(); };

/* ================= Sticky hour-1 bundle bar (shown on every patient page once an ALERT has fired) */
const PATIENT_TABS=["patient","care"];
function renderBundleBar(tab){
  const bar=$("#bundleBar"); let fa=null, B=[];
  try{ B=BUNDLE; fa=S.data?firstAlertT():null; }catch{ bar.hidden=true; return; }
  if(fa==null || !PATIENT_TABS.includes(tab)){ bar.hidden=true; return; }
  const since=careNow()-fa, done=B.filter(b=>S.care.done[b.id]!=null).length, all=done===B.length;
  const late=!all&&since>1, soon=!all&&since>0.75;
  bar.hidden=false; bar.classList.toggle("late",late); bar.classList.toggle("flow",tab==="patient");
  bar.style.setProperty("--bc", all?css("--ok"):late?css("--alert"):soon?css("--review"):css("--accent"));
  const st=all?"Bundle complete":late?`Overdue by ${tH(since-1)}`:soon?`Due in ${Math.max(0,Math.round((1-since)*60))} min`:"On track";
  bar.innerHTML=`<div class="bclock">${tH(since)}</div><div><div class="bt">Hour-1 sepsis bundle · ${st}</div><div class="hint">since first alert at ${fa.toFixed(1)} h · ${done}/${B.length} done</div></div>
    <div class="bsteps">${B.map(b=>`<span class="bs ${S.care.done[b.id]!=null?"done":""}">${S.care.done[b.id]!=null?"✓ ":""}${b.what.replace(/^(Measure|Take|Give|Start) /,"")}</span>`).join("")}</div>
    ${tab==="care"?"":`<button class="b bgo" onclick="go('care')">Open checklist</button>`}`;
  const key=S.runId+"-late"; if(late&&!S[key]){ S[key]=1; if(SET.sound) beep("ALERT"); if(SET.speak) say("The sepsis bundle is overdue."); }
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
const PART_OF = {monitor:["patient"], vitals:["patient","vitals"], why:["patient","why"], compare:["patient","compare"], alerts:["patient","alerts"],
  medlog:["care","medlog"], handover:["care","handover"], scores:["care","scores"],
  model:["evidence","model"], fairness:["evidence","fairness"], limits:["evidence","limits"], about:["evidence","about"]};
const TABS = ["ward","patient","care","evidence","settings"];
const tabNow = () => $$("main section").find(x=>!x.hidden)?.id;
function showTab(id){
  if(id==="details") return openDemo();
  const [tab,part]=PART_OF[id]||[id];
  $$("nav button[data-tab]").forEach(b=>b.setAttribute("aria-selected", b.dataset.tab===tab));
  $$("main section").forEach(s=>s.hidden = s.id!==tab);
  history.replaceState(null,"","#"+id); PAINTED.clear();
  scrollTo(0,0); renderAll();
  const el=part&&document.getElementById(part); if(el&&el.offsetParent) el.scrollIntoView();
}
// Same as showTab, with a short slide between pages. Pages further down the menu come from below, earlier ones from above.
const calm = () => document.documentElement.dataset.motion==="reduce"||document.hidden;
function swap(change, dir=1){
  if(calm()||!document.startViewTransition) return change();
  document.documentElement.style.setProperty("--dir",dir); const t=document.startViewTransition(change);
  t.ready.catch(()=>{}); t.finished.catch(()=>{});            // a quick second click skips the first slide
}
function go(id){
  const to=(PART_OF[id]||[id])[0], from=tabNow();
  if(id==="details"||to===from) return showTab(id);
  swap(()=>showTab(id), TABS.indexOf(to)>=TABS.indexOf(from)?1:-1);
}
$$("nav button[data-tab]").forEach(b=>b.onclick=()=>go(b.dataset.tab));
function openDemo(){ const d=$("#demo"); if(!d.open) d.showModal(); formSummary(); syncSliders(); }
$$(".demoBtn").forEach(b=>b.onclick=openDemo); $("#demoClose").onclick=()=>$("#demo").close();

/* ---------------- form */
$("#swatches").innerHTML = SKIN.map((c,i)=>`<label title="Type ${i+1}"><input type="radio" name="skin_tone" value="${i+1}" ${i==2?"checked":""}><span style="background:${c};${i>3?'color:#fffa':''}">${["I","II","III","IV","V","VI"][i]}</span></label>`).join("");
const sevName = v => v<0.65?"mild":v<0.9?"moderate":"severe";
$("#onset_hour").oninput = e=>{$("#onsetV").textContent=e.target.value; paintRange(e.target);};
$("#severity").oninput = e=>{$("#sevV").textContent=sevName(+e.target.value); paintRange(e.target); e.target.style.setProperty("--fill", +e.target.value<0.65?css("--ok"):+e.target.value<0.9?css("--review"):css("--alert"));};
setTimeout(()=>{ paintRange($("#onset_hour")); $("#severity").dispatchEvent(new Event("input")); });
$("#hours").oninput = e=>{const h=+e.target.value||36; $("#onset_hour").max=Math.max(10,h-2); $("#onsetV").textContent=$("#onset_hour").value;};
$$("input[name=scenario]").forEach(r=>r.onchange=()=>$("#sepsisOpts").style.display = r.value==="sepsis"&&r.checked||$("input[name=scenario]:checked").value==="sepsis"?"":"none");
try{const saved=JSON.parse(sessionStorage.getItem("prodrome-form")||"{}");for(const[k,v]of Object.entries(saved)){const el=$(`[name=${k}]`);if(!el)continue;if(el.type==="radio")$(`[name=${k}][value="${v}"]`)?.click();else if(el.type==="checkbox")el.checked=!!v;else el.value=v;}}catch{}

$("#form").onsubmit = async e=>{
  e.preventDefault();
  const fd = new FormData(e.target), body = Object.fromEntries(fd.entries());
  for(const k of ["beta_blocker","hypothermic","copd","diabetes","immunosuppressed","recent_surgery","antipyretic","steroids"]) body[k]=fd.has(k);
  sessionStorage.setItem("prodrome-form", JSON.stringify(body));   // this browser tab only
  const btn=$("#run"); btn.disabled=true; btn.innerHTML='<span class="spin"></span>Simulating…';
  $("#runMsg").textContent = body.mode==="raw" ? "Full signal path takes about 25 seconds." : "";
  try{
    const r = await fetch("/api/simulate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const j = await r.json(); if(!r.ok) throw new Error(j.error||r.status);
    $("#demo").close(); swap(()=>openRun(j, body.name.trim(), body.scenario));
  }catch(err){ $("#runMsg").textContent = "Couldn't run the simulation: "+err.message; }
  finally{ btn.disabled=false; btn.textContent="Start monitoring"; }
};
function openRun(j, name, scenario){
    if(scenario!=="live") S.isLive=false;
    S.data = j; S.name = name||""; S.now = 0; S.runId = Date.now().toString(36); S.care = {done:{}, meds:[], bp:[]}; S.bpAnyway=false; $("#check1").dataset.key0=""; S.lastKind = null;
    const firstRisk = j.records.findIndex(r=>r.risk!=null);
    $("#scrub").max = j.records.length-1;
    const i = j.info;
    $("#nwho").textContent = S.name||"Demo patient";
    $("#who").textContent = `${S.name||"Demo patient"} · ${Math.round(i.age)} y · ${i.sex? "M":"F"} · skin type ${["I","II","III","IV","V","VI"][i.skin_tone-1]} · ${scenario==="sepsis"?"sepsis scenario":"stays well"}`;
    const ctx=[...(i.conditions||[]),...(i.medications||[])].map(k=>`<span class="badge">${CONDN[k]||k}</span>`).join("");
    $("#ctx").innerHTML = `<span class="hint">BMI ${fmt(i.bmi,0)}${i.source?` · infection source: ${i.source}`:""}</span> ${ctx}`;
    setNow(j.records.length-1); showTab("monitor"); setNow(Math.max(firstRisk,0)); play(true);
}

/* ---------------- time / replay */
function paintRange(el){ const p=((+el.value-(+el.min||0))/((+el.max||100)-(+el.min||0)||1))*100; el.style.setProperty("--pct",p+"%"); }
function paintScrub(){
  const recs=S.data.records, n=Math.max(2,recs.length), el=$("#scrub"), now=S.now/(n-1)*100, col={ALERT:css("--alert"),REVIEW:css("--review"),LOST:css("--review"),UNKNOWN:css("--review"),ok:css("--accent"),warm:css("--mute")};
  const stops=[]; let k0=kind(recs[0].status), i0=0;
  const push=(k,a,b)=>{ const c=col[k]; stops.push(`${c} ${a}%`,`${c} ${b}%`); };
  for(let i=1;i<=n;i++){ const k=i<n?kind((recs[i]||recs[0]).status):null; if(k!==k0){ push(k0,i0/(n-1)*100,Math.min(100,i/(n-1)*100)); k0=k; i0=i; } }
  const timeline=`linear-gradient(90deg,${stops.join(",")})`, veil=`linear-gradient(90deg,transparent ${now}%,${rgba(css("--card"),.78)} ${now}%)`;
  el.style.setProperty("--track",`${veil},${timeline}`); el.style.setProperty("--fill",col[kind(recs[S.now].status)]);
  const tmax=recs.at(-1).t; $("#ticks").innerHTML=[0,.25,.5,.75,1].map(f=>`<span>${(tmax*f).toFixed(0)} h</span>`).join("");
}
function setNow(i){
  if(!S.data) return; const n=S.data.records.length;
  S.now = Math.max(0,Math.min(n-1,i|0)); $("#scrub").value=S.now;
  const t=S.data.records[S.now].t; $("#clock").textContent=`${t.toFixed(1)} h`;
  paintScrub();
  if(["patient","care"].includes(tabNow())) renderAll(); else paintPill();      // the other tabs don't follow the replay
  announce();
}
function play(on){
  S.playing = on ?? !S.playing; $("#play").textContent = S.playing?"Pause":"Replay"; $("#play").classList.toggle("on",S.playing); $("#play").setAttribute("aria-label",S.playing?"Pause replay":"Play replay");
  clearInterval(S.timer);
  if(S.playing){ if(S.now>=S.data.records.length-1) setNow(0);
    S.timer=setInterval(()=>{ if(S.now>=S.data.records.length-1) return play(false); setNow(S.now + +$("#speed").value); }, 60); }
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
function smoothPath(g, pts){ // pts: [[x,y],...] -> monotone-ish smooth curve through midpoints
  g.moveTo(pts[0][0],pts[0][1]);
  if(pts.length<3){ for(const p of pts.slice(1)) g.lineTo(p[0],p[1]); return; }
  for(let i=1;i<pts.length-1;i++){ const mx=(pts[i][0]+pts[i+1][0])/2, my=(pts[i][1]+pts[i+1][1])/2; g.quadraticCurveTo(pts[i][0],pts[i][1],mx,my); }
  const l=pts.at(-1); g.lineTo(l[0],l[1]);
}
function chart(cv, {series, ymin, ymax, tmax, shade=[], vlines=[], hlines=[], yfmt=v=>fmt(v,1), pad={l:42,r:14,t:12,b:24}, upto, axes=true}){
  tmax=Math.max(tmax,1/12);                                  // one record: avoid a zero-width time axis
  const {g,w,h}=setup(cv), X=t=>pad.l+t/tmax*(w-pad.l-pad.r), Y=v=>h-pad.b-(v-ymin)/(ymax-ymin||1)*(h-pad.t-pad.b);
  const top=pad.t, bot=h-pad.b, mute=css("--mute");
  g.lineCap="round"; g.lineJoin="round";
  // grid: soft dotted horizontals, labels outside
  g.font="500 11px system-ui"; g.fillStyle=mute; g.strokeStyle=css("--grid"); g.lineWidth=1;
  if(axes){
  for(let k=0;k<=4;k++){const v=ymin+(ymax-ymin)*k/4,y=Math.round(Y(v))+.5; g.setLineDash(k===0?[]:[2,4]); g.beginPath(); g.moveTo(pad.l,y); g.lineTo(w-pad.r,y); g.stroke(); g.textAlign="right"; g.fillText(yfmt(v),pad.l-8,y+4);}
  g.setLineDash([]); g.textAlign="center"; const step=tmax>48?12:6; for(let t=0;t<=tmax;t+=step) g.fillText(t+" h",X(t),h-6);
  }
  // shaded spans with soft edges
  for(const s of shade){ const x0=X(s.t0), x1=Math.max(x0+1.5,X(s.t1)); const gr=g.createLinearGradient(0,top,0,bot);
    gr.addColorStop(0,rgba(s.color,(s.alpha??.18)*1.4)); gr.addColorStop(1,rgba(s.color,(s.alpha??.18)*.5)); g.fillStyle=gr; g.fillRect(x0,top,x1-x0,bot-top); }
  const hoverPts=[];
  for(const s of series){
    const pts=s.pts.filter(p=>upto==null||p[0]<=upto);
    if(s.band){ g.fillStyle=rgba(s.color,.14); g.beginPath(); let first=true;
      for(const p of pts) if(p[1]!=null){ g[first?"moveTo":"lineTo"](X(p[0]),Y(Math.min(ymax,p[1]+p[2]))); first=false; }
      for(const p of [...pts].reverse()) if(p[1]!=null) g.lineTo(X(p[0]),Y(Math.max(ymin,p[1]-p[2])));
      g.fill(); }
    // split into continuous segments
    const segs=[]; let cur=[], lastT=-1;
    for(const p of pts){ if(p[1]==null||!isFinite(p[1])){ if(cur.length) segs.push(cur); cur=[]; continue; }
      if(s.gap&&cur.length&&p[0]-lastT>s.gap){ segs.push(cur); cur=[]; }
      const x=X(p[0]), y=Y(Math.max(ymin,Math.min(ymax,p[1])));
      if(s.step&&cur.length) cur.push([x,cur.at(-1)[1]]);
      cur.push([x,y]); lastT=p[0]; }
    if(cur.length) segs.push(cur);
    // stroke style: solid colour, or a vertical "heat" gradient (calm -> amber at threshold -> red)
    let stroke=s.color;
    if(s.heat){ const gr=g.createLinearGradient(0,bot,0,top); const tf=Math.min(.95,Math.max(.05,(s.heat-ymin)/(ymax-ymin)));
      gr.addColorStop(0,s.color); gr.addColorStop(Math.max(0,tf-.08),s.color); gr.addColorStop(tf,css("--review")); gr.addColorStop(Math.min(1,tf+.35),css("--alert")); gr.addColorStop(1,css("--alert")); stroke=gr; }
    for(const seg of segs){
      if(s.fill&&seg.length>1){ const gr=g.createLinearGradient(0,top,0,bot); gr.addColorStop(0,rgba(s.color,.28)); gr.addColorStop(1,rgba(s.color,0));
        g.beginPath(); s.step||s.straight?(g.moveTo(...seg[0]),seg.slice(1).forEach(p=>g.lineTo(...p))):smoothPath(g,seg); g.lineTo(seg.at(-1)[0],bot); g.lineTo(seg[0][0],bot); g.closePath(); g.fillStyle=gr; g.fill(); }
      g.beginPath(); s.step||s.straight?(g.moveTo(...seg[0]),seg.slice(1).forEach(p=>g.lineTo(...p))):smoothPath(g,seg);
      g.strokeStyle=stroke; g.lineWidth=s.width||2; g.setLineDash(s.dash||[]);
      if(s.glow){ g.shadowColor=rgba(s.color,.55); g.shadowBlur=8; }
      g.stroke(); g.shadowBlur=0; g.setLineDash([]);
    }
    if(s.heat && upto!=null && segs.length){ const [lx,ly]=segs.at(-1).at(-1), v=1-(ly-top)/(bot-top), c=v>.66?css("--alert"):v>.4?css("--review"):s.color;
      const rg=g.createRadialGradient(lx,ly,0,lx,ly,16); rg.addColorStop(0,rgba(c,.45)); rg.addColorStop(1,rgba(c,0));
      g.fillStyle=rg; g.beginPath(); g.arc(lx,ly,16,0,7); g.fill(); g.fillStyle=c; g.beginPath(); g.arc(lx,ly,4.5,0,7); g.fill();
      g.strokeStyle=css("--card"); g.lineWidth=2; g.stroke(); }
    if(S.hover!=null){ let best=null; for(const p of pts) if(p[1]!=null&&isFinite(p[1])&&(!best||Math.abs(p[0]-S.hover)<Math.abs(best[0]-S.hover))) best=p;
      if(best) hoverPts.push([X(best[0]),Y(Math.max(ymin,Math.min(ymax,best[1]))),s.color]); }
  }
  for(const l of hlines){ g.strokeStyle=rgba(l.color,.8); g.lineWidth=1; g.setLineDash([5,5]); g.beginPath(); const y=Math.round(Y(l.v))+.5; g.moveTo(pad.l,y); g.lineTo(w-pad.r,y); g.stroke(); g.setLineDash([]);
    if(l.label){ g.font="500 11px system-ui"; g.fillStyle=l.color; g.textAlign="right"; g.fillText(l.label,w-pad.r-4,Y(l.v)+(l.below?14:-5)); } }
  for(const l of vlines){ g.strokeStyle=l.color; g.lineWidth=l.width||1.5; g.setLineDash(l.dash||[]); g.beginPath(); g.moveTo(X(l.t),top); g.lineTo(X(l.t),bot); g.stroke(); g.setLineDash([]);
    if(l.label){ g.font="600 11px system-ui"; const tw=g.measureText(l.label).width, lx=X(l.t)+tw+12>w?X(l.t)-tw-9:X(l.t)+5, ly=top+3+(l.row||0)*17;
      g.fillStyle=rgba(css("--card"),.85); g.beginPath(); g.roundRect(lx-3,ly-1,tw+8,15,4); g.fill(); g.fillStyle=l.color; g.textAlign="left"; g.fillText(l.label,lx+1,ly+10); } }
  if(S.hover!=null){ const x=X(S.hover); g.strokeStyle=rgba(mute,.6); g.lineWidth=1; g.beginPath(); g.moveTo(x,top); g.lineTo(x,bot); g.stroke();
    for(const [px,py,c] of hoverPts){ g.fillStyle=rgba(c,.22); g.beginPath(); g.arc(px,py,8,0,7); g.fill(); g.fillStyle=css("--card"); g.beginPath(); g.arc(px,py,4.5,0,7); g.fill(); g.strokeStyle=c; g.lineWidth=2.5; g.stroke(); } }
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
// Only the exact status "ok" is OK. Anything this page doesn't recognise is a warning, never reassurance.
const kind = s => { s=String(s??""); return s.startsWith("ALERT")?"ALERT":s.startsWith("REVIEW")?"REVIEW":s.startsWith("NO SIGNAL")?"LOST":s==="warming up"?"warm":s==="ok"?"ok":"UNKNOWN"; };
// A vital with no usable reading says so: never a number, and never "0.0 SD".
const reading = (v, d=1) => v==null||!Number.isFinite(+v) ? "no reading" : (+v).toFixed(d);
const sdText = (v, z) => v==null||!Number.isFinite(+v)||z==null ? "no reading" : `${z>=0?"▲":"▼"} ${Math.abs(z).toFixed(1)} SD`;
const KTEXT = {ALERT:"ALERT", REVIEW:"REVIEW", LOST:"NO SIGNAL", UNKNOWN:"CHECK STATUS", warm:"learning baseline", ok:"OK"};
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
const wardRank = b => { const k=nowKind(b.status,!!b.stale); return k==="ALERT"?0:k==="REVIEW"?1:k==="UNKNOWN"?2:k==="LOST"?3:k==="ok"?(b.first_alert!=null?4:5):6; };
const wardOrder = beds => [...beds].sort((a,b)=>wardRank(a)-wardRank(b)||(b.risk||0)-(a.risk||0));
// [time since any sensor's last good reading, sensors that have been silent for 15 minutes or more]
const lastGood = (m, seconds) => { const N={pulse:"Pulse board",temp:"Temperature",breath:"Breathing (camera)"}, extra=(seconds||0)/60;
  const ago=x=>{ x+=extra; return x<10?"just now":x<90?`${Math.round(x)} min ago`:`${(x/60).toFixed(1)} h ago`; }, v=Object.values(m||{}).filter(x=>x!=null);
  if(!v.length) return ["none yet",[]];
  const best=Math.min(...v); return [ago(best), Object.keys(N).filter(g=>g in m&&(m[g]==null||m[g]-best>=15)).map(g=>`${N[g]}: ${m[g]==null?"none yet":ago(m[g])}`)]; };
/* pure:end */
const stale = () => !!(S.isLive&&S.data&&S.data.info.stale);
function spans(recs, k){ const out=[]; let s=null; const dt=stepH(recs);
  recs.forEach((r,i)=>{ const on=kind(r.status)===k; if(on&&!s) s={i0:i,t0:r.t}; if(!on&&s){out.push({...s,i1:i-1,t1:recs[i-1].t+dt}); s=null;} });
  if(s) out.push({...s,i1:recs.length-1,t1:recs.at(-1).t+dt}); return out; }

/* ---------------- renderers */
const PAINTED = new Set(), DIRTY = new Set(); let HOLD=false;
const PARTS = {ward:{ward:()=>renderWard()}, evidence:{model:()=>renderModel(), fairness:()=>renderFairness()}, settings:{sysCard:()=>renderSystem()},
  patient:{monitor:()=>renderMonitor(), vitals:()=>renderVitals(), why:()=>renderWhy(), compare:()=>renderCompare(), alerts:()=>renderAlerts()},
  care:{careBody:()=>renderCare(), scores:()=>renderScores()}};
function paintPill(){
  if(!S.data) return; const k=nowKind(S.data.records[S.now].status,stale()), pill=$("#pill");
  if(pill.dataset.k&&pill.dataset.k!==k&&!calm()) pill.animate([{transform:"scale(1)"},{transform:"scale(1.14)"},{transform:"scale(1)"}],{duration:320,easing:"ease-out"});
  pill.dataset.k=k; pill.className="pill "+kcls(k).toLowerCase(); pill.textContent = KTEXT[k]+(k==="ALERT"&&stale()?" · NO SIGNAL":"");
}
function renderAll(){
  const tab=tabNow(); if(!tab) return;
  paintDataLabel(tab); renderBundleBar(tab); paintPill();
  const has=!!S.data; $("#noPatient").hidden=$("#noCare").hidden=has; $("#patientBody").hidden=$("#careBody").hidden=!has;
  DIRTY.clear(); for(const id of Object.keys(PARTS[tab]||{})) if(has||(tab!=="patient"&&id!=="careBody")) DIRTY.add(id);
  paintParts();
}
// Draws the parts on screen now and the rest when they scroll into view, so one long page stays quick.
function paintParts(all){
  if(HOLD&&!all) return;                                     // mid-click: redrawing would swallow the click
  const tab=tabNow(), a=document.activeElement, key=a&&a.dataset&&a.dataset.key, id=a&&a.id;
  for(const p of [...DIRTY]){ const r=document.getElementById(p).getBoundingClientRect();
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
  const past=st.wardTab&&st.realRecords; $("header").classList.toggle("past",past);          // the open simulated bed isn't the record on screen
  if(st.wardTab) $("#ward .phead p")?.replaceChildren(past?"Past patients from open research datasets.":"Every bed at the same moment, most urgent first.");
  $("#dataLabel").textContent=dataLabel(st); [$("#dataBadge").textContent,$("#dataBadge").title]=dataBadge(st);
}
function riskTip(r){ return `<b>${r.t.toFixed(1)} h</b><br>risk ${fmt(r.risk,2)} ± ${fmt(2*(r.spread||0),2)}<br>${r.status}<br>HR ${reading(r.f.hr,0)} · RR ${reading(r.f.resp_rate,0)} · T ${reading(r.f.t_core,1)}${r.f.t_core==null?"":"°C"}`; }
function renderChanged(){
  const cur=S.data.records[S.now], k=nowKind(cur.status,stale()), old=stale()&&S.now>=S.data.records.length-1;
  $("#changed").innerHTML=`<span><i class="tag ${kcls(k)}" style="${k==="ok"?"background:var(--ok)":k==="warm"?"background:var(--mute)":""}">${KTEXT[k]}</i> What changed</span><b>${esc(old?"No new readings from the sensors, so nothing new can be compared.":cur.changed)}</b>`;
}
function renderCheck(k){
  const cur=S.data.records[S.now], el=$("#check1"), c=k==="REVIEW"?cur.check:null, la=S.data.records.slice(0,S.now+1).filter(r=>kind(r.status)==="ALERT").at(-1)?.t, a=bpNow(k,S.care.bp,cur.t,la);
  const askBp=!!c&&(c.kind==="bp"||S.bpAnyway)||a?.level==="now", key=JSON.stringify([c,a,askBp]);
  el.hidden=!c&&!a; if(el.dataset.key0===key) return;                             // unchanged: leave what is being typed alone
  el.dataset.key0=key; el.className="check1 "+(a?.level==="now"?"now":"");
  el.innerHTML=`<div class="ch"><b>Check one thing</b><span class="hint">Prototype rule, not yet tested</span></div>
    ${c?`<p>${esc(c.why)}</p><p class="ask">${esc(c.ask)}</p>`:""}
    ${c&&c.kind==="sensor"&&!askBp?`<button class="b" type="button" id="bpAnyway">Can't fix it? Check blood pressure instead</button>`:""}
    ${askBp?`<form id="bpForm" novalidate><label for="bpIn">Systolic blood pressure (top number)</label><div class="row"><input type="number" id="bpIn" inputmode="numeric" min="40" max="300" autocomplete="off" aria-describedby="bpMsg"><span class="unit">mmHg</span><button class="b primary" type="submit">Check</button></div></form>`:""}
    <div id="bpMsg" role="status">${a?`<b class="${a.level}">${a.text}</b><span class="hint">${a.v} mmHg at ${a.t.toFixed(1)} h. ${a.recent?"A normal blood pressure doesn't cancel an ALERT.":a.level==="now"?"100 or below is a qSOFA warning sign.":"Above the qSOFA cutoff of 100. This doesn't rule sepsis out."}</span>`:""}</div>
    <p class="hint">Worried about the patient? Get help whatever this says. It never changes the risk score or an ALERT.</p>`;
  if($("#bpAnyway")) $("#bpAnyway").onclick=()=>{ S.bpAnyway=true; renderCheck(k); $("#bpIn").focus(); };
  const f=$("#bpForm"); if(!f) return;
  $("#bpIn").onfocus=()=>play(false);
  f.onsubmit=e=>{ e.preventDefault(); const v=$("#bpIn").value, r=bpAdvice(v);
    if(r.level==="bad"){ $("#bpMsg").innerHTML=`<b class="due">${r.text}</b>`; $("#bpIn").focus(); return; }
    S.care.bp.push({t:careNow(),v:+v}); renderAll(); };
}
/* check:end */
function renderMonitor(){
  renderChanged(); renderCheck(nowKind(S.data.records[S.now].status,stale()));
  const d=S.data, recs=d.records, cur=recs[S.now], tmax=recs.at(-1).t, thr=d.policy.threshold, on=d.info.onset_hours;
  const k=nowKind(cur.status,stale()), b=$("#banner"); b.className="banner "+kcls(k);
  b.innerHTML = k==="warm" ? `<b>Learning ${S.name||"your"}${S.name?"'s":""} normal.</b> Risk scoring starts after the first hour.`
    : k==="ALERT" ? `<b>ALERT: sustained rise in sepsis risk (${fmt(cur.risk,2)}).</b> ${cur.prog?"Estimate: "+cur.prog.summary+". ":""}Check the patient. See <a href="#why" onclick="go('why');return false">Why</a>.`
    : k==="REVIEW" ? `<b>REVIEW: risk is elevated but the model isn't sure.</b> Reason: ${cur.status.replace(/^REVIEW - risk elevated but uncertain \((.*)\)$/,"$1")}. See <b>Check one thing</b> above.`
    : k==="LOST" ? `<b>NO SIGNAL: ${stale()?"no new readings from the sensors":"no sensor is giving a usable reading"}.</b> The risk shown relies on old readings. Check the sensors and the patient.`
    : k==="UNKNOWN" ? `<b>CHECK STATUS: this page doesn't recognise the status it was sent.</b> Don't treat it as OK. Check the patient.`
    : `<b>No concern right now.</b> Risk ${fmt(cur.risk,2)}, below the alert threshold of ${fmt(thr,2)}.`;
  if(k==="ALERT"&&stale()) b.insertAdjacentHTML("beforeend"," <b>NO SIGNAL since then:</b> no new readings from the sensors. Check them too.");
  const NS = {
    ALERT:[["Start sepsis bundle","showTab('care')",1],["See why","showTab('why')"],["Check NEWS2 / qSOFA","showTab('scores');$('#scFill').click()"]],
    REVIEW:[["Add a nurse reading","showTab('compare');$('#obsForm').hidden=false;$('#obsForm').t.value=S.data.records[S.now].t.toFixed(1)"],["See why","showTab('why')"],["Check NEWS2 / qSOFA","showTab('scores');$('#scFill').click()"]],
    ok:[["View vitals","showTab('vitals')"],["Check NEWS2 / qSOFA","showTab('scores');$('#scFill').click()"]],
  }[kcls(k)];
  if(NS) b.insertAdjacentHTML("beforeend",`<div class="nextsteps" style="--bc2:${k==="ALERT"?css("--alert"):kcls(k)==="REVIEW"?css("--review"):css("--accent")}">${NS.map(([l,a,p])=>`<button class="b ${p?"primary":""}" data-key="ns-${l}" onclick="${a}">${l}</button>`).join("")}</div>`);
  const sh=[...spans(recs,"REVIEW").map(s=>({...s,color:css("--review"),alpha:.25})),...spans(recs,"ALERT").map(s=>({...s,color:css("--alert"),alpha:.12}))].filter(s=>s.t0<=cur.t).map(s=>({...s,t1:Math.min(s.t1,cur.t)}));
  const first=recs.find(r=>kind(r.status)==="ALERT"&&r.t<=cur.t);
  const vl=[{t:cur.t,color:css("--accent"),width:1,dash:[2,3]}];
  if(first) vl.push({t:first.t,color:css("--alert"),width:2,label:`first alert ${first.t.toFixed(1)} h`});
  if(on!=null) vl.push({t:on,color:css("--ink"),dash:[6,3],label:`onset ${on.toFixed(1)} h`,row:1});
  $("#onsetLeg").style.display=on!=null?"":"none";
  chart($("#riskChart"),{tmax,ymin:0,ymax:1,upto:cur.t,shade:sh,vlines:vl,yfmt:v=>v.toFixed(2),
    hlines:[{v:thr,color:css("--mute"),label:"alert threshold"}],
    series:[{pts:recs.map(r=>[r.t,r.risk,2*(r.spread||0)]),color:css("--accent"),band:true,width:2.6,heat:thr,glow:true}]});
  hookHover($("#riskChart"),riskTip);
  const L=S.meta.labels,U=S.meta.units;
  $("#tiles").innerHTML = KEY.map(f=>{ const v=cur.f[f], z=cur.z[f]??0, cls=Math.abs(z)<1?"flat":z>0?"up":"down";
    return `<div class="tile" role="button" tabindex="0" data-key="tile-${f}" data-f="${f}"><div class="n">${L[f]}${f==="hr"&&cur.f.hr_source?` <span class="hint">· ${({pulse:"pulse board",camera:"camera",ecg:"ECG"})[cur.f.hr_source]||cur.f.hr_source}</span>`:""}${f==="resp_rate"&&cur.f.resp_source?` <span class="hint">· ${({pulse:"pulse board",camera:"camera",imu:"motion sensor"})[cur.f.resp_source]||cur.f.resp_source}</span>`:""}</div>${v==null?`<div class="v none">no reading</div><div class="d hint">Check this sensor</div>`:`<div class="v">${(v>0&&["temp_trend","rel_tachy"].includes(f))?"+":""}${reading(v,{t_core:1,t_periph:1,t_gradient:1,perf_index:1,temp_trend:2,rr_var:1}[f]??0)} <small>${U[f]}</small></div><div class="d"><span class="zc ${cls}">${sdText(v,z)}</span> <span class="hint">vs this patient's normal</span></div>`}<canvas height="30"></canvas></div>`;}).join("");
  $$("#tiles .tile").forEach(t=>t.onclick=()=>{ if(!S.vsel.includes(t.dataset.f)) S.vsel.unshift(t.dataset.f); showTab("vitals"); });
  renderHero(cur,k,thr,recs);
  const perH=Math.round(1/stepH(recs)), i0=Math.max(0,S.now-6*perH);
  $$("#tiles .tile").forEach(t=>{ const f=t.dataset.f, c=GCOL[GROUP_OF[f]]||css("--accent"); t.style.setProperty("--gc",c);
    const cv=t.querySelector("canvas"), pts=recs.slice(i0,S.now+1).map(r=>[r.t-recs[i0].t,r.f[f]]), vals=pts.map(p=>p[1]).filter(v=>v!=null&&isFinite(v));
    if(vals.length<2) return; const lo=Math.min(...vals), hi=Math.max(...vals), m=(hi-lo)*.15||1, keep=S.hover; S.hover=null;
    chart(cv,{tmax:Math.max(.5,recs[S.now].t-recs[i0].t),ymin:lo-m,ymax:hi+m,series:[{pts,color:c,fill:true,width:1.6,gap:0.2}],pad:{l:1,r:4,t:3,b:3},axes:false}); S.hover=keep; });
}
function renderHero(cur,k,thr,recs){
  const r=cur.risk, c=k==="ALERT"?css("--alert"):kcls(k)==="REVIEW"?css("--review"):k==="warm"?css("--mute"):r!=null&&r>=thr*.7?css("--review"):css("--ok");
  const ring=$("#ring"); ring.style.setProperty("--v",r==null?0:Math.max(.02,r)); ring.style.setProperty("--c",c); $("#ringV").textContent=r==null?"–":Math.round(r*100)+"%";
  const pr=cur.prog||{}, tr=pr.trend||"steady", fa=recs.slice(0,S.now+1).find(x=>kind(x.status)==="ALERT");
  $("#heroStat").innerHTML=`<span>Trend <span class="trend ${tr}">${tr==="rising"?"▲ rising":tr==="falling"?"▼ falling":"● steady"}</span></span>
    <span>Uncertainty <b>±${fmt(2*(cur.spread||0),2)}</b></span><span>Threshold <b>${fmt(thr,2)}</b></span>${fa?`<span>First alert <b>${fa.t.toFixed(1)} h</b></span>`:""}`;
  const m=(l,p)=>`<div class="o"><div><span>${l}</span><b>${p==null?"–":Math.round(p*100)+"%"}</b></div><div class="meter"><i style="width:${p==null?0:Math.max(2,p*100)}%"></i></div></div>`;
  $("#odds").innerHTML=`<h3 style="margin-bottom:4px">Chance of sepsis onset</h3>${m("within 6 hours",pr.p_within_6h)}${m("within 24 hours",pr.p_within_24h)}<div class="hint">${pr.if_onset_median_h!=null&&(pr.p_within_24h??0)>.2?`If it develops: most likely in about <b>${Math.round(pr.if_onset_median_h)} h</b>`:k==="LOST"||k==="UNKNOWN"?"Based on old readings, not current ones":pr.p_within_24h==null?"No estimate yet":"No onset expected soon"}</div>`;
}
function renderVitals(){
  const recs=S.data.records, tmax=recs.at(-1).t, L=S.meta.labels, U=S.meta.units, feats=S.meta.features;
  $("#vchips").innerHTML = feats.map(f=>`<span class="chip ${S.vsel.includes(f)?"on":""}" role="button" tabindex="0" aria-pressed="${S.vsel.includes(f)}" data-key="chip-${f}" data-f="${f}" style="--gc:${GCOL[GROUP_OF[f]]||"var(--mute)"}">${L[f]}</span>`).join("");
  $$("#vchips .chip").forEach(c=>c.onclick=()=>{const f=c.dataset.f; S.vsel=S.vsel.includes(f)?S.vsel.filter(x=>x!==f):[...S.vsel,f]; renderVitals();});
  const box=$("#vcharts"), want=S.vsel.join(",");
  if(box.dataset.sel!==want){ box.dataset.sel=want; box.innerHTML=S.vsel.map(f=>`<div class="vcard" style="--gc:${GCOL[GROUP_OF[f]]||"var(--accent)"}"><div class="vh"><span class="nm">${L[f]}<small>${GNAME[GROUP_OF[f]]||""}</small></span><span class="now" data-now="${f}"></span></div><canvas data-f="${f}" height="110"></canvas></div>`).join("")||'<div class="empty">Pick signals above.</div>'; }
  const on=S.data.info.onset_hours, curR=recs[S.now];
  $$("#vcharts [data-now]").forEach(e=>{ const f=e.dataset.now, z=curR.z[f]; e.innerHTML=curR.f[f]==null?"<small>no reading</small>":S.vmode==="z"?`${z>=0?"+":""}${fmt(z,1)}<small>SD</small>`:`${fmt(curR.f[f],{t_core:1,t_periph:1,t_gradient:1,perf_index:1,temp_trend:2,rr_var:1}[f]??0)}<small>${U[f]}</small>`; });
  $$("#vcharts canvas").forEach(cv=>{ const f=cv.dataset.f, z=S.vmode==="z";
    const pts=recs.map(r=>[r.t, z?(r.f[f]!=null?r.z[f]:null):r.f[f]]); const vals=pts.map(p=>p[1]).filter(v=>v!=null&&isFinite(v));
    let lo=Math.min(...vals), hi=Math.max(...vals); if(z){lo=Math.min(lo,-3);hi=Math.max(hi,3);} const m=(hi-lo)*.08||1;
    chart(cv,{tmax,ymin:lo-m,ymax:hi+m,series:[{pts,color:GCOL[GROUP_OF[f]],gap:0.2,fill:true}],
      hlines:z?[{v:0,color:css("--mute"),label:"your normal"}]:[], vlines:[{t:recs[S.now].t,color:css("--accent"),width:1,dash:[2,3]}, ...(on!=null?[{t:on,color:css("--ink"),dash:[6,3]}]:[])],
      yfmt:v=>z?v.toFixed(0):Math.abs(v)<10?v.toFixed(1):v.toFixed(0)});
    hookHover(cv, r=>`<b>${r.t.toFixed(1)} h</b><br>`+S.vsel.map(g=>`${L[g]}: ${r.f[g]==null?"no reading":`${fmt(r.f[g],1)} ${U[g]} (${fmt(r.z[g],1)} SD)`}`).join("<br>")); });
  const sq=recs.map(r=>r.sqi), names=["pulse","temp","breath"];
  chart($("#sqiChart"),{tmax,ymin:0,ymax:1,yfmt:v=>v.toFixed(1),hlines:[{v:0.5,color:css("--mute"),label:"reject below"}],
    series:names.map(n=>({pts:recs.map((r,i)=>[r.t, avg(sq,i,n)]),color:GCOL[n],width:1.5}))});
  $("#sqiLeg").innerHTML=names.map(n=>`<span><i style="background:${GCOL[n]}"></i>${GNAME[n]}</span>`).join("");
  hookHover($("#sqiChart"), r=>`<b>${r.t.toFixed(1)} h</b><br>`+names.map(n=>`${GNAME[n]} ${fmt(r.sqi[n],2)}`).join("<br>"));
}
function avg(sq,i,n){ let s=0,c=0; for(let k=Math.max(0,i-5);k<=Math.min(sq.length-1,i+5);k++){ if(sq[k][n]!=null){s+=sq[k][n];c++;} } return c?s/c:null; }
$$("input[name=vmode]").forEach(r=>r.onchange=()=>{S.vmode=r.value; renderVitals();});

$$("#alerts [data-f]").forEach(b=>b.onclick=()=>{S.filter=b.dataset.f; $$("#alerts [data-f]").forEach(x=>x.classList.toggle("on",x===b)); renderAlerts();});

function bars(el, rows, {max, color=()=>css("--accent"), sign=true, d=2}){
  el.innerHTML = rows.map(([l,v])=>{ const w=Math.min(100,Math.abs(v)/max*100);
    return `<div class="bar"><span class="l">${l}</span><span class="track"><span class="fill" style="width:${w}%;background:${color(l,v)}"></span></span><span class="num">${sign&&v>0?"+":""}${(+v).toFixed(d)}</span></div>`;}).join(""); }
function renderWhy(){
  renderProg();
  const recs=S.data.records, L=S.meta.labels;
  let i=S.now; while(i>0&&!recs[i].why) i--; const r=recs[i];
  if(r&&r.why){ const c=Object.entries(r.why.sensor_contribution).sort((a,b)=>b[1]-a[1]);
    bars($("#contrib"),c.map(([g,v])=>[GNAME[g]||g,v]),{max:Math.max(.05,...c.map(x=>Math.abs(x[1]))),color:(l,v)=>{const g=Object.keys(GNAME).find(k=>GNAME[k]===l); return v<0?css("--mute"):GCOL[g]||css("--accent");}});
    $("#contrib").insertAdjacentHTML("afterbegin",`<p class="hint">Last elevated-risk moment: ${r.t.toFixed(1)} h (risk ${fmt(r.risk,2)})</p>`);
  } else $("#contrib").innerHTML='<div class="empty">Risk hasn\'t been elevated yet at this point in the replay.</div>';
  const cur=recs[S.now], zs=Object.entries(cur.z).filter(([f])=>cur.f[f]!=null).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1])).slice(0,7);
  $("#zbars").innerHTML=zs.map(([f,v])=>{ const w=Math.min(50,Math.abs(v)/4*50), c=Math.abs(v)<1.5?css("--mute"):v>0?css("--alert"):css("--accent");
    return `<div class="zrow"><span>${L[f]}</span><span class="zt"><i style="${v>=0?`left:50%`:`left:${50-w}%`};width:${w}%;background:${c}"></i></span><span class="zn" style="color:${c}">${v>0?"+":""}${(+v).toFixed(1)}</span></div>`; }).join("")
    + `<div class="zaxis"><span></span><div><span>−4 SD</span><span>normal</span><span>+4 SD</span></div><span></span></div>`;
  const top=r&&r.why?Object.entries(r.why.sensor_contribution).filter(x=>x[1]>0.005).sort((a,b)=>b[1]-a[1]).slice(0,2).map(([g])=>GNAME[g]||g):[];
  const kk=nowKind(cur.status,stale()), big=zs.filter(([,v])=>Math.abs(v)>=1.5).slice(0,3).map(([f,v])=>`${L[f].toLowerCase()} (${v>0?"+":""}${(+v).toFixed(1)} SD)`);
  $("#whyText").innerHTML=`<div class="ic">i</div><div><b>${kk==="ALERT"?"Why the alert":kk==="REVIEW"?"Why a review":"What the model sees"} at ${cur.t.toFixed(1)} h</b><p>${
    kk==="LOST"?"No sensor is giving a usable reading, so there is nothing current to compare.":kk==="UNKNOWN"?"The status wasn't recognised. Check the patient.":
    kk==="warm"?"Still learning this person's normal, so nothing is compared yet.":
    (cur.risk!=null&&cur.risk>=S.data.policy.threshold||kk!=="ok") && top.length ? `Risk is ${fmt(cur.risk,2)}, driven mostly by <b>${top.join("</b> and <b>")}</b>.` : `Risk is low (${fmt(cur.risk,2)}).`}
    ${kk==="LOST"?"":big.length?` Furthest from normal: ${big.join(", ")}.`:" All signals are close to this person's normal."}</p></div>`;
  const tmax=recs.at(-1).t, on=S.data.info.onset_hours, cs=recs.map(r=>[r.t,r.cusum]);
  // CUSUM keeps accumulating while drift persists, so cap the axis at 3x the alarm level;
  // what matters clinically is the climb toward and across the line, not how far beyond it.
  const DRIFT=8, CAP=3*DRIFT, dt=stepH(recs), off=[]; let s0=null;
  cs.forEach(([t,v],i)=>{ if(v>CAP&&s0==null) s0=t; if((v<=CAP||i===cs.length-1)&&s0!=null){ off.push({t0:s0,t1:t+dt,color:css("--d4"),alpha:.1}); s0=null; } });
  const maxV=Math.max(...cs.map(p=>p[1]));
  chart($("#cusumChart"),{tmax,ymin:0,ymax:Math.min(CAP,Math.max(DRIFT*1.5,maxV)),yfmt:v=>v.toFixed(0),series:[{pts:cs,color:css("--d4"),fill:true,width:2.2}],shade:off,
    hlines:[{v:DRIFT,color:css("--mute"),label:"sustained drift"},
            ...(off.length?[{v:CAP,color:css("--d4"),label:`off scale above here · peak ${maxV.toFixed(0)}`,below:true}]:[])],
    vlines:[{t:cur.t,color:css("--accent"),width:1,dash:[2,3]},...(on!=null?[{t:on,color:css("--ink"),dash:[6,3],label:"onset"}]:[])]});
  hookHover($("#cusumChart"),r=>`<b>${r.t.toFixed(1)} h</b><br>CUSUM ${fmt(r.cusum,1)}${r.cusum>CAP?" (off scale)":""}`);
}
function renderAlerts(){
  if(document.activeElement&&document.activeElement.matches("#events input.note")) return;       // someone is typing a note
  const recs=S.data.records, on=S.data.info.onset_hours, tmax=Math.max(recs.at(-1).t,1/12);
  const all=[...spans(recs,"ALERT").map(s=>({...s,k:"ALERT"})),...spans(recs,"REVIEW").map(s=>({...s,k:"REVIEW"})),
    ...["LOST","UNKNOWN"].flatMap(k=>spans(recs,k).map(s=>({...s,k})))].sort((a,b)=>a.t0-b.t0);
  $("#ctAll").textContent=all.length; $("#ctA").textContent=all.filter(e=>e.k==="ALERT").length; $("#ctR").textContent=all.filter(e=>e.k==="REVIEW").length;
  $$("#fbar button").forEach(b=>b.classList.toggle("on",b.dataset.f===S.filter));
  const X=t=>(t/tmax*100)+"%", kc=k=>k==="ALERT"?css("--alert"):css("--review");
  $("#strip").innerHTML=all.map(e=>`<span style="left:${X(e.t0)};width:max(3px,${(e.t1-e.t0)/tmax*100}%);background:${kc(e.k)}"></span>`).join("")
    +(on!=null?`<i class="onm" style="left:${X(on)}" title="onset"></i>`:"")+`<i class="nowm" style="left:${X(recs[S.now].t)}"></i>`;
  $("#stripax").innerHTML=`<span>0 h</span>${on!=null?`<span>◆ onset ${on.toFixed(1)} h</span>`:""}<span>${tmax.toFixed(0)} h</span>`;
  $("#strip").onclick=e=>{ const r=e.currentTarget.getBoundingClientRect(), t=(e.clientX-r.left)/r.width*tmax; play(false); setNow(recs.findIndex(x=>x.t>=t)); };
  const ev=all.filter(e=>S.filter==="all"||e.k===S.filter), notes=JSON.parse(sessionStorage.getItem("notes:"+S.runId)||"{}");
  $("#events").innerHTML = ev.length? ev.map(e=>{ const seg=recs.slice(e.i0,e.i1+1), peak=seg.reduce((a,r)=>r.risk>a.risk?r:a,seg[0]);
      const drv=peak.why?Object.entries(peak.why.sensor_contribution).sort((a,b)=>b[1]-a[1])[0]:null, note=(notes[e.i0]||"").replace(/"/g,"&quot;");
      const bo=on!=null?(on-e.t0>0?`${(on-e.t0).toFixed(1)} h before onset`:"after onset"):"no sepsis in this run";
      return `<li data-i="${e.i0}" style="--kc:${kc(e.k)}"><div class="eh"><button class="b t" type="button" data-key="ev-${e.i0}" aria-label="Go to ${e.t0.toFixed(1)} h">${e.t0.toFixed(1)} h</button><span class="tag ${kcls(e.k)}">${KTEXT[e.k]}</span><span class="before">${bo}</span></div>
        <div class="em"><span>Lasted <b>${(e.t1-e.t0)>=2?(e.t1-e.t0).toFixed(1)+" h":((e.t1-e.t0)*60).toFixed(0)+" min"}</b></span><span>Peak risk <b>${fmt(peak.risk,2)}</b></span><span>Main driver <b>${drv?(GNAME[drv[0]]||drv[0])+` (+${drv[1].toFixed(2)})`:"–"}</b></span></div>
        <input class="note" data-i="${e.i0}" placeholder="Add a note, e.g. checked, patient in pain" value="${note}" aria-label="Note for event at ${e.t0.toFixed(1)} h"></li>`;}).join("")
    : `<li style="--kc:var(--ok);cursor:default"><b>No ${S.filter==="all"?"alerts or reviews":S.filter.toLowerCase()+"s"} in this run.</b></li>`;
  $$("#events li[data-i]").forEach(li=>li.onclick=e=>{ if(e.target.tagName==="INPUT") return; play(false); setNow(+li.dataset.i); showTab("monitor");});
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
    series:[{pts:recs.map(r=>[r.t,r.risk==null?null:r.risk*10]),color:css("--accent"),width:2.4,fill:true},{pts:nw,color:css("--d4"),step:true},{pts:sr,color:css("--d2"),step:true,dash:[2,3]},{pts:qs,color:css("--d3"),step:true,dash:[5,3]}],
    hlines:[{v:5,color:css("--d4"),label:"NEWS2 ≥5 (urgent review)"},{v:thr*10,color:css("--mute"),label:"Prodrome threshold"}],
    vlines:on!=null?[{t:on,color:css("--ink"),dash:[6,3],label:"onset"}]:[]});
  hookHover($("#cmpChart"),(r,i)=>`<b>${r.t.toFixed(1)} h</b><br>Prodrome ${fmt(r.risk,2)}<br>NEWS2 ${inf.news2[i]} · qSOFA ${inf.qsofa[i]} · SIRS ${inf.sirs[i]}`);
  const firstT = f => { const i=recs.findIndex(f); return i<0?null:recs[i].t; };
  const sT=firstT(r=>kind(r.status)==="ALERT"), nT=firstT((r,i)=>inf.news2[i]>=5), qT=firstT((r,i)=>inf.qsofa[i]>=2);
  const lead = t => t==null?"never triggered": on==null? `triggered at ${t.toFixed(1)} h (false alarm)` : t<on?`${(on-t).toFixed(1)} h before onset`:`${(t-on).toFixed(1)} h after onset`;
  const lc=t=>t==null?(on==null?css("--ok"):css("--alert")):on==null?css("--review"):t<on?css("--ok"):css("--alert");
  $("#cmpStats").innerHTML=[["Prodrome alert",sT],["NEWS2 ≥ 5",nT],["qSOFA ≥ 2",qT]].map(([n,t])=>`<div class="tile lead" style="--lc:${lc(t)}"><div class="n">${n}</div><div class="v" style="font-size:20px">${lead(t)}</div><div class="hint">${t==null?(on==null?"correctly quiet":"missed"):on==null?"false alarm":t<on?"early warning ✓":"late"}</div></div>`).join("");
  const X=t=>`${Math.max(0,Math.min(100,t/tmax*100))}%`, mk=(t,l,c,cls="")=>t==null?"":`<div class="mk ${cls}" style="left:${X(t)};color:${c}"><b>${l}</b>${t.toFixed(1)} h<i></i></div>`;
  $("#race").innerHTML=`<div class="ln"></div>${mk(on,"Onset",css("--ink"),"on")}${mk(sT,"Prodrome",css("--accent"))}${mk(nT,"NEWS2",css("--accent2"))}${mk(qT,"qSOFA",css("--review"))}<div class="ax"><span>0 h</span><span>${(tmax/2).toFixed(0)} h</span><span>${tmax.toFixed(0)} h</span></div>`;
  // observation table (simulated nurse checks + readings entered here)
  const added=JSON.parse(sessionStorage.getItem("obs:"+S.runId)||"[]");
  const rows=[...inf.observations.map(o=>({...o})),...added.map(o=>({...o,entered:true}))].sort((a,b)=>a.t-b.t);
  const hi={hr:v=>v>90||v<50,rr:v=>v>20||v<10,sbp:v=>v<=100,spo2:v=>v<(inf.copd?88:94),temp:v=>v>38||v<36,shock_index:v=>v>0.9,lactate:v=>v>2,wbc:v=>v>12||v<4,news2:v=>v>=5,qsofa:v=>v>=2,sirs:v=>v>=2};
  const cell=(k,v,d=0)=>`<td class="${v!=null&&hi[k]&&hi[k](v)?"hi":""}">${v==null?"–":(+v).toFixed(d)}</td>`;
  $("#obsTable").innerHTML=`<thead><tr><th>Hour</th><th>HR</th><th>RR</th><th>SBP</th><th>SpO₂</th><th>Temp</th><th>AVPU</th><th>Shock index</th><th>Lactate</th><th>WBC</th><th>NEWS2</th><th>qSOFA</th><th>SIRS</th></tr></thead><tbody>${
    rows.map(o=>`<tr class="${o.entered?"entered":""}"><td>${o.t.toFixed(1)}${o.entered?' <span class="hint">entered</span>':""}</td>${cell("hr",o.hr)}${cell("rr",o.rr)}${cell("sbp",o.sbp)}<td class="${hi.spo2(o.spo2)?"hi":""}">${fmt(o.spo2,0)}${o.o2?" (O₂)":""}</td>${cell("temp",o.temp,1)}<td class="${o.avpu!=="A"?"hi":""}">${o.avpu}</td>${cell("shock_index",o.shock_index,2)}${cell("lactate",o.lactate,1)}${cell("wbc",o.wbc,1)}<td><span class="sc ${o.news2>=7?"h":o.news2>=5?"m":""}">${o.news2}</span></td><td><span class="sc ${o.qsofa>=2?"h":o.qsofa>=1?"m":""}">${o.qsofa}</span></td><td><span class="sc ${o.sirs>=2?"h":o.sirs>=1?"m":""}">${o.sirs}</span></td></tr>`).join("")}</tbody>`;
}
$("#addObsBtn").onclick=()=>{ const f=$("#obsForm"); f.hidden=!f.hidden; if(!f.hidden&&S.data) f.t.value=S.data.records[S.now].t.toFixed(1); };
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
async function loadWard(seed){
  S.ward=null; S.wardFresh=true; S.wardMsg='<span class="spin" style="border-color:var(--line);border-top-color:var(--accent)"></span> Simulating six beds…'; renderWard();
  try{ const r=await fetch("/api/ward",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({seed})});
    const j=await r.json(); if(!r.ok) throw new Error(j.error); S.ward=j; }
  catch(err){ S.wardMsg="Couldn't load the ward: "+esc(err.message); }
  renderWard(); hideSplash();
}
function wardBeds(){                                          // simulated beds plus the live one, in one shape
  const beds=(S.ward?.beds||[]).slice(), j=S.liveData;
  if(j&&j.records.length){ const c=j.records.at(-1), n=j.records.length;
    beds.push({bed:j.info.simulated?"Simulated patch":"Live bed", live:true, stale:!!j.info.stale, status:c.status, risk:c.risk, changed:c.changed, check:c.check,
      last_good:j.info.last_good, status_hours:j.info.status_hours, since:j.info.seconds_since_update, first_alert:j.records.find(r=>r.status==="ALERT")?.t??null,
      vitals:c.f, risk_trace:j.records.filter((_,i)=>i%3===0||i===n-1).map(r=>r.risk), hours:Math.max(c.t,1/12)}); }
  return wardOrder(beds);
}
function wardReason(b,k){
  const h=b.status_hours||0, dur=h<1?`${Math.round(h*60)} min`:`${h.toFixed(1)} h`;
  return k==="ALERT"?`<b>On alert for ${dur}.</b> ${b.stale?"No new readings: check the sensors too.":esc(b.changed)}`
    : k==="REVIEW"?`<b>Prodrome is unsure.</b> ${b.check?esc(b.check.ask):""}`
    : k==="LOST"?"<b>No usable readings.</b> Check the sensors and the patient."
    : k==="UNKNOWN"?"<b>Status not recognised.</b> Check the patient."
    : k==="warm"?"Still learning this patient's normal."
    : (b.first_alert!=null?`<b>Had an alert at ${b.first_alert.toFixed(1)} h.</b> `:"")+esc(b.changed);
}
function renderWard(){
  const real=S.wardView==="real"; $("#simView").hidden=real; $("#recView").hidden=!real; if(real) return renderRecords();
  const beds=wardBeds(), thr=S.meta?S.meta.results.policy.threshold:0.3, was={}; $$("#beds .bed").forEach(e=>was[e.dataset.bed]=e.getBoundingClientRect().top);
  $("#beds").classList.toggle("fresh",!!S.wardFresh&&beds.length>0); if(beds.length) S.wardFresh=false;
  $("#beds").innerHTML=beds.map((b,i)=>{ const k=nowKind(b.status,b.stale), v=b.vitals, [good,late]=lastGood(b.last_good,b.since||0);
    return `<li style="--i:${i}"><div class="bed ${kcls(k)}" role="button" tabindex="0" data-key="bed-${b.bed}" data-bed="${b.bed}">
      <span class="rank" aria-label="Priority ${i+1}">${i+1}</span>
      <div class="bw"><div class="bt"><span class="name">${b.live?'<span class="livedot"></span>':""}${b.bed}</span><span class="tag ${kcls(k)}" style="${k==="ok"?"background:var(--ok)":k==="warm"?"background:var(--mute)":""}">${KTEXT[k]}${k==="ALERT"&&b.stale?" · NO SIGNAL":""}</span>
        <span class="hint">${b.live?(b.stale?"No new readings":"Sensors on this bed"):`${Math.round(b.age)} y · ${b.sex?"M":"F"}${b.conditions.length?" · "+b.conditions.map(c=>CONDN[c]||c).join(", "):""}`}</span></div>
        <div class="reason">${wardReason(b,k)}</div>
        <div class="mini"><span>Last good reading: <b>${good}</b></span>${late.map(x=>`<span class="late">${x}</span>`).join("")}</div></div>
      <div class="br"><div class="bt"><span class="risk">${fmt(b.risk,2)}</span><span class="hint">risk${b.news2!=null?` · NEWS2 ${b.news2}`:""}</span></div>
        <canvas height="36" data-i="${i}"></canvas>
        <div class="mini"><span>HR <b>${reading(v.hr,0)}</b></span><span>RR <b>${reading(v.resp_rate,0)}</b></span><span>SpO₂ <b>${reading(v.spo2,0)}</b></span><span>T <b>${reading(v.t_core,1)}</b></span></div></div></div></li>`;}).join("")
    +(S.ward?"":'<li class="empty">'+(S.wardMsg||"")+"</li>");
  if(!calm()) $$("#beds .bed").forEach(e=>{ const d=was[e.dataset.bed]-e.getBoundingClientRect().top;      // a bed that moved slides to its new place
    if(Math.abs(d)>1&&!$("#beds").classList.contains("fresh")) e.parentNode.animate([{transform:`translateY(${d}px)`},{transform:"none"}],{duration:420,easing:"cubic-bezier(.2,.7,.2,1)"}); });
  $$("#beds canvas").forEach(cv=>{ if(!cv.clientWidth) return; const b=beds[+cv.dataset.i], n=b.risk_trace.length, k=nowKind(b.status,b.stale);
    chart(cv,{tmax:b.hours,ymin:0,ymax:1,series:[{pts:b.risk_trace.map((r,j)=>[n>1?j/(n-1)*b.hours:0,r]),color:k==="ALERT"?css("--alert"):kcls(k)==="REVIEW"?css("--review"):css("--accent"),fill:true,width:2}],
      hlines:[{v:thr,color:css("--mute")}],pad:{l:2,r:2,t:4,b:4},axes:false}); });
  $$("#beds .bed").forEach(el=>el.onclick=async()=>{ const b=wardBeds().find(x=>x.bed===el.dataset.bed); if(!b) return;
    if(b.live) return swap(openLive);
    el.style.opacity=.5;
    try{ const r=await fetch("/api/simulate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b.params)});
      const j=await r.json(); if(!r.ok) throw new Error(j.error); swap(()=>openRun(j,b.bed,b.params.scenario)); }
    catch(err){ alert("Couldn't open "+b.bed+": "+err.message); } finally{ el.style.opacity=1; } });
}
$("#wardNew").onclick=()=>loadWard(Math.floor(Math.random()*1e6));

/* ---------------- real ICU records (open datasets on this computer; the server refuses final-test patients) */
const REC = {source:"c2019", outcome:"septic", hospital:"", page:0, list:null, one:null, key:""};
const OUTCOME = {septic:"Sepsis", late:"Sepsis after 72 h", never:"No sepsis"};
const RVIT = [["hr","Heart rate","/min","--d1",0],["rr","Breathing rate","/min","--d3",0],["spo2","SpO₂","%","--d1",0],["temp","Temperature","°C","--d2",1],["sbp","Systolic blood pressure","mmHg","--d4",0]];
const RLAB = {lactate:"Lactate (mmol/L)", wbc:"White cells (×10⁹/L)", platelets:"Platelets (×10⁹/L)", creatinine:"Creatinine (mg/dL)", bilirubin:"Bilirubin (mg/dL)"};
const recAge = r => `${r.age>=90?"90 or over":Math.round(r.age)+" y"} · ${r.sex?"M":"F"}`;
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
  $("#recHosp").hidden=REC.source!=="c2019";
  if(!j){ box.innerHTML='<div class="empty"><span class="spin" style="border-color:var(--line);border-top-color:var(--ink)"></span> Reading the records…</div>'; $("#recPage").textContent=""; return; }
  if(j.unavailable){ box.innerHTML=`<div class="card empty"><p>${esc(j.unavailable)}</p><p class="hint">docs/MANUAL.md says how to download the open datasets and where to put them.</p></div>`; $("#recPage").textContent=""; return; }
  const c=j.counts; $$("#recOutcome button").forEach(b=>b.querySelector(".ct").textContent=(b.dataset.v?c[b.dataset.v]:c.septic+c.late+c.never).toLocaleString());
  box.innerHTML=j.records.map((r,i)=>{ const v=r.hr, lo=Math.min(...v), hi=Math.max(...v), p=v.map((x,k)=>`${k?"L":"M"}${(k/Math.max(1,v.length-1)*200).toFixed(1)} ${(34-(x-lo)/(hi-lo||1)*30).toFixed(1)}`).join("");
    return `<button class="rec" type="button" data-id="${esc(r.id)}" data-key="rec-${esc(r.id)}" style="--i:${i}"><span class="rl"><b>${recAge(r)}</b><span class="hint">${r.hospital?"Hospital "+esc(r.hospital):esc(j.name)}</span></span>
      <svg viewBox="0 0 200 38" preserveAspectRatio="none" aria-hidden="true"><path d="${p}" fill="none" stroke="var(--d1)" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>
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
    $("#recVit").innerHTML=has.map(([k,n,u,c])=>`<div class="vcard" style="--gc:var(${c})"><div class="vh"><span class="nm">${n}</span><span class="now">${r.series[k].at(-1)[1].toFixed(k==="temp"?1:0)}<small>${u}, last</small></span></div><canvas data-k="${k}" height="130"></canvas></div>`).join("");
    $("#recLabs").innerHTML=labs.length?`<table><thead><tr><th>Blood test</th><th>First</th><th>Lowest</th><th>Highest</th><th>Last</th><th>Times taken</th></tr></thead><tbody>${labs.map(k=>{ const v=r.series[k].map(x=>x[1]), f=x=>x.toFixed(k==="platelets"?0:1); return `<tr><td>${RLAB[k]}</td><td>${f(v[0])}</td><td>${f(Math.min(...v))}</td><td>${f(Math.max(...v))}</td><td>${f(v.at(-1))}</td><td>${v.length}</td></tr>`; }).join("")}</tbody></table>`:'<p class="hint">No blood tests were recorded in this window.</p>';
  }
  const keep=S.hover, onset=r.onset!=null?[{t:r.onset,color:css("--ink"),dash:[6,3],label:`sepsis onset ${r.onset.toFixed(0)} h`}]:[], tmax=r.hours; S.hover=null;
  $$("#recVit canvas").forEach(cv=>{ if(!cv.clientWidth) return; const v=RVIT.find(x=>x[0]===cv.dataset.k), pts=r.series[v[0]], y=pts.map(p=>p[1]), lo=Math.min(...y), hi=Math.max(...y), m=(hi-lo)*.1||1;
    chart(cv,{tmax,ymin:Math.max(0,lo-m),ymax:v[0]==="spo2"?Math.max(100,hi):hi+m,yfmt:x=>x.toFixed(v[4]),series:[{pts,color:css(v[3]),width:1.8,gap:4,straight:true}],vlines:onset.map(l=>({...l,label:""}))}); recHover(cv,()=>r.series[v[0]],v[1],v[2],v[4]); });
  const cv=$("#recScore"); if(cv.clientWidth){ chart(cv,{tmax,ymin:0,ymax:Math.ceil((Math.max(7,...r.scores.map(s=>s.news2))+1)/4)*4,yfmt:x=>x.toFixed(0),series:[{pts:r.scores.map(s=>[s.t,s.news2]),color:css("--accent"),step:true,width:2.2,gap:1.5}],hlines:[{v:5,color:css("--mute"),label:"urgent review at 5"}],vlines:onset});
    recHover(cv,()=>r.scores.map(s=>[s.t,s.news2]),"NEWS2","",0); }
  S.hover=keep;
}
function recHover(cv,pts,name,unit,d){
  cv.onmousemove=e=>{ const b=cv.getBoundingClientRect(), t=cv._x2t(e.clientX-b.left); let p=null; for(const q of pts()) if(!p||Math.abs(q[0]-t)<Math.abs(p[0]-t)) p=q; if(!p) return;
    const tip=$("#tip"); tip.textContent=`${p[0].toFixed(1)} h: ${name} ${p[1].toFixed(d)} ${unit}`; tip.style.display="block"; tip.style.left=Math.min(e.clientX+14,innerWidth-tip.offsetWidth-8)+"px"; tip.style.top=(e.clientY+14)+"px"; };
  cv.onmouseleave=()=>$("#tip").style.display="none";
}
const pick=(box,key)=>$$(`#${box} button`).forEach(b=>b.onclick=()=>{ REC[key]=b.dataset.v; REC.page=0; if(key==="source") REC.hospital=""; $$("#recBrowse .fbar").forEach(f=>f.querySelectorAll("button").forEach(x=>{ const on=x.dataset.v===REC[f.dataset.k]; x.classList.toggle("on",on); x.setAttribute("aria-pressed",on); })); loadRecords(); });
pick("recSource","source"); pick("recOutcome","outcome"); pick("recHosp","hospital");
$("#recPrev").onclick=()=>{ REC.page--; loadRecords(); }; $("#recNext").onclick=()=>{ REC.page++; loadRecords(); };
$("#recBack").onclick=()=>swap(()=>{ REC.one=null; $("#recOne").dataset.id=""; paintRecords(); loadRecords(); },-1);
$$("#wardView button").forEach(b=>b.onclick=()=>swap(()=>{ S.wardView=b.dataset.v; $$("#wardView button").forEach(x=>{ x.classList.toggle("on",x===b); x.setAttribute("aria-pressed",x===b); }); renderAll(); }));

/* ---------------- system status (Settings) */
async function renderSystem(){
  const el=$("#sysRows"); let j; try{ j=await getJSON("/api/status"); }catch(e){ el.innerHTML="<dt>Server</dt><dd>Not answering. Start it with prodrome-app.</dd>"; return; }
  const m=j.uptime_s/60, rec=k=>j.records[k]?"On this computer":"Not found";
  el.innerHTML=[["Server",`Running for ${m<1?"less than a minute":m<90?Math.round(m)+" min":(m/60).toFixed(1)+" h"}${j.network?", open to other devices with the key":", this computer only"}`],["AI model",`${j.members} networks, trained on ${j.trained_on}`],
    ["Live sensors",j.live==="none"?"Not connected":j.live==="on"?"Receiving readings":"No new readings"],["Challenge 2019",rec("c2019")],["eICU demo",rec("eicu")]].map(([a,b])=>`<dt>${a}</dt><dd>${esc(b)}</dd>`).join("");
}

/* ---------------- form helpers */
function updateHistory(){
  const h=+$("#height_cm").value, w=+$("#weight_kg").value; $("#bmi").textContent = h&&w ? (w/(h/100)**2).toFixed(1) : "–";
  const n=$$("#history input[type=checkbox]").filter(c=>c.checked).length; $("#histCount").textContent = n? `${n} selected` : "optional";
}
$$("#history input").forEach(i=>i.addEventListener("input",updateHistory)); setTimeout(updateHistory,0);

function renderModel(){
  if(!S.meta) return; const R=S.meta.results, p=R.policy;
  // The saved real-data runs broke the data rules (docs/DETAILS.md), so their accuracy is never shown.
  $("#model").classList.toggle("invalid",!!R.config.data); $("#modelInvalid").hidden=!R.config.data; if(R.config.data) return;
  const P0=R.test_siteA.Prodrome, N0=R.test_siteA.NEWS2||{}, cmp=(a,b,lower)=>b==null||a==null?"":`<b class="${(lower?a>b:a<b)?"worse":""}">${lower?(b-a>=0?"−":"+")+Math.abs(b-a).toFixed(2):(a-b>=0?"+":"−")+Math.abs(a-b).toFixed(2)}</b> vs NEWS2`;
  $("#kpis").innerHTML=[["AUROC",fmt(P0.AUROC,3),cmp(P0.AUROC,N0.AUROC),"var(--accent)"],["Septic patients detected",Math.round(100*P0.patients_detected)+"%",cmp(P0.patients_detected,N0.patients_detected),"var(--ok)"],
    ["Median warning",fmt(P0.median_hours_warning,1)+" h","before onset","var(--accent2)"],["False alarms / day",fmt(P0.false_alarms_per_patient_day,2),cmp(P0.false_alarms_per_patient_day,N0.false_alarms_per_patient_day,true),"var(--review)"]]
    .map(([n,v,c,k])=>`<div class="kpi" style="--kc:${k}"><div class="n">${n}</div><div class="v">${v}</div><div class="c">${c}</div></div>`).join("");
  $("#policy").innerHTML=`<div class="pchips"><div class="pchip"><span>Alert threshold</span><b>${p.threshold.toFixed(3)}</b></div><div class="pchip"><span>Sustain</span><b>${p.sustain} × 5 min</b></div><div class="pchip"><span>Max disagreement</span><b>${p.max_spread==null?"∞":p.max_spread.toFixed(3)}</b></div><div class="pchip"><span>Quiet period</span><b>${(p.refractory*5/60).toFixed(0)} h</b></div></div><p class="hint" style="margin-top:10px">Alert when calibrated risk ≥ <b>${p.threshold.toFixed(3)}</b> for <b>${p.sustain}</b> × 5-min epoch(s). If ensemble members disagree (spread &gt; <b>${p.max_spread==null?"∞":p.max_spread.toFixed(3)}</b>), the conformal prediction is ambiguous, or the signal is poor, show <b>REVIEW</b> instead. No repeat alarm for <b>${(p.refractory*5/60).toFixed(0)} h</b>. Tuned on validation patients only.</p>`;
  const site=$("#model [data-site].on").dataset.site, T=R[site];
  const cols=[["AUROC","AUROC",3],["patients_detected","Detected",2],["median_hours_warning","Warning (h)",1],["false_alarms_per_patient_day","False alarms/day",2],["reviews_per_patient_day","Reviews/day",2],["alert_precision","Alert precision",2]];
  const lowGood=new Set(["false_alarms_per_patient_day","reviews_per_patient_day"]), best={};
  cols.forEach(c=>{ const v=Object.values(T).map(r=>r[c[0]]).filter(x=>x!=null&&isFinite(x)); if(v.length&&c[0]!=="reviews_per_patient_day") best[c[0]]=lowGood.has(c[0])?Math.min(...v):Math.max(...v); });
  $("#perf").innerHTML=`<div style="overflow-x:auto"><table><thead><tr><th></th>${cols.map(c=>`<th>${c[1]}</th>`).join("")}</tr></thead><tbody>${Object.entries(T).map(([k,r])=>`<tr class="${k==="Prodrome"?"me":""}"><td><b>${k}</b></td>${cols.map(c=>`<td class="${r[c[0]]!=null&&r[c[0]]===best[c[0]]?"best":""}">${fmt(r[c[0]],c[2])}</td>`).join("")}</tr>`).join("")}</tbody></table></div><p class="hint">Bold blue = best in column.</p>`;
  const F=R[$("#model [data-fs].on").dataset.fs];
  bars($("#fair"),Object.entries(F).map(([g,r])=>[`${g} (n=${r.n_patients})`,r.patients_detected??0]),{max:1,sign:false,color:(l)=>l.startsWith("skin")?css("--d2"):l.startsWith("age")?css("--d3"):css("--accent")});
  const A=R.ablations_AUROC, full=A["full model"];
  bars($("#abl"),Object.entries(A),{max:1,sign:false,d:3,color:(l,v)=>l==="full model"?css("--accent"):v<full-0.01?css("--alert"):css("--mute")});
  const e=R.edge; $("#edge").innerHTML=`<div class="grid g2 edgecmp"><div class="tile"><div class="n">Ensemble</div><div class="v">${e.ensemble_params.toLocaleString()} <small>params</small></div><div class="d flat">AUROC ${fmt(e.ensemble_AUROC,3)} · ${fmt(e.ensemble_latency_ms_cpu,1)} ms</div></div><div class="tile"><div class="n">Distilled student (for Jetson)</div><div class="v">${e.student_params.toLocaleString()} <small>params</small></div><div class="d flat">AUROC ${fmt(e.student_AUROC,3)} · ${fmt(e.student_latency_ms_cpu,1)} ms</div><div class="sizebar"><i style="width:${Math.max(2,e.student_params/e.ensemble_params*100)}%"></i></div><div class="hint">${(e.ensemble_params/e.student_params).toFixed(0)}× smaller than the ensemble</div></div></div><p class="hint">${e.note}</p>`;
}
$$("#model [data-site]").forEach(b=>b.onclick=()=>{$$("#model [data-site]").forEach(x=>x.classList.toggle("on",x===b));renderModel();});
$$("#model [data-fs]").forEach(b=>b.onclick=()=>{$$("#model [data-fs]").forEach(x=>x.classList.toggle("on",x===b));renderModel();});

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
  $("#fSensor").style.opacity=S.fg==="skin tone"?1:.4; $$("input[name=fsens]").forEach(r=>{r.disabled=S.fg!=="skin tone"; r.onchange=()=>{S.fs=r.value; renderFairness();};});
  $("#fMetrics").innerHTML=Object.keys(FLAB).map(m=>`<span class="chip ${m===S.fm?"on":""}" role="button" tabindex="0" aria-pressed="${m===S.fm}" data-key="fm-${m}" data-m="${m}">${FLAB[m]}</span>`).join("");
  $$("#fMetrics .chip").forEach(c=>c.onclick=()=>{S.fm=c.dataset.m; renderFairness();});
  const A=fairData(), m=S.fm, groups=Object.entries(A.groups), ref=A.reference, gaps=A.gaps;
  // forest plot
  const cv=$("#forest"); cv.dataset.h=40+groups.length*44; const {g,w,h}=setup(cv);
  const vals=groups.flatMap(([,v])=>[v[m].lo,v[m].hi,v[m].est]).filter(v=>v!=null);
  let lo=Math.min(...vals), hi=Math.max(...vals); if(m==="spo2_bias"){lo=Math.min(lo,0);hi=Math.max(hi,0);} const padv=(hi-lo)*.12||.05; lo-=padv; hi+=padv;
  if(FPCT.has(m)||m==="auroc"){lo=Math.max(0,lo); hi=Math.min(1,hi);}
  const L=150,R=24,X=v=>L+(v-lo)/(hi-lo)*(w-L-R);
  g.font="500 11px system-ui"; g.textAlign="center"; g.fillStyle=css("--mute"); g.strokeStyle=css("--grid");
  for(let k=0;k<=4;k++){ const v=lo+(hi-lo)*k/4, x=Math.round(X(v))+.5; g.setLineDash([2,4]); g.beginPath(); g.moveTo(x,10); g.lineTo(x,h-24); g.stroke(); g.fillText(ffmt(m,v),x,h-8); }
  g.setLineDash([]);
  const refEst=A.groups[ref][m].est;
  if(refEst!=null){ g.strokeStyle=css("--mute"); g.setLineDash([5,4]); g.beginPath(); g.moveTo(X(refEst),10); g.lineTo(X(refEst),h-24); g.stroke(); g.setLineDash([]); }
  if(m==="spo2_bias"){ g.strokeStyle=css("--ink"); g.beginPath(); g.moveTo(X(0),10); g.lineTo(X(0),h-24); g.stroke(); }
  groups.forEach(([name,v],i)=>{ const y=30+i*44, e=v[m], gp=gaps[name]&&gaps[name][m];
    const col= name===ref?css("--mute"): gp&&gp.significant ? (gp.worse===false?css("--ok"):css("--alert")) : css("--accent");
    g.textAlign="right"; g.fillStyle=css("--ink"); g.font="600 13px system-ui"; g.fillText(name,L-14,y+4);
    g.font="500 11px system-ui"; g.fillStyle=css("--mute"); g.fillText(`n=${v.n_patients} (${v.n_septic} septic)${name===ref?" · ref":""}`,L-14,y+18);
    if(e.lo!=null){ g.strokeStyle=rgba(col,.9); g.lineWidth=3; g.lineCap="round"; g.beginPath(); g.moveTo(X(e.lo),y); g.lineTo(X(e.hi),y); g.stroke();
      [e.lo,e.hi].forEach(v2=>{ g.beginPath(); g.moveTo(X(v2),y-6); g.lineTo(X(v2),y+6); g.lineWidth=2; g.stroke(); }); }
    if(e.est!=null){ g.fillStyle=rgba(col,.2); g.beginPath(); g.arc(X(e.est),y,10,0,7); g.fill(); g.fillStyle=col; g.beginPath(); g.arc(X(e.est),y,5.5,0,7); g.fill();
      g.textAlign="left"; g.font="600 12px system-ui"; g.fillStyle=css("--ink"); const lbl=ffmt(m,e.est); const xl=Math.min(X(e.hi??e.est)+10,w-R-g.measureText(lbl).width); g.fillText(lbl,xl,y+4); } });
  const sig=Object.entries(gaps).filter(([,gm])=>gm[m]&&gm[m].significant);
  $("#fHint").textContent = sig.length ? `${sig.length} group(s) differ significantly from ${ref} on this metric.` : `No group differs significantly from ${ref} on this metric (all 95% intervals of the difference include zero).`;
  // findings list
  const allF=S.fg!=="skin tone"?F.findings:S.fs==="noppg"?F.findings_without_ppg:(S.fs==="cam"&&F.findings_camera_only)?F.findings_camera_only:F.findings;
  const fl=allF.filter(f=>f.grouping===S.fg);
  $("#fFindings").innerHTML = fl.length ? `<table><thead><tr><th>Group</th><th>vs</th><th>Metric</th><th>Difference (95% CI)</th><th></th></tr></thead><tbody>${fl.map(f=>`<tr class="click" data-m="${f.metric}"><td><b>${f.group}</b></td><td>${f.reference}</td><td>${FLAB[f.metric]}</td><td>${ffmt(f.metric,f.diff,true)} <span class="hint">(${ffmt(f.metric,f.lo,true)} to ${ffmt(f.metric,f.hi,true)})</span></td><td>${f.worse===true?'<span class="tag ALERT">worse</span>':f.worse===false?'<span class="tag" style="background:var(--ok)">better</span>':'<span class="tag" style="background:var(--mute)">differs</span>'}</td></tr>`).join("")}</tbody></table>`
    : `<div class="empty" style="padding:20px">No significant gaps by ${S.fg}${S.fs==="noppg"?" with the pulse board off":S.fs==="cam"?" with camera heart rate only":""}.</div>`;
  // optical sensors measured on raw signals
  const SN=F.sensor; $("#fSensorCard").hidden=!SN;
  if(SN){ const pc=m=>m.est==null?"–":`${(100*m.est).toFixed(0)}%<br><span class="hint">${(100*m.lo).toFixed(0)}–${(100*m.hi).toFixed(0)}%</span>`;
    const nm=(m,d=1)=>m.est==null?"–":`${m.est.toFixed(d)}<br><span class="hint">${m.lo.toFixed(d)}–${m.hi.toFixed(d)}</span>`;
    const bad=(g,k)=>(F.findings_sensor||[]).some(f=>f.group===g&&f.metric===k&&f.worse!==false)?' style="color:var(--alert)"':"";
    $("#fSensorTable").innerHTML=`<thead><tr><th>Skin tone</th><th>Camera HR kept</th><th>Kept within 5 bpm</th><th>Error when kept</th><th>Wrong but kept</th><th>Pulse board kept</th><th>SpO₂ bias</th></tr></thead><tbody>${
      Object.entries(SN.by_skin).map(([g,b])=>`<tr><td><b>${g}</b></td><td${bad(g,"camera_kept")}>${pc(b.camera_kept)}</td><td${bad(g,"camera_within5_when_kept")}>${pc(b.camera_within5_when_kept)}</td><td${bad(g,"camera_mae_when_kept")}>${nm(b.camera_mae_when_kept)} bpm</td><td${bad(g,"camera_wrong_but_kept")}>${pc(b.camera_wrong_but_kept)}</td><td${bad(g,"pulse_kept")}>${pc(b.pulse_kept)}</td><td${bad(g,"spo2_bias")}>${nm(b.spo2_bias,2)}</td></tr>`).join("")}</tbody>`;
    $("#fSensorHint").textContent=`Measured on simulated raw signals: 6 skin types × heart rates ${SN.config.hrs.join(", ")} bpm × movement levels ${SN.config.motions.join(", ")} × ${SN.config.seeds} repeats. "Kept" = passed the quality check. Red = significantly worse than skin type I–II.`; }
  $$("#fFindings tr.click").forEach(tr=>tr.onclick=()=>{S.fm=tr.dataset.m; renderFairness(); $("#forest").scrollIntoView({behavior:"smooth",block:"center"});});
  // table
  const ms=Object.keys(FLAB);
  $("#fTable").innerHTML=`<thead><tr><th>Group</th>${ms.map(k=>`<th>${FLAB[k]}</th>`).join("")}</tr></thead><tbody>${groups.map(([n,v])=>`<tr><td><b>${n}</b>${n===ref?' <span class="hint">ref</span>':""}</td>${ms.map(k=>{const gp=gaps[n]&&gaps[n][k]; const c=gp&&gp.significant?(gp.worse===false?"var(--ok)":gp.worse?"var(--alert)":"var(--ink)"):"inherit"; return `<td style="color:${c}">${ffmt(k,v[k].est)}<br><span class="hint">${v[k].lo==null?"":ffmt(k,v[k].lo)+"–"+ffmt(k,v[k].hi)}</span></td>`;}).join("")}</tr>`).join("")}</tbody>`;
}

/* ---------------- progression (Why tab) */
const PBANDS=["under 2 h","2–4 h","4–6 h","6–12 h","12–24 h","later / never"];
const PCOL=["ff","d0","a6","7c","52","2a"].map(a=>`color-mix(in srgb,var(--accent) ${Math.round(parseInt(a,16)/2.55)}%,var(--card))`);   // sooner = darker
function renderProg(){
  const el=$("#progCard"); if(!el||!S.data) return;
  const r=S.data.records[S.now], p=r.prog;
  if(!p){ el.innerHTML='<div class="empty" style="padding:16px">No estimate yet (needs the first hour of data).</div>'; return; }
  const bar=p.probs.map((v,i)=>`<span title="${PBANDS[i]}: ${(100*v).toFixed(0)}%" style="width:${(100*v).toFixed(1)}%;background:${PCOL[i]}"></span>`).join("");
  const arrow={rising:"▲ rising",falling:"▼ falling",steady:"● steady"}[p.trend]||p.trend;
  el.innerHTML=`<div class="grid g3"><div class="tile"><div class="n">If it develops, when?</div><div class="v" style="font-size:18px">${p.if_onset_median_h!=null?"in about "+p.if_onset_median_h.toFixed(1)+" h":"–"}</div><div class="d flat">most likely ${p.if_onset_band} (${(100*p.if_onset_p).toFixed(0)}%) · ${(100*p.p_within_24h).toFixed(0)}% chance within 24 h</div></div>
    <div class="tile"><div class="n">Onset within 6 h</div><div class="v" style="font-size:18px">${(100*p.p_within_6h).toFixed(0)}%</div><div class="d flat">sum of first three bands</div></div>
    <div class="tile"><div class="n">Risk trend (last hour)</div><div class="v" style="font-size:18px">${arrow}</div><div class="d flat">at ${r.t.toFixed(1)} h</div></div></div>
    <div class="progbar">${bar}</div><div class="legend">${PBANDS.map((b,i)=>`<span><i style="background:${PCOL[i]};height:8px"></i>${b} ${(100*p.probs[i]).toFixed(0)}%</span>`).join("")}</div>`;
}

/* ---------------- live bed (Jetson recordings) */
async function checkLive(){
  try{ const r=await fetch("/api/live"); const j=await r.json(); S.liveData=j; if(tabNow()==="ward") renderAll(); if(S.isLive&&j.records.length) refreshLive(j); }catch{}
}
function openLive(){ const j=S.liveData; S.isLive=true; openRun(j,"Live bed","live");
  $("#who").textContent=j.info.simulated?"Simulated patch · simulated data":"Live bed · Jetson sensors · updates every 15 s"; }
function refreshLive(j){
  const atEnd=S.now>=S.data.records.length-1;
  S.data=j; $("#scrub").max=j.records.length-1;
  if(atEnd) setNow(j.records.length-1); else renderAll();
}
setInterval(checkLive,15000); setTimeout(checkLive,500);
addEventListener("resize",()=>renderAll());
matchMedia("(prefers-color-scheme: dark)").addEventListener("change",()=>{ if(S.data) paintScrub(); renderAll(); });

/* ---------------- settings + accessibility */
const SET_DEF = {theme:"auto", zoom:"1", contrast:false, cb:false, font:false, motion:false, sound:false, speak:false};
let SET = {...SET_DEF};
try{ SET = {...SET_DEF, ...JSON.parse(localStorage.getItem("prodrome-settings")||"{}")}; }catch{}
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
  $("#setNav").checked=document.documentElement.classList.contains("navmin");
  for(const [id,k] of [["setContrast","contrast"],["setCb","cb"],["setFont","font"],["setMotion","motion"],["setSound","sound"],["setSpeak","speak"]]) $("#"+id).checked=!!SET[k];
  try{ localStorage.setItem("prodrome-settings", JSON.stringify(SET)); }catch{}
  setTimeout(()=>{ if(S.data) paintScrub(); renderAll(); });
}
$("#setTheme").onchange=e=>{SET.theme=e.target.value; applySettings();};
$("#setZoom").onchange=e=>{SET.zoom=e.target.value; applySettings();};
for(const [id,k] of [["setContrast","contrast"],["setCb","cb"],["setFont","font"],["setMotion","motion"],["setSound","sound"],["setSpeak","speak"]])
  $("#"+id).onchange=e=>{SET[k]=e.target.checked; applySettings();};
$("#setReset").onclick=()=>{SET={...SET_DEF}; if(document.documentElement.classList.contains("navmin")) setNavMin(false); applySettings();
  $("#resetMsg").textContent="Settings reset."; setTimeout(()=>$("#resetMsg").textContent="",2500);};
$$("#themeChoices button").forEach(b=>b.onclick=()=>{ SET.theme=b.dataset.v; applySettings(); });
$$("#zoomChoices button").forEach(b=>b.onclick=()=>{ SET.zoom=b.dataset.v; applySettings(); });
$("#setNav").onchange=e=>setNavMin(e.target.checked);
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
  if(S.lastKind!=null && k!==S.lastKind && (k==="ALERT"||kcls(k)==="REVIEW")){
    const who = S.name || "This patient";
    const msg = k==="ALERT" ? `${who} is now on alert. Sepsis risk is high.` : k==="REVIEW" ? `${who} needs review. The system is not sure.`
      : k==="LOST" ? `${who}: no signal from the sensors. Check the sensors and the patient.` : `${who}: status not recognised. Check the patient.`;
    $("#announce").textContent = msg;
    if(SET.sound) beep(k);
    if(SET.speak) say(msg);
  }
  S.lastKind = k;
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
  {id:"lactate", what:"Measure lactate", why:"Re-measure within 2–4 h if the first value is above 2 mmol/L."},
  {id:"cultures", what:"Take blood cultures", why:"Before antibiotics, as long as that does not delay them."},
  {id:"abx", what:"Give broad-spectrum antibiotics", why:"Choice and dose follow the local antimicrobial guideline."},
  {id:"fluids", what:"Give 30 mL/kg crystalloid", why:"If blood pressure is low or lactate is 4 mmol/L or more.", cond:"fluids"},
  {id:"pressors", what:"Start vasopressors", why:"If blood pressure stays low during or after fluids, to keep MAP at 65 mmHg or more.", cond:"pressors"},
];
const MED_EFFECTS = {
  beta_blocker:"<b>Beta blocker:</b> the heart rate may not rise during sepsis. Prodrome watches <i>relative</i> tachycardia (heart rate against this person's own baseline) rather than a fixed threshold, so look at the trend, not the number.",
  antipyretic:"<b>Paracetamol:</b> can hide a fever for 4–6 hours after each dose. The temperature <i>trend</i> and the core-to-finger gap are more useful than a single reading.",
  steroids:"<b>Steroids:</b> can blunt fever and raise the white cell count on their own, which makes SIRS less reliable.",
  immunosuppressed:"<b>Weak immunity:</b> may not mount a fever or a high white count at all. Breathing rate and heart rate changes matter more.",
};
const tH = h => h==null ? "–" : `${Math.floor(h)}:${String(Math.round((h%1)*60)).padStart(2,"0")}`;
function careNow(){ return S.data.records[S.now].t; }
function firstAlertT(){ const r=S.data.records.slice(0,S.now+1).find(r=>kind(r.status)==="ALERT"); return r?r.t:null; }
function latestObs(){ const t=careNow(), obs=(S.data.info.observations||[]).filter(o=>o.t<=t+1e-9);
  const last=obs.at(-1)||{}, lab=[...obs].reverse().find(o=>o.lactate!=null)||{}; return {...last, lactate:lab.lactate, wbc:lab.wbc, labT:lab.t}; }
function weightKg(){ return +(S.data.info.weight_kg || $("#weight_kg").value) || 70; }

function renderCare(){
  const t=careNow(), fa=firstAlertT(), o=latestObs(), cur=S.data.records[S.now], k=nowKind(cur.status,stale());
  const hypot = o.sbp!=null && o.sbp<90, lac4 = o.lactate!=null && o.lactate>=4;
  const need = {fluids: hypot||lac4, pressors: hypot && !!S.care.done.fluids};
  $("#careBanner").className="banner "+kcls(k);
  $("#careBanner").innerHTML = fa==null
    ? `<b>No alert yet.</b> The bundle clock starts at the first ALERT. You can still tick items and log medicines at any time.`
    : `<b>First alert at ${fa.toFixed(1)} h.</b> In sepsis, every hour of delay to antibiotics is linked to higher mortality, so the bundle aims to finish within 1 hour.`;
  if(k==="LOST"||k==="UNKNOWN") $("#careBanner").insertAdjacentHTML("afterbegin",`<b>${KTEXT[k]}: check the sensors and the patient.</b> `);
  // bundle
  const since = fa==null ? null : t-fa, done = BUNDLE.filter(b=>S.care.done[b.id]!=null).length;
  const cl=$("#bundleClock"); cl.textContent = since==null ? "–" : tH(since); cl.classList.toggle("late", since!=null && since>1 && done<BUNDLE.length);
  $("#bundlePct").textContent = `${done}/${BUNDLE.length}`; $("#bprog").style.width=(done/BUNDLE.length*100)+"%";
  $("#bundle").innerHTML = BUNDLE.map(b=>{ const d=S.care.done[b.id], na=b.cond && !need[b.cond] && d==null;
    return `<li class="${d!=null?"done":""} ${na?"na":""}"><input type="checkbox" id="b_${b.id}" ${d!=null?"checked":""} aria-describedby="w_${b.id}">
      <label for="b_${b.id}" style="margin:0;color:var(--ink)"><div class="what"><b>${b.what}</b></div><div class="hint" id="w_${b.id}">${b.why}${na?" Not indicated by the current readings.":""}</div></label>
      <span class="when">${d!=null?`done ${d.toFixed(1)} h${fa!=null?` (+${tH(Math.max(0,d-fa))})`:""}`:""}</span></li>`; }).join("");
  BUNDLE.forEach(b=>$("#b_"+b.id).onchange=e=>{ if(e.target.checked) S.care.done[b.id]=t; else delete S.care.done[b.id]; renderCare(); });
  // triggers
  const row=(l,v,bad,note="")=>`<div class="bar"><span class="l">${l}</span><b style="${bad?"color:var(--alert)":""}">${v}</b><span class="hint" style="margin-left:auto">${note}</span></div>`;
  $("#triggers").innerHTML =
    row("Systolic BP", o.sbp!=null?`${fmt(o.sbp,0)} mmHg`:"–", hypot, hypot?"below 90: low":"") +
    row("Lactate", o.lactate!=null?`${fmt(o.lactate,1)} mmol/L`:"not measured yet", o.lactate>=2, o.labT!=null?`at ${o.labT.toFixed(0)} h`:"") +
    row("Shock index", fmt(o.shock_index,2), o.shock_index>=1, o.shock_index>=1?"1 or more: concerning":"") +
    row("qSOFA / NEWS2", o.qsofa!=null?`${o.qsofa} / ${o.news2}`:"–", o.qsofa>=2||o.news2>=5) +
    `<div class="medeff" style="border-color:var(--accent);background:var(--accent-soft)"><b>Fluid volume for ${fmt(weightKg(),0)} kg:</b> 30 mL/kg = <b>${Math.round(30*weightKg()/10)*10} mL</b> ${need.fluids?"<b style='color:var(--alert)'>· indicated now</b>":"· not indicated by current readings"}. Give in boluses and reassess after each; be cautious with heart or kidney failure.</div>`;
  // medicine effects
  const keys=[...(S.data.info.medications||[]),...(S.data.info.conditions||[])].filter(k=>MED_EFFECTS[k]);
  $("#medEffects").innerHTML = keys.length ? keys.map(k=>`<div class="medeff">${MED_EFFECTS[k]}</div>`).join("")
    : `<p class="hint">None of this patient's medicines or conditions are known to mask sepsis signs. Beta blockers, paracetamol, steroids and weak immunity would show a note here.</p>`;
  // med log
  $("#medRows").innerHTML = S.care.meds.length ? S.care.meds.map((m,i)=>`<tr><td>${m.t.toFixed(1)} h</td><td>${esc(m.name)}</td><td>${esc(m.dose)||"–"}</td><td>${m.route}</td><td>${fa!=null&&m.t>=fa?"+"+tH(m.t-fa):"–"}</td><td><button class="b" data-del="${i}" aria-label="Remove ${esc(m.name)}" style="padding:2px 8px">✕</button></td></tr>`).join("")
    : `<tr><td colspan="6" class="hint">Nothing logged yet. Medicines are stamped with the current replay time.</td></tr>`;
  $$("#medRows [data-del]").forEach(b=>b.onclick=()=>{ S.care.meds.splice(+b.dataset.del,1); renderCare(); });
  const abx = S.care.meds.find(m=>/antibiotic|cillin|cef|penem|vanco|genta|tazo|mycin|floxacin/i.test(m.name));
  $("#abxNote").textContent = abx && fa!=null ? `First antibiotic ${abx.t>=fa?tH(abx.t-fa)+" after the first alert":"before the first alert"}${abx.t-fa>1?" (later than the 1-hour target)":""}.` : "";
  $("#sbar").textContent = sbar();
  const SC={S:"var(--accent)",B:"var(--accent2)",A:"var(--review)",R:"var(--alert)"};
  $("#sbarv").innerHTML=sbar().split("\n").filter(l=>l.trim()).map(l=>{ const m=l.match(/^([SBAR])  (.*)$/);
    return m?`<div><b class="L" style="background:${SC[m[1]]}">${m[1]}</b><span>${esc(m[2])}</span></div>`:l.startsWith("   ")?`<div><b class="L" style="background:transparent"></b><span>${esc(l.trim())}</span></div>`:`<div class="foot">${esc(l)}</div>`; }).join("");
}
function esc(s){ return String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]); }
$("#medForm").onsubmit=e=>{ e.preventDefault(); if(!S.data) return;
  S.care.meds.push({t:careNow(), name:$("#medName").value.trim(), dose:$("#medDose").value.trim(), route:$("#medRoute").value});
  S.care.meds.sort((a,b)=>a.t-b.t);
  if(/antibiotic|cillin|cef|penem|vanco|genta|tazo|mycin|floxacin/i.test($("#medName").value) && S.care.done.abx==null) S.care.done.abx=careNow();
  if(/bolus|crystalloid|chloride|hartmann|plasma-?lyte/i.test($("#medName").value) && S.care.done.fluids==null) S.care.done.fluids=careNow();
  if(/noradrenaline|norepinephrine|vasopressin/i.test($("#medName").value) && S.care.done.pressors==null) S.care.done.pressors=careNow();
  e.target.reset(); renderCare(); $("#medName").focus(); };
$("#medCsv").onclick=()=>{ if(!S.data) return;
  const rows=[["time_h","medicine","dose","route"],...S.care.meds.map(m=>[m.t.toFixed(2),m.name,m.dose,m.route])];
  const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(v=>`"${String(v).replace(/"/g,'""')}"`).join(",")).join("\n")],{type:"text/csv"}));
  a.download="prodrome_medications.csv"; a.click(); };
function sbar(){
  const i=S.data.info, cur=S.data.records[S.now], k=nowKind(cur.status,stale()), o=latestObs(), fa=firstAlertT(), f=cur.f, bp=S.care.bp.filter(b=>b.t<=cur.t+1e-9).sort((a,b)=>a.t-b.t).at(-1);
  const ctx=[...(i.conditions||[]),...(i.medications||[])].map(c=>CONDN[c]||c).join(", ")||"none recorded";
  const doneL=BUNDLE.filter(b=>S.care.done[b.id]!=null).map(b=>`${b.what.toLowerCase()} (${S.care.done[b.id].toFixed(1)} h)`);
  const rec = k==="ALERT" ? "Urgent review by a clinician now. Screen for sepsis and complete the hour-1 bundle. Escalate if blood pressure is low."
    : k==="REVIEW" ? "The system is not sure. Please review within the hour and repeat a full set of observations."
    : k==="LOST" ? "No current sensor readings: Prodrome cannot judge this patient. Check the sensors and take a full set of observations now."
    : k==="UNKNOWN" ? "Prodrome's status was not recognised. Take a full set of observations now."
    : k==="warm" ? "Still learning this person's baseline. Continue routine observations."
    : "Continue routine monitoring. Re-check if the trend changes.";
  return [
`S  ${S.name||"Patient"} — Prodrome status ${KTEXT[k]}${k==="ALERT"&&stale()?" (no signal since)":""} at ${cur.t.toFixed(1)} h, ${k==="LOST"?"last ":""}risk ${fmt(cur.risk,2)}.${fa!=null?` First alert at ${fa.toFixed(1)} h.`:""}`,
`B  ${i.age!=null?Math.round(i.age)+" y, "+(i.sex?"male":"female"):"Live bed"}. Conditions and medicines: ${ctx}.${i.source?` Suspected source: ${i.source}.`:""}`,
`A  HR ${reading(f.hr,0)}, RR ${reading(f.resp_rate,0)}, SpO2 ${reading(f.spo2,0)}${f.spo2==null?"":"%"}, temp ${reading(f.t_core,1)}${f.t_core==null?"":" °C"}. Last ward obs: BP ${fmt(o.sbp,0)}, NEWS2 ${o.news2??"–"}, qSOFA ${o.qsofa??"–"}, lactate ${o.lactate!=null?fmt(o.lactate,1):"not measured"}.${bp?` Blood pressure typed in: systolic ${bp.v} at ${bp.t.toFixed(1)} h.`:""}${cur.prog?" "+cur.prog.summary+".":""}`,
`   Bundle: ${doneL.length?doneL.join("; "):"nothing ticked yet"}. Medicines logged: ${S.care.meds.length?S.care.meds.map(m=>`${m.name}${m.dose?" "+m.dose:""} ${m.route} (${m.t.toFixed(1)} h)`).join("; "):"none"}.`,
`R  ${rec}`,
``,
`Generated by Prodrome, a research prototype${S.isLive&&!i.simulated?"":" using simulated data"}. Not for clinical decisions.`].join("\n");
}
$("#sbarCopy").onclick=async()=>{ try{ await navigator.clipboard.writeText($("#sbar").textContent); $("#sbarCopy").textContent="Copied ✓"; setTimeout(()=>$("#sbarCopy").textContent="Copy",1500);}catch{} };
$("#sbarPrint").onclick=()=>{ document.body.classList.add("print-sbar"); print(); document.body.classList.remove("print-sbar"); };


/* ---------------- slider bubbles + scenario preview */
function bubble(el,b,text){ const p=((+el.value-(+el.min))/((+el.max)-(+el.min)||1)); b.parentElement.style.setProperty("--p",p); b.textContent=text;
  b.style.background=getComputedStyle(el).getPropertyValue("--fill")||css("--accent"); }
function drawPreview(){
  const cv=$("#pv"); if(!cv||!cv.clientWidth) return;
  const H=+$("#hours").value||36, on=+$("#onset_hour").value, sev=+$("#severity").value, sep=$("input[name=scenario]:checked").value==="sepsis";
  const warn=Math.max(1,on-(2+3*(sev-0.5)/0.6)), pts=[];
  for(let t=0;t<=H;t+=H/120){ let r=0.03+0.015*Math.sin(t*1.7);
    if(sep){ const x=(t-warn)/(1.2+1.5*(1.1-sev)); r+= (0.55+0.4*(sev-0.5)/0.6)/(1+Math.exp(-x*2.2)); }
    pts.push([t,Math.min(.99,Math.max(0,r))]); }
  const keep=S.hover; S.hover=null;
  chart(cv,{series:[{pts,color:css("--accent"),heat:.5,fill:true,glow:true,width:2.5}],ymin:0,ymax:1,tmax:H,pad:{l:8,r:8,t:8,b:18},axes:false,
    hlines:[{v:.5,color:css("--mute")}],
    vlines:sep?[{t:warn,color:css("--review"),label:"warns ~"+warn.toFixed(0)+" h",dash:[3,3]},{t:on,color:css("--alert"),label:"onset "+on+" h",row:1}]:[]});
  S.hover=keep;
  const g=cv.getContext("2d"); g.fillStyle=css("--mute"); g.font="500 10px system-ui"; g.textAlign="left"; g.fillText("0 h",8,94); g.textAlign="right"; g.fillText(H+" h",cv.clientWidth-8,94);
  $("#pvCap").innerHTML = sep ? `about <b>${(on-warn).toFixed(0)} h</b> of warning before onset` : `<b>stays low</b>: no alert expected`;
}
function syncSliders(){
  const o=$("#onset_hour"), v=$("#severity");
  $("#onsetMin").textContent=o.min+" h"; $("#onsetMax").textContent=o.max+" h";
  v.style.setProperty("--fill", +v.value<0.65?css("--ok"):+v.value<0.9?css("--review"):css("--alert"));
  bubble(o,$("#onsetB"),"hour "+o.value); bubble(v,$("#sevB"),sevName(+v.value)); drawPreview();
}
for(const id of ["onset_hour","severity","hours"]) $("#"+id).addEventListener("input",syncSliders);
$$("input[name=scenario]").forEach(r=>r.addEventListener("change",syncSliders));
addEventListener("resize",()=>drawPreview());
setTimeout(syncSliders,50);

fetch("/api/meta").then(r=>r.json()).then(m=>{S.meta=m; const h=location.hash.slice(1); showTab(TABS.includes(h)||PART_OF[h]||h==="details"?h:"ward"); if(!tabNow()) showTab("ward"); loadWard(11);})
  .catch(()=>{ hideSplash(); showTab("ward"); $("#beds").innerHTML='<li class="empty">Can\'t reach the Prodrome server. Start it with <code>prodrome-app</code>, then reload this page.</li>'; });
