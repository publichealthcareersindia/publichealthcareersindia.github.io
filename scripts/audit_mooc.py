"""Daily public MOOC link health checks. No login, forms, payment or account creation.
Only public HTTPS GET requests. A reachable course page is not proof of open enrolment.
"""
import concurrent.futures as cf
import datetime as dt
import hashlib
import html
from html.parser import HTMLParser
import json
import re
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / 'dist' / 'mooc.html'
REPORT = ROOT / 'dist' / 'mooc-link-audit.json'
USER_AGENT = 'PublicHealthCareersIndia-LinkChecker/1.0 (+https://publichealthcareersindia.github.io/mooc.html)'
GHLC = 'globalhealthlearning.frank-foundation.org'
GHLC_CATALOG = 'https://globalhealthlearning.org/category/courses/'
GHLC_HELP = 'https://globalhealthlearning.org/help/'
GHLC_START = 'https://globalhealthlearning.org/start-learning/'
GHLC_SIGNUP = 'https://globalhealthlearning.frank-foundation.org/login/signup.php'
PGI_REGISTER = 'https://healtheconomics.pgisph.in/Registration'
NEXT_REGISTER = 'https://courses.nextgenu.org/login/signup.php'
CARD = re.compile(r'<article class="mooc-course job"[^>]*>[\s\S]*?</article>')
ACTION = re.compile(r'<div class="mooc-link-actions">[\s\S]*?</div>')
REACHABLE = {'reachable', 'registration', 'signin'}
FAIL_TEXT = re.compile(r'database connection failed|error establishing a database connection|could not connect to (?:the )?database|temporarily unavailable|site is under maintenance|website is under maintenance|service unavailable|internal server error|fatal error:', re.I)
BLOCK_TEXT = re.compile(r'just a moment|verify you are human|access denied|attention required|checking your browser|enable javascript and cookies to continue|captcha challenge|request blocked|access to this page has been denied', re.I)
NOT_FOUND = re.compile(r'^(?:error\s*[:\-]?\s*)?(?:(?:404|410)\s*[:\-]?\s*)?(?:page not found|not found|course not found|page unavailable|this page could not be found|404|410)(?:\s*\|.*)?$', re.I)
LOGIN = re.compile(r'/login(?:/|\.|$)|/signin(?:/|\.|$)|/sign-in(?:/|\.|$)|/auth/login|/user/login|/accounts/login', re.I)
CTA = re.compile(r'^(?:enrol(?:l)?(?:\s+(?:now|for free|in this course|today))?|register(?:\s+(?:now|for free|for this course|today))?|apply(?:\s+(?:now|for this course))?|sign\s*up(?:\s+(?:for free|now))?|create(?:\s+(?:a|an|new|free))*\s+account|join(?:\s+(?:now|course|for free))?)$', re.I)
ACCOUNT_ROUTE = re.compile(r'(?:register|registration|sign.?up|create.?account|enrol|enroll|apply|application|/login)', re.I)
BAD_ROUTE = re.compile(r'(?:logout|logoff|signout|admin|checkout|payment|purchase|delete|unsubscribe|reset|forgot|sesskey|token=|password=|action=|confirm=)', re.I)
class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text=[]; self.titles=[]; self.headings=[]; self.links=[]; self.skip=0; self.heading=None; self.anchor=None
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag in ('script','style','noscript'): self.skip+=1
        if tag in ('title','h1'): self.heading=(tag,[])
        if tag=='a': self.anchor=(a.get('href',''),[])
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript') and self.skip: self.skip-=1
        if self.heading and tag==self.heading[0]:
            dest=self.titles if tag=='title' else self.headings
            dest.append(' '.join(' '.join(self.heading[1]).split())); self.heading=None
        if tag=='a' and self.anchor:
            self.links.append((self.anchor[0],' '.join(' '.join(self.anchor[1]).split())))
            self.anchor=None
    def handle_data(self, data):
        if self.skip: return
        if data.strip(): self.text.append(data)
        if self.heading: self.heading[1].append(data)
        if self.anchor: self.anchor[1].append(data)

def attr(card, name):
    m=re.search(r'\bdata-'+re.escape(name)+r'="([^"]*)"',card)
    return html.unescape(m.group(1)) if m else ''

def clean_url(url):
    try:
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443): return ''
        return url.split('#',1)[0]
    except ValueError: return ''

def host(url):
    return (urlsplit(url).hostname or '').removeprefix('www.')

def relation(a,b):
    return host(a)==host(b)

def classify(body, original, final):
    p=PageParser()
    try: p.feed(body)
    except Exception: pass
    visible=' '.join(p.text)
    first=visible[:12000]
    title=' '.join(p.titles+p.headings)
    path=urlsplit(final).path
    if re.search(r'database connection failed|error establishing a database connection',first,re.I) or (FAIL_TEXT.search(first) and (len(visible)<18000 or FAIL_TEXT.search(title))):
        return 'unavailable','Provider server/database or maintenance error',p
    if any(NOT_FOUND.fullmatch(x.strip()) for x in p.titles+p.headings) or re.search(r'the requested (?:course|page) (?:was not found|does not exist)|invalid course id|this course is not available to students',first,re.I):
        return 'unavailable','Course not found or not available',p
    if BLOCK_TEXT.search(title) or (len(visible)<8000 and BLOCK_TEXT.search(first)):
        return 'unverified','Provider blocked automated verification; not proof of a broken page',p
    if not relation(original,final):
        return 'unverified','Redirected to a different domain; needs manual verification',p
    if LOGIN.search(path) or (re.search(r'log in to the site|sign in to your account',title,re.I) and len(visible)<18000):
        return 'signin','Provider sign-in page reachable; course availability after login not checked',p
    if urlsplit(original).path.strip('/') and not path.strip('/'):
        return 'unverified','Redirected to provider homepage instead of course',p
    if len(visible.strip())<100:
        return 'unverified','Page content was empty or requires browser rendering',p
    return 'reachable','Public page loaded; registration and eligibility are not guaranteed',p

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not clean_url(newurl) or not relation(req.full_url,newurl):
            raise URLError("Cross-domain or unsafe redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class Checker:
    def __init__(self):
        self.robots={}; self.lock=threading.Lock(); self.byhost=defaultdict(threading.Lock); self.cache={}; self.last={}
    def request(self,url,limit=750000):
        req=Request(url,headers={'User-Agent':USER_AGENT,'Accept':'text/html,application/xhtml+xml,text/plain;q=0.8,*/*;q=0.2'})
        with build_opener(SafeRedirect()).open(req,timeout=9) as res:
            final=res.geturl(); charset=res.headers.get_content_charset() or 'utf-8'
            return int(res.status),final,res.read(limit).decode(charset,errors='replace')
    def allowed(self,url):
        u=urlsplit(url); origin=u.scheme+'://'+u.netloc
        if origin not in self.robots:
            rp=RobotFileParser(); rp.set_url(origin+'/robots.txt')
            try:
                code,_,body=self.request(origin+'/robots.txt',100000)
                rp.parse(body.splitlines()); self.robots[origin]=rp
            except HTTPError as e:
                self.robots[origin]=False if e.code in (401,403,429) or e.code>=500 else (True if e.code in (404,410) else None)
            except Exception: self.robots[origin]=None
        rules=self.robots[origin]
        return rules is True or (isinstance(rules,RobotFileParser) and rules.can_fetch(USER_AGENT,url))
    def check(self,url):
        if not clean_url(url): return {'status':'unverified','reason':'Invalid HTTPS URL'},None
        with self.byhost[host(url)]:
            if url in self.cache: return self.cache[url]
            result=None; p=None
            try:
                if not self.allowed(url):
                    result={'status':'unverified','reason':'Automated verification not permitted or robots rules unavailable'}
                else:
                    delay=.35-(time.monotonic()-self.last.get(host(url),0))
                    if delay>0: time.sleep(delay)
                    code,final,body=self.request(url); self.last[host(url)]=time.monotonic()
                    if not clean_url(final):
                        result={'status':'unverified','reason':'Unexpected or non-HTTPS redirect','http':code}
                    else:
                        state,reason,p=classify(body,url,final)
                        result={'status':state,'reason':reason,'http':code,'final_url':final}
            except HTTPError as e:
                if e.code in (404,410,500,502,503,504):
                    result={'status':'unavailable','reason':f'Provider returned HTTP {e.code}','http':e.code}
                else:
                    result={'status':'unverified','reason':f'HTTP {e.code}; automated check could not confirm access','http':e.code}
            except (URLError,TimeoutError,OSError,ValueError) as e:
                result={'status':'unverified','reason':'Connection failed or timed out; availability not confirmed'}
            except Exception:
                result={'status':'unverified','reason':'Could not complete automated verification'}
            self.cache[url]=(result,p)
            return result,p
    def registration(self,source,p):
        if p is None: return ''
        preferred=[]
        for href,label in p.links:
            if not CTA.fullmatch(label.strip()) or not href: continue
            link=clean_url(urljoin(source,href))
            if not link or link==source or not relation(source,link) or BAD_ROUTE.search(link) or not ACCOUNT_ROUTE.search(urlsplit(link).path): continue
            score=0 if re.match(r'enrol|register|apply|join',label,re.I) else 1
            preferred.append((score,link))
        for _,link in sorted(set(preferred))[:2]:
            result,_=self.check(link)
            if result['status'] in ('reachable','signin'):
                if result.get('final_url') and relation(source,result['final_url']) and ACCOUNT_ROUTE.search(urlsplit(result['final_url']).path) and not (result['final_url']==source and link!=source):
                    return link
        return ''

def main(force=False):
    text=PAGE.read_text(encoding='utf-8'); cards=CARD.findall(text)
    entries=[]
    for card in cards:
        u=attr(card,'source-url')
        if not u: continue
        entries.append((u,attr(card,'kind')))
    if not entries: raise ValueError('No MOOC source URLs found')
    fingerprint=hashlib.sha256(json.dumps(entries,ensure_ascii=False).encode()).hexdigest()
    now=dt.datetime.now(dt.timezone.utc)
    if REPORT.exists() and not force:
        try:
            previous=json.loads(REPORT.read_text())
            age=now-dt.datetime.fromisoformat(previous['checked_at'])
            if previous['fingerprint']==fingerprint and age<dt.timedelta(hours=24):
                print('MOOC links already checked in the last 24 hours'); return
        except (ValueError,KeyError,TypeError): pass
    checker=Checker(); groups=defaultdict(list)
    for url,kind in entries: groups[host(url)].append((url,kind))
    # Keep 53 entries discoverable but do not hammer a provider with a reported database failure.
    # Verify one course and the public registration endpoint first; if either is inaccessible,
    # quarantine the whole affected learning host until a later check. Main catalogue stays separate.
    def batch(group):
        out={}
        urls=groups[group]
        if group==GHLC:
            sampled,_=checker.check(urls[0][0])
            signup,_=checker.check(GHLC_SIGNUP)
            if sampled['status'] not in REACHABLE or signup['status'] not in REACHABLE:
                for url,_ in urls: out[url]={'status':'unavailable','reason':'Reported provider database outage; course and/or registration could not be confirmed. Use the official catalogue/help for updates.'}
                return out
        # Limit repeated timeouts across a whole host. No bypass of provider access controls.
        consecutive=0
        for url,kind in urls:
            if consecutive>=3:
                out[url]={'status':'unverified','reason':'Repeated provider access failures; course check deferred'}
                continue
            checked,p=checker.check(url); r=dict(checked)
            if r['status']=='unverified' and ('timed out' in r['reason'] or 'robots' in r['reason'] or 'HTTP 403' in r['reason'] or 'HTTP 429' in r['reason']):
                consecutive+=1
            else: consecutive=0
            if kind=='course' and r['status']=='reachable':
                candidate=checker.registration(url,p)
                if candidate:
                    r['registration_url']=candidate
                    r['status']='registration'
                    r['reason']='Course page and provider registration/entry page responded; intake and eligibility still require confirmation'
            out[url]=r
        return out
    results={}
    with cf.ThreadPoolExecutor(max_workers=12) as pool:
        for f in cf.as_completed([pool.submit(batch,g) for g in groups]):
            results.update(f.result())
    # Official account-registration forms independently identified by their providers.
    for reg,domain in [(PGI_REGISTER,'healtheconomics.pgisph.in'),(NEXT_REGISTER,'courses.nextgenu.org')]:
        if domain not in groups: continue
        result,_=checker.check(reg)
        if result['status'] in REACHABLE:
            for url,kind in groups[domain]:
                r=results[url]
                if kind=='course' and r['status'] in REACHABLE:
                    r['registration_url']=reg; r['status']='registration'
                    r['reason']='Course and official provider registration/account form responded; intake and eligibility still need confirmation'
    # Fallbacks are official destinations already listed on this directory, never invented substitutes.
    catalogs=defaultdict(list)
    for url,kind in entries:
        if kind=='catalog' and results[url]['status'] in REACHABLE: catalogs[host(url)].append(url)
    for url,kind in entries:
        r=results[url]
        if r['status'] not in REACHABLE:
            if host(url)==GHLC and results.get(GHLC_CATALOG,{}).get('status') in REACHABLE:
                r['fallback_url']=GHLC_CATALOG
            elif catalogs[host(url)]: r['fallback_url']=catalogs[host(url)][0]
    stamp=now.astimezone(dt.timezone(dt.timedelta(hours=5,minutes=30))).strftime('%d %b %Y, %H:%M IST')
    def esc(s): return html.escape(str(s),quote=True)
    def link(url,label,extra=''):
        return f'<a class="outline course-link{extra}" href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>'
    def render(m):
        card=m.group(); url=attr(card,'source-url'); kind=attr(card,'kind'); r=results[url]; state=r['status']
        label={'registration':'Registration page checked','reachable':'Course page reachable' if kind=='course' else 'Official page reachable','signin':'Sign-in required','unavailable':'Temporarily unavailable / broken','unverified':'Link not confirmed'}[state]
        buttons=[]
        if state in REACHABLE:
            if r.get('registration_url') and kind=='course':
                buttons.append(link(r['registration_url'],'Registration / account page',' primary-link'))
            buttons.append(link(url, 'Sign in to provider' if state=='signin' else ('Course details' if kind=='course' else 'Official catalogue' if kind=='catalog' else 'Learning resource')))
        else:
            buttons.append('<span class="link-disabled" aria-disabled="true">Direct link paused</span>')
            if r.get('fallback_url'): buttons.append(link(r['fallback_url'],'Official provider catalogue'))
            if host(url)==GHLC and r.get('fallback_url'): buttons.append(link(GHLC_HELP,'Provider help / outage support'))
        markup=f'<div class="mooc-link-actions"><p class="link-status {state}"><strong>{esc(label)}</strong> · {esc(r["reason"])}</p>'+''.join(buttons)+'</div>'
        card=re.sub(r'data-link-status="[^"]*"',f'data-link-status="{state}"',card,count=1)
        return ACTION.sub(lambda _:markup,card,count=1)
    new=CARD.sub(render,text)
    counts=Counter(r['status'] for r in results.values())
    summary=f'Last checked: {stamp}. {sum(counts[s] for s in REACHABLE)} reachable pages; {counts["registration"]} with a checked registration/account route; {counts["unavailable"]} unavailable; {counts["unverified"]} not confirmed. A reachable link is not proof of open admission.'
    new=re.sub(r'<p id="link-audit-summary"[^>]*>[\s\S]*?</p>',lambda _:f'<p id="link-audit-summary" class="link-audit-summary">{esc(summary)}</p>',new,count=1)
    PAGE.write_text(new,encoding='utf-8')
    REPORT.write_text(json.dumps({'checked_at':now.isoformat(),'fingerprint':fingerprint,'counts':dict(counts),'results':results},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('MOOC link audit:',dict(counts),flush=True)
if __name__=='__main__':
    import sys
    main('--force' in sys.argv)
