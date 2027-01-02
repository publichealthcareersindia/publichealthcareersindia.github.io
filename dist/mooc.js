"use strict";
(() => {
const byId=id=>document.getElementById(id);
const names=["region","topic","cost","mode","kind","provider"];
const filters=names.map(byId);
const search=byId("course-search");
const statusFilter=byId("link-status");
const reachable=new Set(["reachable","registration","signin"]);
const cards=[...document.querySelectorAll(".mooc-course")];
const quick=[...document.querySelectorAll("[data-quick]")];
let excludeCoursera=false;
function render(){
  const words=search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  let count=0;
  for(const card of cards){
    const includes=words.every(word=>card.dataset.search.includes(word));
    const state=card.dataset.linkStatus;
    const filterStatus=statusFilter.value;
    const statusOK=filterStatus==="all"||(filterStatus==="available"?reachable.has(state):filterStatus==="paused"?!reachable.has(state):state===filterStatus);
    const ok=statusOK && includes && (!excludeCoursera||card.dataset.provider!=="Coursera") && filters.every((input,i)=>!input.value || (input.id==="cost"&&input.value==="freelearning"?["free","mixed"].includes(card.dataset.cost):card.dataset[names[i]]===input.value));
    card.hidden=!ok; if(ok)count++;
  }
  const active={free:byId("cost").value==="freelearning",india:byId("region").value==="India",community:byId("topic").value==="Community medicine & primary health care",research:byId("topic").value==="Research methods",noncoursera:excludeCoursera};
  quick.forEach(btn=>btn.setAttribute("aria-pressed",String(active[btn.dataset.quick])));
  byId("course-count").textContent=count+" of "+cards.length+" entries";
  byId("no-results").hidden=count!==0;
}
const toggle=(field,val)=>{field.value=field.value===val?"":val;};
for(const field of filters)field.addEventListener("change",()=>{if(field.id==="provider"&&field.value==="Coursera")excludeCoursera=false;render();});
quick.forEach(btn=>btn.addEventListener("click",()=>{
  switch(btn.dataset.quick){
    case "free":toggle(byId("cost"),"freelearning");break;
    case "india":toggle(byId("region"),"India");break;
    case "community":toggle(byId("topic"),"Community medicine & primary health care");break;
    case "research":toggle(byId("topic"),"Research methods");break;
    case "noncoursera":excludeCoursera=!excludeCoursera;if(excludeCoursera&&byId("provider").value==="Coursera")byId("provider").value="";break;
  }render();
}));
statusFilter.addEventListener("change",render);
search.addEventListener("input",render);
byId("reset-filters").addEventListener("click",()=>{filters.forEach(f=>f.value="");statusFilter.value="available";search.value="";excludeCoursera=false;render();search.focus();});
render();
})();