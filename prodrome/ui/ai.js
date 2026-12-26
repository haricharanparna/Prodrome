"use strict";
/* The AI's own part of the Ward and the Patient page: its answer in a navy strip, what moved it, its five votes and "try it".
   Navy (white on the black theme) is used for the AI only, so it is never mixed up with a reading (coloured) or a status (red, amber).
   Every number comes from the model itself (prodrome/icu.py). Without the model file none of this is shown. */
/* pure:start (tests/test_ai_view.py runs this block in Node) */
const AIREADS = ["hr","rr","spo2","temp"];
const pc1 = v => (v*100).toFixed(1)+"%";
// How the risk has moved over the last 3 hours. Small moves aren't called a change.
const trendOf = r => { const now=r.at(-1), was=r.at(-4); if(now==null||was==null) return ""; return now>=was*1.2?"rising":now<=was/1.2?"falling":"steady"; };
// What each reading does to the risk: the real risk against the risk if that reading had been usual all along. Biggest effect first.
const movesOf = b => !b.ai?[]:Object.entries(b.ai.usual).map(([k,u])=>({k,without:u,times:b.risk/u})).sort((a,c)=>Math.abs(Math.log(c.times))-Math.abs(Math.log(a.times)));
const moveSay = t => t>=1.05?`Raises the risk ${t.toFixed(1)} times`:t<=1/1.05?"Lowers the risk a little":"Almost no effect";
const votesOver = (votes, level) => votes.filter(v=>v>=level).length;
const readCount = (beds, keys) => beds.reduce((n,b)=>n+keys.reduce((m,k)=>m+b.f[k].filter(v=>v!=null).length,0),0);
// One sentence for the band on the Patient page. "Raises it most" is only said of a reading that really raises it.
const verdictOf = (b, name) => { const top=movesOf(b).filter(m=>m.times>=1.05).sort((a,c)=>c.times-a.times)[0], over=b.risk>=b.level;
  return `${over?"The AI is raising an ALERT.":"Below the level where the AI alerts."}${top?` ${name(top.k)} raises the risk most.`:""}`; };
/* pure:end */
const aiOn = b => byAI()&&b&&b.risk!=null&&!["SEPSIS","ENDED","WAITING"].includes(b.status);
const aiMeter = (v, level, cls="") => `<i class="aim ${cls}${v>=level?" over":""}" aria-hidden="true"><i style="width:${Math.min(100,100*v/(level*3)).toFixed(1)}%"></i><u></u></i>`;

/* ---------------- the Ward */
function aiWard(){
  const on=byAI(), bar=$("#aiBar"); bar.classList.toggle("on",on); $("#aiBtn").hidden=!on; if(!on){ $("#aiCount").textContent=""; return; }
  $("#aiCount").textContent=`It has checked ${readCount(R.cur.beds,AIREADS).toLocaleString("en-US")} readings so far.`;
}

/* ---------------- the Patient page */
let aiKey="", aiAsk=0, aiTimer=0, aiTry={};
const aiName = k => PV[k].name, unitOf = k => ({hr:" a minute",rr:" a minute",spo2:"%",temp:" °C"})[k];
function aiPatient(b){
  const band=$("#aiNow"), more=$("#aiWhy"); band.hidden=!byAI(); more.hidden=!aiOn(b)||!b.ai; if(!byAI()) return;
  if(!aiOn(b)){ band.innerHTML=`<b class="aimark">AI</b><p class="aisay">${b.status==="SEPSIS"?"The AI predicts sepsis before it begins, so it gives no risk after that.":b.status==="ENDED"?"This patient's record has ended.":"The AI has no risk for this hour."}</p>`; return; }
  const tr=trendOf(b.risks);
  band.innerHTML=`<b class="aimark">AI</b><p class="airisk"><b>${pc1(b.risk)}</b><span>sepsis risk${tr?", "+tr:""}</span></p><div class="aigauge">${aiMeter(b.risk,b.level,"wide")}<span>Alerts from ${pc1(b.level)}</span></div><p class="aisay">${verdictOf(b,aiName)}</p>${b.ai?'<button type="button" id="aiGo">See how it decided</button>':""}`;
  if(!b.ai) return; $("#aiGo").onclick=()=>more.scrollIntoView({behavior:calm()?"auto":"smooth"});
  const rows=movesOf(b), top=Math.max(Math.log(2),...rows.map(m=>Math.abs(Math.log(m.times))));
  $("#aiMoves").innerHTML=rows.map(m=>{ const v=b.now[m.k], l=Math.log(m.times)/top*50; return `<li style="--c:var(--${CV[m.k]})"><b>${aiName(m.k)}</b><span class="v">${v==null?"no recent reading":v.toFixed(PV[m.k].d)+unitOf(m.k)}</span><i class="pull" aria-hidden="true"><i style="left:${Math.min(50,50+l).toFixed(1)}%;width:${Math.abs(l).toFixed(1)}%"></i></i><span>${moveSay(m.times)}. <span class="dim">If it had been usual: ${pc1(m.without)}</span></span></li>`; }).join("");
  const n=votesOver(b.ai.votes,b.level); $("#aiVoteSay").textContent=`${n} of 5 are at the alert level. Prodrome uses their average, ${pc1(b.risk)}.`;
  $("#aiVotes").innerHTML=b.ai.votes.map((v,i)=>`<li><span>Model ${i+1}</span>${aiMeter(v,b.level,"wide dark")}<b>${pc1(v)}</b></li>`).join("");
  const key=b.bed+"/"+R.hour; if(key!==aiKey){ aiKey=key; aiReset(b); }
}
const TRYR = {hr:[40,180,1],rr:[6,45,1],spo2:[75,100,1],temp:[34,41,.1]}, USUALV = {hr:80,rr:16,spo2:98,temp:37};
function aiReset(b){
  aiTry={}; aiAsk++; clearTimeout(aiTimer);
  $("#aiSliders").innerHTML=AIREADS.map(k=>{ const v=b.now[k]??USUALV[k], [lo,hi,st]=TRYR[k]; return `<label style="--c:var(--${CV[k]})"><span>${aiName(k)}</span><input type="range" data-k="${k}" min="${lo}" max="${hi}" step="${st}" value="${v}"><b>${b.now[k]==null?"no reading":v.toFixed(PV[k].d)+unitOf(k)}</b></label>`; }).join("");
  $("#aiSliders").querySelectorAll("input").forEach(e=>{ paintRange(e); e.oninput=()=>{ const k=e.dataset.k; aiTry[k]=+e.value; paintRange(e); e.nextElementSibling.textContent=(+e.value).toFixed(PV[k].d)+unitOf(k); clearTimeout(aiTimer); aiTimer=setTimeout(aiSend,250); }; });
  aiAnswer(b.risk,b.level,"Move a slider. The AI will answer again."); $("#aiBack").hidden=true;
}
function aiAnswer(risk, level, text){ $("#aiTryOut").innerHTML=`<b>${pc1(risk)}</b>${aiMeter(risk,level,"wide dark")}<span>${text}</span>`; }
async function aiSend(){
  const me=++aiAsk, b=R.cur.beds.find(x=>x.bed===R.bed); if(!aiOn(b)) return; $("#aiBack").hidden=false; $("#aiTryOut").classList.add("busy");
  try{ const j=await getJSON("/api/whatif?"+new URLSearchParams({bed:b.bed,hour:R.hour,...aiTry})); if(me!==aiAsk) return; if(j.unavailable) throw new Error(j.unavailable);
    aiAnswer(j.risk,j.level,`${j.risk>=j.level?"The AI would raise an ALERT.":"The AI would not raise an ALERT."} The real risk is ${pc1(b.risk)}.`); }
  catch(err){ if(me===aiAsk) $("#aiTryOut").innerHTML=`<span>${esc(err.message)}</span>`; }
  finally{ if(me===aiAsk) $("#aiTryOut").classList.remove("busy"); }
}
$("#aiBack").onclick=()=>{ const b=R.cur.beds.find(x=>x.bed===R.bed); if(b) aiReset(b); };
for(const id of ["aiBtn","aiBtn2"]) $("#"+id).onclick=()=>{ $("#aiLevel").textContent=R.cur?.beds.find(b=>b.level)?pc1(R.cur.beds.find(b=>b.level).level):"its alert level"; $("#aiHow").showModal(); };
$("#aiHowX").onclick=()=>$("#aiHow").close(); $("#aiEv").onclick=()=>{ $("#aiHow").close(); go("evidence"); };
