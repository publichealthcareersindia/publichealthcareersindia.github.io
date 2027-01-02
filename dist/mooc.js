"use strict";
(() => {
const byId=id=>document.getElementById(id);
const names=["region","semester","topic","cost","mode","kind"];
const filters=names.map(byId);
const search=byId("course-search");
const cards=[...document.querySelectorAll(".mooc-course")];
function render(){
  const words=search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  let count=0;
  for(const card of cards){
    const includes=words.every(word=>card.dataset.search.includes(word));
    const ok=includes && filters.every((input,i)=>!input.value || card.dataset[names[i]]===input.value || (names[i]==="semester" && card.dataset.semester==="0"));
    card.hidden=!ok; if(ok)count++;
  }
  byId("course-count").textContent=count+" of "+cards.length+" entries";
  byId("no-results").hidden=count!==0;
}
for(const field of filters)field.addEventListener("change",render);
search.addEventListener("input",render);
byId("reset-filters").addEventListener("click",()=>{filters.forEach(f=>f.value="");search.value="";render();search.focus();});
for(const link of document.querySelectorAll(".semester-jump")){
  link.addEventListener("click",()=>{filters.forEach(f=>f.value="");search.value="";byId("semester").value=link.dataset.setSemester;render();});
}
render();
})();