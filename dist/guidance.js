"use strict";
const rates=Object.freeze({"Text chat":99,"Voice call":200,"Video call":300});
const el=id=>document.getElementById(id);
function showQuote(){const mode=el("mode").value,duration=el("minutes"),hour=duration.querySelector('option[value="60"]');hour.hidden=hour.disabled=mode==="Text chat";if(mode==="Text chat")duration.value="30";const minutes=Number(duration.value),language=el("language").value;el("quote").textContent=new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",minimumFractionDigits:(rates[mode]*minutes/60)%1?2:0,maximumFractionDigits:2}).format(rates[mode]*minutes/60);el("selection").textContent=mode+" · "+minutes+" minutes · "+language;}
for(const id of ["mode","minutes","language"])el(id).addEventListener("change",showQuote);
showQuote();
fetch("data/guidance.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("unavailable");return r.json()}).then(cfg=>{
 if(!cfg.registrationOpen||typeof cfg.registrationUrl!=="string")return;
 const u=new URL(cfg.registrationUrl);if(u.protocol!=="https:"||!(u.hostname==="docs.google.com"&&u.pathname.startsWith("/forms/")||u.hostname==="forms.gle"))return;
 const a=el("booking-link");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";a.removeAttribute("aria-disabled");a.textContent="Open registration form";el("booking-status").textContent="Registration is separate from payment. Select your language, topic and timing in the form.";
}).catch(()=>{});
