"use strict";
{
/* Sepsis in the United States, for the Ward and Research. Each fact was read on the page it links to, on December 27, 2026 */
const FROM={cdc:["CDC","https://www.cdc.gov/sepsis/about/index.html"],news:["CDC, 2023","https://www.cdc.gov/media/releases/2023/s0824-sepsis-patients.html"],mmwr:["CDC survey of 5,221 hospitals, 2022","https://www.cdc.gov/mmwr/volumes/72/wr/mm7234a2.htm"],ahrq:["AHRQ, 2021 data","https://www.ahrq.gov/news/blog/ahrqviews/portrait-of-sepsis.html"],wong:["Wong 2021","https://doi.org/10.1001/jamainternmed.2021.2626"]};
const US={adults:["1.7 million","or so US adults get sepsis each year","cdc"],die:["350,000","or more of them die in the hospital or leave for hospice care","cdc"],kids:["18,000","or more US children get it each year too","cdc"],third:["1 in 3","people who die in a US hospital have sepsis during that stay","news"],
  arrive:["87 in 100","adults with sepsis come to the hospital with an infection that isn't getting better","news"],visit:["About 1 in 4","to 1 in 3 had seen a health worker in the week before their hospital stay","cdc"],
  cost:["$52.1 billion","was spent by US hospitals on sepsis stays in 2021, up from $31.2 billion in 2016","ahrq"],share:["Over 14%","of all US hospital costs went to sepsis stays","ahrq"],older:["1 in 6","sepsis patients aged 65 or over died in the hospital","ahrq"],
  team:["73 in 100","US hospitals had a sepsis team in 2022","mmwr"],small:["53 in 100","of the smallest hospitals had one, against 95 in 100 of the largest","mmwr"],missed:["67 in 100","sepsis patients were missed by a tool used in hundreds of US hospitals, when others checked it","wong"]};
window.usFacts=keys=>`<div class="facts">${keys.split(" ").map(k=>{ const [n,t,f]=US[k]; return `<p><b>${n}</b>${t} <a href="${FROM[f][1]}" target="_blank" rel="noopener">${FROM[f][0]}</a></p>`; }).join("")}</div>`;
if(document.querySelector("#usBox")) document.querySelector("#usBox").innerHTML=usFacts("adults third arrive cost");
}
