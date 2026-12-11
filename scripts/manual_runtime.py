"""DEV-02B candidate: actual Git + injected Drive; workflow supplies Pages receipt.
No cloud calls during local tests. Runtime commands require explicit Actions guards.
"""
import argparse, datetime, hashlib, json, os, re, subprocess, sys
from pathlib import Path
from manual_git import GitTransaction, GitFailure
from pull_drive_package import Publisher, DriveAPI, Reject, Retry, digest, canonical, json_load, validate_article, refs, protected, atomic_json
from audit_gate import check

LEDGER=Path('status/manual-publish'); HOLDS=Path('status/manual-hold'); STATE=Path('status/deploy-state.json')
FOLDERS='application/vnd.google-apps.folder'
PUBLIC_FILES=('index.html','citizen.html','voice.html','greeting.html','admin.html','sitemap.xml','rss.xml','manifest.webmanifest','sw.js')
PUBLIC_DIRS=('articles','assets','config','content')

def read(p): return json_load(p.read_bytes())
def now(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='seconds')
def fingerprint(root):
    h=hashlib.sha256(); paths=[root/p for p in PUBLIC_FILES if (root/p).is_file()]
    for d in PUBLIC_DIRS:
        if (root/d).is_dir(): paths.extend(p for p in (root/d).rglob('*') if p.is_file())
    for p in sorted(paths,key=lambda p:p.relative_to(root).as_posix()):
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()): raise Reject('unsafe public path')
        h.update(p.relative_to(root).as_posix().encode()+b'\0'+p.read_bytes()+b'\0')
    return h.hexdigest()
def run(root,*args): subprocess.run(args,cwd=root,check=True,timeout=300)
def assert_current(git,plan):
    root=git.root
    if fingerprint(root)!=plan['fingerprint']: raise Retry('local public snapshot mismatch')
    upstream=git.latest()
    diff=git.git('diff','--quiet','HEAD',upstream,'--',*PUBLIC_FILES,*PUBLIC_DIRS,check=False)
    if diff.returncode!=0: raise Retry('upstream public snapshot changed or diff failed')

def ledger(root): return {p.stem:read(p) for p in sorted((root/LEDGER).glob('*.json'))}
def path_for(pid):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}',pid): raise Reject('package id')
    return LEDGER/(pid+'.json')
def safe_file(root,rel):
    p=root/rel
    if not p.resolve().is_relative_to(root.resolve()) or any(q.is_symlink() for q in [p,*p.parents] if q!=root and q.is_relative_to(root)): raise Reject('unsafe asset path')
    return p

class Runtime:
    def __init__(self,git,drive,build=None,approval_hash='', baseline_ids=None):
        self.git=git; self.drive=drive; self.loader=Publisher(drive,None,None,None)
        self.build=build or self.build_candidate; self.approval_hash=approval_hash; self.baseline_ids=baseline_ids
    @staticmethod
    def build_candidate(root):
        run(root,sys.executable,'scripts/generate_seo.py'); run(root,sys.executable,'scripts/validate.py')
    def prepare(self,folder):
        pkg=self.loader.package(folder)
        if pkg is None: return None
        m,mh=pkg; a,assets=self.loader.load_files(folder,m); pid=m['package_id']; lp=path_for(pid)
        def mutate(root,base):
            records=ledger(root); existing=records.get(pid)
            if existing:
                if existing['manifest_sha256']!=mh: raise Reject('package ID/hash conflict')
                if existing['folder_id']!=folder and existing['status']!='DONE': raise Retry('original package pending')
                return []
            if any(r['status']!='DONE' for r in records.values()): raise Retry('another publication pending')
            cfg=read(root/'config/site.json'); store=read(root/'content/articles.json'); rows=store['articles']; old=next((x for x in rows if x['id']==a['id']),None)
            if protected(a,cfg) or (old and protected(old,cfg)):
                if self.approval_hash!=mh: raise Reject('protected article requires explicit approved manifest hash')
            if m['action']=='create' and old: raise Reject('article ID conflict')
            if m['action']=='update' and (not old or digest(canonical(old))!=m['expected_article_sha256']): raise Reject('stale update')
            other=set()
            for x in rows:
                if x['id']!=a['id']:
                    other.add(x.get('image')); other.update(f.get('image') for f in x.get('figures',[]) if isinstance(f,dict))
            oldrefs=set(refs(old)) if old else set()
            for rel,b in assets.items():
                p=safe_file(root,rel)
                if p.exists() and p.read_bytes()!=b and (rel in other or rel not in oldrefs): raise Reject('asset overwrite denied')
                p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b)
            store['articles']=[a]+[x for x in rows if x['id']!=a['id']]; store['updated']=now()[:10]
            atomic_json(root/'content/articles.json',store)
            errors,_,_=check(root,self.baseline_ids if self.baseline_ids is not None else {x['id'] for x in rows})
            if errors: raise Reject('audit gate: '+'; '.join(errors))
            self.build(root)
            atomic_json(root/lp,{'package_id':pid,'manifest_sha256':mh,'folder_id':folder,'article_id':a['id'],'asset_paths':sorted(assets),'article_count':len(store['articles']),'fingerprint':fingerprint(root),'status':'PENDING_DEPLOY'})
            paths=['content/articles.json',str(lp),*assets]
            paths.extend(p for p in ('index.html','articles','rss.xml','sitemap.xml') if (root/p).exists())
            return paths
        self.git.transact(mutate,'manual: stage '+pid)
        return self.plan(pid)
    def plan(self,pid):
        root=self.git.root; self.git.checkout(self.git.latest()); lp=path_for(pid); r=read(root/lp)
        # Commit adding the ledger is the exact publication snapshot; no circular self-hash.
        sha=self.git.git('log','--diff-filter=A','--format=%H','--',str(lp)).stdout.strip().splitlines()[-1]
        r['commit_sha']=sha
        if r['status']!='DONE' and fingerprint(root)!=r['fingerprint']: raise Retry('public tree changed; refuse stale deployment/ACK')
        return r
    def pending(self):
        self.git.checkout(self.git.latest()); rows=[r for r in ledger(self.git.root).values() if r['status']!='DONE']
        if len(rows)>1: raise Retry('multiple pending transactions')
        return self.plan(rows[0]['package_id']) if rows else None
    def transition(self,plan,expected,target,receipt=None):
        pid=plan['package_id']; lp=path_for(pid)
        def mutate(root,base):
            r=read(root/lp)
            if r['manifest_sha256']!=plan['manifest_sha256'] or r['fingerprint']!=plan['fingerprint'] or fingerprint(root)!=plan['fingerprint']: raise Retry('snapshot changed during status transition')
            if r['status']==target: return []
            if r['status']!=expected: raise Retry('unexpected ledger state')
            paths=[str(lp)]
            if target=='AUDIT_PENDING':
                if receipt!={'commit_sha':plan['commit_sha'],'deployed_site_sha256':plan['fingerprint'],'verified':True}: raise Retry('bad deploy receipt')
                atomic_json(root/STATE,{'commit_sha':plan['commit_sha'],'deployed_site_sha256':plan['fingerprint'],'recorded_at':now()}); paths.append(str(STATE))
            else:
                if target=='ACK_PENDING' and receipt!={'commit_sha':plan['commit_sha'],'article_count':plan['article_count'],'verified':True}: raise Retry('bad audit receipt')
                st=read(root/STATE)
                if st['commit_sha']!=plan['commit_sha'] or st['deployed_site_sha256']!=plan['fingerprint']: raise Retry('deployment state mismatch')
            r['status']=target; atomic_json(root/lp,r); return paths
        self.git.transact(mutate,'manual: '+target+' '+pid)
        return self.plan(pid)
    def acknowledge(self,plan):
        # Recheck latest state before external side effect; shared workflow lock is also required.
        current=self.plan(plan['package_id'])
        if current['status']!='ACK_PENDING': raise Retry('not ready for ACK')
        st=read(self.git.root/STATE)
        if st['commit_sha']!=current['commit_sha'] or st['deployed_site_sha256']!=current['fingerprint']: raise Retry('ACK deploy-state mismatch')
        pkg=self.loader.package(current['folder_id'])
        if not pkg or pkg[0]['package_id']!=current['package_id'] or pkg[1]!=current['manifest_sha256']: raise Retry('ACK package changed')
        self.loader.load_files(current['folder_id'],pkg[0])
        self.drive.move(current['folder_id'],'done')
        if self.drive.location(current['folder_id'])!='done': raise Retry('ACK readback failure')
        return self.transition(current,'ACK_PENDING','DONE')
    def quarantine(self,folder,reason):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,150}',folder): raise Reject('invalid folder ID')
        lp=HOLDS/(folder+'.json')
        def record(root,base):
            if (root/lp).exists(): return []
            # Public Git ledger: do not persist arbitrary rejected input or credentials.
            atomic_json(root/lp,{'folder_id':folder,'status':'HOLD_PENDING','reason_code':'PACKAGE_REJECTED','reason_sha256':digest(str(reason).encode())}); return [str(lp)]
        self.git.transact(record,'manual: hold pending '+folder)
        self.finish_hold(lp,folder)
    def finish_hold(self,lp,folder):
        self.drive.move(folder,'hold')
        if self.drive.location(folder)!='hold': raise Retry('hold readback')
        def finish(root,base):
            r=read(root/lp); r['status']='HOLD'; atomic_json(root/lp,r); return [str(lp)]
        self.git.transact(finish,'manual: hold confirmed '+folder)
    def select(self):
        self.git.checkout(self.git.latest())
        for p in sorted((self.git.root/HOLDS).glob('*.json')):
            r=read(p)
            if r['status']=='HOLD_PENDING': self.finish_hold(p.relative_to(self.git.root),r['folder_id'])
        pending=self.pending()
        if pending: return pending
        for item in sorted(self.drive.children(self.drive.folders['inbox']),key=lambda x:x['id']):
            if item.get('mimeType')!=FOLDERS or item.get('name','').startswith('DEV03-PROBE'): continue
            folder=item['id']
            try:
                p=self.prepare(folder)
                if p is None: continue
                if p['status']=='DONE':
                    self.drive.move(folder,'done')
                    if self.drive.location(folder)!='done': raise Retry('duplicate ACK readback')
                    continue
                return p
            except Reject as e:
                # Invalid package: never edit content; move only the verified inbox child.
                print('HOLD folder='+folder+' reason=PACKAGE_REJECTED',flush=True)
                self.quarantine(folder,e)
        return None

def connect():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds=service_account.Credentials.from_service_account_info(json.loads(os.environ['MANUAL_GOOGLE_CREDENTIALS']),scopes=['https://www.googleapis.com/auth/drive'])
    return DriveAPI(build('drive','v3',credentials=creds,cache_discovery=False),*[os.environ[k] for k in ('MANUAL_INBOX_ID','MANUAL_DONE_ID','MANUAL_HOLD_ID')])
def preflight(drive,folder):
    for parent in drive.folders.values():
        m=drive.meta(parent)
        if m.get('mimeType')!=FOLDERS or m.get('trashed'): raise Reject('invalid configured folder')
        drive.children(parent)
    m=drive.meta(folder)
    if m.get('name')!='DEV03-PROBE' or m.get('mimeType')!=FOLDERS or drive.location(folder) not in ('inbox','done','hold'): raise Reject('dedicated probe required')
    entries=drive.children(folder)
    if len(entries)!=1 or entries[0].get('name')!='probe.txt': raise Reject('probe must contain only probe.txt')
    b=drive.read(folder,entries[0]['id'],4096)
    if b!=b'DEV03-PROBE\n': raise Reject('probe contents mismatch')
    for target in ('done','hold','inbox'):
        old=drive.location(folder)
        if old!=target:
            drive.files.update(fileId=folder,addParents=drive.folders[target],removeParents=drive.folders[old],fields='id,parents',supportsAllDrives=True).execute()
        if drive.location(folder)!=target or drive.read(folder,entries[0]['id'],4096)!=b: raise Retry('probe move/readback mismatch')
    print('preflight list/download/move/readback OK; no deployment')
def assert_unified_fence(root):
    import yaml
    workflow=yaml.load((root/'.github/workflows/site-publish-and-deploy.yml').read_text(),Loader=yaml.BaseLoader)
    if workflow.get('concurrency')!={'group':'magazine-main-deploy','cancel-in-progress':'false'}: raise Retry('unified concurrency mismatch')
    steps=workflow['jobs']['publish-and-deploy']['steps']
    gates=[i for i,x in enumerate(steps) if x.get('name')=='Block unified writes and deployment while manual transaction pending' and x.get('if')=='inputs.dry_run != true' and 'python scripts/check_manual_fence.py' in x.get('run','')]
    writes=[i for i,x in enumerate(steps) if x.get('id')=='sync_push']
    if len(gates)!=1 or len(writes)!=1 or gates[0]>=writes[0] or not (root/'scripts/check_manual_fence.py').is_file(): raise Retry('unified pending fence not installed; refuse manual publication')

def guard():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REPOSITORY')!='gimpo-rebuilding/magazine' or os.environ.get('GITHUB_REF')!='refs/heads/main': raise RuntimeError('production CLI restricted to approved Actions main')
def audit_receipt(text,plan,rows):
    lines=[l[len('AUDIT_STATE '):] for l in text.splitlines() if l.startswith('AUDIT_STATE ')]
    if len(lines)!=1: raise Retry('audit state missing')
    state=json.loads(lines[0]); hashes={a['id']:digest(canonical(a)) for a in rows}
    if state.get('sha')!=plan['commit_sha'] or state.get('hashes')!=hashes or len(rows)!=plan['article_count']: raise Retry('audit SHA/article hashes mismatch')
    return {'commit_sha':plan['commit_sha'],'article_count':len(rows),'verified':True}
def audit_readback(plan):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds=service_account.Credentials.from_service_account_info(json.loads(os.environ['AUDIT_GOOGLE_CREDENTIALS']),scopes=['https://www.googleapis.com/auth/documents'])
    doc=build('docs','v1',credentials=creds,cache_discovery=False).documents().get(documentId=os.environ['AUDIT_DOC_ID']).execute()
    text=''.join(e.get('textRun',{}).get('content','') for p in doc['body']['content'] for e in p.get('paragraph',{}).get('elements',[]))
    return audit_receipt(text,plan,read(Path('content/articles.json'))['articles'])
def main():
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['preflight','prepare','check-snapshot','verify','audit','ack']); p.add_argument('--plan',type=Path,default=Path('/tmp/manual-plan.json')); args=p.parse_args(); guard()
    if args.command=='preflight': preflight(connect(),os.environ['MANUAL_PROBE_ID']); return
    if os.environ.get('MANUAL_PUBLISH_ENABLED')!='true': raise RuntimeError('manual publication disabled')
    root=Path.cwd(); git=GitTransaction(root)
    if git.git('remote','get-url','origin').stdout.strip().rstrip('/') not in ('https://github.com/gimpo-rebuilding/magazine','https://github.com/gimpo-rebuilding/magazine.git'): raise RuntimeError('unexpected origin')
    if args.command=='check-snapshot':
        plan=read(args.plan)
        if plan and plan['status']=='PENDING_DEPLOY': assert_current(git,plan)
        return
    drive=connect(); rt=Runtime(git,drive,approval_hash=os.environ.get('APPROVED_MANIFEST_SHA256',''))
    if args.command=='prepare':
        assert_unified_fence(root)
        baseline=json.loads(git.git('show','326d62ad1da1e39d48edf234bce3f6eaf95af23e:content/articles.json').stdout)
        rt.baseline_ids={a['id'] for a in baseline['articles']}; plan=rt.select(); atomic_json(args.plan,plan)
        if plan: print('selected '+plan['package_id']+' '+plan['status'])
        return
    plan=read(args.plan)
    if not plan: return
    if args.command=='verify':
        if plan['status']!='PENDING_DEPLOY': return
        from process_publish_package import verify_site_live, verify_live
        assert_current(git,plan)
        base='https://gimpo-rebuilding.github.io/magazine'
        manifest=Path('/tmp/manual-verify.json'); atomic_json(manifest,{'processed':[{'slot':plan['package_id'],'result':'ready_for_verify','published_ids':[plan['article_id']],'asset_paths':plan['asset_paths']} ]})
        if verify_site_live(base,root=root)!=0: raise Retry('live site mismatch')
        verify_live(base,manifest,6,15,root=root)
        if read(manifest)['processed'][0]['result']!='success': raise Retry('live article mismatch')
        atomic_json(args.plan,rt.transition(plan,'PENDING_DEPLOY','AUDIT_PENDING',{'commit_sha':plan['commit_sha'],'deployed_site_sha256':plan['fingerprint'],'verified':True}))
    elif args.command=='audit':
        if plan['status']!='AUDIT_PENDING': return
        # Existing script independently fetches deployed SHA and performs revision-guarded readback.
        if os.environ.get('AUDIT_DRIVE_SYNC_ENABLED')!='true': raise Retry('audit synchronization disabled')
        run(root,sys.executable,'scripts/sync_audit_drive.py'); receipt=audit_readback(plan)
        atomic_json(args.plan,rt.transition(plan,'AUDIT_PENDING','ACK_PENDING',receipt))
    elif args.command=='ack':
        if plan['status']=='ACK_PENDING': atomic_json(args.plan,rt.acknowledge(plan))
if __name__=='__main__': main()
