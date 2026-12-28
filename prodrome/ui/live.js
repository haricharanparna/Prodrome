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

  /* ---------------- common questions: one list, shown in Help and in Research. Each is a question, an answer, and the research page that says more */
  const ASK=[
    ["Using Prodrome",[
      ["Where do I start?","Open the Ward and drag the bar at the bottom. Hours pass, and the list changes. Press a red row to see that patient's chart.","guide"],
      ["What do the colors mean?","Red is an ALERT: a clinician should see the patient now. Amber means NEWS2 asks for a check. Navy is always the SI. Every color also has a word and a shape."],
      ["What does the number beside SI mean?","It is the SI's estimate of the chance that sepsis starts soon. The small mark on the bar is the alert line.","ai"],
      ["Why is 2% called high?","Sepsis is rare in any one hour, so the risk is usually well under 1%. What matters is whether the bar passes the line."],
      ["Why does it say \"no reading\"?","Nobody measured that vital sign lately. Prodrome shows the gap. It never makes up a reading."],
      ["Can I break anything?","No. You can't change a patient's record. Reset all settings, in Settings, puts everything back."]]],
    ["The SI",[
      ["What does SI mean?","Super Intelligence. It is the word the Presidential SI Challenge uses in place of AI, so we use it too. Here it means five models that learned from past patients."],
      ["How does it decide?","It reads the vital signs and blood tests on file, and how they have changed. Five models each give a risk, and Prodrome uses the average. It raises an ALERT when the risk stays over the line for 2 hours in a row.","ai"],
      ["Does it learn while I use it?","No. It is fixed, so it gives the same answer for the same readings every time."],
      ["Does it choose a treatment?","No. It never picks a medicine or a dose. A clinician always decides."],
      ["What is NEWS2?","A score hospitals already use. It adds up points for vital signs that are too high or too low. We show it beside the SI so you can compare them.","news2"]]],
    ["Sepsis",[
      ["What is sepsis?","The body's reaction to an infection starts to damage its own organs. It is an emergency.","sepsis"],
      ["How big is the problem in the US?","The CDC says about 1.7 million US adults get sepsis each year. At least 350,000 of them die in the hospital or leave for hospice care.","sepsis"],
      ["What does sepsis cost US hospitals?","About $52.1 billion in 2021, which was more than 14% of all US hospital costs, says AHRQ, the US health research agency.","sepsis"],
      ["Do US hospitals have sepsis teams?","In a 2022 CDC survey, 73 in 100 did. Among the smallest hospitals it was 53 in 100, and among the largest 95 in 100.","sepsis"],
      ["Why does finding it early matter?","It can get worse within hours, and treatment works best when it starts soon.","sepsis"],
      ["Can I use this to check myself or my family?","No. If you think someone has sepsis, call 911 or see a doctor right away."]]],
    ["The results",[
      ["Are these real patients?","Yes. The Ward shows real past ICU patients from US hospitals, from open research data, with names removed. Only the Lab bench uses practice patients, and it says so.","data"],
      ["Does it work better than NEWS2?","In our final test, at the same number of calls to staff, the SI warned about 87% of the patients who got sepsis and NEWS2 warned about 74%. At the Ward's quieter setting it was 58% against 40%.","final"],
      ["How often does it miss sepsis?","At the setting the Ward uses, it missed 42% of the patients who got sepsis. NEWS2, tuned the same way, missed 60%.","final"],
      ["How often is an ALERT a false alarm?","In the final test, about 3 in 10 patients who never got sepsis had an ALERT at some point. That is why a clinician checks the patient first.","final"],
      ["What was the final test?","We kept some patients locked away until the SI was finished. Then we opened them once and wrote down the result. We can't go back and tune it.","final"],
      ["Would it work at another hospital?","When we trained it at one hospital and tested it at the other, it still ranked patients better than NEWS2. Its alerts must be set up again for each new hospital.","hospitals"],
      ["Is it fair to everyone?","We checked age and sex. These records don't hold race or skin tone, so we can't say for those.","people"]]],
    ["The project",[
      ["Can a hospital use it?","Not yet. It is a student research prototype, not a medical device.","safety"],
      ["What hardware does it use?","A small computer called a Raspberry Pi 3, with low-cost sensors and a camera. The camera saves no pictures.","hardware"],
      ["Who made it?","FutureMinds SI, a US student team, for the national Presidential SI Challenge. Meet us on the About us page."]]]];
  /* the pages about how the SI works are on /si, the rest are in Research */
  const IN_SI=new Set(["lobby","inputs","clues","trees","ai","line","reasons","jobs","versions","spot","engine","explain","helper"]), pageOf=window.pageOf=p=>(IN_SI.has(p)?"/si#":"/lab#")+p;
  const askHtml=([q,a,p])=>`<details class="more"><summary>${esc(q)}</summary><p>${esc(a)}${p?` <a href="${pageOf(p)}">${IN_SI.has(p)?"See it on the SI pages":"Read more in Research"}</a>`:""}</p></details>`;
  window.FAQ={few:()=>[ASK[0][1][3],ASK[1][1][0],ASK[3][1][0],ASK[0][1][5],ASK[4][1][0]].map(askHtml).join(""),
    into(box){ box.innerHTML=`<input type="text" class="faqQ" aria-label="Search the questions" placeholder="Search the questions" autocomplete="off"><div class="faqG">${ASK.map(([n,l])=>`<div><h4>${n}</h4>${l.map(askHtml).join("")}</div>`).join("")}</div><p class="hint" role="status"></p>`;
      const q=$(".faqQ",box), tell=$("[role=status]",box); q.oninput=()=>{ const w=q.value.toLowerCase().split(/\s+/).filter(Boolean); let n=0; for(const g of $$(".faqG>div",box)){ let k=0; for(const d of $$("details",g)){ const t=d.textContent.toLowerCase(), ok=w.every(x=>t.includes(x)); d.hidden=!ok; k+=ok; } g.hidden=!k; n+=k; } tell.textContent=!w.length?"":n?`${n} ${n===1?"question":"questions"} found.`:"No question matches. Try one simple word, like alert."; }; }};
  if($("#helpFaq")) FAQ.into($("#helpFaq"));

  /* ---------------- search: every page, bed and common action, from both sites */
  const go=u=>()=>{ const [path,hash]=u.split("#"); if(path===location.pathname){ if(location.hash==="#"+hash) return; location.hash=hash; } else location.href=u; };
  const APP=[["Ward","ward","beds patients home"],["Patient","patient","monitor chart vitals"],["Alert history","alerts","log events"],["Why this answer","why","explain reason"],["Care checklist","care","sepsis bundle lactate antibiotics"],["Score calculator","scores","news2 qsofa sirs"],["Evidence","evidence","results tests"],["Limits","limits","caveats"],["Settings","settings","theme text size sound contrast"]];
  const LABS=[["Ask the SI","helper","question chat help assistant helper bot"],["How the SI works","lobby","si inside steps overview"],["The 143 clues","clues","wall inputs features"],["The decision trees","trees","forest 4000 model"],["The alert line","line","rule threshold draw"],["The reasons","reasons","why what if explain change"],["Its jobs in the app","jobs","what the si does on off"],["User guide","guide","help how to use start manual instructions"],["Questions and answers","faq","faq help common questions ask"],["What sepsis is","sepsis","infection signs why matters"],["What it does well","strengths","best results proof pros"],["NEWS2 and the SI","news2","define what is news2 compare contrast difference same calculator"],["Prodrome and other scores","rivals","news2 qsofa sirs compare comparison better existing"],["SI against the hospital score","versus","news2 compare calls alarms"],["What it reads","inputs","blood tests vital signs readings lactate"],["How it got better","versions","history version 1 3 4 progress"],["The final test","final","locked 14933 final result once"],["How sure are we?","proof","honest limits claims evidence range confidence trust"],["At a new hospital","hospitals","outside transfer external eicu swap set up generalise"],["Works for different people","people","fair age sex women men"],["Research: start here","home","menu overview trust"],["The vote","ai","how it works votes model run ai"],["Beat the SI","spot","game guess quiz"],["Real-patient results","real","roc precision recall calibration fairness age sex"],["Command Center","command","ward beds timeline"],["The bedside SI","engine","model networks"],["Research Laboratory","lab","experiment compare train"],["Fairness and Equity","fairness","skin tone age bias"],["Practice Studio","sim","simulation simulate patient"],["Question the bedside SI","explain","why reason"],["Model Monitoring","drift","shift"],["Dataset Explorer","data","records"],["Hardware and Edge SI","hardware","pi sensors"],["SI Innovation Center","innovation","idea"],["Developer Tools","tools","api"],["Safety and Governance","safety","risk rules accounts"],["Publication Center","publish","notebook paper model card"],["Roadmap","roadmap","not built yet missing"]];
  function items(){ const out=[]; 
    if(!lab) $$("#beds .bt .open").forEach(b=>out.push([b.textContent.trim(),"Bed",()=>b.click(),"patient bed "+(b.closest(".bt").querySelector(".pst")?.textContent||"")]));
    APP.forEach(([n,h,k])=>out.push([n,"Ward app",go("/app#"+h),k])); LABS.forEach(([n,h,k])=>out.push([n,IN_SI.has(h)?"SI":"Research",go(pageOf(h)),k]));
    if(!lab&&$("#replay")&&!$("#replay").hidden) out.push([R.playing?"Pause the ward":"Play the ward","Action",()=>runPlay(!R.playing),"start stop time replay"]);
    if(!lab) out.push(["Help","Action",()=>$("#helpBtn").click(),"how to use keys shortcuts"]);
    out.push(["Sepsis check","Page",()=>{ location.href="/check"; },"am i at risk warning signs symptoms oximeter webcam temperature check myself"]);
    out.push(["About us","Page",()=>{ location.href="/about"; },"team who made it haricharan hari parna aajay sutharsanam arnav durai futureminds"]);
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
