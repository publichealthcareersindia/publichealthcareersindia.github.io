"use strict";
const fees=Object.freeze({"Text chat":{15:50},"Voice call":{30:100,60:200},"Video call":{30:200,60:300}});
const el=id=>document.getElementById(id);
function showQuote(){const mode=el("mode").value,duration=el("minutes"),allowed=fees[mode];for(const opt of duration.options)opt.hidden=opt.disabled=!Object.hasOwn(allowed,opt.value);if(!Object.hasOwn(allowed,duration.value))duration.value=Object.keys(allowed)[0];const minutes=Number(duration.value),language=el("language").value,amount=allowed[minutes];el("quote").textContent=new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",minimumFractionDigits:amount%1?2:0,maximumFractionDigits:2}).format(amount);el("selection").textContent=mode+" · "+minutes+" minutes · "+language;}
for(const id of ["mode","minutes","language"])el(id).addEventListener("change",showQuote);
showQuote();
fetch("data/guidance.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("unavailable");return r.json()}).then(cfg=>{
 if(!cfg.registrationOpen||typeof cfg.registrationUrl!=="string")return;
 const u=new URL(cfg.registrationUrl);if(u.protocol!=="https:"||!(u.hostname==="docs.google.com"&&u.pathname.startsWith("/forms/")||u.hostname==="forms.gle"))return;
 const a=el("booking-link");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";a.removeAttribute("aria-disabled");a.textContent="Register & continue to payment";el("booking-status").textContent="Sign in with verified Google email. Submit your registration to open the Paytm QR payment form. Check your booking ID and exact fee in the email before paying.";
}).catch(()=>{});
