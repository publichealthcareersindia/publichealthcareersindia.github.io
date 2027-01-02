#!/usr/bin/env python3
"""Conservative hourly official-source discovery, archival and validation."""
import json, re, hashlib, sys, urllib.request, urllib.parse, urllib.robotparser
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path
from html.parser import HTMLParser
import verify
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'dist/data'
AGENT='TrilokPublicHealthCareersBot/1.0'
READER=verify.Reader()
def read(p): return json.loads(p.read_text())
def write(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def now(): return datetime.now(ZoneInfo('Asia/Kolkata'))
def canonical(url):
    p=urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/'),p.query,''))
def key(j): return (re.sub(r'\W','',j['title'].lower()),re.sub(r'\W','',j['organization'].lower()),canonical(j['notification']))
def dedupe(rows):
    found={}; ids=set()
    for j in rows:
        if j['id'] in ids: continue
        ids.add(j['id']); found.setdefault(key(j),j)
    return list(found.values())
def expired_by(j,today,instant=None):
    if j.get('deadline_at'):
        cutoff=datetime.fromisoformat(j['deadline_at'])
        if instant is not None:return instant>=cutoff
        return cutoff.astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat()<today
    return j['deadline']<today

def archive(active,old,today,instant=None):
    keep=[]; expired=list(old)
    for j in dedupe(active):
        past=expired_by(j,today,instant)
        if j.get('status')=='archived' or past:
            expired.append(dict(j,status='archived',archive_reason='expired' if past else j.get('archive_reason','archived')))
        else: keep.append(j)
    ids={j['id'] for j in keep}; keys={key(j) for j in keep}
    return keep,[j for j in dedupe(expired) if j['id'] not in ids and key(j) not in keys]
def validate(j):
    required=['id','title','organization','sector','type','state','location','degree','eligibility','experience','deadline','notification','apply','verified','status']
    for field in required:
        if not j.get(field): raise ValueError('Missing '+field)
    for field in ['deadline','verified']: date.fromisoformat(j[field])
    if j.get('deadline_at'):
        cutoff=datetime.fromisoformat(j['deadline_at'])
        if cutoff.tzinfo is None or cutoff.date().isoformat()!=j['deadline']: raise ValueError('Invalid exact deadline')
    if not set(j['degree'])<= {'Biostatistics / Epidemiology', 'MD Community Medicine', 'Health Management', 'MPH', 'MBBS', 'PhD', 'BDS', 'AYUSH', 'Other relevant qualifications', 'BSc Nursing', 'MSc Nursing'}: raise ValueError('Unsupported qualification')
    for field in ['notification','apply']:
        p=urllib.parse.urlsplit(j[field])
        if p.scheme!='https' or not p.hostname or p.username: raise ValueError('Unsafe official URL')
    if j['status'] not in ('active','archived'): raise ValueError('Bad status')
    return j
class Rows(HTMLParser):
    def __init__(self): super().__init__(); self.rows=[]; self.row=None; self.cell=None; self.links=[]; self.anchor=None
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='tr': self.row=[]; self.links=[]
        if tag in ('td','th') and self.row is not None: self.cell=[]
        if tag=='a' and self.row is not None and attrs.get('href'): self.anchor=attrs['href']; self.links.append(self.anchor)
    def handle_data(self,data):
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:
            self.rows.append((self.row,self.links));self.row=None;self.cell=None
def is_aiims_jodhpur_source(source):
    return urllib.parse.urlsplit(source['url']).hostname in ('aiimsjodhpur.edu.in','www.aiimsjodhpur.edu.in') and (urllib.parse.urlsplit(source['url']).path.endswith('-rec.php') or urllib.parse.urlsplit(source['url']).path in ('/phd-course.php','/sph.php'))

def parse_aiims_jodhpur(html,source,today):
    parser=Rows();parser.feed(html); candidates=[]; header=False
    trusted={'aiimsjodhpur.edu.in','www.aiimsjodhpur.edu.in','rec.aiimsjodhpur.edu.in'}
    for cells,links in parser.rows:
        if len(cells)>=6 and 'subject' in cells[1].lower() and 'status' in cells[5].lower():
            header=True;continue
        if len(cells)<6 or cells[5].strip().lower() not in ('live','open','active'): continue
        if not cells[1].strip(): continue
        deadline=None
        for fmt in ('%d-%m-%Y','%d/%m/%Y','%Y-%m-%d','%d.%m.%Y','%d %b %Y','%d %B %Y'):
            try: deadline=datetime.strptime(cells[3],fmt).date().isoformat();break
            except ValueError: pass
        if deadline and deadline<today: continue
        official=[]
        for href in links:
            url=urllib.parse.urljoin(source['url'],href)
            p=urllib.parse.urlsplit(url)
            if p.scheme=='https' and p.hostname in trusted and not p.username and not re.search(r'login|signup|javascript:|#',url,re.I) and canonical(url)!=canonical(source['url']):
                official.append(url)
        official=list(dict.fromkeys(official))[:1]+[source['url']]
        ident=hashlib.sha256((source['name']+'|'+cells[0]+'|'+cells[1]).encode()).hexdigest()[:20]
        candidates.append({'id':ident,'source':source['name'],'summary':' | '.join(cells[:7]),'deadline_candidate':deadline,'official_links':list(dict.fromkeys(official)),'discovered':today,'review_required':True,'aiims_live_notice':True,'cells':cells[:7]})
    if not header and not candidates: raise RuntimeError('AIIMS recruitment table not recognized; official page requires manual review')
    return candidates

IIT_HEALTH = re.compile(r'\b(?:ICMR|mHealth|eHealth|healthcare|health care|medical statistics|clinical statistics|digital health|health data science|health technology|health systems|medical device|clinical research|population health)\b',re.I)
def iit_relevant(source_name, text):
    return not source_name.startswith('IIT ') or bool(verify.RELEVANCE.search(text) or IIT_HEALTH.search(text))

def iit_list_deadline(source_name,cells):
    # BHU's recruitment table has a separate final deadline cell; never infer
    # a year or closing date from a posting date or a relative deadline alone.
    if source_name.startswith('IIT BHU') and cells:
        dates={verify.parse_date(m.group()) for m in verify.DATE_RE.finditer(cells[-1])}
        dates.discard(None)
        if len(dates)==1:return next(iter(dates))
    return None

def broad_notice(source, text):
    return bool(source.get('notice_wide') and re.search(r'\b(?:recruitment|advertisement|vacanc(?:y|ies)|walk[\s-]*in|applications? invited|engagement)\b',text,re.I) and not NON_VACANCY.search(text))

def listing_date(cell):
    """Parse date-only cells and dates with display/sorting metadata; disagreement stays unknown."""
    value=verify.parse_date(cell)
    if value:return value
    matches=set()
    for m in re.finditer(r'(?<!\d)(?:20\d{2}\d{4}|\d{1,2}[-/][A-Za-z]{3,9}[-/]20\d{2}|[A-Za-z]{3,9}/\d{1,2}/20\d{2})\b',cell):
        token=m.group()
        for fmt in ('%Y%m%d','%d-%b-%Y','%d-%B-%Y','%d/%b/%Y','%b/%d/%Y','%B/%d/%Y'):
            try:matches.add(datetime.strptime(token,fmt).date().isoformat());break
            except ValueError:pass
    return next(iter(matches)) if len(matches)==1 else None

def closing_col(rows):
    return next((i for row,_ in rows for i,cell in enumerate(row) if re.fullmatch(r'(?:last date(?: of application| to apply)?|closing date|application deadline|end date)',cell.strip(),re.I)),None)

def expired_table_links(html,source,today):
    parser=Rows();parser.feed(html)
    idx=closing_col(parser.rows)
    if idx is None:return set()
    old=set();current=set()
    for cells,links in parser.rows:
        if len(cells)<=idx:continue
        deadline=listing_date(cells[idx])
        dest=old if deadline and deadline<today else current
        dest.update(canonical(urllib.parse.urljoin(source['url'],u)) for u in links)
    return old-current

def parse_rows(html,source,today):
    if is_aiims_jodhpur_source(source): return parse_aiims_jodhpur(html,source,today)
    parser=Rows();parser.feed(html); candidates=[]
    nhsrc_header=source['name']=='NHSRC' and any(len(row)>=4 and 'job application title' in row[1].lower() and 'last date' in row[3].lower() for row,_ in parser.rows)
    explicit_col=closing_col(parser.rows) if source.get('notice_wide') else None
    for cells,links in parser.rows:
        raw=' | '.join(cells)
        if not iit_relevant(source['name'],raw):continue
        if not (broad_notice(source,raw) or verify.RELEVANCE.search(raw) or re.search(r'internship|dissertation|fellowship|\bfellow\b|public.health|community.medicine|preventive.{0,8}social.medicine|\bpsm\b|health.policy|adolescent.health|epidemiolog|biostat|health.system|health.research|community.health|health.program|health.management|health.promotion|health.econom|maternal.health|child.health|nutrition|disease.surveillance|tuberculosis|immunization|vaccination|\bncd\b|monitoring.{0,10}evaluation|project.research|research.scientist|project.nurse|scientist|consultant|project.position|research.position|project.technical.support|field.investigator|doctoral|studentship|scholarship|\bPhD\b',raw,re.I)): continue
        if re.search(r'\bclosed\b|\bcancelled\b|\bexpired\b|\bwithdrawn\b',raw,re.I): continue
        if source['name']=='ICMR' and (len(cells)<6 or cells[3].strip().lower()!='open'): continue
        dates=[]
        for cell in cells:
            for fmt in ('%d/%m/%Y','%d-%m-%Y','%b. %d, %Y','%b %d, %Y','%B %d, %Y','%Y-%m-%d','%d %b %Y','%d %B %Y','%d.%m.%Y'):
                try: dates.append(datetime.strptime(cell,fmt).date().isoformat());break
                except ValueError: pass
        explicit_date=listing_date(cells[explicit_col]) if explicit_col is not None and len(cells)>explicit_col else None
        deadline=explicit_date if explicit_col is not None else iit_list_deadline(source['name'],cells) or (None if source.get('notice_wide') else max(dates,default=''))
        posted=max((d for cell in cells for d in [listing_date(cell)] if d and d<=today),default=None)
        if deadline and deadline<today: continue
        official=[]
        for link in links:
            url=urllib.parse.urljoin(source['url'],link)
            p=urllib.parse.urlsplit(url)
            if verify.source_origin_ok(url,source) and not re.search(r'login|signup|javascript:',url,re.I): official.append(url)
        if not official: continue
        ident=hashlib.sha256((source['name']+'|'+canonical(official[0])+'|'+raw).encode()).hexdigest()[:20]
        candidates.append({'id':ident,'source':source['name'],'summary':raw,'deadline_candidate':deadline or None,'official_links':list(dict.fromkeys(official)),'discovered':today,'review_required':True,'cells':cells[:8],'explicit_table_deadline':nhsrc_header or bool(explicit_date),'broad_notice':broad_notice(source,raw),'posted_candidate':posted})
    return candidates
def get(url):
    data,kind=READER.raw(url,2_000_000)
    return data.decode('utf-8',errors='replace')
def permitted(url):
    return READER.allowed(url)
def main():
    day=now().date().isoformat()
    active=read(DATA/'jobs.json'); old=read(DATA/'archive.json')
    for j in active+old: validate(j)
    active,old=archive(active,old,day,now())
    write(DATA/'jobs.json',active);write(DATA/'archive.json',old)
    if '--validate-only' in sys.argv: return
    pending=ROOT/'review_queue.json'
    queue={j['id']:j for j in read(pending) if not j.get('deadline_candidate') or j['deadline_candidate']>=day}
    reports=[]; fresh=[]
    # Parallelize distinct hosts only; each host's pages are checked serially.
    # Thread-local readers avoid sharing mutable robots caches or openers.
    groups=defaultdict(list)
    for source in read(DATA/'sources.json'):
        if source['scan']: groups[urllib.parse.urlsplit(source['url']).hostname].append(source)
    def scan_host(sources):
        reader=verify.Reader(); completed=[]
        for source in sources:
            try:
                reason=reader.access_reason(source['url'])
                if reason: raise RuntimeError(reason)
                raw,kind=reader.raw(source['url'],2_000_000)
                page=raw.decode('utf-8',errors='replace')
                rows=parse_rows(page,source,day)
                # For an official status table, do not rediscover closed notices from generic anchors.
                if not is_aiims_jodhpur_source(source): rows+=opportunity_links(page,source,day)
                old_links=expired_table_links(page,source,day)
                rows=[j for j in rows if canonical(j['official_links'][0]) not in old_links]
                completed.append((source,rows,{'source':source['name'],'status':'scanned','candidates':len(rows),'note':'No matching notices parsed; check employer page if vacancies are expected' if not rows else 'Recruitment candidates extracted','expired_table_links':sorted(old_links)}))
            except Exception as e:
                completed.append((source,[],{'source':source['name'],'status':'skipped','reason':str(e)[:220]}))
        return completed
    with ThreadPoolExecutor(max_workers=5) as executor:
        for completed in executor.map(scan_host,groups.values()):
            for source,rows,report in completed:
                old_links=set(report.get('expired_table_links',[]))
                fresh.extend(rows); reports.append(report)
                if old_links:queue={k:v for k,v in queue.items() if v['source']!=source['name'] or not v.get('official_links') or canonical(v['official_links'][0]) not in old_links}
                if report['status']=='scanned' and is_aiims_jodhpur_source(source):
                    queue={k:v for k,v in queue.items() if v['source']!=source['name']}
                for j in rows:
                    prior=queue.get(j['id'],{})
                    queue[j['id']]=dict(j,**({'last_attempt':prior['last_attempt']} if prior.get('last_attempt') else {}))
    write(pending,list(queue.values()))
    write(DATA/'discovered.json',list(queue.values()))
    ok=sum(r['status']=='scanned' for r in reports)
    write(DATA/'status.json',{'last_run':now().isoformat(),'results':reports,'note':f'{ok}/{len(reports)} configured sources scanned; {len(reports)-ok} unavailable or blocked. Official notices that pass automatic checks are published; remaining leads are unverified. Other sources are directory-only.'})
    return fresh
NON_VACANCY = re.compile(r'\b(?:selection list|merit list|shortlisted candidates?|list of shortlisted|eligibility list|list of eligible|interview schedule|interview results?|selection results?|result notice|final result|postponement of (?:the )?interview|cancellation of (?:the )?(?:recruitment|interview)|admit cards?|document verification notice)\b',re.I)
def clean_discovered(rows, day):
    unique = {}
    for j in rows:
        raw = j['summary']
        if not iit_relevant(j['source'],raw):continue
        if NON_VACANCY.search(raw) and not j.get('aiims_live_notice'): continue
        if j.get('aiims_live_notice'):
            if not j.get('deadline_candidate') or j['deadline_candidate']>=day:
                unique[(j['source'],j['id'])]=j
            continue
        if re.search(r'graphic designer|administrative officer|information technology \(IT\)|PFMS', raw, re.I) and not re.search(r'public.health|community.medicine|epidemiolog|health.policy', raw, re.I):
            continue
        dates=[]
        for m in re.finditer(r'(?<!\d)(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(20\d{2})(?!\d)',raw):
            try: dates.append(date(int(m[3]),int(m[2]),int(m[1])).isoformat())
            except ValueError: pass
        deadline=iit_list_deadline(j['source'],j.get('cells',[])) or j.get('deadline_candidate')
        if not deadline and not j.get('cells') and not j.get('broad_notice'):deadline=max(dates,default=None)
        if deadline and deadline<day: continue
        links=j.get('official_links',[])
        if not links: continue
        key=(j['source'],canonical(links[0]))
        # Prefer an explicit source-table row over an anchor-only discovery.
        # A generic title link must not erase the table's status, date or PDF links.
        record=dict(j,deadline_candidate=deadline)
        prev=unique.get(key)
        if prev is not None and prev.get('last_attempt') and not record.get('last_attempt'):record['last_attempt']=prev['last_attempt']
        if prev is not None and record.get('last_attempt') and not prev.get('last_attempt'):prev['last_attempt']=record['last_attempt']
        if prev is None or (bool(record.get('explicit_table_deadline')),bool(record.get('cells')),len(record.get('official_links',[]))) > (bool(prev.get('explicit_table_deadline')),bool(prev.get('cells')),len(prev.get('official_links',[]))):
            unique[key]=record
    return list(unique.values())

def opportunity_links(html, source, day, only_training=False):
    class Anchors(HTMLParser):
        def __init__(self): super().__init__(); self.href=None; self.words=[]; self.items=[]
        def handle_starttag(self,tag,attrs):
            if tag=='a': self.href=dict(attrs).get('href');self.words=[]
        def handle_data(self,data):
            if self.href: self.words.append(data)
        def handle_endtag(self,tag):
            if tag=='a' and self.href:
                self.items.append((self.href,' '.join(' '.join(self.words).split())));self.href=None
    p=Anchors();p.feed(html);result=[]; old_links=expired_table_links(html,source,day)
    for href,title in p.items:
        if only_training and not (verify.INTERNSHIP.search(title) or verify.FELLOWSHIP.search(title)): continue
        if not broad_notice(source,title) and (not verify.ROLE.search(title) or not (verify.RELEVANCE.search(title) or (source['name'].startswith('IIT ') and IIT_HEALTH.search(title)))): continue
        if len(title)<18 or len(title)>700 or NON_VACANCY.search(title): continue
        url=urllib.parse.urljoin(source['url'],href)
        up=urllib.parse.urlsplit(url)
        if not verify.source_origin_ok(url,source) or canonical(url) in old_links: continue
        if not re.search(r'/job[s]?/|jobdetail|/vacanc(?:y|ies)(?:/|\.aspx)|/career[s]?/|/upload|/internship/|/fellowship/|/project/|/phd-opportunities/|/funding-scholarships/|/notice/|\.pdf|/web/content/|advertiseview\.jsp|/notices/|/recruitments/|/project[_-]positions|/career/|/careers/|/documents/|/document/|vacancies-desc\.php|/recruitment-for-|/advertisements-for-',url,re.I): continue
        result.append(dict(id=hashlib.sha256(canonical(url).encode()).hexdigest()[:20],source=source['name'],summary=title,deadline_candidate=None,official_links=[url],discovered=day,review_required=True,title=title,broad_notice=broad_notice(source,title)))
    return result

if __name__=='__main__':
    fresh=main()
    if '--validate-only' not in sys.argv:
        day=now().date().isoformat()
        q=ROOT/'review_queue.json'
        all_rows=clean_discovered(read(q),day)
        interns=[j for j in all_rows if re.search(r'\bintern(?:ship)?\b|dissertation',j['summary'],re.I)]
        jobs=[j for j in all_rows if j not in interns]
        # Separate internship pages: scan only permitted official HTML links.
        reports=[]
        for source in read(DATA/'internship-sources.json'):
            try:
                reason=READER.access_reason(source['url'])
                if reason: raise RuntimeError(reason)
                page=get(source['url'])
                found=opportunity_links(page,source,day,only_training=True)
                interns.extend(j for j in found if verify.INTERNSHIP.search(j['summary']))
                jobs.extend(j for j in found if not verify.INTERNSHIP.search(j['summary']))
                fresh.extend(found)
                reports.append(dict(source=source['name'],status='scanned',candidates=len(found)))
            except Exception as e: reports.append(dict(source=source['name'],status='skipped',reason=str(e)[:180]))
        interns=clean_discovered(interns,day)
        jobs=clean_discovered(jobs,day)
        # Recheck pending notices and verified active calls. Source outages
        # are not evidence that an officially dated call has closed.
        sources=read(DATA/'sources.json')+read(DATA/'internship-sources.json')
        reviewed={verify.canonical(j['notification']) for j in read(DATA/'jobs.json') if j.get('verification_method')!=verify.METHOD}
        previous_jobs=read(DATA/'jobs.json')
        previous_interns=read(DATA/'internships.json')
        source_map={x['name']:x for x in sources}
        rechecks=[]
        for j in previous_jobs+previous_interns+read(DATA/'archive.json'):
            source=source_map.get(j.get('auto_source'))
            if not source or j.get('verification_method')!=verify.METHOD or j.get('deadline','')<day or j.get('archive_reason') not in (None,'not-reconfirmed'):continue
            url=j.get('notification') or j.get('url')
            title=j['title'].removeprefix('Official recruitment notice – ')
            rechecks.append(dict(id=hashlib.sha256(canonical(url).encode()).hexdigest()[:20],source=source['name'],summary=title,title=title,official_links=[url],deadline_candidate=j['deadline'],broad_notice=bool(source.get('notice_wide')),last_attempt=j.get('last_recheck_attempt',j.get('verified','')),discovered=day,review_required=True))
        candidates=clean_discovered(all_rows+fresh+rechecks,day)
        candidates=[j for j in candidates if not any(verify.canonical(u) in reviewed for u in j.get('official_links',[]))]
        aut_jobs,aut_interns,accepted,stats=verify.collect(candidates,sources,day,reader=READER)
        attempted={o['id'] for o in stats['outcomes']}
        for j in all_rows+jobs+interns:
            if j['id'] in attempted:j['last_attempt']=now().isoformat()
        closed_urls={o['url'] for o in stats['outcomes'] if o.get('url') and o['result']=='closed notice'}
        for report in read(DATA/'status.json')['results']:
            closed_urls.update(verify.canonical(u) for u in report.get('expired_table_links',[]))
        merged_jobs=verify.retain_open_verified(previous_jobs,aut_jobs,'notification',day,closed_urls)
        active_ids={j['id'] for j in merged_jobs}
        historical=read(DATA/'archive.json')+[dict(j,status='archived',archive_reason='officially-closed' if verify.canonical(j['notification']) in closed_urls else 'not-reconfirmed') for j in previous_jobs if j.get('verification_method')==verify.METHOD and j['id'] not in active_ids]
        historical=[dict(j,archive_reason='expired') if expired_by(j,day,now()) else j for j in historical]
        merged_jobs,historical=archive(merged_jobs,historical,day,now())
        write(DATA/'archive.json',historical)
        merged_interns=verify.merge_internship_history(previous_interns,aut_interns,day,closed_urls)
        attempted_urls={o['url'] for o in stats['outcomes'] if o.get('url')}
        for j in merged_jobs+merged_interns:
            if j.get('verification_method')==verify.METHOD and verify.canonical(j.get('notification') or j.get('url')) in attempted_urls:j['last_recheck_attempt']=now().isoformat()
        for j in merged_jobs: validate(j)
        write(DATA/'jobs.json',dedupe(merged_jobs))
        write(DATA/'internships.json',merged_interns)
        approved_links={verify.canonical(j['notification']) for j in merged_jobs}|{verify.canonical(j['url']) for j in merged_interns if j.get('deadline') and j['deadline']>=day and not j.get('archive_reason')}
        outcomes={o['id']:o['result'] for o in stats['outcomes']}
        def outstanding(items):
            return [dict(j,remark=outcomes.get(j['id'],'Not confirmed by an official detail check; consult the employer notice.')) for j in items if not any(verify.canonical(u) in accepted|approved_links for u in j.get('official_links',[]))]
        # Never relabel an incomplete candidate as a checked opportunity.
        write(q,outstanding(clean_discovered(all_rows+jobs+interns,day)))
        write(DATA/'discovered.json',outstanding(jobs))
        write(DATA/'internship-discovered.json',outstanding(interns))
        status=read(DATA/'status.json')
        stats['published_auto_jobs']=sum(j.get('verification_method')==verify.METHOD and j['type']!='Fellowship' for j in merged_jobs)
        stats['published_auto_fellowships']=sum(j.get('verification_method')==verify.METHOD and j['type']=='Fellowship' for j in merged_jobs)
        stats['published_auto_internships']=sum(j.get('verification_method')==verify.METHOD and not j.get('archive_reason') and j.get('deadline','')>=day for j in merged_interns)
        status['verification']=stats
        status['last_run']=now().isoformat()
        status['note'] += f" Automatic source checks this run: {stats['detail_checks']}; published {stats['published_auto_jobs']} jobs, {stats['published_auto_fellowships']} fellowships and {stats['published_auto_internships']} internships. Full applicant eligibility must still be checked against the notice."
        write(DATA/'status.json',status)
        write(DATA/'internship-status.json',dict(last_run=now().isoformat(),results=reports,verification=stats))

