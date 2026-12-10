import json,tempfile,unittest
from pathlib import Path
from audit_gate import check
class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        for d in ("content","config","assets"): (self.root/d).mkdir()
        (self.root/"config/site.json").write_text(json.dumps({"categories":[["news","뉴스"]]}))
        (self.root/"assets/a.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.a=dict(id="a",title="제목",category="news",date="2026-12-10",type="뉴스",priority=1,summary="요약",body=["본문"],sources=[{"label":"자료","url":"https://example.com"}],image="assets/a.svg")
    def tearDown(self): self.tmp.cleanup()
    def runcheck(self,rows,baseline=None):
        (self.root/"content/articles.json").write_text(json.dumps({"articles":rows}))
        return check(self.root,baseline)
    def test_valid(self): self.assertEqual(self.runcheck([self.a])[0],[])
    def test_duplicate(self): self.assertTrue(self.runcheck([self.a,self.a])[0])
    def test_missing_image(self): self.assertTrue(self.runcheck([dict(self.a,image="assets/no.svg")])[0])
    def test_new_no_image(self): self.assertTrue(self.runcheck([dict(self.a,image="")],set())[0])
    def test_legacy_no_image(self): self.assertFalse(self.runcheck([dict(self.a,image="")],{"a"})[0])
    def test_no_body(self): self.assertTrue(self.runcheck([dict(self.a,body=[])])[0])
    def test_bad_url(self): self.assertTrue(self.runcheck([dict(self.a,sources=[{"label":"bad","url":"foo"}])])[0])
if __name__=="__main__": unittest.main()
