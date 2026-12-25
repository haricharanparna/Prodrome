"use strict";
/* The Ward's Tools: totals, search and filter, two patients side by side, and what has happened so far. Built only from the hour on
   screen, so nothing from later can appear. It lists patients; it never hides anyone on the board. */
const TF = {all:["Everyone",()=>true], help:["Needs someone",b=>["URGENT","SEPSIS","NEWS2","CHECK"].includes(b.status)||b.look], alert:["ALERT",b=>b.status==="URGENT"], news:["NEWS2 says check",b=>b.status==="NEWS2"],
  gap:["No recent reading",b=>b.status==="SENSOR"], calm:["No warning",b=>b.status==="OK"&&!b.look], left:["Record ended",b=>b.status==="ENDED"]};
$("#toolF").innerHTML=Object.entries(TF).map(([k,[n]])=>`<option value="${k}">${n}</option>`).join("");
const safe = s => String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]);
function toolsPaint(){
  if(!$("#tools").open||!R.cur) return; const j=R.cur, beds=j.beds, n=f=>beds.filter(f).length, q=$("#toolQ").value.trim().toLowerCase(), keep=TF[$("#toolF").value][1];
  $("#toolsWhich").textContent=`${isSim()?"Practice patients, simulated.":"Real past ICU patients, replayed."} ${hourText(j.hour)}.`;
  const onNow=n(b=>b.status!=="ENDED"); $("#totals").innerHTML=[["On the ward",onNow],["ALERT",n(TF.alert[1])],...(isSim()?[["REVIEW",n(b=>b.status==="CHECK")]]:[["Sepsis began",n(b=>b.status==="SEPSIS")]]),["NEWS2 says check",n(TF.news[1])],["No recent reading",n(TF.gap[1])],["Record ended",beds.length-onNow]].map(([a,b])=>`<div><dt>${a}</dt><dd>${b}</dd></div>`).join("");
  const hit=[...beds].filter(b=>keep(b)&&(!q||[b.bed,wordOf(b),b.say,PV[b.main].name,b.age==null?"":personOf(b)].join(" ").toLowerCase().includes(q)));
  $("#toolList").innerHTML=hit.map(b=>`<li><button type="button" data-bed="${safe(b.bed)}"><b>${safe(b.bed)}</b><span class="pst">${markOf(b)}</span><span>${safe(b.say)}</span></button></li>`).join("")||"<li>Nobody matches. Try another word or choose Everyone.</li>";
  $$("#toolList button").forEach(e=>e.onclick=()=>{ $("#tools").close(); pickBed(e.dataset.bed); });
  const names=beds.map(b=>b.bed).sort(); for(const [id,i] of [["#cmpA",0],["#cmpB",1]]){ const e=$(id), was=e.value, h=names.map(x=>`<option>${safe(x)}</option>`).join(""); if(e.dataset.h!==h){ e.dataset.h=h; e.innerHTML=h; e.value=names.includes(was)?was:(R.centre[i]||names.filter(x=>!R.centre.includes(x))[i]||names[i]); } }
  compare(beds.find(b=>b.bed===$("#cmpA").value),beds.find(b=>b.bed===$("#cmpB").value));
  const ev=eventsOf(j).reverse(), say={ALERT:"Prodrome raised an ALERT.",NEWS2:"NEWS2 said to check. Prodrome had no ALERT."};
  $("#events").innerHTML=ev.map(e=>`<li><button type="button" data-t="${e.t}">${hourText(+e.t.toFixed(1))}</button><b>${safe(e.bed)}</b><span>${safe(say[e.kind]||e.text)}</span></li>`).join("")||`<li>${isSim()?"No ALERT so far.":"Nothing so far."}</li>`;
  $$("#events button").forEach(e=>e.onclick=()=>{ runPlay(false); askHour(Math.ceil(+e.dataset.t)); });
}
function compare(a, b){
  const box=$("#cmp"); if(!a||!b||a===b){ box.innerHTML=`<p class="hint">Choose two different patients.</p>`; return; }
  const txt=(p,k)=>p.now[k]==null?"none":shown(k,p.now[k]), T=R.cur.hour;
  box.innerHTML=`<div class="cl h"><span>Last 12 hours: ${safe(a.bed)} solid, ${safe(b.bed)} dashed</span><b>${safe(a.bed)}</b><b>${safe(b.bed)}</b></div>`+R.keys.map(k=>`<div class="cl"><span><span style="color:var(--c-${k},${PV[k].c})">${PV[k].name}</span><canvas data-k="${k}" role="img" aria-label="${PV[k].name}: ${safe(a.bed)} ${txt(a,k)}, ${safe(b.bed)} ${txt(b,k)}"></canvas></span><b>${txt(a,k)}</b><b>${txt(b,k)}</b></div>`).join("")+
    (isSim()&&a.score==null&&b.score==null?"":`<div class="cl"><span>NEWS2 score</span><b>${a.score??"none"}</b><b>${b.score??"none"}</b></div>`)+(a.risk==null&&b.risk==null?"":`<div class="cl"><span>Prodrome risk</span>${[a,b].map(p=>`<b>${p.risk==null?"none":(100*p.risk).toFixed(1)+"%"}</b>`).join("")}</div>`);
  for(const cv of box.querySelectorAll("canvas")){ const k=cv.dataset.k, w=cv.clientWidth, h=54, d=Math.min(2,devicePixelRatio||1), g=cv.getContext("2d"); cv.width=w*d; cv.height=h*d; g.scale(d,d); const t0=T-12, all=[a,b].flatMap(p=>p.t.map((t,i)=>t>=t0?p.f[k][i]:null)).filter(v=>v!=null), lo=Math.min(...all,PV[k].lo+(PV[k].hi-PV[k].lo)*.3), hi=Math.max(...all,PV[k].lo+(PV[k].hi-PV[k].lo)*.6);
    [a,b].forEach((p,i)=>{ g.setLineDash(i?[6,5]:[]); g.strokeStyle=g.fillStyle=PV[k].c; g.lineWidth=2.5; for(const part of pieces(p.t,p.f[k])){ const q=part.filter(([t])=>t>=t0); if(!q.length) continue; g.beginPath(); q.forEach(([t,v],m)=>g[m?"lineTo":"moveTo"]((t-t0)/12*(w-8)+4,h-5-(v-lo)/(hi-lo||1)*(h-10))); g.stroke(); if(q.length===1){ g.beginPath(); g.arc((q[0][0]-t0)/12*(w-8)+4,h-5-(q[0][1]-lo)/(hi-lo||1)*(h-10),2.5,0,7); g.fill(); } } }); }
}
window.toolsPaint=toolsPaint;
$("#toolsBtn").onclick=()=>{ $("#tools").showModal(); toolsPaint(); }; $("#toolsX").onclick=()=>$("#tools").close(); $("#tools").onclick=e=>{ if(e.target.id==="tools"&&e.clientX<innerWidth-$("#tools").offsetWidth) e.target.close(); };
$("#toolQ").oninput=$("#toolF").onchange=$("#cmpA").onchange=$("#cmpB").onchange=toolsPaint;
