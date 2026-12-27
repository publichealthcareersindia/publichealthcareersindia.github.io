#!/usr/bin/env python3
"""Conservative six-hour official-source discovery, archival and validation."""
import json, re, hashlib, sys, urllib.request, urllib.parse, urllib.robotparser
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'dist/data'
AGENT='TrilokPublicHealthCareersBot/1.0'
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
def archive(active,old,today):
    keep=[]; expired=list(old)
    for j in dedupe(active):
        if j.get('status')=='archived' or j['deadline']<today:
            expired.append(dict(j,status='archived'))
        else: keep.append(j)
    ids={j['id'] for j in keep}; return keep,[j for j in dedupe(expired) if j['id'] not in ids]
def validate(j):
    required=['id','title','organization','sector','type','state','location','degree','eligibility','experience','deadline','notification','apply','verified','status']
    for field in required:
        if not j.get(field): raise ValueError('Missing '+field)
    for field in ['deadline','verified']: date.fromisoformat(j[field])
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
    return urllib.parse.urlsplit(source['url']).hostname in ('aiimsjodhpur.edu.in','www.aiimsjodhpur.edu.in') and urllib.parse.urlsplit(source['url']).path.endswith('-rec.php')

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
        candidates.append({'id':ident,'source':source['name'],'summary':' | '.join(cells[:7]),'deadline_candidate':deadline,'official_links':list(dict.fromkeys(official)),'discovered':today,'review_required':True,'aiims_live_notice':True})
    if not header and not candidates: raise RuntimeError('AIIMS recruitment table not recognized; official page requires manual review')
    return candidates

def parse_rows(html,source,today):
    if is_aiims_jodhpur_source(source): return parse_aiims_jodhpur(html,source,today)
    parser=Rows();parser.feed(html); candidates=[]
    for cells,links in parser.rows:
        raw=' | '.join(cells)
        if not re.search(r'internship|dissertation|public.health|community.medicine|preventive.{0,8}social.medicine|\bpsm\b|health.policy|adolescent.health|epidemiolog|biostat|health.system|health.research|community.health|health.program|health.management|health.promotion|health.econom|maternal.health|child.health|nutrition|disease.surveillance|tuberculosis|immunization|vaccination|\bncd\b|monitoring.{0,10}evaluation|project.research|research.scientist|project.nurse|scientist|consultant|project.position|research.position',raw,re.I): continue
        if re.search(r'\bclosed\b|\bcancelled\b|\bexpired\b',raw,re.I): continue
        dates=[]
        for cell in cells:
            for fmt in ('%d/%m/%Y','%d-%m-%Y','%b. %d, %Y','%b %d, %Y','%B %d, %Y','%Y-%m-%d','%d %b %Y','%d %B %Y','%d.%m.%Y'):
                try: dates.append(datetime.strptime(cell,fmt).date().isoformat());break
                except ValueError: pass
        deadline=max(dates,default='')
        if deadline and deadline<today: continue
        official=[]
        for link in links:
            url=urllib.parse.urljoin(source['url'],link)
            p=urllib.parse.urlsplit(url)
            if p.scheme=='https' and p.netloc==urllib.parse.urlsplit(source['url']).netloc and not re.search(r'login|signup|javascript:',url,re.I): official.append(url)
        if not official: continue
        ident=hashlib.sha256((source['name']+'|'+canonical(official[0])+'|'+raw).encode()).hexdigest()[:20]
        candidates.append({'id':ident,'source':source['name'],'summary':raw,'deadline_candidate':deadline or None,'official_links':list(dict.fromkeys(official)),'discovered':today,'review_required':True})
    return candidates
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':AGENT,'Accept':'text/html, text/plain'})
    with urllib.request.urlopen(req,timeout=20) as r:
        if urllib.parse.urlsplit(r.url).hostname!=urllib.parse.urlsplit(url).hostname: raise RuntimeError('Cross-host redirect refused')
        return r.read(2_000_001).decode('utf-8',errors='replace')[:2_000_000]
def permitted(url):
    p=urllib.parse.urlsplit(url); robots=f'{p.scheme}://{p.netloc}/robots.txt'
    rp=urllib.robotparser.RobotFileParser()
    try: rp.parse(get(robots).splitlines())
    except Exception: return False
    return rp.can_fetch(AGENT,url)
def main():
    day=now().date().isoformat()
    active=read(DATA/'jobs.json'); old=read(DATA/'archive.json')
    for j in active+old: validate(j)
    active,old=archive(active,old,day)
    write(DATA/'jobs.json',active);write(DATA/'archive.json',old)
    if '--validate-only' in sys.argv: return
    pending=ROOT/'review_queue.json'
    queue={j['id']:j for j in read(pending) if not j.get('deadline_candidate') or j['deadline_candidate']>=day}
    reports=[]
    for s in read(DATA/'sources.json'):
        if not s['scan']: continue
        try:
            if not permitted(s['url']): raise RuntimeError('robots.txt unavailable or disallows access')
            rows=parse_rows(get(s['url']),s,day)
            if is_aiims_jodhpur_source(s):
                queue={k:v for k,v in queue.items() if v['source']!=s['name']}
            for j in rows: queue[j['id']]=j
            reports.append({'source':s['name'],'status':'scanned','candidates':len(rows)})
        except Exception as e: reports.append({'source':s['name'],'status':'skipped','reason':str(e)[:220]})
    write(pending,list(queue.values()))
    write(DATA/'discovered.json',list(queue.values()))
    ok=sum(r['status']=='scanned' for r in reports)
    write(DATA/'status.json',{'last_run':now().isoformat(),'results':reports,'note':f'{ok}/{len(reports)} configured sources scanned. Candidate notices are displayed separately as unverified; verified job cards require manual eligibility verification. Other sources are directory-only.'})
def clean_discovered(rows, day):
    unique = {}
    for j in rows:
        raw = j['summary']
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
        deadline=j.get('deadline_candidate') or max(dates,default=None)
        if deadline and deadline<day: continue
        links=j.get('official_links',[])
        if not links: continue
        key=(j['source'],canonical(links[0]))
        unique[key]=dict(j,deadline_candidate=deadline)
    return list(unique.values())

def internship_leads(html, source, day):
    class Anchors(HTMLParser):
        def __init__(self): super().__init__(); self.href=None; self.words=[]; self.items=[]
        def handle_starttag(self,tag,attrs):
            if tag=='a': self.href=dict(attrs).get('href');self.words=[]
        def handle_data(self,data):
            if self.href: self.words.append(data)
        def handle_endtag(self,tag):
            if tag=='a' and self.href:
                self.items.append((self.href,' '.join(' '.join(self.words).split())));self.href=None
    p=Anchors();p.feed(html);result=[]
    for href,title in p.items:
        if not re.search(r'\bintern(?:ship)?\b|dissertation',title,re.I): continue
        if not re.search(r'public.health|health|nutrition|epidemiolog|disease|population|water|sanitation|research|dissertation|global.internship.roster',title,re.I): continue
        if len(title)<18 or len(title)>350: continue
        url=urllib.parse.urljoin(source['url'],href)
        up=urllib.parse.urlsplit(url)
        if up.scheme!='https' or up.hostname!=urllib.parse.urlsplit(source['url']).hostname: continue
        if not re.search(r'/job[s]?/|jobdetail|/upload|\.pdf',url,re.I): continue
        result.append(dict(id=hashlib.sha256(canonical(url).encode()).hexdigest()[:20],source=source['name'],summary=title,deadline_candidate=None,official_links=[url],discovered=day,review_required=True))
    return result

if __name__=='__main__':
    main()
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
                if not permitted(source['url']): raise RuntimeError('robots.txt unavailable or disallows access')
                page=get(source['url'])
                found=internship_leads(page,source,day)
                interns.extend(found)
                reports.append(dict(source=source['name'],status='scanned',candidates=len(found)))
            except Exception as e: reports.append(dict(source=source['name'],status='skipped',reason=str(e)[:180]))
        interns=clean_discovered(interns,day)
        write(q,all_rows)
        write(DATA/'discovered.json',jobs)
        write(DATA/'internship-discovered.json',interns)
        write(DATA/'internship-status.json',dict(last_run=now().isoformat(),results=reports))

