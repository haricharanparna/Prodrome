/* Ask the SI: a red blood cell in the corner of every page that opens a chat. The question goes to our own small model on this computer (prodrome/helper.py) and is not saved. */
"use strict";
(function(){
  const el=(t,c,x)=>{ const e=document.createElement(t); if(c) e.className=c; if(x!=null) e.textContent=x; return e; };
  const btn=(c,x,f)=>{ const b=el("button",c,x); b.type="button"; b.onclick=f; return b; };
  const hourNow=()=>{ try{ if(typeof R!=="undefined"&&R&&R.hour) return Math.round(R.hour); }catch{} try{ if(typeof CARRY!=="undefined"&&CARRY.hour) return CARRY.hour; }catch{} return 30; };
  const send=async q=>{ const r=await fetch("/api/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({q,hour:hourNow()})}), d=await r.json(); if(!r.ok) throw new Error(d.error||"The helper didn't answer."); return d; };
  window.ASKSI={send,hourNow};
  const still=()=>document.documentElement.dataset.motion==="reduce"||matchMedia("(prefers-reduced-motion:reduce)").matches, small=()=>innerWidth<=640;
  let ids=0;
  /* A red blood cell: a round disc that is thinner, so darker, in the middle */
  const cell=()=>{ const i="rbc"+ids++; return `<svg class="rbc" viewBox="0 0 64 64" aria-hidden="true"><defs><radialGradient id="${i}a" cx=".38" cy=".3" r=".8"><stop offset="0" stop-color="#f0626a"/><stop offset=".55" stop-color="#c81e2a"/><stop offset="1" stop-color="#7d0c15"/></radialGradient><radialGradient id="${i}b" cx=".56" cy=".62" r=".6"><stop offset="0" stop-color="#b81c27"/><stop offset=".7" stop-color="#8f101a"/><stop offset="1" stop-color="#8f101a" stop-opacity="0"/></radialGradient></defs><circle cx="32" cy="32" r="30" fill="url(#${i}a)"/><ellipse cx="32" cy="33" rx="19" ry="18" fill="url(#${i}b)"/><path d="M13 22C17 13 26 8 35 9" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="3.5" stroke-linecap="round"/></svg>`; };
  const icon=d=>`<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;

  const GROUPS=[["This hour",["Who needs help right now?"]],["The SI",["How does the SI work?","Where does the app use SI?","When does it raise an ALERT?","Does it explain its answers?"]],["Results",["Is it better than other scores?","How accurate is it?","How often does it miss sepsis?","What are its limits?"]],["Sepsis",["What is sepsis?","What are the early signs of sepsis?","Why does finding sepsis early matter?"]],["Us",["Who made this?","Why did you choose sepsis?","Is it low cost?","What hardware does it use?"]]];
  const PAGES={"/app":"the Ward","/si":"the SI page","/lab":"Research","/about":"About us","/check":"the Sepsis check"};

  const cellBtn=btn("","",()=>isOpen()?shut():open()); cellBtn.id="askBtn"; cellBtn.setAttribute("aria-label","Ask the SI"); cellBtn.setAttribute("aria-expanded","false"); cellBtn.setAttribute("aria-controls","ask");
  cellBtn.innerHTML=`<span class="askTag">Ask the SI</span><span class="askCell">${cell()}<b>Ask</b>${icon("M6 6l12 12M18 6L6 18")}</span>`;
  setTimeout(()=>cellBtn.classList.add("quiet"),location.pathname==="/app"?3000:7000);
  const box=el("section"); box.id="ask"; box.hidden=true; box.setAttribute("role","dialog"); box.setAttribute("aria-labelledby","askT");
  box.innerHTML=`<div class="askH">${cell()}<div><h2 id="askT">Ask the SI</h2><p>Our own trained model</p></div><button type="button" class="askNew">Start over</button><button type="button" class="askX" aria-label="Close">${icon("M6 6l12 12M18 6L6 18")}</button></div>
    <div class="askL" id="askL" role="log" aria-live="polite" tabindex="0" aria-label="Questions and answers"></div>
    <div class="askS" id="askS" hidden></div>
    <form class="askF"><input id="askQ" type="text" maxlength="300" autocomplete="off" aria-label="Your question" placeholder="Type a question"><button type="submit" aria-label="Ask">${icon("M12 19V5m-6 6 6-6 6 6")}</button></form>
    <p class="askN">Not medical advice. <a href="/si#helper">How this helper works</a></p>`;
  document.body.append(box,cellBtn);
  const log=box.querySelector(".askL"), inp=box.querySelector("#askQ"), sug=box.querySelector("#askS"), again=box.querySelector(".askNew"), isOpen=()=>!box.hidden;
  let busy=false, turn=0, asked=[], back=0, known=null;

  const chips=l=>{ const c=el("div","askC"); for(const q of l) c.append(btn("",q,()=>go(q))); return c; };
  const said=()=>{ const a=el("div","askSi"); a.innerHTML=cell(); const b=el("div"); a.append(b); log.append(a); return b; };
  function hello(){ log.replaceChildren(); asked=[]; again.hidden=true; const b=said(); b.append(el("p","","Hi! What would you like to know?"));
    const tabs=el("div","askG"), out=el("div","askO"); tabs.setAttribute("role","group"); tabs.setAttribute("aria-label","Topics");
    const pick=i=>{ [...tabs.children].forEach((t,j)=>t.setAttribute("aria-pressed",i===j)); out.replaceChildren(chips(GROUPS[i][1]));
      if(!i){ const r=el("div","askBeds"); r.append(el("span","","Or pick a bed")); for(let n=1;n<7;n++){ const c=btn("",null,()=>go(`How is Bed ${n} doing?`)); c.innerHTML=`${cell()}<b>${n}</b>`; c.setAttribute("aria-label",`How is Bed ${n} doing?`); r.append(c); } out.append(r); } };
    GROUPS.forEach(([n],i)=>tabs.append(btn("",n,()=>pick(i)))); b.append(tabs,out); pick(0); }

  const here=p=>{ const [a,h]=p.split("#"); return location.pathname===a&&(location.hash.slice(1)||(a==="/app"?"ward":""))===(h||"ward"); };
  /* The five networks as five cells. Click them to see what each question was taken for. */
  function votes(d){ const w=el("div","askV"), b=btn("askVb",null,()=>{ const on=more.hidden; more.hidden=!on; b.setAttribute("aria-expanded",on); if(on) more.scrollIntoView({block:"nearest",behavior:still()?"auto":"smooth"}); }), more=el("div","askB"); b.setAttribute("aria-expanded","false");
    b.innerHTML=`<span class="five" aria-hidden="true">${[0,1,2,3,4].map(i=>`<i class="${i<d.agree&&d.sure&&!d.checked?"on":""}"></i>`).join("")}</span><span>${d.checked?"Matched by key words, because the networks weren't sure":d.sure?`${d.agree} of 5 networks agree`:"The networks weren't sure"}</span><u>See the votes</u>`; more.hidden=true;
    for(const g of d.guesses.slice(0,3)){ const r=el("div"), i=el("i"), s=el("s"); s.style.width=(100*g.p).toFixed(1)+"%"; i.append(s); r.append(el("span","",g.q),i,el("b","",Math.round(100*g.p)+"%")); more.append(r); }
    w.append(b,more); return w; }

  async function go(q){ q=q.trim(); if(!q||busy) return; const me=++turn; busy=true; again.hidden=false; asked.push(q); back=asked.length; suggest([]); log.querySelectorAll(".askNext").forEach(x=>x.remove());
    const mine=el("p","askMe",q); log.append(mine); const b=said(); b.innerHTML=`<p class="askW"><span class="sr">Thinking</span><i></i><i></i><i></i></p>`; log.scrollTop=log.scrollHeight;
    try{ const [d]=await Promise.all([send(q),new Promise(r=>setTimeout(r,still()?0:350))]); if(me!==turn) return; b.replaceChildren(el("p",d.sure?"":"unsure",d.answer));
      const bed=d.topic==="How is Bed 5 doing?"&&q.match(/\b(?:bed|patient)\s*([1-6])\b/i); if(bed&&typeof openPast==="function"){ const c=btn("askGo",`Open Bed ${bed[1]}'s chart`,()=>{ if(small()) shut(); openPast("Bed "+bed[1]); }); c.insertAdjacentHTML("beforeend",icon("M5 12h14m-6-6 6 6-6 6")); b.append(c); }
      else if(d.page&&!here(d.page)){ const l=el("a","askGo",`Open ${PAGES[d.page.split("#")[0]]||"the page"}`); l.href=d.page; l.insertAdjacentHTML("beforeend",icon("M5 12h14m-6-6 6 6-6 6")); l.onclick=()=>{ if(small()) shut(); }; b.append(l); }
      if(d.guesses.length) b.append(votes(d));
      if(d.more?.length){ const n=el("div",d.sure?"askNext":""); n.append(el("span","askM",d.sure?"Ask next":"Did you mean"),chips(d.more)); b.append(n); }
    }catch(e){ if(me!==turn) return; b.replaceChildren(el("p","","The helper couldn't answer. "+(e.message==="Failed to fetch"?"Is Prodrome still running?":e.message)),chips([q])); }
    busy=false; log.scrollTo({top:mine.offsetTop-log.offsetTop-12,behavior:still()?"auto":"smooth"}); }

  /* Questions it knows that match what is being typed */
  const suggest=l=>{ sug.hidden=!l.length; sug.replaceChildren(...l.map(q=>btn("",q,()=>{ inp.value=""; go(q); inp.focus(); }))); };
  inp.oninput=()=>{ const w=inp.value.toLowerCase().match(/[a-z0-9]{2,}/g); suggest(w&&known?known.filter(q=>{ const t=q.toLowerCase().split(/[^a-z0-9]+/); return w.every(x=>t.some(y=>y.startsWith(x))); }).slice(0,3):[]); };
  inp.onkeydown=e=>{ if(e.key==="ArrowUp"&&asked.length&&(!inp.value||inp.value===asked[back])){ e.preventDefault(); back=Math.max(0,back-1); inp.value=asked[back]; } };
  box.querySelector("form").onsubmit=e=>{ e.preventDefault(); const q=inp.value; if(busy) return; inp.value=""; go(q); };
  box.querySelector(".askX").onclick=()=>shut(); again.onclick=()=>{ turn++; busy=false; hello(); inp.focus(); };
  box.addEventListener("keydown",e=>{ if(e.ctrlKey||e.metaKey) return; e.stopPropagation(); if(e.key==="Escape") shut(); });      // the page's own shortcuts stay off while you type

  const others=on=>{ for(const x of document.body.children) if(x!==box&&x.tagName!=="SCRIPT"){ if(on&&!x.inert){ x.inert=true; x.dataset.askInert=""; } else if(!on&&"askInert" in x.dataset){ x.inert=false; delete x.dataset.askInert; } } };
  /* Small cells drift out when the big one is clicked */
  const burst=()=>{ if(still()) return; const s=cellBtn.querySelector(".askCell"); for(let i=0;i<8;i++){ const c=el("span","askBit"), a=Math.PI*(.95+i*.09), r=60+Math.random()*70; c.innerHTML=cell(); c.style.setProperty("--x",Math.cos(a)*r+"px"); c.style.setProperty("--y",Math.sin(a)*r+"px"); c.style.setProperty("--s",(.5+Math.random()*.6).toFixed(2)); c.onanimationend=()=>c.remove(); s.append(c); } };
  function open(){ if(isOpen()||document.querySelector("dialog[open]")) return; burst(); if(!log.children.length) hello(); box.hidden=false; document.body.classList.add("asking"); cellBtn.setAttribute("aria-expanded","true"); cellBtn.setAttribute("aria-label","Close Ask the SI"); if(small()) others(true); else inp.focus({preventScroll:true});
    if(!known) fetch("/api/helper").then(r=>r.json()).then(d=>{ known=d.questions||[]; }).catch(()=>{}); }
  function shut(){ if(!isOpen()) return; box.hidden=true; others(false); document.body.classList.remove("asking"); cellBtn.setAttribute("aria-expanded","false"); cellBtn.setAttribute("aria-label","Ask the SI"); cellBtn.focus({preventScroll:true}); }
  ASKSI.open=q=>{ open(); if(q) go(q); };
  addEventListener("resize",()=>{ if(isOpen()) others(small()); });

  /* The cell leans toward the pointer */
  const face=cellBtn.querySelector(".askCell"); let wait=0;
  addEventListener("pointermove",e=>{ if(wait||still()||e.pointerType==="touch") return; wait=requestAnimationFrame(()=>{ wait=0; const r=face.getBoundingClientRect(), x=e.clientX-r.x-r.width/2, y=e.clientY-r.y-r.height/2, far=Math.hypot(x,y), k=Math.max(0,1-far/420); face.style.setProperty("--ry",(x/(far||1)*28*k).toFixed(1)+"deg"); face.style.setProperty("--rx",(-y/(far||1)*28*k).toFixed(1)+"deg"); }); },{passive:true});
  /* Sit above a bar that is fixed to the bottom of the page */
  const bars=[...document.querySelectorAll("#replay,#demobar,.player")], lift=()=>document.documentElement.style.setProperty("--asklift",Math.max(0,...bars.map(b=>b.offsetHeight&&getComputedStyle(b).position==="fixed"?b.offsetHeight:0))+"px"), ro=new ResizeObserver(lift); bars.forEach(b=>ro.observe(b)); lift();
})();
