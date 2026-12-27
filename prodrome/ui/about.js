/* About us: walk up to a portrait, read the card beside it, or turn the lights off and look around with a flashlight.
   The words and photos come from ui/team (see team.json). A line that isn't written yet says so; nothing about a person is made up. */
"use strict";
(()=>{
  const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]);
  try{ const s=JSON.parse(localStorage.getItem("prodrome-settings"))||{}, r=document.documentElement; if(s.theme==="auto") delete r.dataset.theme; else if(s.theme) r.dataset.theme=s.theme; FX.fit(s.zoom); if(s.contrast) r.dataset.contrast="high"; if(s.cb) r.dataset.cb="on"; if(s.motion) r.dataset.motion="reduce"; if(s.font) r.dataset.font="readable"; }catch{}
  const TABS=[["about","About me"],["built","What I made"],["why","Why sepsis"],["fun","Fun fact"]];
  const G=$("#gallery"), room=$("#room"), card=$("#card"), lamps=$("#lamps"), how=$("#how"); let T=[], at=-1, tab="about";
  const touch=matchMedia("(hover:none)").matches;
  // Until there is a photo, the frame shows a drawing of what the person works on.
  const MARK={hari:'<rect x="10" y="24" width="60" height="50" rx="5"/><path d="M10 36h60M17 30h.1M23 30h.1"/><path class="beat" d="M16 57h13l4-7 6 15 7-25 5 17h13"/>',
    aajay:'<path d="M14 20v58h54"/><path d="M26 78V58M40 78V46M54 78V34"/><path class="beat" d="M20 52l14-12 12 5 20-22"/>',
    arnav:'<rect x="20" y="29" width="40" height="42" rx="4"/><path d="M29 29V17M40 29V17M51 29V17M29 83V71M40 83V71M51 83V71M20 39H8M20 50H8M20 61H8M72 39H60M72 50H60M72 61H60"/><path class="beat" d="M25 51h7l3-6 5 12 5-18 3 12h7"/>',
    any:'<path class="beat" d="M4 52h24l4-7 6 15 7-27 6 19h25"/>'};
  const face=p=>p.photo?`<img src="${esc(p.photo)}" alt="Photo of ${esc(p.name)}">`:`<svg class="mark" viewBox="0 0 80 100" aria-hidden="true">${MARK[p.id]||MARK.any}</svg>`;
  const first=p=>p.name.split(" ")[0];
  const tell=()=>{ how.textContent=at>=0?"Press Step back, or the Esc key, to see the whole room.":G.classList.contains("out")?(touch?"Drag your finger to point the flashlight.":"Move the pointer to shine the flashlight."):(touch?"Press a picture to walk up to it.":"Move the pointer to look around. Press a picture to walk up to it."); };
  function build(){
    room.innerHTML=`<div class="awall"></div><div class="afloor"></div><p class="atitle" aria-hidden="true">FutureMinds SI</p><div class="hang${T.length>2?" many":""}">${T.map((p,i)=>`<button type="button" class="frame" data-i="${i}" aria-label="Meet ${esc(p.name)}"><span class="pic">${face(p)}</span><span class="plate">${esc(p.name)}</span></button>`).join("")}</div>
    <div class="rope" aria-hidden="true"><svg viewBox="0 0 100 40" preserveAspectRatio="none"><path d="M0 3${T.map((p,i)=>`Q${(i+.5)*100/T.length} 56 ${(i+1)*100/T.length} 3`).join("")}"/></svg>${[0,...T.map((p,i)=>(i+1)*100/T.length)].map(x=>`<i style="left:${x}%"></i>`).join("")}</div>`;
    $$(".frame").forEach(f=>{ f.onclick=()=>{ location.hash=T[+f.dataset.i].id; }; f.onpointermove=e=>{ if(FX.still()||touch) return; const r=f.getBoundingClientRect(); f.style.setProperty("--fy",((e.clientX-r.left)/r.width-.5)*14+"deg"); f.style.setProperty("--fx",(.5-(e.clientY-r.top)/r.height)*10+"deg"); }; });
  }
  function camera(){                                          // where the visitor stands
    const s=room.style; if(at<0){ s.setProperty("--x","0px"); s.setProperty("--y","0px"); s.setProperty("--z","0px"); return; }
    const f=$$(".frame")[at], h=f.offsetParent, small=innerWidth<=760, mid=h.offsetLeft+f.offsetLeft+f.offsetWidth/2, up=h.offsetTop+f.offsetTop+f.offsetHeight/2, W=G.clientWidth, H=small?330:G.clientHeight;
    const want=small?W/2:(W-card.offsetWidth)/2, z=small?330:260, k=1200/(1200-z-26), eyeY=G.clientHeight*.42;     // things closer than the wall look k times bigger, measured from the eye point
    s.setProperty("--z",z+"px"); s.setProperty("--x",((want-W/2)/k-(mid-W/2))+"px"); s.setProperty("--y",((H/2+6-eyeY)/k-(up-eyeY))+"px"); s.setProperty("--ry","0deg"); s.setProperty("--rx","0deg");
  }
  function paint(focus){
    const p=T[at]; G.classList.toggle("near",at>=0); card.hidden=at<0; $$(".frame").forEach((f,i)=>{ f.tabIndex=at<0||i===at?0:-1; }); tell();
    if(at<0){ camera(); return; }
    const next=T[(at+1)%T.length], words=p[tab];
    card.innerHTML=`<p class="no">Portrait ${at+1} of ${T.length}</p><h2 tabindex="-1">${esc(p.name)}</h2><p class="role">${esc(p.role||"FutureMinds SI")}</p>
      <div class="ctabs" role="tablist" aria-label="About ${esc(p.name)}">${TABS.map(([k,n])=>`<button type="button" role="tab" id="t-${k}" aria-controls="cText" data-k="${k}" aria-selected="${k===tab}" tabindex="${k===tab?0:-1}">${n}</button>`).join("")}</div>
      <div class="ctext${words?"":" soon"}" id="cText" role="tabpanel" aria-labelledby="t-${tab}">${words?esc(words):`${esc(first(p))} is still writing this. Coming soon.`}</div>
      <div class="cgo"><button type="button" class="b" id="cBack">Step back</button>${T.length>1?`<button type="button" class="b primary" id="cNext">Meet ${esc(first(next))}</button>`:""}</div>`;
    $$("[data-k]",card).forEach(b=>b.onclick=()=>{ tab=b.dataset.k; paint(); $("#t-"+tab).focus(); });
    $(".ctabs",card).onkeydown=e=>{ const d={ArrowRight:1,ArrowLeft:-1}[e.key]; if(!d) return; e.preventDefault(); const i=TABS.findIndex(([k])=>k===tab); tab=TABS[(i+d+TABS.length)%TABS.length][0]; paint(); $("#t-"+tab).focus(); };
    $("#cBack").onclick=()=>{ location.hash=""; }; if($("#cNext")) $("#cNext").onclick=()=>{ location.hash=next.id; };
    camera(); if(focus) $("h2",card).focus({preventScroll:true});
  }
  function route(focus){ const was=at, i=T.findIndex(p=>"#"+p.id===location.hash); if(i!==at) tab="about"; at=i; paint(focus); if(i<0&&was>=0) $$(".frame")[was]?.focus({preventScroll:true}); document.title=(i<0?"About us":T[i].name)+" | Prodrome"; }
  G.addEventListener("pointermove",e=>{ const r=G.getBoundingClientRect(), x=(e.clientX-r.left)/r.width, y=(e.clientY-r.top)/r.height; G.style.setProperty("--tx",x*100+"%"); G.style.setProperty("--ty",y*100+"%"); if(at<0&&!FX.still()&&!touch){ room.style.setProperty("--ry",(.5-x)*9+"deg"); room.style.setProperty("--rx",(y-.5)*3+"deg"); } });
  G.addEventListener("pointerleave",()=>{ room.style.setProperty("--ry","0deg"); room.style.setProperty("--rx","0deg"); });
  lamps.onclick=()=>{ const on=lamps.getAttribute("aria-checked")!=="true"; lamps.setAttribute("aria-checked",on); $("span",lamps).textContent=on?"Lights on":"Lights off"; G.classList.toggle("out",!on); G.style.touchAction=on?"":"none"; tell(); };
  addEventListener("keydown",e=>{ if(e.key==="Escape"&&at>=0&&!$("dialog[open]")){ location.hash=""; } });
  addEventListener("hashchange",()=>route(true)); new ResizeObserver(()=>{ if(T.length) camera(); }).observe(G);
  fetch("/api/team").then(async r=>{ const d=await r.json(); if(!r.ok) throw Error(d.error); T=d.people; build(); route(false); }).catch(e=>{ room.innerHTML=`<p class="err" role="alert" style="padding:24px">${esc(e.message||"The team couldn't be loaded.")}</p>`; });
})();
