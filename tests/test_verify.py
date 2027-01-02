import sys,unittest,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import verify,scan
DAY='2026-12-28'
HOST='https://recruitment.nhsrcindia.org/'
URL=HOST+'web/content/123?download=true'
SRC={'name':'NHSRC','sector':'Government','url':HOST,'scan':True}
TITLE='Junior Consultant - Health Policy and Integrated Planning'
CAND={'source':'NHSRC','cells':['JC',TITLE,'04/12/2026','05/01/2027'],'official_links':[URL]}
BODY=TITLE+' Terms of reference. Qualifications: MBBS and a Master of Public Health (MPH). Experience: At least one year in public health. Work Location: New Delhi. How to apply: submit your application online. Last date for receiving applications is 5th January 2027.'
class VerifyTests(unittest.TestCase):
    def test_nhsrc_check(self):
        kind,j=verify.verify(CAND,SRC,BODY,[],DAY,URL)
        self.assertEqual(kind,'job');self.assertEqual(j['deadline'],'2027-01-05');self.assertEqual(j['verification_method'],verify.METHOD)
        self.assertIn('MPH',j['degree']);self.assertIn('MBBS',j['degree']);self.assertEqual(j['state'],'Delhi')
        scan.validate(j)
    def test_no_guessing(self):
        for body in [BODY.replace('5th January 2027','6th January 2027'),BODY.replace('Last date for receiving applications is','Posted on'), BODY.replace('Qualifications: MBBS and a Master of Public Health (MPH).','Duties: support public health.'), BODY+' Applications are closed.',BODY.replace(TITLE,'Other role'), BODY.replace('How to apply: submit your application online.',''),BODY+' Closing date: 06/01/2027.']:
            self.assertIsNone(verify.verify(CAND,SRC,body,[],DAY,URL),body)
        self.assertIsNotNone(verify.verify(CAND,SRC,BODY,[],'2027-01-05',URL))
        self.assertIsNone(verify.verify(CAND,SRC,BODY,[],'2027-01-06',URL))
        self.assertIsNone(verify.verify(CAND,SRC,BODY,[],DAY,'https://external.example/notice'))
    def test_document_date_and_explicit_table_header(self):
        page='<tr><th>Job code</th><th>Job application title</th><th>Publish date</th><th>Last date</th></tr><tr><td>JC</td><td>'+TITLE+'</td><td>04/12/2026</td><td>05/01/2027</td><td><a href="/web/content/123?download=true">Notice</a></td></tr>'
        candidate=scan.parse_rows(page,SRC,DAY)[0]
        self.assertTrue(candidate['explicit_table_deadline'])
        body=BODY.replace('Last date for receiving applications is','Applications accepted until').replace('5th January','5 th January')
        result=verify.verify(candidate,SRC,body,[],DAY,URL)
        self.assertIsNotNone(result)
        self.assertIsNone(verify.verify(candidate,SRC,body.replace('5 th January','6 th January'),[],DAY,URL))
    def test_fellowship(self):
        title='Public Health Fellowship'
        c={'source':'Example','title':title,'official_links':['https://example.org/jobs/fellowship']}
        src={'name':'Example','url':'https://example.org/jobs','sector':'Research'}
        body=title+' Eligibility: Master of Public Health (MPH). Application deadline: 10 January 2027. How to apply: submit your application online.'
        kind,j=verify.verify(c,src,body,[],DAY,c['official_links'][0]);self.assertEqual(kind,'fellowship');self.assertEqual(j['type'],'Fellowship')
        self.assertEqual(j['deadline'],'2027-01-10');scan.validate(j)
    def test_internship_and_jsonld(self):
        title='Public Health Internship'
        src={'name':'UNICEF vacancies','url':'https://jobs.unicef.org/'}
        url='https://jobs.unicef.org/jobs/health-intern'
        c={'source':src['name'],'title':title,'official_links':[url]}
        post={'@context':'https://schema.org','@type':'JobPosting','title':title,'validThrough':'2027-01-15T12:00:00Z','qualifications':'Enrolled in an undergraduate degree in public health','directApply':True}
        h='<html><head><script type="application/ld+json">'+__import__('json').dumps(post)+'</script></head><body><h1>'+title+'</h1><p>Apply now</p></body></html>'
        b,posts=verify.html_detail(h)
        kind,j=verify.verify(c,src,b,posts,DAY,url);self.assertEqual(kind,'internship');self.assertEqual(j['region'],'Worldwide');self.assertEqual(j['deadline'],'2027-01-15')
        self.assertIsNone(verify.verify(c,src,b,[post,post],DAY,url))
    def test_doctoral_and_worldwide(self):
        title='PhD – Infection Prevention and Control'
        url='https://example.org/project/42'
        src={'name':'Example University','url':'https://example.org/','region':'Worldwide','sector':'University'}
        c={'source':src['name'],'title':title,'official_links':[url]}
        body=title+' Eligibility: A relevant bachelor degree in biostatistics. Application deadline: 30 April 2027. How to apply: submit your application online.'
        kind,j=verify.verify(c,src,body,[],DAY,url)
        self.assertEqual(kind,'job')
        self.assertEqual(j['type'],'PhD / Doctoral')
        self.assertEqual(j['state'],'Worldwide / check notice')
        self.assertNotIn('PhD',j['degree'])
        scan.validate(j)
        page='<a href="/project/42">'+title+'</a><a href="/project/43">PhD – Finance</a>'
        self.assertEqual(len(scan.opportunity_links(page,src,DAY)),1)
    def test_community_health_and_field_research(self):
        self.assertTrue(verify.single_title('Community Health Officer'))
        self.assertTrue(verify.single_title('Field Investigator – Maternal Health'))
        self.assertTrue(verify.single_title('Project Technical Support III – Mental Health'))
        self.assertFalse(verify.single_title('Administrative Officer – Finance'))
    def test_manual_preserved_and_no_duplicates(self):
        original={'notification':URL, 'id':'manual'}
        old={'notification':'https://recruitment.nhsrcindia.org/web/content/other', 'id':'auto-old','verification_method':verify.METHOD}
        replacement={'notification':URL,'id':'auto-duplicate','verification_method':verify.METHOD}
        self.assertEqual(verify.merge_manual([original,old],[replacement],'notification'),[original])
        self.assertEqual(verify.merge_manual([original,old],[],'notification'),[original])
    def test_internship_history_preserves_older_calls(self):
        x={'id':'x','url':'https://example.org/job/x','deadline':'2027-01-05','verification_method':verify.METHOD,'status':'Automatically checked call'}
        history=verify.merge_internship_history([x],[],DAY)
        self.assertNotIn('archive_reason',history[0])
        self.assertEqual(history[0]['status'],'Previously checked; latest recheck unavailable')
        expired=verify.merge_internship_history(history,[],'2027-01-06')
        self.assertEqual(expired[0]['archive_reason'],'expired')
        self.assertEqual(verify.merge_internship_history(history,[x],DAY),[x])
    def test_verified_jobs_survive_skipped_scan(self):
        _,job=verify.verify(CAND,SRC,BODY,[],DAY,URL)
        kept=verify.retain_open_verified([job],[],'notification',DAY)
        self.assertEqual(kept[0]['verified'],job['verified'])
        self.assertIn('not confirmed this scan',kept[0]['deadline_note'])
        self.assertEqual(verify.retain_open_verified(kept,[],'notification',DAY),kept)
        self.assertEqual(verify.retain_open_verified([job],[],'notification',DAY,{verify.canonical(URL)}),[])
        self.assertEqual(verify.retain_open_verified([job],[],'notification','2027-01-06'),[])
        self.assertEqual(verify.retain_open_verified(kept,[job],'notification',DAY),[job])
    def test_explicit_closure_reports_url(self):
        class Closed:
            def detail(self,url):return BODY+' Applications are closed.',[]
        _,_,_,stats=verify.collect([CAND],[SRC],DAY,reader=Closed())
        self.assertEqual(stats['outcomes'][0]['result'],'closed notice')
        self.assertEqual(stats['outcomes'][0]['url'],verify.canonical(URL))
    def test_multiple_roles_not_inferred(self):
        self.assertIsNone(verify.verify(CAND,SRC,BODY+' Multiple posts are advertised.',[],DAY,URL))
    def test_blocked_documents_are_not_promoted(self):
        class Blocked:
            def detail(self,url):raise ValueError('Blocked')
        j,i,a,status=verify.collect([CAND],[SRC],DAY,reader=Blocked())
        self.assertEqual((j,i,a),([],[],set()));self.assertEqual(status['detail_failures'],1)
    def test_robots_missing_vs_denied(self):
        for code,allowed in [(404,True),(410,True),(403,False),(429,False),(503,False)]:
            reader=verify.Reader()
            def raw(url,lim): raise urllib.error.HTTPError(url,code,'fixture',{},None)
            reader.raw=raw
            self.assertEqual(reader.allowed(URL),allowed)
            self.assertEqual(reader.access_reason(URL),None if allowed else f'robots.txt HTTP {code}; access not attempted')
        reader=verify.Reader();reader.raw=lambda url,lim:(b'User-agent: *\nDisallow: /web/', 'text/plain')
        self.assertFalse(reader.allowed(URL))
        self.assertIn('explicitly disallows',reader.access_reason(URL))
        reader=verify.Reader();reader.raw=lambda url,lim:(b'<html>error</html>', 'text/html')
        self.assertIn('invalid or redirected',reader.access_reason(URL))
        reader=verify.Reader()
        def timeout(url,lim): raise TimeoutError('fixture')
        reader.raw=timeout
        self.assertIn('TimeoutError',reader.access_reason(URL))
    def test_transient_retry_only(self):
        from unittest.mock import patch
        for code,expected in [(503,2),(500,2),(403,1),(429,1),(404,1)]:
            reader=verify.Reader()
            calls=[]
            def raw(url,lim):
                calls.append(url)
                if len(calls)==1:raise urllib.error.HTTPError(url,code,'fixture',{},None)
                return b'User-agent: *\nDisallow:', 'text/plain'
            reader._raw_once=raw
            with patch('verify.time.sleep'):
                reader.allowed(URL)
            self.assertEqual(len(calls),expected)
        reader=verify.Reader()
        calls=[]
        def raw(url,lim):
            calls.append(url)
            if len(calls)==1:raise urllib.error.URLError('temporary DNS error')
            return b'User-agent: *\nDisallow:', 'text/plain'
        reader._raw_once=raw
        with patch('verify.time.sleep'):
            self.assertTrue(reader.allowed(URL))
        self.assertEqual(len(calls),2)
    def test_discovery_fellowship_and_internship(self):
        source={'name':'Example','url':'https://example.org/jobs'}
        page='<a href="/jobs/public-health-fellow">Public Health Fellowship</a><a href="/jobs/health-intern">Public Health Internship</a><a href="/jobs/random">Finance Internship</a>'
        self.assertEqual(len(scan.opportunity_links(page,source,DAY,only_training=True)),2)
    def test_walk_in_and_offline(self):
        title='Research Assistant – Public Health'
        url='https://example.org/notice/42'
        src={'name':'Example','url':'https://example.org/','sector':'Research'}
        c={'source':'Example','title':title,'official_links':[url]}
        body=title+' Eligibility: Master of Public Health (MPH). Walk-in interview on 28 December 2026. Reporting time: 10:00 AM. Bring original documents.'
        kind,j=verify.verify(c,src,body,[],DAY,url)
        self.assertEqual(j['type'],'Walk-in')
        self.assertEqual(j['deadline'],DAY)
        self.assertEqual(j['interview_date'],DAY)
        self.assertIn('10:00 AM',j['deadline_note'])
        scan.validate(j)
        self.assertIsNone(verify.verify(c,src,body,[],'2026-12-29',url))
        self.assertIsNone(verify.verify(c,src,body+' Walk-in interview on 29 December 2026.',[],DAY,url))
        self.assertIsNone(verify.verify(c,src,body+' Interview is cancelled.',[],DAY,url))
        self.assertIsNone(verify.verify(c,src,body.replace('28 December 2026','soon'),[],DAY,url))
        off=title+' Eligibility: Master of Public Health (MPH). Submit the application by speed post. Last date: 28 December 2026.'
        _,j=verify.verify(c,src,off,[],DAY,url)
        self.assertEqual(j['application_mode'],'Offline application')
        self.assertIn('offline',j['apply_label'])
        advance=body.replace('28 December 2026','30 December 2026')+' Last date for submission of applications: 27 December 2026.'
        self.assertIsNone(verify.verify(c,src,advance,[],DAY,url))
if __name__=='__main__': unittest.main()
