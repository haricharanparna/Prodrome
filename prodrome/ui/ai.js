"use strict";
/* The SI's own part of the Ward and the Patient page: its answer in a navy strip, what moved it, its five votes and "try it".
   Navy (white on the black theme) is used for the SI only, so it is never mixed up with a reading (coloured) or a status (red, amber).
   Every number comes from the model itself (prodrome/icu.py). Without the model file none of this is shown. */
/* pure:start (tests/test_ai_view.py runs this block in Node) */
const AIREADS = ["hr","rr","spo2","temp"];                                   // version 1. The server says what the model on this computer reads
// Blood tests on file: name, unit, decimals. Version 3 reads them; version 1 doesn't.
const LAB = {lactate:["Lactate","mmol/L",1],creatinine:["Creatinine","mg/dL",1],wbc:["White cells","thousand/µL",1],platelets:["Platelets","thousand/µL",0],bilirubin:["Bilirubin","mg/dL",1],urea:["Urea (BUN)","mg/dL",0],
  glucose:["Glucose","mg/dL",0],bicarbonate:["Bicarbonate","mmol/L",0],ph:["Blood pH","",2],co2:["Carbon dioxide","mmHg",0],haemoglobin:["Hemoglobin","g/dL",1],potassium:["Potassium","mmol/L",1],fio2:["Oxygen support","% oxygen",0],
  ast:["AST","U/L",0],alp:["ALP","U/L",0],base:["Base excess","mmol/L",0],calcium:["Calcium","mg/dL",1],chloride:["Chloride","mmol/L",0],magnesium:["Magnesium","mg/dL",1],phosphate:["Phosphate","mg/dL",1],ptt:["Clotting time (PTT)","seconds",0],
  haematocrit:["Hematocrit","%",0],sao2:["Blood gas oxygen","%",0],etco2:["Breathed-out CO₂","mmHg",0],bilirubin_direct:["Direct bilirubin","mg/dL",1],troponin:["Troponin","ng/mL",2],fibrinogen:["Fibrinogen","mg/dL",0]};
// Typical adult ranges, only as a guide: every hospital lab prints its own. Tests without one simple range are left out.
const LABUSUAL = {lactate:[.5,2],creatinine:[.6,1.3],wbc:[4,11],platelets:[150,400],bilirubin:[.1,1.2],urea:[7,20],glucose:[70,140],bicarbonate:[22,29],ph:[7.35,7.45],co2:[35,45],potassium:[3.5,5],ast:[10,40],alp:[40,130],base:[-2,2],calcium:[8.5,10.5],chloride:[96,106],magnesium:[1.7,2.4],phosphate:[2.5,4.5],ptt:[25,35],etco2:[35,45],bilirubin_direct:[0,.3],fibrinogen:[200,400]};
const labUsual = (k, b) => k==="haemoglobin"?b.sex?[13.5,17.5]:[12,16]:k==="haematocrit"?b.sex?[41,50]:[36,44]:LABUSUAL[k]||null;
// 1 above the range, -1 below, 0 inside or no range. The value is rounded first, so it always agrees with the number shown.
const labOut = (k, v, b) => { const r=labUsual(k,b), x=+(+v).toFixed(LAB[k][2]); return !r?0:x>r[1]?1:x<r[0]?-1:0; };
const labText = (k, v) => `${(k==="fio2"&&v<=1?v*100:v).toFixed(LAB[k][2])}${LAB[k][1]?(LAB[k][1][0]==="%"?"":" ")+LAB[k][1]:""}`;
const agoText = h => h?`${h} hour${h===1?"":"s"} ago`:"this hour";
// The readings that moved the risk, and a sentence for the rest, so thirty readings don't become thirty rows.
// The readings with almost no effect by name, and how many have no recent result at all. Short names such as AST keep their capitals.
const restSay = (names, all) => [names.length?`Almost no effect: ${names.map(n=>/^[A-Z]{2}/.test(n)?n:n[0].toLowerCase()+n.slice(1)).join(", ")}.`:"",all>names.length?`No recent result for ${all-names.length} other${all-names.length>1?"s":""}.`:""].filter(Boolean).join(" ");
const splitMoves = (rows, most=7) => { const big=rows.length<=4?rows:rows.filter(m=>m.times>=1.05||m.times<=1/1.05).slice(0,most); return [big,rows.filter(m=>!big.includes(m)).map(m=>m.k)]; };
const pc1 = v => (v*100).toFixed(1)+"%";
// How the risk has moved over the last 3 hours. Small moves aren't called a change.
const trendOf = r => { const now=r.at(-1), was=r.at(-4); if(now==null||was==null) return ""; return now>=was*1.2?"rising":now<=was/1.2?"falling":"steady"; };
// What each reading does to the risk: the real risk against the risk if that reading had been usual all along. Biggest effect first.
const movesOf = b => !b.ai?[]:Object.entries(b.ai.usual).map(([k,u])=>({k,without:u,times:b.risk/u})).sort((a,c)=>Math.abs(Math.log(c.times))-Math.abs(Math.log(a.times)));
const moveSay = t => t>=1.05?`Raises the risk ${t.toFixed(1)} times`:t<=1/1.05?"Lowers the risk a little":"Almost no effect";
const votesOver = (votes, level) => votes.filter(v=>v>=level).length;
const readCount = (beds, keys) => beds.reduce((n,b)=>n+keys.reduce((m,k)=>m+b.f[k].filter(v=>v!=null).length,0),0);
// The SI alerts after two hours in a row over the level (icu.Policy), so one passing jump calls nobody.
const justOver = b => b.risk>=b.level&&!!b.status&&b.status!=="URGENT";
// One sentence for the band on the Patient page. "Raises it most" is only said of a reading that really raises it.
const verdictOf = (b, name) => { const top=movesOf(b).filter(m=>m.times>=1.05).sort((a,c)=>c.times-a.times)[0], over=b.risk>=b.level;
  return `${justOver(b)?"The risk just passed the alert level. The SI raises an ALERT if it stays there next hour.":over?"The SI is raising an ALERT.":"Below the level where the SI alerts."}${top?` ${name(top.k)} raises the risk most.`:""}`; };
/* pure:end */
const aiOn = b => byAI()&&b&&b.risk!=null&&!["SEPSIS","ENDED","WAITING"].includes(b.status);
const aiMeter = (v, level, cls="") => `<i class="aim ${cls}${v>=level?" over":""}" aria-hidden="true"><i style="width:${Math.min(100,100*v/(level*3)).toFixed(1)}%"></i><u></u></i>`;

// The SI pages show the same model reading this patient at this hour
const watchLink = b => b?`/si#ai/${b.bed.replace(/\D/g,"")}-${R.hour}`:"/si#ai";

/* ---------------- the Ward */
function aiWard(){
  const on=byAI(), bar=$("#aiBar"); bar.classList.toggle("on",on); $("#aiBtn").hidden=$("#aiWatch").hidden=!on; if(!on){ $("#aiCount").textContent=""; return; }
  const lead=[...R.cur.beds].filter(aiOn).sort((a,b)=>b.risk-a.risk)[0]; $("#aiWatch").href=watchLink(lead);
  const keys=aiReads(); $("#aiCount").textContent=`It has checked ${readCount(R.cur.beds,keys.filter(k=>PV[k])).toLocaleString("en-US")} ${wide()?"vital signs, plus blood tests":"readings so far"}.`;
  $("#aiStep2").innerHTML=wide()?`<b>It reads what is on file every hour.</b> ${keys.filter(k=>PV[k]).length} vital signs, ${keys.filter(k=>LAB[k]).length?"blood tests, oxygen support ":""}and age, and how they have changed. A test nobody took counts as usual.`:"<b>It reads four things every hour.</b> Heart rate, breathing, oxygen and temperature, and how they have changed.";
  $("#aiFlaw").hidden=R.cur?.ai?.version!==3; $("#aiReadsSay").textContent=wide()?"It also uses age, but doesn't name it as a reason. It never uses sex, the hospital, or how long the patient has been in intensive care. A reading nobody took counts as usual.":"The SI only reads these four. It doesn't use blood pressure, age or sex.";
}
/* Blood tests on file at the hour on screen. An arrow marks a result outside the typical adult range. */
function labPaint(b){
  const box=$("#labBox"), have=Object.keys(LAB).filter(k=>b.tests?.[k]); box.hidden=!byAI()||!wide()||b.status==="ENDED"; if(box.hidden) return;
  $("#labRows").innerHTML=have.map(k=>{ const [v,h,was]=b.tests[k], a=labText(k,v), z=was==null?"":labText(k,was); const o=labOut(k,v,b); return `<div><dt>${LAB[k][0]}</dt><dd><b>${a}${o?`<span class="sr"> ${o>0?"high":"low"}</span><i aria-hidden="true"> ${o>0?"↑":"↓"}</i>`:""}</b><span>${agoText(h)}${!z?"":z===a?", no change":`, was ${z}`}</span></dd></div>`; }).join("")||`<p class="empty">No blood test in the last 24 hours.</p>`;
}

/* ---------------- the Patient page */
let aiKey="", aiAsk=0, aiTimer=0, aiTry={};
const aiReads = () => R.cur?.ai?.reads||AIREADS, wide = () => R.cur?.ai?.version>1;
const aiName = k => LAB[k]?LAB[k][0]:PV[k].name, unitOf = k => ({hr:" a minute",rr:" a minute",spo2:"%",temp:" °F",sbp:" mmHg"})[k];
const aiInk = k => LAB[k]?"var(--ink)":`var(--${CV[k]})`, valText = (k, v) => LAB[k]?labText(k,v):showT(k,v).toFixed(PV[k].d)+unitOf(k), nowOf = (b, k) => LAB[k]?b.tests?.[k]?.[0]??null:b.now[k];
function aiPatient(b){
  labPaint(b); const band=$("#aiNow"), more=$("#aiWhy"); band.hidden=!byAI(); more.hidden=!aiOn(b)||!b.ai; if(!byAI()) return;
  if(!aiOn(b)){ band.innerHTML=`<b class="aimark">SI</b><p class="aisay">${b.status==="SEPSIS"?"The SI predicts sepsis before it begins, so it gives no risk after that.":b.status==="ENDED"?"This patient's record has ended.":"The SI has no risk for this hour."}</p>`; return; }
  const tr=trendOf(b.risks);
  band.innerHTML=`<b class="aimark">SI</b><p class="airisk"><b>${pc1(b.risk)}</b><span>sepsis risk${tr?", "+tr:""}</span></p><div class="aigauge">${aiMeter(b.risk,b.level,"wide")}<span>Alerts from ${pc1(b.level)}</span></div><p class="aisay">${verdictOf(b,aiName)}</p>${b.ai?'<button type="button" id="aiGo">See how it decided</button><a class="watch" data-boom="24" href="'+watchLink(b)+'">Watch it think</a>':""}`;
  if(!b.ai) return; $("#aiGo").onclick=()=>more.scrollIntoView({behavior:calm()?"auto":"smooth"});
  const [rows,rest]=splitMoves(movesOf(b)), top=Math.max(Math.log(2),...rows.map(m=>Math.abs(Math.log(m.times))));
  $("#aiMoves").innerHTML=rows.map(m=>{ const v=nowOf(b,m.k), l=Math.log(m.times)/top*50; return `<li style="--c:${aiInk(m.k)}"><b>${aiName(m.k)}</b><span class="v">${v!=null?valText(m.k,v):m.k==="sbp"&&b.tests?.map?`mean ${b.tests.map[0].toFixed(0)} mmHg`:Math.abs(l)>1?"earlier readings":"no recent reading"}</span><i class="pull" aria-hidden="true"><i style="left:${Math.min(50,50+l).toFixed(1)}%;width:${Math.abs(l).toFixed(1)}%"></i></i><span>${moveSay(m.times)}. <span class="dim">If it had been usual: ${pc1(m.without)}</span></span></li>`; }).join(""); $("#aiRest").textContent=restSay(rest.filter(k=>nowOf(b,k)!=null||k==="sbp"&&b.tests?.map).map(aiName),rest.length);
  const n=votesOver(b.ai.votes,b.level); $("#aiVoteSay").textContent=`${n} of 5 are at the alert level. Prodrome uses their average, ${pc1(b.risk)}.`;
  $("#aiVotes").innerHTML=b.ai.votes.map((v,i)=>`<li><span>Model ${i+1}</span>${aiMeter(v,b.level,"wide dark")}<b>${pc1(v)}</b></li>`).join("");
  const key=b.bed+"/"+R.hour; if(key!==aiKey){ aiKey=key; aiReset(b); }
}
const TRYR = {hr:[40,180,1],rr:[6,45,1],spo2:[75,100,1],temp:[34,41,.1],lactate:[.5,12,.1],creatinine:[.3,8,.1],wbc:[1,40,.5],platelets:[10,600,5]}, USUALV = {hr:80,rr:16,spo2:98,temp:37,lactate:1.6,creatinine:.9,wbc:10.4,platelets:189};
function aiReset(b){
  aiTry={}; aiAsk++; clearTimeout(aiTimer);
  $("#aiSliders").innerHTML=(R.cur.ai?.try||AIREADS).map(k=>{ const real=nowOf(b,k), v=real??USUALV[k], [lo,hi,st]=TRYR[k]; return `<label style="--c:${aiInk(k)}"><span>${aiName(k)}</span><input type="range" data-k="${k}" min="${lo}" max="${hi}" step="${st}" value="${v}"><b>${real==null?"no reading":valText(k,v)}</b></label>`; }).join("");
  $("#aiSliders").querySelectorAll("input").forEach(e=>{ paintRange(e); e.oninput=()=>{ const k=e.dataset.k; aiTry[k]=+e.value; paintRange(e); e.nextElementSibling.textContent=valText(k,+e.value); clearTimeout(aiTimer); aiTimer=setTimeout(aiSend,250); }; });
  aiAnswer(b.risk,b.level,"Move a slider. The SI will answer again."); $("#aiBack").hidden=true;
}
function aiAnswer(risk, level, text){ $("#aiTryOut").innerHTML=`<b>${pc1(risk)}</b>${aiMeter(risk,level,"wide dark")}<span>${text}</span>`; }
async function aiSend(){
  const me=++aiAsk, b=R.cur.beds.find(x=>x.bed===R.bed); if(!aiOn(b)) return; $("#aiBack").hidden=false; $("#aiTryOut").classList.add("busy");
  try{ const j=await getJSON("/api/whatif?"+new URLSearchParams({bed:b.bed,hour:R.hour,...aiTry})); if(me!==aiAsk) return; if(j.unavailable) throw new Error(j.unavailable);
    aiAnswer(j.risk,j.level,`${j.risk>=j.level?"The SI would raise an ALERT.":"The SI would not raise an ALERT."} The real risk is ${pc1(b.risk)}.`); }
  catch(err){ if(me===aiAsk) $("#aiTryOut").innerHTML=`<span>${esc(err.message)}</span>`; }
  finally{ if(me===aiAsk) $("#aiTryOut").classList.remove("busy"); }
}
$("#aiBack").onclick=()=>{ const b=R.cur.beds.find(x=>x.bed===R.bed); if(b) aiReset(b); };
for(const id of ["aiBtn","aiBtn2"]) $("#"+id).onclick=()=>{ $("#aiLevel").textContent=R.cur?.beds.find(b=>b.level)?pc1(R.cur.beds.find(b=>b.level).level):"its alert level"; $("#aiHow").showModal(); };
$("#aiHowX").onclick=()=>$("#aiHow").close(); $("#aiEv").onclick=()=>{ $("#aiHow").close(); go("evidence"); };
