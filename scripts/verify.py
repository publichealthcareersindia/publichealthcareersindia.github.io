"""Bounded, fail-closed official notice checks; no API, credentials or AI guesses."""
import hashlib, html, json, re, subprocess, time, unicodedata
import urllib.parse, urllib.request, urllib.robotparser, urllib.error
from datetime import date, datetime
from html.parser import HTMLParser

METHOD = 'automated-official-source'
AGENT = 'TrilokPublicHealthCareersBot/1.0'
MAX_BYTES = 8_000_000
RELEVANCE = re.compile(r'public[\s-]*health|community[\s-]*(?:medicine|health)|family[\s-]*medicine|preventive[\s-]*(?:and social[\s-]*)?medicine|\bPSM\b|epidemiolog|biostatistic|medical[\s-]*statistics|clinical[\s-]*statistics|health[\s-]*data[\s-]*science|healthcare[\s-]*(?:analytics|data science|AI)|digital[\s-]*health|clinical[\s-]*research|health[\s-]*(?:policy|system|program|management|promotion|econom|research|equity|informatic|education|service|surveillance|protection)|human resources for health|adolescent health|maternal health|child health|newborn care|global health|population health|population science|demograph|disease surveillance|nutrition|immuni[sz]ation|vaccin|reproductive health|mental health|behavio[u]?ral health|oral health|occupational health|environmental health|one health|implementation science|infection (?:prevention|control)|outbreak|tuberculosis|malaria|\bHIV\b|communicable disease|\bNCD\b|monitoring and evaluation|healthy ageing|\bAYUSH\b|ayurved|\bBAMS\b|yoga therapy|sarcopenia|clinical trials?|randomi[sz]ed controlled trial|health educator|geriatric|pharmacovigilance|\bICMR\b', re.I)
ROLE = re.compile(r'\b(?:consultant|scientist|manager|officer|coordinator|research assistant|research associate|project assistant|project technical support|technical assistant|technical support|health educator|field investigator|field worker|enumerator|data analyst|analyst|faculty|professor|lecturer|demonstrator|nurse|intern(?:ship)?|fellow(?:ship)?|dissertation|specialist|associate|advisor|researcher|epidemiologist|biostatistician|statistician|trainee|JRF|SRF|Ph\.?\s*D\.?|doctoral|postdoctoral|postdoc|studentship|scholarship)\b', re.I)
INTERNSHIP = re.compile(r'\bintern(?:ship)?\b|\bdissertation\b', re.I)
DOCTORAL = re.compile(r'\b(?:Ph\.?\s*D\.?|doctoral|doctorate|studentship)\b', re.I)
POSTDOCTORAL = re.compile(r'\b(?:post[- ]?doctoral|postdoc)\b', re.I)
SCHOLARSHIP = re.compile(r'\bscholarship\b', re.I)
FELLOWSHIP = re.compile(r'\bfellow(?:ship)?\b', re.I)
DEGREES = {
    'MPH': r'\bMPH\b|master(?:’s|\'s|s)?\s+(?:in|of)\s+public health',
    'MBBS': r'\bMBBS\b', 'BDS': r'\bBDS\b', 'PhD': r'\bPh\.?\s*D\.?\b',
    'MD Community Medicine': r'\bMD\b.{0,30}community medicine',
    'BSc Nursing': r'\bB\.?\s*Sc\.?\s*(?:\(nursing\)|nursing)\b',
    'MSc Nursing': r'\bM\.?\s*Sc\.?\s*(?:\(nursing\)|nursing)\b',
    'AYUSH': r'\bAYUSH\b|\bBAMS\b|\bBHMS\b',
    'Health Management': r'health(?:care| and hospital)?\s+(?:management|administration)',
    'Biostatistics / Epidemiology': r'\b(?:biostatistics|medical statistics|clinical statistics|epidemiology)\b',
}
EDUCATION = re.compile(r'\b(?:bachelor|master|undergraduate|postgraduate|graduate|degree|doctoral|enrolled|student|university|MBBS|BDS|MPH|PhD|AYUSH|BAMS|BHMS|nursing)\b', re.I)
QUAL_LABEL = r'(?:(?:minimum|essential|required|educational|academic)\s+)?(?:qualifications?(?:,\s*skills\s+and\s+experience)?|eligibility(?:\s+criteria)?|education(?:\s+requirements?)?|who can apply)'
DEADLINE_LABEL = r'(?:last\s+date(?:\s+(?:for|of|to)\s+(?:receipt|receiving|submission|submitting|apply|application(?:s)?)(?:\s+of\s+applications?)?)?|application\s+deadline|closing\s+date|apply\s+by|deadline(?:\s+for\s+applications?)?)'
DATE_RE = re.compile(r'\b(?:20\d{2}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]20\d{2}|\d{1,2}(?:\s*(?:st|nd|rd|th))?\s+[A-Za-z]{3,9}\.?[ ,]+20\d{2}|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?[ ,]+20\d{2})\b',re.I)
CLOSED = re.compile(r'\b(?:applications?\s+(?:are|is|have been|has been)\s+(?:closed|withdrawn|cancelled)|vacancy\s+(?:cancelled|closed)|recruitment\s+(?:cancelled|withdrawn)|no longer accepting applications|position has been filled|job is no longer available)\b', re.I)

def normalized(s):
    return ' '.join(re.findall(r'[a-z0-9]+', unicodedata.normalize('NFKC',s).lower()))

def clean(s): return ' '.join(html.unescape(s or '').split())

def canonical(url):
    p=urllib.parse.urlsplit(url); host=(p.hostname or '').removeprefix('www.')
    return urllib.parse.urlunsplit(('https',host,p.path.rstrip('/'),p.query,''))

def origin_ok(url, source):
    try:
        p=urllib.parse.urlsplit(url); base=urllib.parse.urlsplit(source)
        return p.scheme=='https' and p.hostname==base.hostname and p.port in (None,443) and not p.username and not p.password and not p.fragment
    except ValueError: return False

def source_origin_ok(url,source):
    # Additional detail hosts must be explicitly configured and independently robots-checked.
    if origin_ok(url,source['url']):return True
    return any(origin_ok(url,'https://'+host) for host in source.get('allowed_detail_hosts',[]))

def parse_date(v):
    v=clean(v); v=re.sub(r'(?<=\d)\s*(?:st|nd|rd|th)\b','',v,flags=re.I).replace(',',' ').replace('. ', ' ')
    v=clean(v)
    for fmt in ('%Y-%m-%d','%d/%m/%Y','%d-%m-%Y','%d.%m.%Y','%d %b %Y','%d %B %Y','%b %d %Y','%B %d %Y'):
        try: return datetime.strptime(v,fmt).date().isoformat()
        except ValueError: pass
    return None

def explicit_deadlines(text):
    # A date must follow a closing/deadline label, never a posting date or an unrelated date.
    found=set()
    for label in re.finditer(DEADLINE_LABEL, text, re.I):
        prefix=text[label.end():label.end()+120]
        m=DATE_RE.search(prefix)
        if not m or m.start()>70: continue
        between=prefix[:m.start()]
        if re.search(r'[.;]|\b(?:extended|extension)\b',between,re.I): continue
        d=parse_date(m.group());
        if d: found.add(d)
    return found


WALK_IN = re.compile(r'\bwalk[\s-]*in\b', re.I)
OFFLINE = re.compile(r'\b(?:offline application|apply offline|(?:send|submit|forward|deliver|receive)[^.]{0,90}(?:speed post|registered post|by post|courier|by hand|in person|hard cop(?:y|ies))|(?:hard cop(?:y|ies)|physical application)[^.]{0,60}(?:submit|send|reach|deliver)|postal application|hand delivery)\b',re.I)

def interview_dates(text):
    if not WALK_IN.search(text):return set()
    labels=r'\b(?:date of (?:the )?(?:walk[\s-]*in )?interview|(?:walk[\s-]*in )?interview date|walk[\s-]*in interview(?:\s+(?:will be held|is scheduled|scheduled))?(?:\s+on)?)\b'
    found=set()
    for label in re.finditer(labels,text,re.I):
        prefix=text[label.end():label.end()+100]
        m=DATE_RE.search(prefix)
        if not m or m.start()>65:continue
        between=prefix[:m.start()]
        if re.search(r'[.;]|\b(?:last date|deadline|application|advertisement|published|result|cancelled|postponed)\b',between,re.I):continue
        d=parse_date(m.group())
        if d:found.add(d)
    return found

def walk_reporting(text):
    m=re.search(r'\b(?:reporting time|time of reporting|interview time|time of interview)\s*[:–-]?\s*((?:\d{1,2}(?:[:.]\d{2})?\s*(?:a\.?m\.?|p\.?m\.?))|(?:[01]?\d|2[0-3]):[0-5]\d(?:\s*hrs?)?)',text,re.I)
    return clean(m.group(1)) if m else ''


class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not origin_ok(newurl,req.full_url): raise ValueError('Cross-origin redirect refused')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class DetailHTML(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]; self.json=[]; self.skip=0; self.ld=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','noscript'): self.skip+=1
        if tag=='script' and a.get('type','').lower()=='application/ld+json': self.ld=[]
        if tag in ('p','br','li','h1','h2','h3','h4','tr','div'): self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag=='script' and self.ld is not None:
            try: self.json.append(json.loads(''.join(self.ld)))
            except (ValueError,TypeError): pass
            self.ld=None
        if tag in ('script','style','noscript'): self.skip=max(0,self.skip-1)
        if tag in ('p','li','h1','h2','h3','h4','tr','div'): self.parts.append('\n')
    def handle_data(self,data):
        if self.ld is not None:self.ld.append(data)
        if not self.skip:self.parts.append(data+' ')

def postings(obj):
    if isinstance(obj,list):
        for x in obj: yield from postings(x)
    if isinstance(obj,dict):
        t=obj.get('@type',[]); t=[t] if isinstance(t,str) else t
        if isinstance(t,list) and 'JobPosting' in t: yield obj
        if '@graph' in obj: yield from postings(obj['@graph'])

def html_detail(s):
    p=DetailHTML();p.feed(s);return clean(' '.join(p.parts)), [j for obj in p.json for j in postings(obj)]

def extract_payload(payload,content_type):
    if payload.startswith(b'%PDF-'):
        # Poppler reads only bounded text pages, never executes document scripts.
        result=subprocess.run(['pdftotext','-f','1','-l','15','-layout','-','-'],input=payload,capture_output=True,timeout=8,check=True)
        return clean(result.stdout.decode('utf-8','replace')), []
    if 'html' not in content_type and b'<html' not in payload[:1000].lower(): raise ValueError('Unsupported detail document')
    return html_detail(payload.decode('utf-8','replace'))

class Reader:
    def __init__(self): self.opener=urllib.request.build_opener(SameHostRedirect());self.robots={};self.robots_diagnostics={};self.count=0
    def raw(self,url,limit):
        # One bounded retry for transient failures only. Never retry an access denial,
        # rate limit, invalid response, redirect refusal or certificate verification failure.
        try:
            return self._raw_once(url,limit)
        except urllib.error.HTTPError as e:
            if e.code not in (500,502,503,504) or (e.headers and e.headers.get('Retry-After')):raise
        except urllib.error.URLError as e:
            import ssl
            if isinstance(e.reason,ssl.SSLCertVerificationError):raise
        except (TimeoutError, ConnectionResetError):
            pass
        time.sleep(1)
        return self._raw_once(url,limit)
    def _raw_once(self,url,limit):
        req=urllib.request.Request(url,headers={'User-Agent':AGENT,'Accept':'text/html,application/pdf,text/plain'})
        with self.opener.open(req,timeout=10) as r:
            if not origin_ok(r.url,url): raise ValueError('Redirect refused')
            data=r.read(limit+1)
            if len(data)>limit: raise ValueError('Document exceeds safe limit')
            return data,r.headers.get('Content-Type','')
    def allowed(self,url):
        p=urllib.parse.urlsplit(url); base=f'{p.scheme}://{p.netloc}'
        if base not in self.robots:
            rp=urllib.robotparser.RobotFileParser()
            try:
                data,kind=self.raw(base+'/robots.txt',500_000)
                if 'html' in kind or data.lstrip().lower().startswith(b'<'):raise ValueError('Non-robots response')
                rp.parse(data.decode('utf-8','replace').splitlines());self.robots[base]=rp
            except urllib.error.HTTPError as e:
                # Explicit missing robots file is not an access denial. 401/403/429,
                # 5xx and transport errors all remain fail-closed.
                self.robots[base]=True if e.code in (404,410) else None
                if self.robots[base] is None: self.robots_diagnostics[base]=f'robots.txt HTTP {e.code}; access not attempted'
            except ValueError as e:
                self.robots[base]=None;self.robots_diagnostics[base]=f'robots.txt invalid or redirected ({str(e)[:100]}); access not attempted'
            except Exception as e:
                self.robots[base]=None;self.robots_diagnostics[base]=f'robots.txt unavailable ({type(e).__name__}); access not attempted'
        rp=self.robots[base];return rp is True or bool(rp and rp.can_fetch(AGENT,url))
    def access_reason(self,url):
        if self.allowed(url): return None
        p=urllib.parse.urlsplit(url);base=f'{p.scheme}://{p.netloc}'
        return self.robots_diagnostics.get(base,'robots.txt explicitly disallows this path; access not attempted')
    def detail(self,url):
        reason=self.access_reason(url)
        if reason: raise ValueError(reason)
        self.count+=1
        return extract_payload(*self.raw(url,MAX_BYTES))

def qualification_block(text):
    # Start only at an explicit criteria label, not an incidental keyword in job duties.
    for m in re.finditer(r'\b'+QUAL_LABEL+r'\s*(?:[:–—-]|(?=(?:[•●▪]|\(?[0-9]+[.)]|(?:only|a |an |the |minimum|bachelor|master|degree|MBBS|BDS|MPH|PhD|enrolled|students?|graduate|postgraduate|at least)\b)))',text,re.I):
        block=text[m.end():m.end()+1800]
        stop=re.search(r'\b(?:how to apply|application procedure|job responsibilities|key responsibilities|remuneration|work location|salary|selection process|age limit|desirable qualifications?|preferred qualifications?)\b',block,re.I)
        if stop: block=block[:stop.start()]
        if len(block)>=30 and EDUCATION.search(block): return block
    return ''

def degree_tags(block):
    # Mentions are pathways, not a decision that a person qualifies. Exclude expressly negative contexts.
    tags=[]
    for name,pat in DEGREES.items():
        for m in re.finditer(pat,block,re.I):
            around=block[max(0,m.start()-35):m.end()+40]
            if not re.search(r'\b(?:not eligible|not accepted|not considered|not required|excluded|ineligible)\b',around,re.I): tags.append(name);break
    return tags

def single_title(title):
    return 12<=len(title)<=220 and ROLE.search(title) and RELEVANCE.search(title) and not re.search(r'\b(?:various|multiple|several)\s+(?:posts?|positions?|vacanc)|\bpositions\s+of\b|\bposts\s+of\b|\b(?:corrigendum|cancellation|result|shortlist|interview schedule|extension notice|merit list)\b',title,re.I)

def row_title(candidate):
    cells=candidate.get('cells',[]);source=candidate['source']
    if source=='NHSRC' and len(cells)>=4:
        return clean(cells[1]),parse_date(cells[3])
    if candidate.get('aiims_live_notice') and len(cells)>=6 and cells[5].strip().lower() in ('live','open','active'):
        return clean(cells[1]),parse_date(cells[3])
    if source=='ICMR' and len(cells)>=6 and cells[3].strip().lower()=='open':
        title=clean(cells[1]); title=re.sub(r'^advertisement\s+(?:\([^)]{1,110}\)\s*)?(?:for\s+(?:engagement\s+of|recruitment\s+of|the position of|position of)\s+)?','',title,flags=re.I)
        return title,parse_date(cells[5])
    title=clean(candidate.get('title',''))
    if not title:
        plausible=[clean(v) for v in cells if single_title(clean(v))]
        if len(plausible)==1:title=plausible[0]
    return title,None

def choose_post(postings_,hint):
    if len(postings_)!=1:return None
    p=postings_[0];title=clean(p.get('title','')) if isinstance(p.get('title'),str) else ''
    if not single_title(title):return None
    if hint and normalized(title)!=normalized(hint) and normalized(hint) not in normalized(title):return None
    return p

def verify(candidate, source, body, structured, day, url, diagnostic=None):
    def reject(reason):
        if diagnostic is not None:diagnostic.append(reason)
        return None
    hint, listed_deadline=row_title(candidate)
    if CLOSED.search(body):return reject('closed notice')
    events=interview_dates(body)
    if WALK_IN.search(body) and (re.search(r'\b(?:walk[\s-]*in interview|interview)\s+(?:has been |is )?(?:cancelled|postponed|rescheduled)\b',body,re.I) or len(events)>1):return reject('cancelled or ambiguous walk-in schedule')
    event=next(iter(events)) if events else None
    offline=bool(OFFLINE.search(body))
    # Multiple structured postings or clearly multi-post advertisements need
    # role-specific qualification/date matching, never whole-document inference.
    if len(structured)>1:return reject('multiple roles in official notice')
    if re.search(r'\b(?:various|multiple|several)\s+(?:posts?|positions?|vacancies)\b|\b(?:following (?:two|three|four|five|[2-9]) (?:posts?|positions?|vacancies))\b',body,re.I):return reject('multiple roles in official notice')
    post=choose_post(structured,hint)
    if post:
        title=clean(post['title']); raw_date=post.get('validThrough','')
        if not isinstance(raw_date,str):return reject('structured deadline missing')
        deadline=parse_date(raw_date[:10]); q=post.get('qualifications','');e=post.get('educationRequirements','')
        if isinstance(e,dict):e=e.get('credentialCategory','')
        criteria=clean(' '.join(x for x in (q,e) if isinstance(x,str))) or qualification_block(body)
        if listed_deadline and listed_deadline not in (deadline,event):return reject('deadline disagreement')
        # If the body shows a date too, it must not contradict structured expiry.
        dates=explicit_deadlines(body)
        if dates and dates!={deadline}:return reject('deadline disagreement')
    else:
        title=hint
        if not single_title(title):return reject('title not specific or relevant')
        norm_title=normalized(title);norm_body=normalized(body)
        if norm_title not in norm_body:
            # For titles with departmental suffixes or PDF wrapping, require the
            # complete role and discipline phrase after removing only known suffixes.
            core=normalized(re.sub(r',?\s*(?:RCH\s*,?\s*)?MoHFW\s*$', '', title, flags=re.I))
            if len(core.split())<3 or core not in norm_body:return reject('title not matched in notice')
        dates=explicit_deadlines(body)
        if len(dates)==1:deadline=next(iter(dates))
        elif not dates and event:deadline=event
        elif not dates and listed_deadline and candidate.get('explicit_table_deadline') is True and source['name']=='NHSRC' and listed_deadline in {parse_date(m.group()) for m in DATE_RE.finditer(body)}:
            # The official table explicitly labels Last Date; the document must
            # contain the same date, even if PDF line layout obscures its label.
            deadline=listed_deadline
        else:return reject('missing or ambiguous closing date')
        if listed_deadline and listed_deadline not in (deadline,event):return reject('deadline disagreement')
        criteria=qualification_block(body)
    if event and deadline:deadline=min(deadline,event)
    if not deadline or deadline<day:return reject('deadline has passed')
    if WALK_IN.search(body) and not event:return reject('walk-in date missing or unreadable')
    if not criteria or not EDUCATION.search(criteria):return reject('qualification section not readable')
    tags=degree_tags(criteria)
    if not tags and not INTERNSHIP.search(title):return reject('no supported degree in qualification section')
    if DOCTORAL.search(title) and not POSTDOCTORAL.search(title) and not re.search(r'\b(?:requires?|must have|hold)\b.{0,35}\bPhD\b',criteria,re.I): tags=[t for t in tags if t!='PhD']
    if not tags:tags=['Other relevant qualifications']
    # Require an explicit application instruction or a JobPosting with direct application eligibility.
    if not re.search(r'\b(?:how to apply|apply online|online application|applications? (?:will be|are|must be|should be|can be)|submit (?:your |the )?application|apply now|application procedure|application form|send (?:your |the )?application)\b',body,re.I) and not (event or offline or (post and post.get('directApply') is True)):return reject('application instructions not readable')
    if not source_origin_ok(url,source):return reject('official host mismatch')
    category='internship' if INTERNSHIP.search(title) else 'fellowship' if FELLOWSHIP.search(title) else 'job'
    org='National Health Systems Resource Centre' if source['name']=='NHSRC' else source['name']
    location='See official notice';state='Check notice';region=source.get('region') or ('Worldwide' if source['name'] in ('UNFPA careers','UNICEF vacancies','WHO internship vacancies') else 'India');state=source.get('state','Worldwide / check notice' if region=='Worldwide' else 'Check notice')
    if re.search(r'\b(?:work location|place of posting|duty station|job location)\s*[:–-]?\s*new delhi\b',body,re.I): location='New Delhi';state='Delhi'
    kind='Postdoctoral' if POSTDOCTORAL.search(title) else 'PhD / Doctoral' if DOCTORAL.search(title) else 'Scholarship' if SCHOLARSHIP.search(title) else 'Fellowship' if category=='fellowship' else 'Walk-in' if event else 'Contractual' if re.search(r'\b(?:contractual basis|contract position|fixed[- ]term)\b',body,re.I) else 'Permanent' if re.search(r'\b(?:permanent post|regular basis)\b',body,re.I) else 'Project based' if re.search(r'\bproject\b',title,re.I) else 'Check notice'
    description='The official qualification section mentions '+', '.join(tags)+'. Read the complete education, experience, age and combination requirements in the original notice; tags do not establish individual eligibility.'
    # Keep the official detail as the application instructions, never guess a portal URL.
    apply=source['url'] if source['name']=='NHSRC' else url
    ident='auto-'+hashlib.sha256((canonical(url)+'|'+normalized(title)).encode()).hexdigest()[:20]
    mode='Walk-in / direct interview' if event else 'Offline application' if offline else 'See official application instructions'
    note='Date checked from the official notice; verify exact time and current status before applying.'
    if deadline==day:note+=' Closing today; check the official cutoff before applying.'
    label='Official application instructions'
    if event:
        reporting=walk_reporting(body)
        note='Walk-in interview: '+event+('. Reporting/interview time: '+reporting if reporting else '')+'. '+('Advance application closes '+deadline+'. ' if deadline<event else '')+'Confirm exact reporting cutoff, venue, required documents and current status in the official notice before travel.'
        label='Official walk-in notice / form'
    elif offline:
        note='Offline application: check the original form, submission address, required documents and receipt cutoff in the official notice.'
        label='Official offline notice / form'
    base={'application_mode':mode,'verification_method':METHOD,'auto_source':source['name'],'verified':day,'id':ident,'deadline':deadline}
    if event:base['interview_date']=event
    if event and reporting:base['reporting_time']=reporting
    if category=='internship':
        return category,dict(base,title=title,org=org,region=region,field='Public health / related discipline',eligibility=description,funding='See official notice',window=note if event or offline else 'Applications close '+deadline,status='Automatically checked call',url=url,apply=apply)
    return category,dict(base,title=title,organization=org,sector=source.get('sector','International organisation' if region=='Worldwide' else 'Research'),type=kind,state=state,location=location,degree=tags,eligibility=description,experience='See full official criteria',salary='See official notice',deadline_note=note,notification=url,apply=apply,apply_label=label,status='active')

def verify_group_notice(candidate, source, body, structured, day, url):
    """Verify a recruitment notice without guessing qualifications across roles."""
    if not candidate.get('broad_notice') or not source.get('notice_wide') or structured or not source_origin_ok(url,source):return None
    if CLOSED.search(body) or re.search(r'\b(?:result notice|merit list|list of shortlisted candidates|interview\s+(?:is|has been)\s+(?:cancelled|postponed))\b',body,re.I):return None
    if not (RELEVANCE.search(body) and ROLE.search(body) and EDUCATION.search(body)):return None
    dates=explicit_deadlines(body); events=interview_dates(body)
    if len(dates)==1:deadline=next(iter(dates))
    elif not dates and len(events)==1:deadline=next(iter(events))
    else:return None
    listed=candidate.get('deadline_candidate') if candidate.get('explicit_table_deadline') else None
    if listed and listed!=deadline:return None
    if deadline<day:return None
    if not re.search(r'\b(?:applications? (?:are|is) invited|invited to apply|application form|how to apply|walk[\s-]*in interview)\b',body,re.I):return None
    summary=clean(candidate.get('title') or next((x for x in candidate.get('cells',[]) if len(x)>25),candidate.get('summary','')))
    if len(summary)<15:return None
    title='Official recruitment notice – '+summary[:180]
    ident='auto-notice-'+hashlib.sha256(canonical(url).encode()).hexdigest()[:20]
    return 'job',dict(id=ident,title=title,organization=source['name'],sector=source.get('sector','Government'),type='Check notice',state=source.get('state','Check notice'),location='See official notice',degree=['Other relevant qualifications'],eligibility='Official recruitment notice; separate posts and qualifications may be listed. Open the original notice for role-specific eligibility, salary, age and experience. No blanket MPH eligibility is implied.',experience='See role-specific criteria in official notice',salary='See official notice',deadline=deadline,deadline_note='Official closing/interview date checked; confirm exact cutoff and instructions in the notice.',notification=url,apply=url,apply_label='Official notice / application instructions',verified=day,status='active',verification_method=METHOD,auto_source=source['name'])

def collect(fresh, sources, day, budget=220, max_details=80, reader=None):
    """Only current-run candidates; caps prevent free runner overruns. Never retry blocked hosts."""
    reader=reader or Reader(); started=time.monotonic(); jobs=[];interns=[]; checked=0; failures=0; seen=set(); accepted=set(); outcomes=[]
    mapping={s['name']:s for s in sources}
    # Round-robin opportunity categories; prioritize precise titles; no stale queue inputs.
    candidates=[]
    for c in fresh:
        source=mapping.get(c['source']);hint,_=row_title(c)
        if source and (c.get('broad_notice') or single_title(hint) or (hint and ROLE.search(hint) and RELEVANCE.search(hint))): candidates.append((c,source))
    # Interleave official sources to avoid exhausting the detail budget on one institution.
    from collections import defaultdict, deque
    buckets=defaultdict(deque)
    def priority(pair):
        c=pair[0];deadline=c.get('deadline_candidate')
        # Confirming today's/near-term deadlines first prevents large undated historical archives
        # from exhausting the scan. Within each tier, rotate unattempted/oldest first.
        tier=0 if deadline==day else 1 if deadline else 2
        return (tier,c.get('last_attempt',''),deadline or '9999',-int((c.get('posted_candidate') or '0000-00-00').replace('-','')))
    for c,s in sorted(candidates,key=priority): buckets[s['name']].append((c,s))
    candidates=[]
    while buckets:
        for name in list(buckets):
            candidates.append(buckets[name].popleft())
            if not buckets[name]: del buckets[name]
    candidates.sort(key=lambda pair: priority(pair)[:2])
    for c,source in candidates:
        if time.monotonic()-started>budget or checked>=max_details:break
        urls=c.get('official_links',[])
        # Prefer an actual notice PDF to general listings, but try another official
        # detail link if the first cannot be read. Budget applies to every attempt.
        urls=sorted(urls,key=lambda u:0 if re.search(r'\.pdf(?:$|[?#])|/web/content/',u,re.I) else 1)
        for url in urls[:3]:
            if checked>=max_details or time.monotonic()-started>budget:break
            if not source_origin_ok(url,source) or canonical(url)==canonical(source['url']) or canonical(url) in seen:continue
            seen.add(canonical(url));checked+=1
            try:
                body,structured=reader.detail(url); diagnostic=[]; result=verify(c,source,body,structured,day,url,diagnostic) or verify_group_notice(c,source,body,structured,day,url)
                outcomes.append({'source':source['name'],'id':c.get('id',''), 'url':canonical(url), 'result':'checked' if result else diagnostic[0] if diagnostic else 'incomplete'})
                if result:
                    category,record=result;accepted.add(canonical(url));(interns if category=='internship' else jobs).append(record)
                    break
            except Exception:failures+=1;outcomes.append({'source':source['name'],'id':c.get('id',''),'url':canonical(url),'result':'official detail inaccessible or unreadable'})
    return jobs,interns,accepted,{'detail_checks':checked,'detail_failures':failures,'auto_jobs':sum(x['type']!='Fellowship' for x in jobs),'auto_fellowships':sum(x['type']=='Fellowship' for x in jobs),'auto_internships':len(interns),'scanner_limit':max_details,'eligible_candidates':len(candidates),'deferred_candidates':max(0,len(candidates)-len({o['id'] for o in outcomes})),'outcomes':outcomes}

def merge_manual(existing,new,link_key):
    """Refresh machine records only. Preserve reviewed records byte-for-byte and dedupe by official link."""
    manual=[x for x in existing if x.get('verification_method')!=METHOD]; used={canonical(x[link_key]) for x in manual}
    result=list(manual)
    for x in new:
        k=canonical(x[link_key]);
        if k not in used:result.append(x);used.add(k)
    return result

def retain_open_verified(existing,new,link_key,day,closed_urls=(),kind='job'):
    """Do not equate a skipped or failed recheck with an official closure."""
    result=merge_manual(existing,new,link_key)
    used={canonical(x[link_key]) for x in result}
    closed=set(closed_urls)
    for x in existing:
        url=canonical(x[link_key])
        if x.get('verification_method')!=METHOD or url in used or url in closed or x.get('archive_reason') or x.get('status')=='archived' or x.get('deadline','')<day:
            continue
        entry=dict(x)
        if kind=='job':
            entry['deadline_note']=entry.get('deadline_note','').split(' Latest recheck:')[0]+' Latest recheck: not confirmed this scan; check the official notice for changes.'
        else:
            entry['status']='Previously checked; latest recheck unavailable'
        result.append(entry);used.add(url)
    return result

def merge_internship_history(existing,new,day,closed_urls=()):
    """Retain expired and temporarily unconfirmed dated calls outside Open."""
    active=retain_open_verified(existing,new,'url',day,closed_urls,kind='internship')
    ids={x.get('id') for x in active if x.get('id')}
    urls={canonical(x['url']) for x in active}
    for x in existing:
        if x.get('verification_method')!=METHOD or x.get('id') in ids or canonical(x['url']) in urls:
            continue
        reason='expired' if x.get('deadline','')<day else 'officially-closed' if canonical(x['url']) in closed_urls else 'not-reconfirmed'
        active.append(dict(x,archive_reason=reason,status='Expired call' if reason=='expired' else 'Officially closed' if reason=='officially-closed' else 'Previously checked — not reconfirmed'))
        urls.add(canonical(x['url']))
    return active
