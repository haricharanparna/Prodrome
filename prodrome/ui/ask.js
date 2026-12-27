/* Ask the SI: a drawer on every page. The question goes to our own small model on this computer (prodrome/helper.py) and is not saved. */
"use strict";
(function(){
  const el=(t,c,x)=>{ const e=document.createElement(t); if(c) e.className=c; if(x!=null) e.textContent=x; return e; };
  const hourNow=()=>{ try{ if(typeof R!=="undefined"&&R&&R.hour) return Math.round(R.hour); }catch{} try{ if(typeof CARRY!=="undefined"&&CARRY.hour) return CARRY.hour; }catch{} return 30; };
  const send=async q=>{ const r=await fetch("/api/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({q,hour:hourNow()})}), d=await r.json(); if(!r.ok) throw new Error(d.error||"The helper didn't answer."); return d; };
  window.ASKSI={send,hourNow};
  const box=el("dialog"); box.id="ask"; box.setAttribute("aria-labelledby","askT");
  box.innerHTML=`<div class="askH"><h2 id="askT">Ask the SI</h2><button type="button" class="askX" aria-label="Close">Close</button></div><div class="askL" id="askL" role="log" aria-live="polite" tabindex="0" aria-label="Questions and answers"></div><form class="askF"><input id="askQ" type="text" maxlength="300" autocomplete="off" aria-label="Your question" placeholder="Ask about Prodrome or a bed"><button type="submit" class="b primary">Ask</button></form><p class="askN">A small model we trained ourselves. It runs on this computer. <a href="/si#helper">See how it works</a></p>`;
  document.body.append(box);
  const log=box.querySelector(".askL"), inp=box.querySelector("#askQ"), chips=l=>{ const c=el("div","askC"); for(const q of l){ const b=el("button","b small",q); b.type="button"; b.onclick=()=>go(q); c.append(b); } return c; };
  const down=()=>{ log.scrollTop=log.scrollHeight; };
  let busy=false;
  async function go(q){ q=q.trim(); if(!q||busy) return; busy=true; log.append(el("p","askMe",q)); const a=el("div","askSi"); a.append(el("p","hint","Thinking…")); log.append(a); down();
    try{ const d=await send(q); a.replaceChildren(); a.append(el("p","",d.answer));
      if(d.page){ const l=el("a","","See more"); l.href=d.page; l.onclick=()=>box.close(); a.append(l); }
      a.append(el("small","",d.sure?`${d.agree} of 5 networks agree`:"Not sure enough to answer")); if(d.more?.length){ a.append(el("span","askM",d.sure?"You could also ask":"Did you mean")); a.append(chips(d.more)); }
    }catch(e){ a.replaceChildren(el("p","","The helper couldn't answer. "+(e.message==="Failed to fetch"?"Is Prodrome still running?":e.message))); } busy=false; down(); }
  box.querySelector("form").onsubmit=e=>{ e.preventDefault(); const q=inp.value; inp.value=""; go(q); };
  box.querySelector(".askX").onclick=()=>box.close(); box.addEventListener("click",e=>{ if(e.target===box) box.close(); });
  const open=()=>{ if(document.querySelector("dialog[open]")) return; if(!log.children.length){ const a=el("div","askSi"); a.append(el("p","","Hi. Ask me how Prodrome works, how well it did, or about a bed on the ward.")); a.append(chips(["Who needs help right now?","How is Bed 5 doing?","How does the SI work?","Is it better than other scores?"])); log.append(a); } box.showModal(); inp.focus(); };
  const b=el("button","askB","Ask the SI"); b.type="button"; b.id="askBtn"; b.onclick=open; const f=document.getElementById("findBtn"); if(f) f.before(b);
})();
