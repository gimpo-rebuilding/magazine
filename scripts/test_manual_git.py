"""Actual local bare Git remote; no GitHub, Google credentials or Pages."""
import contextlib, io, json, os, subprocess, tempfile, unittest
from pathlib import Path
from manual_git import GitTransaction, GitFailure
from manual_runtime import Runtime, fingerprint, read, STATE, LEDGER, FOLDERS, assert_current, preflight, audit_receipt, assert_unified_fence
from pull_drive_package import canonical, digest, Reject, Retry
from check_manual_fence import pending
from test_pull_drive_package import FakeDrive, article, raster

class Inbox(FakeDrive):
    folders={'inbox':'inbox','done':'done','hold':'hold'}
    def children(self,folder):
        return [{'id':f,'name':f,'mimeType':FOLDERS} for f,x in self.parents.items() if x==folder]

def git(root,*args):
    return subprocess.check_output(['git',*args],cwd=root,text=True,stderr=subprocess.STDOUT).strip()

def put(d,folder='f1',pid='p1',a=None,asset=None,action='create',expected=None):
    a=a or article(); b=asset if asset is not None else raster(); ar=canonical(a)
    m={'schema_version':'1.0','package_id':pid,'action':action,'article':{'file_id':'article','path':'article.json','role':'article','size':len(ar),'sha256':digest(ar)},'assets':[{'file_id':'asset','path':a.get('image','assets/images/sample.png'),'role':'thumbnail','size':len(b),'sha256':digest(b)}]}
    if expected: m['expected_article_sha256']=expected
    raw=canonical(m); h=digest(raw); d.data[folder]={'ready':canonical({'manifest_id':'manifest','manifest_sha256':h}),'manifest':raw,'article':ar,'asset':b}; d.parents[folder]='inbox'; return h

class BareTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='dev02b-bare-'); self.addCleanup(self.tmp.cleanup); t=Path(self.tmp.name)
        self.remote=t/'remote.git'; git(t,'init','--bare','--initial-branch=main',str(self.remote)); self.a=t/'a'; self.b=t/'b'
        git(t,'clone',str(self.remote),str(self.a)); self.identity(self.a)
        for d in ('config','content'): (self.a/d).mkdir()
        (self.a/'config/site.json').write_bytes(canonical({'categories':[[x,x] for x in ('news','administration','culture','party','column')]}))
        (self.a/'content/articles.json').write_bytes(canonical({'articles':[]})); (self.a/'index.html').write_text('<main>fixture</main>')
        git(self.a,'add','.'); git(self.a,'commit','-m','baseline'); git(self.a,'push','origin','HEAD:refs/heads/main'); self.base=self.head()
        git(t,'clone',str(self.remote),str(self.b)); self.identity(self.b)
        self.d=Inbox(); self.tx=GitTransaction(self.a,sleep=lambda _:None); self.rt=Runtime(self.tx,self.d,build=self.build)
    def identity(self,r): git(r,'config','user.name','DEV02B local fixture'); git(r,'config','user.email','fixture@example.invalid')
    def head(self): return git(self.remote,'rev-parse','refs/heads/main')
    def show(self,p): return json.loads(git(self.remote,'show','main:'+str(p)))
    def build(self,root):
        # Deterministic synthetic SEO output; production invokes existing generate_seo.py.
        rows=read(root/'content/articles.json')['articles']; (root/'articles').mkdir(exist_ok=True)
        for a in rows: (root/'articles'/f"{a['id']}.html").write_text(a['title'])
        (root/'rss.xml').write_text('<rss/>'); (root/'sitemap.xml').write_text('<urlset/>')
    def competitor(self,attempt,base,candidate,public=False):
        git(self.b,'fetch','origin','main'); git(self.b,'reset','--hard','origin/main')
        path=self.b/('index.html' if public else 'notes.txt'); path.write_text('external '+str(attempt)+' '+candidate)
        git(self.b,'add',str(path.relative_to(self.b))); git(self.b,'commit','-m','external competitor'); git(self.b,'push','origin','HEAD:refs/heads/main')
    def stage(self): put(self.d); p=self.rt.select(); self.assertEqual(p['status'],'PENDING_DEPLOY'); return p
    def receipt(self,p): return {'commit_sha':p['commit_sha'],'deployed_site_sha256':p['fingerprint'],'verified':True}
    def audited(self,p): return self.rt.transition(p,'PENDING_DEPLOY','AUDIT_PENDING',self.receipt(p))
    def ack_pending(self,p):
        a=self.audited(p); rows=self.show('content/articles.json')['articles']; receipt=audit_receipt('AUDIT_STATE '+json.dumps({'sha':p['commit_sha'],'hashes':{x['id']:digest(canonical(x)) for x in rows}}),p,rows)
        return self.rt.transition(a,'AUDIT_PENDING','ACK_PENDING',receipt)
    def test_01_real_stage_commit_push_and_exact_receipt(self):
        p=self.stage(); self.assertEqual(p['commit_sha'],self.head()); self.assertEqual(git(self.remote,'rev-list','--count','main'),'2'); self.assertEqual(self.show('content/articles.json')['articles'][0]['id'],'sample-news'); self.assertEqual(git(self.remote,'cat-file','-t','main:assets/images/sample.png'),'blob'); self.assertEqual(self.show(LEDGER/'p1.json')['fingerprint'],p['fingerprint']); self.assertEqual(pending(self.a),['p1']); self.assertEqual(fingerprint(self.a),p['fingerprint']); self.assertEqual(self.d.location('f1'),'inbox')
        p=self.ack_pending(p); self.assertEqual(self.show(STATE)['commit_sha'],p['commit_sha']); p=self.rt.acknowledge(p); self.assertEqual(p['status'],'DONE'); self.assertEqual(self.d.location('f1'),'done'); self.assertEqual(pending(self.a),[]); self.assertEqual(git(self.remote,'rev-list','--count','main'),'5')
    def test_02_non_fast_forward_reapplies_latest_without_overwriting(self):
        calls=[]
        def hook(attempt,base,candidate):
            calls.append(attempt)
            if attempt==1: self.competitor(attempt,base,candidate,public=True)
        self.tx.before_push=hook; p=self.stage(); self.assertEqual(calls,[1,2]); self.assertTrue(git(self.remote,'show','main:index.html').startswith('external')); self.assertEqual(git(self.remote,'rev-list','--count','main'),'3'); self.assertEqual(p['commit_sha'],self.head())
    def test_03_retry_bound_no_force(self):
        calls=[]
        def hook(attempt,base,candidate): calls.append(attempt); self.competitor(attempt,base,candidate)
        self.tx.attempts=3; self.tx.before_push=hook; put(self.d)
        with self.assertRaisesRegex(GitFailure,'exhausted'): self.rt.prepare('f1')
        self.assertEqual(calls,[1,2,3]); self.assertEqual(self.show('content/articles.json')['articles'],[]); self.assertEqual(git(self.remote,'rev-list','--count','main'),'4'); self.assertEqual(self.d.location('f1'),'inbox')
    def test_04_revalidate_competing_article_id(self):
        def hook(attempt,base,candidate):
            if attempt!=1: return
            a=article(title='external article'); (self.b/'content/articles.json').write_bytes(canonical({'articles':[a]})); git(self.b,'add','content/articles.json'); git(self.b,'commit','-m','conflicting article'); git(self.b,'push','origin','HEAD:refs/heads/main')
        self.tx.before_push=hook; put(self.d)
        with self.assertRaisesRegex(Reject,'ID conflict'): self.rt.prepare('f1')
        self.assertEqual(self.show('content/articles.json')['articles'][0]['title'],'external article'); self.assertEqual(git(self.remote,'rev-list','--count','main'),'2')
    def test_05_rejected_push_no_upstream_movement(self):
        hook=self.remote/'hooks/pre-receive'; hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755); put(self.d)
        with self.assertRaisesRegex(GitFailure,'without upstream movement'): self.rt.prepare('f1')
        self.assertEqual(self.head(),self.base); self.assertEqual(self.d.location('f1'),'inbox')
    def test_06_build_failure_atomic_rollback(self):
        put(self.d)
        def fail(root): raise RuntimeError('fixture build failure')
        self.rt.build=fail
        with self.assertRaisesRegex(RuntimeError,'fixture build failure'): self.rt.prepare('f1')
        self.assertEqual(self.head(),self.base); self.assertFalse((self.a/'assets/images/sample.png').exists()); self.assertFalse(git(self.a,'status','--porcelain'))
    def test_07_pending_deploy_bad_receipt_and_restart(self):
        p=self.stage(); head=self.head()
        with self.assertRaises(Retry): self.rt.transition(p,'PENDING_DEPLOY','AUDIT_PENDING',{})
        self.assertEqual(self.head(),head); self.assertEqual(self.rt.select()['commit_sha'],p['commit_sha']); self.assertEqual(self.d.location('f1'),'inbox'); self.assertFalse((self.a/STATE).exists())
    def test_08_ack_failure_after_move_recovers_same_content_commit(self):
        p=self.ack_pending(self.stage()); head=self.head(); self.d.fail_after_move=True
        with self.assertRaises(Retry): self.rt.acknowledge(p)
        self.assertEqual(self.head(),head); self.assertEqual(self.d.location('f1'),'done'); self.assertEqual(self.rt.select()['status'],'ACK_PENDING'); self.assertEqual(self.rt.acknowledge(p)['status'],'DONE'); self.assertEqual(self.show(STATE)['commit_sha'],p['commit_sha'])
    def test_09_duplicate_done_no_additional_commit(self):
        p=self.rt.acknowledge(self.ack_pending(self.stage())); head=self.head(); put(self.d,'f2'); self.assertIsNone(self.rt.select()); self.assertEqual(self.head(),head); self.assertEqual(self.d.location('f2'),'done'); self.assertEqual(self.show(STATE)['commit_sha'],p['commit_sha'])
    def test_10_invalid_package_quarantine_durable(self):
        a=article(); del a['summary']; put(self.d,a=a); self.assertIsNone(self.rt.select()); self.assertEqual(self.d.location('f1'),'hold'); self.assertEqual(self.show('status/manual-hold/f1.json')['status'],'HOLD'); self.assertEqual(self.show('content/articles.json')['articles'],[])
    def test_11_hold_resume_after_move_response_loss(self):
        a=article(); del a['summary']; put(self.d,a=a); original=self.d.move
        def lost(f,d): original(f,d); raise Retry('lost response')
        self.d.move=lost
        with self.assertRaises(Retry): self.rt.select()
        self.assertEqual(self.show('status/manual-hold/f1.json')['status'],'HOLD_PENDING'); self.d.move=original; self.assertIsNone(self.rt.select()); self.assertEqual(self.show('status/manual-hold/f1.json')['status'],'HOLD')
    def test_12_pending_blocks_next_and_external_public_change(self):
        p=self.stage(); put(self.d,'f2','p2',article(id='next',path='assets/images/next.png')); self.assertEqual(self.rt.select()['package_id'],'p1'); self.competitor(1,p['commit_sha'],p['commit_sha'],public=True)
        with self.assertRaises(Retry): assert_current(self.tx,p)
        with self.assertRaises(Retry): self.rt.select()
        self.assertEqual(self.d.location('f2'),'inbox'); self.assertEqual(self.d.location('f1'),'inbox')
    def test_13_status_only_competition_during_transition(self):
        p=self.stage(); self.tx.before_push=lambda n,b,c:self.competitor(n,b,c) if n==1 else None; a=self.audited(p); self.assertEqual(a['status'],'AUDIT_PENDING'); self.assertEqual(self.show(STATE)['commit_sha'],p['commit_sha']); self.assertEqual(fingerprint(self.a),p['fingerprint'])
    def test_14_new_empty_source_column_rejected_even_with_hash(self):
        h=put(self.d,a=article(category='column',type='위원장 칼럼',sources=[])); self.rt.approval_hash=h
        with self.assertRaisesRegex(Reject,'missing sources'): self.rt.prepare('f1')
        self.assertEqual(self.head(),self.base)
    def test_15_protected_exact_manifest_approval(self):
        h=put(self.d,a=article(id='20261211-ai-trust-column',category='column',type='위원장 칼럼',sources=[]))
        with self.assertRaisesRegex(Reject,'explicit approved'): self.rt.prepare('f1')
        self.rt.approval_hash=h; self.assertEqual(self.rt.prepare('f1')['status'],'PENDING_DEPLOY')
    def test_16_stale_update_rejected_on_retry(self):
        p=self.rt.acknowledge(self.ack_pending(self.stage())); old=self.show('content/articles.json')['articles'][0]
        put(self.d,'f2','p2',article(title='our update'),action='update',expected=digest(canonical(old)))
        def hook(n,b,c):
            if n!=1:return
            git(self.b,'fetch','origin','main'); git(self.b,'reset','--hard','origin/main'); store=read(self.b/'content/articles.json'); store['articles'][0]['title']='competitor update'; (self.b/'content/articles.json').write_bytes(canonical(store)); git(self.b,'add','content/articles.json'); git(self.b,'commit','-m','external update'); git(self.b,'push','origin','HEAD:refs/heads/main')
        self.tx.before_push=hook
        with self.assertRaisesRegex(Reject,'stale update'): self.rt.prepare('f2')
        self.assertEqual(self.show('content/articles.json')['articles'][0]['title'],'competitor update')

    def test_17_audit_hash_and_receipt_required(self):
        p=self.audited(self.stage()); head=self.head(); rows=self.show('content/articles.json')['articles']
        with self.assertRaises(Retry): audit_receipt('AUDIT_STATE '+json.dumps({'sha':p['commit_sha'],'hashes':{}}),p,rows)
        with self.assertRaises(Retry): self.rt.transition(p,'AUDIT_PENDING','ACK_PENDING')
        self.assertEqual(self.head(),head); self.assertEqual(self.rt.select()['status'],'AUDIT_PENDING'); self.assertEqual(self.d.location('f1'),'inbox')
    def test_18_ack_package_mutation_fails_closed(self):
        p=self.ack_pending(self.stage()); head=self.head(); self.d.data['f1']['asset']=raster(color='blue')
        with self.assertRaises(Reject): self.rt.acknowledge(p)
        self.assertEqual(self.head(),head); self.assertEqual(self.d.location('f1'),'inbox'); self.assertEqual(self.rt.select()['status'],'ACK_PENDING')
    def test_19_unified_fence_required_before_live_prepare(self):
        import yaml
        root=self.a; p=root/'.github/workflows/site-publish-and-deploy.yml'; p.parent.mkdir(parents=True)
        w={'concurrency':{'group':'magazine-main-deploy','cancel-in-progress':'false'},'jobs':{'publish-and-deploy':{'steps':[{'id':'sync_push'}]}}}
        p.write_text(yaml.safe_dump(w))
        with self.assertRaisesRegex(Retry,'fence not installed'): assert_unified_fence(root)
        (root/'scripts').mkdir(); (root/'scripts/check_manual_fence.py').write_text('# fixture')
        w['jobs']['publish-and-deploy']['steps'].insert(0,{'name':'Block unified writes and deployment while manual transaction pending','if':'inputs.dry_run != true','run':'python scripts/check_manual_fence.py'})
        p.write_text(yaml.safe_dump(w)); assert_unified_fence(root)

class PreflightTests(unittest.TestCase):
    class ProbeDrive:
        def __init__(self):
            from unittest.mock import Mock
            self.folders={'inbox':'in','done':'out','hold':'hold'}; self.parent='inbox'; self.moves=[]; self.files=Mock(); self.files.update.side_effect=self.update
        def update(self,**kw):
            from unittest.mock import Mock
            self.parent=next(k for k,v in self.folders.items() if v==kw['addParents']); self.moves.append(self.parent); return Mock()
        def meta(self,i): return {'name':'DEV03-PROBE' if i=='probe' else i,'mimeType':FOLDERS}
        def children(self,i): return [{'id':'text','name':'probe.txt'}] if i=='probe' else []
        def read(self,folder,id,limit): return b'DEV03-PROBE\n'
        def location(self,i): return self.parent
    def test_probe_moves_and_restores(self):
        d=self.ProbeDrive(); preflight(d,'probe'); self.assertEqual(d.moves,['done','hold','inbox']); self.assertEqual(d.parent,'inbox')
    def test_non_probe_no_move(self):
        d=self.ProbeDrive()
        with self.assertRaises(Reject): preflight(d,'other')
        self.assertEqual(d.moves,[])
if __name__=='__main__': unittest.main()
