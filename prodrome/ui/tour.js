"use strict";
/* The guided tour: seven short steps on the real pages. It moves between pages and points at one thing; it changes no data. */
const TOUR = [
  ["ward","#stage","Start with the Ward","Each row is one bed. The navy column is the SI's sepsis risk. Red means the SI thinks sepsis may be starting. Click a row to see that patient's chart below, or its NEWS2 or SI number to compare the two scores. These are real past patients."],
  ["ward","#replay","Move through time","Drag the bar, or press the space bar to let the hours run. Marks show each ALERT, and when sepsis began. Nothing from later is ever shown."],
  ["patient","#patient","Look closer at one patient","Press a bed button to change patient. The SI's risk is beside the chart, with the NEWS2 score and a timeline. Press See how it decided for its reasons, its five votes, and sliders to test it yourself."],
  ["care","#care","Do one step at a time","Care shows the next step, a medicine log, scores and a handover note. For a past patient it is only practice."],
  ["evidence","#evidence .huge","See what is proved","These are results from real past patients. They come from one final test on patients we had locked away."],
  ["settings","#settings h1","Make it yours","Change the text size, colors, sounds and what you're told about."],
  ["settings","#labLink","Go deeper","Research is always in the menu. It has a user guide, common questions, NEWS2 explained, the results, and things to try."]];
let AT = -1, PUT = null;
function light(){ const e=$(TOUR[AT]?.[1]||"#none"); $$(".spot").forEach(x=>x.classList.remove("spot")); e?.classList.add("spot"); }
async function tour(i){
  if(i<0) return; if(i>=TOUR.length) return endTour(); if(AT<0){ $("#help").close(); $("#tools").close(); runPlay(false); PUT=document.activeElement; if(S.wardView!=="now") $("#wardView [data-v=now]")?.click(); }
  AT=i; const [page,,title,text]=TOUR[i]; if(tabNow()!==page) go(page); $("#tour").hidden=false; $("#tourN").textContent=`${i+1} of ${TOUR.length}`; $("#tourT").textContent=title; $("#tourP").textContent=text;
  $("#tourB").disabled=!i; $("#tourGo").textContent=i===TOUR.length-1?"Finish":"Next"; $("#tourT").focus({preventScroll:true}); light();
}
function endTour(){ AT=-1; light(); $("#tour").hidden=true; PUT?.focus?.({preventScroll:true}); }
$("#tourGo").onclick=()=>tour(AT+1); $("#tourB").onclick=()=>tour(AT-1); $("#tourX").onclick=endTour; $("#helpTour").onclick=$("#setTour").onclick=()=>tour(0);
addEventListener("keydown",e=>{ if(AT>=0&&e.key==="Escape"){ e.stopImmediatePropagation(); endTour(); } },true);
$("#setBackup").onclick=async()=>{ const m=$("#bakMsg"); m.textContent=""; try{ const j=await getJSON("/api/lab/backup"), a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([JSON.stringify(j)],{type:"application/json"})); a.download="prodrome-backup.json"; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  m.textContent=`Saved ${j.experiments.length} experiment${j.experiments.length===1?"":"s"} and ${j.notes.length} note${j.notes.length===1?"":"s"}.`; }catch(e){ m.textContent="The backup couldn't be made. Try again."; } };
$("#bakBox").onkeydown=e=>{ if(e.key==="Enter"||e.key===" "){ e.preventDefault(); $("#bakFile").click(); } };
$("#bakFile").onchange=async e=>{ const f=e.target.files[0], m=$("#bakMsg"), many=(n,w)=>`${n} ${w}${n===1?"":"s"}`; e.target.value=""; if(!f) return; m.textContent="Checking the file.";
  try{ let body; try{ body=JSON.stringify(JSON.parse(await f.text())); }catch{ throw new Error("This isn't a Prodrome backup, or it is damaged. Nothing was changed."); }
    const r=await fetch("/api/lab/restore",{method:"POST",headers:{"Content-Type":"application/json"},body}), j=await r.json(); if(!r.ok) throw new Error(j.error);
    m.textContent=`Restored ${many(j.experiments,"experiment")} and ${many(j.notes,"note")}.${j.already_here?` ${j.already_here} already here, left as they were.`:""}`; }catch(x){ m.textContent=x instanceof TypeError?"The backup couldn't be restored. Try again.":x.message; } };
if(location.search==="?tour"){ const w=setInterval(()=>{ if(RR.now?.cur||$("#ward").textContent.includes("isn't on this computer")){ clearInterval(w); tour(0); } },200); }
// A one-line welcome above the Ward, until it has been used once on this browser.
{ const box=$("#hello"), done=()=>{ box.hidden=true; try{ localStorage.setItem("prodrome-hello","1"); }catch{} }; let seen=null; try{ seen=localStorage.getItem("prodrome-hello"); }catch{}
  box.hidden=!!seen||location.search==="?tour"; $("#helloNo").onclick=done; $("#helloTour").onclick=()=>{ done(); tour(0); }; box.querySelector("a").onclick=done; }
