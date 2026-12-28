/* Sepsis check: published warning signs (NEWS2 points and the CDC's list) joined by one plain rule. No model is used, and nothing is saved or sent. */
"use strict";
/* rule:start */
const bucketPts=(v,rows)=>{ for(const [top,p] of rows) if(v<=top) return p; };
const NEWS2={ hr:v=>bucketPts(v,[[40,3],[50,1],[90,0],[110,1],[130,2],[1e9,3]]), rr:v=>bucketPts(v,[[8,3],[11,1],[20,0],[24,2],[1e9,3]]), ox:v=>bucketPts(v,[[91,3],[93,2],[95,1],[1e9,0]]),
  tc:v=>bucketPts(v,[[35,3],[36,1],[38,0],[39,1],[1e9,2]]), bp:v=>bucketPts(v,[[90,3],[100,2],[110,1],[219,0],[1e9,3]]) };
const NAMES={hr:"heart rate",rr:"breathing rate",ox:"oxygen",tc:"temperature",bp:"blood pressure"};
/* read: {hr,rr,ox,tc,bp} with only what was measured. say: the signs that are true. */
function sepsisCheck(read,say,infection,adult){
  const pts={}, given=Object.keys(NAMES).filter(k=>read[k]!=null); let total=0;
  if(adult){ for(const k of given) total+=pts[k]=NEWS2[k](k==="tc"?Math.round(read[k]*10)/10:Math.round(read[k])); if(say.confused) total+=3; }
  const high=given.filter(k=>pts[k]===3), lowOx=read.ox!=null&&read.ox<=91, hot=!adult&&read.tc!=null&&(read.tc>=38||read.tc<36), signs=Object.keys(say).filter(k=>say[k]);
  let level="none";
  if(total>0||signs.length||infection||hot) level="low";
  if(total>=3||high.length||hot||signs.length>=(infection?1:2)||say.pain||say.skin) level="soon";
  if(total>=5||say.confused||say.breath||lowOx||(infection&&(signs.length>=2||say.pain||say.skin||high.length))) level="now";
  if(level==="none"&&given.length<3) level="few";
  return {level,total,pts,given,high,signs,missing:Object.keys(NAMES).filter(k=>!given.includes(k))};
}
/* rule:end */
if(typeof document!=="undefined") (()=>{
  const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
  try{ const s=JSON.parse(localStorage.getItem("prodrome-settings"))||{}, r=document.documentElement; if(s.theme==="auto") delete r.dataset.theme; else if(s.theme) r.dataset.theme=s.theme; FX.fit(s.zoom); if(s.contrast) r.dataset.contrast="high"; if(s.cb) r.dataset.cb="on"; if(s.motion) r.dataset.motion="reduce"; if(s.font) r.dataset.font="readable"; }catch{}
  const RANGE={hr:[20,250],rr:[3,80],ox:[50,100],tf:[80,113],bp:[40,300]}, SIGN={confused:"Confused, or hard to wake up",breath:"Short of breath",skin:"Clammy or sweaty skin",pain:"Extreme pain or discomfort",cold:"Fever, shivering, or feeling very cold",pulse:"A weak or very fast pulse"};
  const SAY={ now:["Warning signs found: get medical help now","Call 911 if they are confused, struggling to breathe, or getting worse. Otherwise go to an emergency room now. Say: “I'm worried about sepsis.”"],
    soon:["Some warning signs: talk to a doctor today","Call a doctor or nurse today and tell them these numbers. If they get worse, or you're worried, go to an emergency room."],
    low:["No strong warning signs in what you entered","Keep watching, and check again in a few hours. If they get worse, or you're worried, get medical help."],
    none:["No warning signs in what you entered","This doesn't rule out sepsis. If they feel very sick, or you're worried, get medical help."],
    few:["Not enough to go on","Add at least three measurements. If they feel very sick, or you're worried, get medical help now."] };
  const res=$("#cres"), form=$("#cform"), stale=()=>{ res.hidden=true; };
  const li=a=>`<ul>${a.map(x=>`<li>${x}</li>`).join("")}</ul>`;
  form.oninput=e=>{ stale(); const m=document.getElementById(e.target.id+"E"); if(m){ m.textContent=""; e.target.removeAttribute("aria-invalid"); } };
  form.onreset=()=>{ stale(); $$(".cerr").forEach(x=>x.textContent=""); $$("[aria-invalid]").forEach(x=>x.removeAttribute("aria-invalid")); $("#main").focus(); };
  form.onsubmit=e=>{ e.preventDefault(); const v={}; let bad=null;
    for(const k in RANGE){ const i=document.getElementById(k), [a,b]=RANGE[k], empty=i.value.trim()===""&&!i.validity.badInput, ok=empty||(+i.value>=a&&+i.value<=b&&!i.validity.badInput);
      document.getElementById(k+"E").textContent=ok?"":`Type a number from ${a} to ${b}, or leave it empty.`; if(ok) i.removeAttribute("aria-invalid"); else { i.setAttribute("aria-invalid","true"); bad=bad||i; } if(ok&&!empty) v[k]=+i.value; }
    if(bad){ stale(); bad.focus(); return; }
    const read={hr:v.hr,rr:v.rr,ox:v.ox,tc:v.tf==null?undefined:(v.tf-32)*5/9,bp:v.bp}, say=Object.fromEntries(Object.keys(SIGN).map(k=>[k,document.getElementById(k).checked])), adult=$("[name=age]:checked").value==="16", inf=$("#infect").checked;
    const r=sepsisCheck(read,say,inf,adult), [head,act]=SAY[r.level], unit={hr:" a minute",rr:" a minute",ox:"%",tc:" °F",bp:" mmHg"}, shown=k=>(k==="tc"?v.tf:read[k])+unit[k];
    const cap=s=>s[0].toUpperCase()+s.slice(1), rows=r.given.map(k=>`${cap(NAMES[k])}: ${shown(k)}`+(adult?r.pts[k]?` <b>(${r.pts[k]} point${r.pts[k]>1?"s":""})</b>`:" (0 points)":""));
    res.className="c-"+r.level; res.hidden=false;
    res.innerHTML=`<h2>${head}</h2><p class="do">${act}</p>${r.signs.length||inf?`<h3>What stood out</h3>${li([...(inf?["A possible infection"]:[]),...r.signs.map(k=>SIGN[k])])}`:""}
      ${rows.length?`<h3>What you measured</h3>${li(rows)}`:""}${adult?`<p>NEWS2 score: <b>${r.total}</b>${say.confused?", with 3 points for being confused":""}. Hospitals act urgently at 5 or more.${r.missing.length?` Not measured: ${r.missing.map(k=>NAMES[k]).join(", ")}. The real score could be higher.`:""}</p>`:"<p>NEWS2 isn't made for people under 16, so their numbers aren't scored. A child's normal numbers depend on their age. Ask a doctor or nurse if you aren't sure.</p>"}
      <p class="hint">A webcam reading can be wrong. If a number looks odd, measure it again. This page can't tell you if someone has sepsis.</p>`;
    res.focus({preventScroll:true}); res.scrollIntoView({block:"start"}); };
})();
