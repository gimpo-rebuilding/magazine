import json,tempfile,unittest,subprocess,sys,shutil
from pathlib import Path
from audit_gate import check
class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        for d in ("content","config","assets","scripts"): (self.root/d).mkdir()
        (self.root/"config/site.json").write_text(json.dumps({"categories":[["news","뉴스"],["column","칼럼"]]}))
        (self.root/"assets/a.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        shutil.copy2(Path(__file__).with_name('validate.py'),self.root/'scripts/validate.py')
        self.a=dict(id="a",title="제목",category="news",date="2026-12-10",type="뉴스",priority=1,summary="요약",body=["본문"],sources=[{"label":"자료","url":"https://example.com"}],image="assets/a.svg")
        self.column=dict(self.a,id='20261211-ai-trust-column',category='column',type='위원장 칼럼',sources=[])
    def tearDown(self): self.tmp.cleanup()
    def runcheck(self,rows,baseline=None):
        (self.root/"content/articles.json").write_text(json.dumps({"articles":rows}))
        return check(self.root,baseline)
    def both(self,row,expected):
        errs=self.runcheck([row])[0]
        p=subprocess.run([sys.executable,str(self.root/'scripts/validate.py')],capture_output=True)
        self.assertEqual(not errs,expected,errs); self.assertEqual(p.returncode==0,expected,p.stderr.decode())
    def test_valid(self): self.assertEqual(self.runcheck([self.a])[0],[])
    def test_duplicate(self): self.assertTrue(self.runcheck([self.a,self.a])[0])
    def test_missing_image(self): self.assertTrue(self.runcheck([dict(self.a,image="assets/no.svg")])[0])
    def test_new_no_image(self): self.assertTrue(self.runcheck([dict(self.a,image="")],set())[0])
    def test_legacy_no_image(self): self.assertFalse(self.runcheck([dict(self.a,image="")],{"a"})[0])
    def test_no_body(self): self.assertTrue(self.runcheck([dict(self.a,body=[])])[0])
    def test_bad_url(self): self.assertTrue(self.runcheck([dict(self.a,sources=[{"label":"bad","url":"foo"}])])[0])
    def test_exact_column_exception(self): self.both(self.column,True)
    def test_news_empty_sources(self): self.both(dict(self.a,sources=[]),False)
    def test_column_other_id(self): self.both(dict(self.column,id='another'),False)
    def test_column_wrong_category(self): self.both(dict(self.column,category='news'),False)
    def test_column_wrong_type(self): self.both(dict(self.column,type='뉴스'),False)
    def test_column_null_sources(self): self.both(dict(self.column,sources=None),False)
    def test_column_string_sources(self): self.both(dict(self.column,sources=''),False)
    def test_column_bad_url(self): self.both(dict(self.column,sources=[{'label':'bad','url':'foo'}]),False)
if __name__=="__main__": unittest.main()
