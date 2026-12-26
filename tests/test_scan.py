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
    def test_schema(self):
        for j in scan.read(scan.DATA/'jobs.json'): scan.validate(j)
if __name__=='__main__':unittest.main()
