/**
 * Private Google Apps Script for Public Health Careers India career guidance.
 * The admin spreadsheet is never published. Forms collect requests, not payments.
 * Approval is an owner-only spreadsheet action. No payment processor is connected.
 * Add the Advanced Google Calendar service (identifier Calendar) before running setup.
 */
const TZ = 'Asia/Kolkata';
const FEES = Object.freeze({'Text chat':Object.freeze({15:49.5}),'Voice call':Object.freeze({30:100,60:200}),'Video call':Object.freeze({30:200,60:300})});
const SESSION_OPTIONS = Object.freeze({
 'Text chat — 15 minutes — ₹49.50':{mode:'Text chat',minutes:15},
 'Voice call — 30 minutes — ₹100':{mode:'Voice call',minutes:30},
 'Voice call — 1 hour — ₹200':{mode:'Voice call',minutes:60},
 'Video call — 30 minutes — ₹200':{mode:'Video call',minutes:30},
 'Video call — 1 hour — ₹300':{mode:'Video call',minutes:60}
});
const TOPICS = ['MPH and public health career planning','Community medicine and community health','Research and dissertation guidance','PhD and fellowships','Epidemiology and biostatistics','Health policy, health systems and programme management','CV, interview and job applications','Other public health career guidance'];
const LANGUAGES = ['Hindi','English','Hinglish (Hindi + English)','Bengali','Marathi','Gujarati','Punjabi','Tamil','Telugu','Kannada','Malayalam','Odia','Assamese','Urdu','Other (specify)'];
const H = ['Booking ID','Requested at','Email','Name','Topic','Mode','Minutes','Preferred time (IST)','Fee (INR)','Status','Expert ID','Final start (IST)','Owner action','Payment reference','Verified amount (INR)','Event ID','Meet link','Owner note','Offer expires','Updated at','Confirmation email sent','Request response ID','Payment response ID','Preferred language','Highest qualification','Course / field','Current stage','Institution (optional)','Experience','Guidance goal','Offered start (IST)','Final end (IST)','Offered expert ID','Final approval at (IST)'];
const X = Object.fromEntries(H.map((v,i)=>[v,i]));
const EH = ['Expert ID','Name','Email','Specialty','Enabled (YES/NO)','Languages'];
const AH = ['Received','Expert email','Start (IST)','End (IST)','Status','Response ID'];
const SETTINGS = [
 ['Booking enabled','NO'],['Payment enabled','NO'],['Owner approved payment/cancellation terms',''],['Paytm merchant QR (base64 PNG)',''],['Support email','phcareersindia.support@gmail.com'],['Booking Form URL',''],['Payment verification Form URL',''],['Expert availability Form URL',''],['Admin calendar ID','']
];
function props_(){return PropertiesService.getScriptProperties();}
function sheet_(){return SpreadsheetApp.openById(props_().getProperty('BOOKING_DB_ID'));}
function lock_(fn){const l=LockService.getScriptLock();l.waitLock(30000);try{return fn();}finally{l.releaseLock();}}
function settings_(){return Object.fromEntries(sheet_().getSheetByName('Settings').getDataRange().getValues().slice(1).map(r=>[String(r[0]),String(r[1]||'')]));}
function createSheet_(ss,name,headers){let sh=ss.getSheetByName(name)||ss.insertSheet(name);if(sh.getMaxColumns()<headers.length)sh.insertColumnsAfter(sh.getMaxColumns(),headers.length-sh.getMaxColumns());sh.getRange(1,1,1,headers.length).setValues([headers]).setBackground('#0a4234').setFontColor('#ffffff').setFontWeight('bold');sh.setFrozenRows(1);return sh;}
function text_(s,max=160){return String(s||'').trim().replace(/[\r\n\t]/g,' ').slice(0,max);}
function cell_(s,max=160){let x=text_(s,max);return /^[=+@-]/.test(x)?"'"+x:x;}
function email_(s){const e=String(s||'').trim().toLowerCase();return /^[^\s@<>]{1,100}@[^\s@<>]{1,150}\.[^\s@<>]{2,}$/.test(e)?e:'';}
function quote_(minutes,mode){const m=Number(minutes);if(!Object.prototype.hasOwnProperty.call(FEES,mode)||!Object.prototype.hasOwnProperty.call(FEES[mode],m))throw new Error('Invalid service or duration');return FEES[mode][m];}
function end_(start,minutes){const m=Number(minutes);if(![15,30,60].includes(m)||!(start instanceof Date)||isNaN(start.getTime()))throw new Error('Select a valid 15-, 30- or 60-minute session.');return new Date(start.getTime()+m*60000);}
function money_(n){return Number(n)%1===0?String(Number(n)):Number(n).toFixed(2);}
function ist_(v){if(v instanceof Date && !isNaN(v.getTime()))return v;let s=String(v||'').trim();if(!/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}$/.test(s))return null;let d=new Date(s.replace(' ','T')+':00+05:30');return isNaN(d.getTime())?null:d;}
function pretty_(d){return Utilities.formatDate(d,TZ,'dd MMM yyyy, hh:mm a')+' IST';}
function find_(sh,col,value){if(sh.getLastRow()<2)return -1;const a=sh.getRange(2,col+1,sh.getLastRow()-1,1).getValues();const i=a.findIndex(r=>String(r[0])===String(value));return i<0?-1:i+2;}
function row_(sh,r){return sh.getRange(r,1,1,H.length).getValues()[0];}
function val_(r,n){return r[X[n]];}
function put_(sh,r,n,v){sh.getRange(r,X[n]+1).setValue(v);}
function update_(sh,r,values){Object.keys(values).forEach(k=>put_(sh,r,k,values[k]));put_(sh,r,'Updated at',new Date());SpreadsheetApp.flush();}
function answers_(e){const a={};for(const item of e.response.getItemResponses())a[item.getItem().getTitle()]=item.getResponse();return a;}
function notice_(recipient,subject,body,options){if(!email_(recipient)||MailApp.getRemainingDailyQuota()<1)throw new Error('Mail unavailable or quota reached');MailApp.sendEmail(recipient,subject,body,options||{});}
function form_(title,desc,confirm){const f=FormApp.create(title,false);f.setDescription(desc).setCollectEmail(true).setPublishingSummary(false).setAllowResponseEdits(false).setShowLinkToRespondAgain(false).setConfirmationMessage(confirm);return f;}
function choose_(f,title,choices){return f.addMultipleChoiceItem().setTitle(title).setChoiceValues(choices).setRequired(true);}
function line_(f,title,help){return f.addTextItem().setTitle(title).setHelpText(help||'').setRequired(true);}
function consent_(f,label){choose_(f,label,['I agree']);}
function ensureTrigger_(fn,form,ss){if(ScriptApp.getProjectTriggers().some(t=>t.getHandlerFunction()===fn))return;if(form)ScriptApp.newTrigger(fn).forForm(form).onFormSubmit().create();else if(ss)ScriptApp.newTrigger(fn).forSpreadsheet(ss).onEdit().create();else ScriptApp.newTrigger(fn).timeBased().everyMinutes(5).create();}
/** Run once as owner in the Apps Script editor. Idempotent after full setup. */
function setupCounselling(){
 const p=props_(); if(p.getProperty('SETUP_DONE')==='YES'){console.log('Private admin spreadsheet: '+sheet_().getUrl());return;}if(p.getProperty('BOOKING_DB_ID'))throw new Error('Previous setup was incomplete. Inspect the private files and restore missing setup steps before retrying.');
 const ss=SpreadsheetApp.create('Public Health Careers India — Private Counselling Management');ss.setSpreadsheetTimeZone(TZ);p.setProperty('BOOKING_DB_ID',ss.getId());
 const bookings=createSheet_(ss,'Bookings',H);bookings.getRange('A2:A').setNumberFormat('@');bookings.getRange('N2:N').setNumberFormat('@');bookings.getRange('L2:L').setNumberFormat('yyyy-mm-dd hh:mm');bookings.getRange('S2:S').setNumberFormat('yyyy-mm-dd hh:mm');for(const name of ['Offered start (IST)','Final end (IST)','Final approval at (IST)'])bookings.getRange(2,X[name]+1,bookings.getMaxRows()-1,1).setNumberFormat('yyyy-mm-dd hh:mm');bookings.getRange('M2:M').setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(['OFFER','APPROVE','CANCEL','RETRY'],true).setAllowInvalid(false).build());
 createSheet_(ss,'Experts',EH);createSheet_(ss,'Expert availability',AH);
 const settings=createSheet_(ss,'Settings',['Setting','Value']);settings.getRange(2,1,SETTINGS.length,2).setValues(SETTINGS);settings.setColumnWidth(1,330);settings.setColumnWidth(2,450);
 const b=form_('Career & Guidance Counselling | Public Health Careers India','Select your guidance area and preferred time. Text chat: 15 minutes ₹49.50 only. Voice: 30 minutes ₹100 or 1 hour ₹200. Video: 30 minutes ₹200 or 1 hour ₹300. Your request is not a confirmed booking, and no payment is requested yet. Owner assigns a suitable expert and approves the final time. Career guidance is educational, not clinical or mental-health treatment. Do not share confidential patient data, financial details or sensitive documents. Your email is used for booking, payment review and Google Calendar invitations.','Request received. Wait for the owner-approved time and payment instructions. Do not pay yet.');
 line_(b,'Full name','Name for booking correspondence.');choose_(b,'Highest qualification',['Class 12 / equivalent','Diploma','Bachelor degree (including MBBS/BDS/BSc/BA/BTech)','Master degree (including MPH/MD/MS/MSc/MA)','PhD / doctoral degree','Other / currently studying']);line_(b,'Course or field of study','Example: MPH, BSc Nursing, BDS, Epidemiology, Community Medicine.');choose_(b,'Current stage',['School student','Undergraduate student','Postgraduate student','Doctoral scholar','Recent graduate / job seeker','Working professional','Other']);b.addTextItem().setTitle('Institution or employer (optional)').setHelpText('Optional; name only, no confidential details.');choose_(b,'Relevant experience',['No work experience yet','Less than 1 year','1–3 years','3–5 years','More than 5 years']);b.addParagraphTextItem().setTitle('What guidance are you looking for?').setHelpText('Briefly describe academic or career goals. Do not share confidential patient, personal medical or financial information.').setRequired(true);choose_(b,'Preferred counselling language',LANGUAGES);b.addTextItem().setTitle('Other language (if selected)').setHelpText('Optional. Write the language name only.');choose_(b,'Guidance topic',TOPICS);choose_(b,'Session format and duration',Object.keys(SESSION_OPTIONS));line_(b,'Preferred date and time (IST)','Example: 2027-01-05 18:00. Owner will confirm the final slot.');consent_(b,'I agree to be contacted by email for my request and Google Meet session. No payment is made now.');
 const pay=form_('Counselling payment reference | Public Health Careers India','Only submit after receiving a slot-offer email with the exact fee and Paytm QR. Use the same email as your booking. Do not share UPI PINs, OTPs, card or bank account details. A reference does not verify payment; the owner must check the merchant dashboard.','Reference received for manual review. Do not pay twice. The meeting link will be sent only after owner approval.');
 line_(pay,'Booking ID','From your slot-offer email.');line_(pay,'UPI transaction reference / UTR','Transaction reference only.');consent_(pay,'I understand payment is manually reviewed and the session is not confirmed yet.');
 const expert=form_('Expert availability | Public Health Careers India','For authorized counselling experts only. Use the email registered with the owner. Submit available windows in IST; the owner approves bookings and final times.','Availability received for owner review.');
 line_(expert,'Available start (IST)','YYYY-MM-DD HH:MM, e.g. 2027-01-05 18:00');line_(expert,'Available end (IST)','YYYY-MM-DD HH:MM');consent_(expert,'I agree this is a proposed availability window, subject to owner approval.');
 p.setProperties({BOOKING_DB_ID:ss.getId(),BOOK_FORM_ID:b.getId(),PAY_FORM_ID:pay.getId(),EXPERT_FORM_ID:expert.getId()});
 const cal=CalendarApp.createCalendar('Public Health Careers India — Counselling',{timeZone:TZ,description:'Private career guidance appointments'});p.setProperty('BOOKING_CAL_ID',cal.getId());
 const links={'Booking Form URL':b.getPublishedUrl(),'Payment verification Form URL':pay.getPublishedUrl(),'Expert availability Form URL':expert.getPublishedUrl(),'Admin calendar ID':cal.getId()};
 for(const k of Object.keys(links)){const n=SETTINGS.findIndex(r=>r[0]===k)+2;settings.getRange(n,2).setValue(links[k]);}
 ensureTrigger_('onBookingResponse',b);ensureTrigger_('onPaymentResponse',pay);ensureTrigger_('onExpertAvailability',expert);ensureTrigger_('onAdminEdit',null,ss);ensureTrigger_('processQueue');
 p.setProperty('SETUP_DONE','YES');console.log('Private admin: '+ss.getUrl());console.log('Booking form (unpublished): '+b.getPublishedUrl());console.log('Setup complete. Configure experts, payment policy and QR; set Booking enabled YES and run publishBookingForms.');
}
/** Owner runs after settings are complete; only responder links become public. */
function publishBookingForms(){
 const cfg=settings_();if(cfg['Booking enabled']!=='YES')throw new Error('Set Booking enabled to YES before publishing.');
 const p=props_(); for(const key of ['BOOK_FORM_ID','EXPERT_FORM_ID','PAY_FORM_ID']){const f=FormApp.openById(p.getProperty(key));if(f.supportsAdvancedResponderPermissions())f.setPublished(true);f.setAcceptingResponses(true);}
 console.log('Booking responder link: '+cfg['Booking Form URL']);
}
function onBookingResponse(e){lock_(()=>{
 const cfg=settings_(), a=answers_(e), sh=sheet_().getSheetByName('Bookings'), em=email_(e.response.getRespondentEmail()), responseId=e.response.getId(), selection=SESSION_OPTIONS[text_(a['Session format and duration'])], topic=text_(a['Guidance topic']);
 if(!selection||!Object.prototype.hasOwnProperty.call(SESSION_OPTIONS,text_(a['Session format and duration'])))return;const {mode,minutes}=selection;
 if(cfg['Booking enabled']!=='YES'||!em||!TOPICS.includes(topic)||!a['I agree to be contacted by email for my request and Google Meet session. No payment is made now.'])return;
 if(find_(sh,X['Request response ID'],responseId)!==-1)return;
 const selectedLanguage=text_(a['Preferred counselling language']);if(!LANGUAGES.includes(selectedLanguage))return;const language=selectedLanguage==='Other (specify)'?cell_(a['Other language (if selected)'],60)||'Other – confirm with applicant':selectedLanguage;
 let amount=quote_(minutes,mode),id='PHC-'+Utilities.getUuid().slice(0,8).toUpperCase();while(find_(sh,0,id)!==-1)id='PHC-'+Utilities.getUuid().slice(0,8).toUpperCase();
 const r=Array(H.length).fill('');Object.assign(r,{[X['Booking ID']]:id,[X['Requested at']]:new Date(),[X['Email']]:em,[X['Name']]:cell_(a['Full name']),[X['Topic']]:topic,[X['Mode']]:mode,[X['Minutes']]:minutes,[X['Preferred time (IST)']]:cell_(a['Preferred date and time (IST)']),[X['Fee (INR)']]:amount,[X['Status']]:'NEW',[X['Updated at']]:new Date(),[X['Request response ID']]:responseId,[X['Preferred language']]:language,[X['Highest qualification']]:cell_(a['Highest qualification']),[X['Course / field']]:cell_(a['Course or field of study']),[X['Current stage']]:cell_(a['Current stage']),[X['Institution (optional)']]:cell_(a['Institution or employer (optional)']),[X['Experience']]:cell_(a['Relevant experience']),[X['Guidance goal']]:cell_(a['What guidance are you looking for?'],700)});sh.appendRow(r);
 try{notice_(em,'Counselling request received — '+id,'We received your '+mode+' request ('+minutes+' min, proposed fee INR '+money_(amount)+'). Booking ID: '+id+'.\nThe owner will approve the final time and assign an expert. Do not pay yet.\nSupport: '+cfg['Support email']);}catch(err){put_(sh,sh.getLastRow(),'Owner note','Request logged; acknowledgement email needs review.');}
});}
function onExpertAvailability(e){lock_(()=>{
 const a=answers_(e),em=email_(e.response.getRespondentEmail()),ss=sheet_(),ex=ss.getSheetByName('Experts'),av=ss.getSheetByName('Expert availability');if(!em||ex.getLastRow()<2||find_(av,5,e.response.getId())!==-1)return;
 const match=ex.getDataRange().getValues().slice(1).find(r=>email_(r[2])===em&&String(r[4]).toUpperCase()==='YES');if(!match)return;
 let start=ist_(a['Available start (IST)']),end=ist_(a['Available end (IST)']);if(!start||!end||end<=start||start<=new Date())return;av.appendRow([new Date(),em,start,end,'PROPOSED',e.response.getId()]);
});}
function onPaymentResponse(e){lock_(()=>{
 const a=answers_(e),em=email_(e.response.getRespondentEmail()),sh=sheet_().getSheetByName('Bookings'),id=text_(a['Booking ID'],32).toUpperCase(),ref=text_(a['UPI transaction reference / UTR'],64);if(!em||!/^PHC-[A-F0-9]{8}$/.test(id)||!/^[A-Za-z0-9-]{6,64}$/.test(ref))return;
 const n=find_(sh,0,id);if(n===-1)return;const r=row_(sh,n);if(email_(val_(r,'Email'))!==em||!['SLOT_OFFERED','PAYMENT_SUBMITTED'].includes(val_(r,'Status'))||val_(r,'Payment reference')||find_(sh,X['Payment reference'],ref)!==-1)return;
 const expiry=val_(r,'Offer expires'),late=expiry instanceof Date&&expiry<new Date();
 update_(sh,n,{'Payment reference':ref,'Payment response ID':e.response.getId(),'Status':late?'PAYMENT_REVIEW_EXPIRED':'PAYMENT_SUBMITTED','Owner note':late?'Reference after expiry; review merchant payment and reassign/refund before confirming.':'Reference submitted. Check the exact payment in the merchant dashboard before approving.'});
});}
function expert_(id){const r=sheet_().getSheetByName('Experts').getDataRange().getValues().slice(1).find(v=>String(v[0])===String(id)&&String(v[4]).toUpperCase()==='YES');if(!r||!email_(r[2]))throw new Error('Assign an enabled expert with authorized email.');return {id:String(r[0]),name:text_(r[1]),email:email_(r[2]),specialty:text_(r[3]),languages:text_(r[5])};}
function conflict_(sh,n,id,start,end){return sh.getDataRange().getValues().slice(1).some((r,i)=>{if(i+2===n||String(val_(r,'Expert ID'))!==String(id)||!['SLOT_OFFERED','PAYMENT_SUBMITTED','PAYMENT_REVIEW_EXPIRED','CONFIRMING','CONFIRMED'].includes(val_(r,'Status')))return false;const expiry=val_(r,'Offer expires');if(val_(r,'Status')==='SLOT_OFFERED'&&expiry instanceof Date&&expiry<new Date()&&!val_(r,'Payment reference'))return false;let s=ist_(val_(r,'Final start (IST)'));return s&&start<new Date(s.getTime()+Number(val_(r,'Minutes'))*60000)&&end>s;});}
function offer_(sh,n,r,cfg){
 if(val_(r,'Status')!=='NEW')throw new Error('Only a new request can receive a slot offer.');
 if(cfg['Payment enabled']!=='YES'||!cfg['Owner approved payment/cancellation terms'].trim()||!cfg['Paytm merchant QR (base64 PNG)'])throw new Error('Payment is disabled; configure verified QR and approved payment terms in Settings.');
 const expert=expert_(val_(r,'Expert ID')),start=ist_(val_(r,'Final start (IST)')),amount=quote_(val_(r,'Minutes'),val_(r,'Mode'));
 if(!start||start.getTime()<Date.now()+2*60*60*1000)throw new Error('Enter a final start at least two hours ahead.');
 const end=end_(start,val_(r,'Minutes'));if(conflict_(sh,n,expert.id,start,end))throw new Error('Conflicting appointment for this expert.');
 const expires=new Date(Math.min(Date.now()+24*60*60*1000,start.getTime()-60*60*1000));
 const id=val_(r,'Booking ID'),qr=Utilities.newBlob(Utilities.base64Decode(cfg['Paytm merchant QR (base64 PNG)']),'image/png','paytm-qr.png');
 if(qr.getBytes().length<50||qr.getBytes().length>300000)throw new Error('Configured QR is invalid.');
 // Set held status before sending; owner can inspect failures rather than resend automatically.
 update_(sh,n,{'Status':'SLOT_OFFERED','Fee (INR)':amount,'Offered start (IST)':start,'Final end (IST)':end,'Offered expert ID':expert.id,'Offer expires':expires,'Owner note':'Slot held. Awaiting payment reference; check sent email if uncertainty.'});
 const body='Booking '+id+'\nExpert: '+expert.name+'\nMode: '+val_(r,'Mode')+'\nPreferred language: '+val_(r,'Preferred language')+' (subject to owner matching)\nFinal time: '+pretty_(start)+' – '+pretty_(end)+'\nExact fee: INR '+money_(amount)+'\nOffer expires '+pretty_(expires)+'. Scan the attached verified merchant QR in your payment app and enter the exact amount. Confirm recipient before paying. Submit transaction reference using '+cfg['Payment verification Form URL']+' with this booking ID and your booking email.\nPayment submission does not confirm the appointment. Only the owner’s final APPROVE action after merchant verification can create a meeting link. Do not pay twice.\nTerms: '+cfg['Owner approved payment/cancellation terms']+'\nSupport: '+cfg['Support email'];
 try{notice_(val_(r,'Email'),'Owner-approved counselling slot — '+id,body,{attachments:[qr]});}catch(err){update_(sh,n,{'Owner note':'Slot offered but email not confirmed. Check Sent and contact customer; do not send duplicate payment request.'});}
}
function conferenceLink_(event){const points=event.conferenceData&&event.conferenceData.entryPoints||[];const v=points.find(x=>x.entryPointType==='video'&&/^https:\/\/meet\.google\.com\//.test(x.uri));return v?v.uri:'';}
function approvalGate_(r,explicitApproval){
 const state=val_(r,'Status'),approved=ist_(val_(r,'Final approval at (IST)'));
 if(state==='PAYMENT_SUBMITTED'&&explicitApproval===true&&!approved)return;
 if(state==='CONFIRMING'&&approved)return;
 throw new Error('Final manual owner approval is required before meeting creation.');
}
function approve_(sh,n,r,cfg,explicitApproval=false){
 approvalGate_(r,explicitApproval);
 if(cfg['Payment enabled']!=='YES')throw new Error('Payments are disabled; owner review required.');
 const amount=quote_(val_(r,'Minutes'),val_(r,'Mode')),ref=String(val_(r,'Payment reference')||'');if(!ref||!val_(r,'Payment response ID')||Number(val_(r,'Verified amount (INR)'))!==amount||Number(val_(r,'Fee (INR)'))!==amount)throw new Error('Check actual merchant payment and enter the exact verified amount.');
 const start=ist_(val_(r,'Final start (IST)')),expert=expert_(val_(r,'Expert ID'));if(!start||start<=new Date())throw new Error('Slot has passed. Review payment and reschedule/refund manually.');const end=end_(start,val_(r,'Minutes'));
 const offeredStart=ist_(val_(r,'Offered start (IST)')),offeredEnd=ist_(val_(r,'Final end (IST)'));
 if(!offeredStart||!offeredEnd||offeredStart.getTime()!==start.getTime()||offeredEnd.getTime()!==end.getTime()||String(val_(r,'Offered expert ID'))!==expert.id)throw new Error('Offered slot or expert changed. Resolve payment and agree a new slot manually before approval.');
 if(conflict_(sh,n,expert.id,start,end))throw new Error('Conflicting appointment for this expert.');
 const id=val_(r,'Booking ID'), calendar=props_().getProperty('BOOKING_CAL_ID'),eid=String(val_(r,'Event ID')||('phc'+id.slice(4).toLowerCase()));
 // Persist deterministic ID before network call to avoid duplicate events on retries.
 update_(sh,n,{'Event ID':eid,'Status':'CONFIRMING','Final approval at (IST)':ist_(val_(r,'Final approval at (IST)'))||new Date(),'Owner note':'Payment verified and final owner approval recorded. Creating or checking meeting.'});
 let ev;try{ev=Calendar.Events.get(calendar,eid);}catch(err){if(!/not found|404/i.test(String(err)))throw err;ev=Calendar.Events.insert({id:eid,summary:'Public Health Career Guidance — '+id,start:{dateTime:start.toISOString(),timeZone:TZ},end:{dateTime:end.toISOString(),timeZone:TZ},description:'Career guidance session. '+val_(r,'Mode')+'. For text chat, use meeting chat with microphone and camera off; voice sessions use audio with camera off.',visibility:'private',guestsCanInviteOthers:false,guestsCanSeeOtherGuests:false,extendedProperties:{private:{bookingId:id}},conferenceData:{createRequest:{requestId:eid,conferenceSolutionKey:{type:'hangoutsMeet'}}} },calendar,{conferenceDataVersion:1,sendUpdates:'none'});}
 if(!ev.extendedProperties||!ev.extendedProperties.private||ev.extendedProperties.private.bookingId!==id)throw new Error('Event ID conflict; owner review needed.');
 const link=conferenceLink_(ev);if(!link){update_(sh,n,{'Owner note':'Google Meet generation pending; will retry. If it fails, contact owner.'});return;}
 const attendees=[email_(val_(r,'Email')),expert.email].filter((v,i,x)=>v&&x.indexOf(v)===i);
 const actual=(ev.attendees||[]).map(x=>email_(x.email));if(!attendees.every(v=>actual.includes(v)))Calendar.Events.patch({attendees:attendees.map(email=>({email})),description:'Career guidance session — '+val_(r,'Mode')+'. Preferred language: '+val_(r,'Preferred language')+'. Join using the Google Meet link. Text chat uses meeting chat; for voice keep camera off.',guestsCanInviteOthers:false,guestsCanSeeOtherGuests:false},calendar,eid,{conferenceDataVersion:1,sendUpdates:'all'});
 update_(sh,n,{'Meet link':link,'Status':'CONFIRMED','Owner action':'','Owner note':'Google Calendar invitation sent to client and assigned expert.'});
}
function processRow_(sh,n){let r=row_(sh,n),cfg=settings_(),action=String(val_(r,'Owner action')||'').trim().toUpperCase(),state=val_(r,'Status');if(!val_(r,'Booking ID'))return;
 try{
  if(action==='OFFER'){put_(sh,n,'Owner action','');offer_(sh,n,r,cfg);}
  else if(action==='APPROVE'){put_(sh,n,'Owner action','');approve_(sh,n,r,cfg,true);}
  else if(action==='CANCEL'){if(['CONFIRMED','CONFIRMING'].includes(state)||val_(r,'Payment reference'))throw new Error('Payment or meeting exists; resolve refund/reschedule and calendar manually before changing status.');update_(sh,n,{'Status':'CANCELLED','Owner action':'','Owner note':'Cancelled by owner; notify customer if previously offered.'});}
  else if(action==='RETRY'){put_(sh,n,'Owner action','');if(state==='CONFIRMING')approve_(sh,n,r,cfg);else throw new Error('Retry available only for meeting generation.');}
  else if(state==='CONFIRMING')approve_(sh,n,r,cfg,false);
  else if(state==='SLOT_OFFERED'&&!val_(r,'Payment reference')&&val_(r,'Offer expires') instanceof Date&&val_(r,'Offer expires')<new Date())update_(sh,n,{'Status':'EXPIRED','Owner note':'Offer expired without submitted reference. If someone paid late, resolve manually.'});
 }catch(err){update_(sh,n,{'Owner action':'','Owner note':'Review required: '+String(err.message||err).slice(0,250)});}
}
function onAdminEdit(e){if(!e||e.range.getSheet().getName()!=='Bookings'||e.range.getRow()<2||e.range.getColumn()!==X['Owner action']+1||e.range.getNumRows()!==1)return;lock_(()=>processRow_(e.range.getSheet(),e.range.getRow()));}
function processQueue(){lock_(()=>{const sh=sheet_().getSheetByName('Bookings'),rows=sh.getLastRow();for(let i=2;i<=rows;i++){const r=row_(sh,i);if(val_(r,'Status')==='CONFIRMING'||val_(r,'Status')==='SLOT_OFFERED'||val_(r,'Owner action'))processRow_(sh,i);}});}
