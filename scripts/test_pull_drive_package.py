import copy,io,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from pull_drive_package import *

class FakeDrive:
    def __init__(self): self.data={}; self.parents={}; self.fail_ack=False; self.fail_after_move=False
    def ready(self,f): return self.data[f].get('ready')
    def read(self,f,i,limit):
        if i not in self.data[f]: raise Reject('missing file')
        b=self.data[f][i]
        if len(b)>limit: raise Reject('too big')
        return b
    def move(self,f,d):
        if self.parents[f]==d: return
        if d=='done' and self.fail_ack: raise Retry('mock ACK failure')
        self.parents[f]=d
        if d=='done' and self.fail_after_move: raise Retry('mock lost ACK response')
    def location(self,f): return self.parents[f]
class Deploy:
    def __init__(self): self.fail=False; self.wrong=False; self.calls=0
    def deploy(self,sha,fp):
        self.calls+=1
        if self.fail: raise Retry('mock deployment failure')
        return {'commit_sha':sha,'deployed_site_sha256':'bad' if self.wrong else fp,'verified':True}
class Audit:
    def __init__(self): self.fail=False; self.calls=0
    def sync(self,state,n):
        self.calls+=1
        if self.fail: raise Retry('mock audit sync failure')
        return {'commit_sha':state['commit_sha'],'article_count':n}
def raster(fmt='PNG',color='red'):
    b=io.BytesIO(); Image.new('RGB',(4,4),color).save(b,format=fmt); return b.getvalue()
SVG=b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="2" height="2"/></svg>'
def article(id='sample-news',path='assets/images/sample.png',**kw):
    return dict(dict(id=id,title='Synthetic fixture',category='news',date='2026-12-11',type='뉴스',priority=10,summary='fixture only',body=['synthetic'],sources=[{'label':'fixture','url':'https://example.com'}],image=path),**kw)
class Cases(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.repo=LocalRepo(Path(self.t.name)/'repo.json'); self.d=FakeDrive(); self.dep=Deploy(); self.aud=Audit(); self.approvals={}; self.p=Publisher(self.d,self.repo,self.dep,self.aud,self.approvals)
    def put(self,f='f1',pid='p1',a=None,b=None,action='create',approval=None,expected=None,ready=True,manifest_edit=None):
        if a is None: a=article()
        if b is None: b=raster()
        ar=canonical(a); path=a.get('image','assets/images/sample.png')
        m={'schema_version':'1.0','package_id':pid,'action':action,'article':{'file_id':'article','path':'article.json','role':'article','size':len(ar),'sha256':digest(ar)},'assets':[{'file_id':'asset','path':path,'role':'thumbnail','size':len(b),'sha256':digest(b)}]}
        if approval: m['approval_ref']=approval
        if expected: m['expected_article_sha256']=expected
        if manifest_edit: manifest_edit(m)
        raw=canonical(m); self.d.data[f]={'manifest':raw,'article':ar,'asset':b}; self.d.parents[f]='inbox'
        if ready: self.d.data[f]['ready']=canonical({'manifest_id':'manifest','manifest_sha256':digest(raw)})
        return digest(raw)
    def state(self): return self.repo.load()
    def assert_held(self,f='f1'):
        self.assertEqual(self.p.run(f),'HOLD'); self.assertEqual(self.d.location(f),'hold'); self.assertEqual(self.state()['commits'],0); self.assertFalse(self.state()['articles'])
    def test_P1_normal(self):
        self.put(); self.assertEqual(self.p.run('f1'),'DONE'); s=self.state(); self.assertEqual(s['commits'],1); self.assertEqual(len(s['articles']),1); self.assertEqual(self.d.location('f1'),'done'); self.assertEqual(s['deploy_state']['commit_sha'],s['ledger']['p1']['commit_sha']); self.assertEqual(self.aud.calls,1)
    def test_P1_webp(self): self.put(a=article(path='assets/images/sample.webp'),b=raster('WEBP')); self.assertEqual(self.p.run('f1'),'DONE')
    def test_P1_jpeg(self): self.put(a=article(path='assets/images/sample.jpg'),b=raster('JPEG')); self.assertEqual(self.p.run('f1'),'DONE')
    def test_P1_svg(self): self.put(a=article(path='assets/images/sample.svg'),b=SVG); self.assertEqual(self.p.run('f1'),'DONE')
    def test_P2_duplicate(self): self.put(); self.p.run('f1'); self.put('f2'); self.assertEqual(self.p.run('f2'),'DUPLICATE'); self.assertEqual(self.state()['commits'],1); self.assertEqual(self.dep.calls,1)
    def test_P2_conflicting_hash(self): self.put(); self.p.run('f1'); self.put('f2',a=article(title='changed')); self.assertEqual(self.p.run('f2'),'HOLD_CONFLICT'); self.assertEqual(self.state()['commits'],1)
    def test_P2_article_id_conflict(self): self.put(); self.p.run('f1'); self.put('f2','p2'); self.assertEqual(self.p.run('f2'),'HOLD'); self.assertEqual(self.state()['commits'],1)
    def test_P3_required_field(self): a=article(); del a['summary']; self.put(a=a); self.assert_held()
    def test_P3_missing_image_file(self): self.put(); del self.d.data['f1']['asset']; self.assert_held()
    def test_P3_missing_image_ref(self): a=article(); del a['image']; self.put(a=a); self.assert_held()
    def test_P3_wrong_asset_role(self): self.put(manifest_edit=lambda m:m['assets'][0].update(role='figure')); self.assert_held()
    def test_P3_wrong_hash(self): self.put(); self.d.data['f1']['asset']=raster(color='blue'); self.assert_held()
    def test_P3_traversal(self): self.put(a=article(path='assets/images/../bad.png')); self.assert_held()
    def test_P3_bad_image(self): self.put(b=b'\x89PNG\r\n\x1a\nnot-an-image'); self.assert_held()
    def test_P3_unsafe_svg(self): self.put(a=article(path='assets/images/sample.svg'),b=b'<svg xmlns="http://www.w3.org/2000/svg"><script>bad</script></svg>'); self.assert_held()
    def test_P3_ready_absent(self): self.put(ready=False); self.assertEqual(self.p.run('f1'),'NOT_READY'); self.assertEqual(self.state()['commits'],0); self.assertEqual(self.d.location('f1'),'inbox')
    def test_P3_manifest_hash(self): self.put(); self.d.data['f1']['manifest']+=b' '; self.assert_held()
    def test_P4_deploy_retry(self):
        self.put(); self.dep.fail=True
        with self.assertRaises(Retry): self.p.run('f1')
        self.assertEqual(self.state()['ledger']['p1']['status'],'PENDING_DEPLOY'); self.assertIsNone(self.state()['deploy_state']); self.assertEqual(self.d.location('f1'),'inbox')
        self.dep.fail=False; self.p=Publisher(self.d,LocalRepo(self.repo.path),self.dep,self.aud); self.assertEqual(self.p.run('f1'),'DONE'); self.assertEqual(self.state()['commits'],1)
    def test_P4_wrong_deployment_receipt(self):
        self.put(); self.dep.wrong=True
        with self.assertRaises(Retry): self.p.run('f1')
        self.assertIsNone(self.state()['deploy_state']); self.assertEqual(self.d.location('f1'),'inbox')
    def test_P4_ack_retry(self):
        self.put(); self.d.fail_ack=True
        with self.assertRaises(Retry): self.p.run('f1')
        self.assertEqual(self.state()['ledger']['p1']['status'],'ACK_PENDING'); self.d.fail_ack=False; self.assertEqual(self.p.run('f1'),'DONE'); self.assertEqual(self.dep.calls,1); self.assertEqual(self.aud.calls,1); self.assertEqual(self.state()['commits'],1)
    def test_P4_lost_ack_response(self):
        self.put(); self.d.fail_after_move=True
        with self.assertRaises(Retry): self.p.run('f1')
        self.assertEqual(self.d.location('f1'),'done'); self.assertEqual(self.state()['ledger']['p1']['status'],'ACK_PENDING'); self.assertEqual(self.p.run('f1'),'DONE'); self.assertEqual(self.dep.calls,1)
    def test_audit_sync_failure(self):
        self.put(); self.aud.fail=True
        with self.assertRaises(Retry): self.p.run('f1')
        self.assertEqual(self.state()['ledger']['p1']['status'],'AUDIT_PENDING'); self.assertEqual(self.d.location('f1'),'inbox'); self.aud.fail=False; self.assertEqual(self.p.run('f1'),'DONE'); self.assertEqual(self.dep.calls,1)
    def test_concurrency_shared_lock(self):
        self.put()
        with exclusive(self.repo.lock):
            with self.assertRaises(Busy): self.p.run('f1')
        self.assertEqual(self.state()['commits'],0); self.assertEqual(self.p.run('f1'),'DONE')
    def test_concurrency_pending_blocks_next(self):
        self.put(); self.dep.fail=True
        with self.assertRaises(Retry): self.p.run('f1')
        self.put('f2','p2',article(id='other',path='assets/images/other.png'))
        self.assertEqual(self.p.run('f2'),'WAIT_PENDING'); self.assertEqual(self.state()['commits'],1); self.dep.fail=False; self.p.run('f1'); self.assertEqual(self.p.run('f2'),'DONE')
    def test_news_empty_sources(self): self.put(a=article(sources=[])); self.assert_held()
    def test_column_unapproved(self): self.put(a=article(id=ORIGINAL_ID,category='column',type='위원장 칼럼',sources=[])); self.assert_held()
    def test_column_manifest_claim_not_approval(self): self.put(a=article(category='column',type='위원장 칼럼'),approval='fake'); self.assert_held()
    def test_column_approved_exact(self):
        h=self.put(a=article(id=ORIGINAL_ID,category='column',type='위원장 칼럼',sources=[]),approval='pm1'); self.p.approvals={'pm1':{'package_id':'p1','manifest_sha256':h}}; self.assertEqual(self.p.run('f1'),'DONE')
    def test_column_new_source_free_blocked_even_approved(self):
        h=self.put(a=article(category='column',type='위원장 칼럼',sources=[]),approval='pm1'); self.p.approvals={'pm1':{'package_id':'p1','manifest_sha256':h}}; self.assert_held()
    def test_column_approved_with_source(self):
        h=self.put(a=article(category='column',type='위원장 칼럼'),approval='pm1'); self.p.approvals={'pm1':{'package_id':'p1','manifest_sha256':h}}; self.assertEqual(self.p.run('f1'),'DONE')
    def test_protected_cover_update(self):
        old=article(); self.repo=LocalRepo(Path(self.t.name)/'cover.json',config={'categories':[['news','뉴스']], 'homepage':{'coverArticleId':old['id']}},articles=[old],assets={old['image']:raster()}); self.p=Publisher(self.d,self.repo,self.dep,self.aud)
        self.put(a=article(title='change'),action='update',expected=digest(canonical(old))); self.assertEqual(self.p.run('f1'),'HOLD'); self.assertEqual(self.state()['commits'],0)
    def test_update_stale(self):
        self.put(); self.p.run('f1'); self.put('f2','p2',article(title='changed'),action='update',expected='0'*64); self.assertEqual(self.p.run('f2'),'HOLD'); self.assertEqual(self.state()['commits'],1)
    def test_update_valid(self):
        self.put(); self.p.run('f1'); old=self.state()['articles'][0]; self.put('f2','p2',article(title='changed'),action='update',expected=digest(canonical(old))); self.assertEqual(self.p.run('f2'),'DONE'); self.assertEqual(len(self.state()['articles']),1); self.assertEqual(self.state()['articles'][0]['title'],'changed')
    def test_shared_asset_overwrite(self):
        self.put(); self.p.run('f1'); self.put('f2','p2',article(id='other'),b=raster(color='blue')); self.assertEqual(self.p.run('f2'),'HOLD'); self.assertEqual(self.state()['commits'],1)
    def test_snapshot_change_blocks_ack(self):
        self.put(); self.dep.fail=True
        with self.assertRaises(Retry): self.p.run('f1')
        s=self.state(); s['articles'][0]['title']='external change'; self.repo.save(s); self.dep.fail=False
        with self.assertRaises(Retry): self.p.run('f1')
        self.assertEqual(self.d.location('f1'),'inbox')
if __name__=='__main__': unittest.main()
