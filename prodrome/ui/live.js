/* What the Ward and the Research pages share: search (Ctrl+K), and tables that sort.
   Nothing here reads or changes a patient's numbers. */
"use strict";
(()=>{
  const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)], lab=document.body.classList.contains("lab");
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]);

  /* ---------------- research tables sort when a heading is chosen. "No reading" always goes last */
  if(lab){
    const value=td=>{ const t=(td?.querySelector("b,.tag")||td)?.childNodes[0]?.textContent?.trim()||td?.textContent.trim()||"", n=t.replace(/,/g,"").match(/^[-+]?\d+(\.\d+)?/); return !t||/^(no|not) /.test(t)?null:n?+n[0]:t.toLowerCase(); };
    const sort=th=>{ const tb=th.closest("table").tBodies[0], i=th.cellIndex, up=th.getAttribute("aria-sort")!=="ascending"; $$("th",th.parentNode).forEach(x=>x.removeAttribute("aria-sort")); th.setAttribute("aria-sort",up?"ascending":"descending");
      [...tb.rows].map(r=>[value(r.cells[i]),r]).sort(([a],[b])=>a==null||b==null?(a==null)-(b==null):(typeof a==="number"&&typeof b==="number"?a-b:String(a).localeCompare(String(b)))*(up?1:-1)).forEach(([,r])=>tb.append(r)); };
    const ready=()=>$$("main table:not([data-s])").forEach(t=>{ t.dataset.s=1; if(!t.tBodies[0]||t.tBodies[0].rows.length<3||$("td[colspan],td[rowspan]",t)) return; $$("thead th",t).forEach(h=>{ if(h.textContent.trim()&&h.textContent!=="Compare"){ h.tabIndex=0; h.classList.add("sorts"); h.title="Sort by "+h.textContent.toLowerCase(); } }); });
    new MutationObserver(ready).observe($("#main"),{childList:true,subtree:true});
    addEventListener("click",e=>{ const h=e.target.closest?.("th.sorts"); if(h) sort(h); }); addEventListener("keydown",e=>{ if(e.key==="Enter"&&e.target.matches?.("th.sorts")) sort(e.target); });
  }

  /* ---------------- search: every page, bed and common action, from both sites */
  const go=u=>()=>{ const [path,hash]=u.split("#"); if(path===location.pathname){ if(location.hash==="#"+hash) return; location.hash=hash; } else location.href=u; };
  const APP=[["Ward","ward","beds patients home"],["Patient","patient","monitor chart vitals"],["Alert history","alerts","log events"],["Why this answer","why","explain reason"],["Care checklist","care","sepsis bundle lactate antibiotics"],["Score calculator","scores","news2 qsofa sirs"],["Evidence","evidence","results tests"],["Limits","limits","caveats"],["Settings","settings","theme text size sound contrast"]];
  const LABS=[["User guide","guide","help how to use start manual instructions"],["What sepsis is","sepsis","infection signs why matters"],["What it does well","strengths","best results proof pros"],["NEWS2 and the SI","news2","define what is news2 compare contrast difference same calculator"],["SI against the hospital score","versus","news2 compare calls alarms"],["What it reads","inputs","blood tests vital signs readings lactate"],["How it got better","versions","history version 1 3 4 progress"],["The final test","final","locked 14933 final result once"],["How sure are we?","proof","honest limits claims evidence range confidence trust"],["At a new hospital","hospitals","outside transfer external eicu swap set up generalise"],["Works for different people","people","fair age sex women men"],["Research: start here","home","menu overview trust"],["Watch the SI think","ai","how it works votes model run ai"],["Spot the sepsis","spot","game guess quiz"],["Real-patient results","real","roc precision recall calibration fairness age sex"],["Command Center","command","ward beds timeline"],["Inside the SI engine","engine","model networks"],["Research Laboratory","lab","experiment compare train"],["Fairness and Equity","fairness","skin tone age bias"],["Simulation Studio","sim","simulate patient"],["Explainability","explain","why reason"],["Model Monitoring","drift","shift"],["Dataset Explorer","data","records"],["Hardware and Edge SI","hardware","jetson sensors"],["SI Innovation Center","innovation","idea"],["Developer Tools","tools","api"],["Safety and Governance","safety","risk rules accounts"],["Publication Center","publish","notebook paper model card"],["Roadmap","roadmap","not built yet missing"]];
  function items(){ const out=[]; 
    if(!lab) $$("#beds .bt .open").forEach(b=>out.push([b.textContent.trim(),"Bed",()=>b.click(),"patient bed "+(b.closest(".bt").querySelector(".pst")?.textContent||"")]));
    APP.forEach(([n,h,k])=>out.push([n,"Ward app",go("/app#"+h),k])); LABS.forEach(([n,h,k])=>out.push([n,"Research",go("/lab#"+h),k]));
    if(!lab&&$("#replay")&&!$("#replay").hidden) out.push([$("#go").classList.contains("on")?"Pause the ward":"Play the ward","Action",()=>$("#go").click(),"start stop time replay"]);
    if(!lab) out.push(["Help","Action",()=>$("#helpBtn").click(),"how to use keys shortcuts"]);
    out.push(["Watch the film","Home page",()=>{ location.href="/"; },"intro story website trailer"]); return out; }
  const box=document.createElement("dialog"); box.id="find"; box.setAttribute("aria-label","Search Prodrome");
  box.innerHTML=`<input id="findQ" type="text" role="combobox" aria-expanded="true" aria-controls="findL" aria-autocomplete="list" aria-label="Search pages, beds and actions" placeholder="Search pages, beds and actions" autocomplete="off" spellcheck="false"><ul id="findL" role="listbox" aria-label="Results"></ul><p class="hint"><kbd>↑</kbd> <kbd>↓</kbd> to choose, <kbd>Enter</kbd> to open, <kbd>Esc</kbd> to close</p>`; document.body.append(box);
  const q=$("#findQ"), ul=$("#findL"); let all=[], hits=[], on=0;
  const score=([n,,,k],s)=>{ const a=n.toLowerCase(), i=a.indexOf(s); if(i===0) return 0; if(i>0) return a[i-1]===" "?1:3; return (k||"").toLowerCase().split(" ").some(w=>w.startsWith(s))?2:s.split(" ").every(w=>(a+" "+k).toLowerCase().includes(w))?4:9; };
  const paint=()=>{ ul.innerHTML=hits.length?hits.map((h,i)=>`<li role="option" id="find${i}" data-i="${i}" aria-selected="${i===on}"><span>${esc(h[0])}</span><small>${h[1]}</small></li>`).join(""):`<li class="nil">Nothing matches.</li>`; if(hits.length) q.setAttribute("aria-activedescendant","find"+on); else q.removeAttribute("aria-activedescendant"); $("#find"+on)?.scrollIntoView({block:"nearest"}); };
  const seek=()=>{ const s=q.value.trim().toLowerCase(); on=0; hits=s?all.map(h=>[score(h,s),h]).filter(x=>x[0]<9).sort((a,b)=>a[0]-b[0]).map(x=>x[1]):all; paint(); };
  const run=i=>{ const h=hits[i]; if(!h) return; box.close(); setTimeout(h[2],0); };
  const show=()=>{ if($("dialog[open]")) return; all=items(); q.value=""; seek(); box.showModal(); q.focus(); };
  q.oninput=seek; box.onkeydown=e=>{ if(e.key==="ArrowDown"||e.key==="ArrowUp"){ e.preventDefault(); if(hits.length){ on=(on+(e.key==="ArrowDown"?1:-1)+hits.length)%hits.length; paint(); } } else if(e.key==="Enter"){ e.preventDefault(); run(on); } };
  ul.onclick=e=>{ const li=e.target.closest("li[data-i]"); if(li) run(+li.dataset.i); }; ul.onpointermove=e=>{ const li=e.target.closest("li[data-i]"); if(li&&+li.dataset.i!==on){ $("#find"+on)?.setAttribute("aria-selected","false"); on=+li.dataset.i; li.setAttribute("aria-selected","true"); q.setAttribute("aria-activedescendant",li.id); } }; box.onclick=e=>{ if(e.target===box) box.close(); };
  $("#findBtn").onclick=show; addEventListener("keydown",e=>{ if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==="k"){ e.preventDefault(); e.stopPropagation(); box.open?box.close():show(); } },true);
})();
// A browser may skip the page-change effect. That is fine, so it isn't reported as an error.
for(const e of ["pagereveal","pageswap"]) addEventListener(e,v=>{ const t=v.viewTransition; if(t) for(const p of [t.ready,t.finished,t.updateCallbackDone]) p?.catch?.(()=>{}); });
