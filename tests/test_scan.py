import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scan
class Tests(unittest.TestCase):
    def test_date_archive_and_dedupe(self):
        rows=[{'id':'a','title':'A','organization':'Org','notification':'https://example.org/a','deadline':'2027-01-05','status':'active'},{'id':'b','title':'B','organization':'Org','notification':'https://example.org/b','deadline':'2026-12-29','status':'active'}]
        a,b=scan.archive(rows+rows,[],'2027-01-01')
        self.assertEqual(len(a),1);self.assertEqual(len(b),1)
        self.assertEqual(b[0]['status'],'archived')
    def test_parse(self):
        s={'url':'https://example.org/jobs','name':'Fixture'}
        html='<tr><td>Public Health Consultant</td><td>01/12/2026</td><td>05/01/2027</td><td><a href="/notice.pdf">Notice</a></td></tr><tr><td>Public Health Manager</td><td>Closed</td><td><a href="/old">Notice</a></td></tr>'
        r=scan.parse_rows(html,s,'2026-12-27')
        self.assertEqual(len(r),1);self.assertEqual(r[0]['deadline_candidate'],'2027-01-05');self.assertTrue(r[0]['review_required'])
    def test_academic_live_only_and_results(self):
        source={'name':'AIIMS Jodhpur – PhD notices','url':'https://aiimsjodhpur.edu.in/phd-course.php'}
        header='<tr><th>Adv No.</th><th>Subject</th><th>Start Date</th><th>End Date</th><th>Application</th><th>Status</th><th>Type</th><th>Documents</th></tr>'
        def row(num,status,end):
            return f'<tr><td>{num}</td><td>Public Health PhD</td><td>01-12-2026</td><td>{end}</td><td></td><td>{status}</td><td>Online</td><td><a href="/{num}.pdf">Notice</a></td></tr>'
        r=scan.parse_rows(header+row('open','Live','10-01-2027')+row('closed','Closed','10-01-2027'),source,'2026-12-29')
        self.assertEqual(len(r),1);self.assertEqual(r[0]['deadline_candidate'],'2027-01-10')
        base={'source':'Fixture','official_links':['https://example.org/notice']}
        self.assertEqual(scan.clean_discovered([dict(base,id='a',summary='Eligibility list for Project Nurse')],'2026-12-29'),[])
        self.assertEqual(len(scan.clean_discovered([dict(base,id='b',summary='Advertisement for walk-in recruitment of Public Health Consultant')],'2026-12-29')),1)
    def test_history_reactivation_and_expiration(self):
        prior={'id':'old','title':'Research role','organization':'Org','notification':'https://example.org/notice','deadline':'2027-01-05','status':'archived','archive_reason':'not-reconfirmed'}
        reopened=dict(prior,id='new',status='active')
        a,b=scan.archive([reopened],[prior],'2027-01-01')
        self.assertEqual(a,[reopened]);self.assertEqual(b,[])
        _,b=scan.archive([dict(prior,status='active')],[],'2027-01-06')
        self.assertEqual(b[0]['archive_reason'],'expired')
    def test_table_row_takes_precedence_over_anchor(self):
        base={'id':'row','source':'NHSRC','summary':'Public Health Consultant','official_links':['https://example.org/notice'],'deadline_candidate':'2027-01-05','cells':['Public Health Consultant'],'explicit_table_deadline':True}
        anchor=dict(base,id='anchor',cells=[],explicit_table_deadline=False,deadline_candidate=None)
        self.assertEqual(scan.clean_discovered([base,anchor],'2026-12-31')[0]['id'],'row')
    def test_explicit_international_cutoff(self):
        from datetime import datetime
        j={"deadline":"2027-01-31","deadline_at":"2027-01-31T23:59:00+00:00"}
        self.assertFalse(scan.expired_by(j,"2027-02-01",datetime.fromisoformat("2027-02-01T05:00:00+05:30")))
        self.assertTrue(scan.expired_by(j,"2027-02-01",datetime.fromisoformat("2027-02-01T05:30:00+05:30")))
    def test_aiims_generic_ayush_recruitment(self):
        s={'name':'AIIMS Rishikesh – Project jobs','url':'https://aiimsrishikesh.edu.in/a1_1/?page_id=6279','notice_wide':True,'state':'Uttarakhand'}
        page='<tr><th>S. No.</th><th>Advertisement</th><th>Date of opening</th><th>Last Date</th></tr><tr><td>2</td><td><a href="/images/upload_documents/notice.pdf">Recruitment of Contractual Staff in ICMR-funded extramural project on Holistic Ayurveda Intervention in Sarcopenia</a></td><td>31-12-2026</td><td>25-01-2027</td></tr>'
        row=scan.parse_rows(page,s,'2027-01-02')[0]
        self.assertTrue(row['broad_notice'])
        self.assertTrue(row['explicit_table_deadline'])
        self.assertEqual(row['deadline_candidate'],'2027-01-25')
        body='Applications are invited for an ICMR-funded Ayurveda clinical trial. Project Research Scientist II and Senior Health Educator. Qualification: BAMS degree or postgraduate degree. Last Date to Apply: 25th January, 2027. Application form provided.'
        result=scan.verify.verify_group_notice(row,s,body,[],'2027-01-02',row['official_links'][0])
        self.assertIsNotNone(result)
        scan.validate(result[1])
        self.assertIsNone(scan.verify.verify_group_notice(row,s,body.replace('25th January','26th January'),[],'2027-01-02',row['official_links'][0]))
        self.assertIsNone(scan.verify.verify_group_notice(row,s,body+' Applications are closed.',[],'2027-01-02',row['official_links'][0]))
        self.assertTrue(scan.verify.single_title('Senior Health Educator – Ayurveda clinical trial'))
    def test_pending_attempt_order(self):
        base={'id':'a','source':'Example','summary':'Recruitment for project staff','official_links':['https://example.org/notice.pdf'],'broad_notice':True,'last_attempt':'2027-01-01'}
        merged=scan.clean_discovered([base,dict(base,last_attempt=None)],'2027-01-02')
        self.assertEqual(merged[0]['last_attempt'],'2027-01-01')
    def test_closed_table_rows_not_rediscovered(self):
        src={'name':'AIIMS Patna – Advertisements','url':'https://aiimspatna.edu.in/advertisement','allowed_detail_hosts':['api.aiimspatna.edu.in'],'notice_wide':True}
        page='<tr><th>Advertisement</th><th>Last Date</th></tr><tr><td><a href="https://api.aiimspatna.edu.in/advertisement/old.pdf">Recruitment for public health officer</a></td><td>Dec/31/2026</td></tr><tr><td><a href="https://api.aiimspatna.edu.in/advertisement/new.pdf">Recruitment of ICMR staff</a></td><td>Jan/09/2027</td></tr>'
        rows=scan.parse_rows(page,src,'2027-01-02')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['deadline_candidate'],'2027-01-09')
        self.assertEqual(len(scan.opportunity_links(page,src,'2027-01-02')),1)
        self.assertFalse(scan.verify.source_origin_ok('https://evil.example/notice.pdf',src))
        self.assertEqual(scan.listing_date('20261231 31-Dec-2026'),'2026-12-31')
        self.assertIsNone(scan.listing_date('20270105 05-Jan-2026'))
    def test_dated_notice_priority(self):
        src={'name':'Fixture','url':'https://example.org/jobs','notice_wide':True}
        old={'id':'old','source':'Fixture','summary':'Recruitment notice','broad_notice':True,'official_links':['https://example.org/old.pdf']}
        new=dict(old,id='new',deadline_candidate='2027-01-05',last_attempt='2027-01-01',official_links=['https://example.org/new.pdf'])
        class Reader:
            def __init__(self):self.urls=[]
            def detail(self,url):self.urls.append(url);raise ValueError('fixture')
        reader=Reader();scan.verify.collect([old,new],[src],'2027-01-02',max_details=1,reader=reader)
        self.assertEqual(reader.urls,[new['official_links'][0]])
    def test_schema(self):
        for j in scan.read(scan.DATA/'jobs.json'): scan.validate(j)
if __name__=='__main__':unittest.main()
