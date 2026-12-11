"""DEV-02 local candidate. No production CLI, remote Git, or live Pages operations.
Ports: Drive API reader/mover; repository, deploy and audit adapters. Production
repository/Pages adapters intentionally not supplied at this stage.
"""
from __future__ import annotations
import base64, copy, datetime, fcntl, hashlib, io, json, os, re, tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from jsonschema import Draft202012Validator
from PIL import Image
from audit_gate import check

SCHEMA = Path(__file__).resolve().parents[1]/'schemas/manual-publish-manifest.schema.json'
MAX_FILE=10*1024*1024; MAX_MANIFEST=128*1024; MAX_TOTAL=40*1024*1024
MAX_ARTICLE=512*1024
ORIGINAL_ID='20261211-ai-trust-column'
CATEGORIES={'news','administration','culture','party','column'}
REQ={'id','title','category','date','type','priority','summary','body','sources','image'}
OPTIONAL={'updated','tags','imageAlt','imageCaption','thumbnailType','imagePlacement','headings','figures'}
SHA=re.compile(r'^[a-f0-9]{64}$')
ID=re.compile(r'^[a-z0-9-]+$')
SAFE_SVG_TAGS=set('svg g defs title desc rect circle ellipse line polyline polygon path text tspan lineargradient radialgradient stop clippath mask'.split())
SAFE_SVG_ATTRS=set('xmlns viewbox width height id class role aria-label x y x1 y1 x2 y2 cx cy r rx ry dx dy d points fill fill-opacity fill-rule stroke stroke-width stroke-opacity stroke-linecap stroke-linejoin stroke-dasharray opacity transform font-family font-size font-weight text-anchor dominant-baseline letter-spacing offset stop-color stop-opacity gradientunits clip-path mask preserveaspectratio'.split())

class Reject(Exception): pass
class Retry(Exception): pass
class Busy(Retry): pass

def digest(b): return hashlib.sha256(b).hexdigest()
def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def json_load(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise Reject('duplicate JSON key')
            d[k]=v
        return d
    try: return json.loads(raw.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    except (ValueError,UnicodeError) as e: raise Reject('invalid JSON') from e

def atomic_json(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.tmp-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(canonical(obj)); f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
        dfd=os.open(path.parent,os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        if os.path.exists(name): os.unlink(name)

@contextmanager
def exclusive(path):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as e: raise Busy('publication lock busy') from e
        try: yield
        finally: fcntl.flock(f,fcntl.LOCK_UN)

def refs(a):
    if not isinstance(a.get('figures',[]),list): raise Reject('invalid figures')
    pairs=[(a.get('image'),'thumbnail')]
    for f in a.get('figures',[]):
        if not isinstance(f,dict) or set(f)-{'after','image','alt','caption'} or type(f.get('after')) is not int or not 0<=f['after']<=len(a.get('body',[])): raise Reject('invalid figure')
        if any(not isinstance(f[k],str) for k in ('alt','caption') if k in f): raise Reject('invalid figure text')
        pairs.append((f.get('image'),'figure'))
    if any(not isinstance(p,str) or not re.fullmatch(r'assets/images/(?:[a-z0-9-]+/)*[a-z0-9-]+\.(?:png|jpg|jpeg|webp|svg)',p) for p,_ in pairs): raise Reject('invalid/missing local image reference')
    if len({p for p,_ in pairs})!=len(pairs): raise Reject('duplicate asset role/path')
    return dict(pairs)

def asset_check(path,b):
    if not 0<len(b)<=MAX_FILE: raise Reject('asset size')
    ext=Path(path).suffix
    if ext=='.svg':
        if len(b)>200*1024 or re.search(rb'<!DOCTYPE|<!ENTITY|<\?xml-stylesheet',b,re.I): raise Reject('unsafe SVG prolog')
        try: root=ET.fromstring(b)
        except ET.ParseError as e: raise Reject('invalid SVG') from e
        if root.tag not in ('svg','{http://www.w3.org/2000/svg}svg'): raise Reject('invalid SVG root')
        for el in root.iter():
            if el.tag.startswith('{') and not el.tag.startswith('{http://www.w3.org/2000/svg}'): raise Reject('SVG namespace')
            if el.tag.split('}')[-1].lower() not in SAFE_SVG_TAGS: raise Reject('unsafe SVG tag')
            for k,v in el.attrib.items():
                if k.startswith('{') or k.lower() not in SAFE_SVG_ATTRS: raise Reject('unsafe SVG attribute')
                low=v.lower()
                if any(t in low for t in ('javascript:','vbscript:','data:','http:','https:','//','..','@import','expression(')) or ('url(' in low and not re.fullmatch(r'url\(#[-a-zA-Z0-9_]+\)',v.strip())): raise Reject('unsafe SVG reference')
    else:
        expected={'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.webp':'WEBP'}[ext]
        try:
            with Image.open(io.BytesIO(b)) as im:
                if im.format!=expected or im.width*im.height>25_000_000 or getattr(im,'n_frames',1)!=1: raise Reject('image format/dimensions')
                im.verify()
            with Image.open(io.BytesIO(b)) as im: im.load()
        except (OSError,ValueError,Image.DecompressionBombError) as e: raise Reject('invalid raster image') from e

def protected(a,config):
    home=config.get('homepage',{})
    ids={home.get('coverArticleId'),home.get('todayIssueId')}
    ids.update(config.get(k) for k in ('coverStory','coverStoryId','todaysIssueId'))
    for k in ('featuredIds','protectedIds','pinnedIds'): ids.update(config.get(k,[]))
    t=a.get('type','')
    return a.get('category')=='column' or a.get('protected') is True or t in {'칼럼','특별기획','기획연재'} or '기획' in t or a.get('id') in ids

def validate_article(a):
    if not isinstance(a,dict) or not REQ<=set(a) or set(a)-REQ-OPTIONAL: raise Reject('article field mismatch')
    if not isinstance(a['id'],str) or not ID.fullmatch(a['id']) or not isinstance(a['category'],str) or a['category'] not in CATEGORIES: raise Reject('article ID/category')
    for k,n in [('title',150),('summary',500),('type',100)]:
        if not isinstance(a[k],str) or not a[k].strip() or len(a[k])>n: raise Reject('invalid '+k)
    for k in ('date','updated'):
        if k in a:
            try:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',a[k]): raise ValueError()
                datetime.date.fromisoformat(a[k])
            except (ValueError,TypeError): raise Reject('invalid date')
    if type(a['priority']) is not int or not 1<=a['priority']<=200: raise Reject('invalid priority')
    if not isinstance(a['body'],list) or not a['body'] or any(not isinstance(x,str) or not x.strip() for x in a['body']): raise Reject('invalid body')
    if not isinstance(a['sources'],list): raise Reject('sources type')
    if not a['sources'] and not (a['id']==ORIGINAL_ID and a['category']=='column' and a['type']=='위원장 칼럼'): raise Reject('missing sources; new original-column policy not approved')
    for s in a['sources']:
        if not isinstance(s,dict) or set(s)!={'label','url'} or not isinstance(s['label'],str) or not s['label'].strip() or not isinstance(s['url'],str): raise Reject('invalid source')
        try: u=urlparse(s['url'])
        except ValueError as e: raise Reject('invalid source URL') from e
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password: raise Reject('invalid source URL')
    for k in ('imageAlt','imageCaption','thumbnailType','imagePlacement'):
        if k in a and not isinstance(a[k],str): raise Reject('invalid '+k)
    if 'tags' in a and (not isinstance(a['tags'],list) or any(not isinstance(t,str) or not t.strip() for t in a['tags'])): raise Reject('invalid tags')
    if 'headings' in a and (not isinstance(a['headings'],dict) or any(not isinstance(v,str) for v in a['headings'].values())): raise Reject('invalid headings')
    return refs(a)

class DriveAPI:
    """Injected google Drive v3 service; never authenticates itself. Folder per package.
    API service is deliberately not instantiated in DEV-02. No native Docs conversion.
    """
    def __init__(self,service,inbox,done,hold):
        if len({inbox,done,hold})!=3: raise ValueError('distinct folders required')
        self.files=service.files(); self.folders={'inbox':inbox,'done':done,'hold':hold}
    def meta(self,id):
        return self.files.get(fileId=id,fields='id,name,mimeType,size,parents,trashed,capabilities(canDownload)',supportsAllDrives=True).execute()
    def children(self,folder):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',folder): raise Reject('invalid folder id')
        out=[]; token=None
        while True:
            r=self.files.list(q=f"'{folder}' in parents and trashed = false",fields='nextPageToken,incompleteSearch,files(id,name,mimeType,size,parents)',pageSize=100,pageToken=token,supportsAllDrives=True,includeItemsFromAllDrives=True).execute()
            if r.get('incompleteSearch'): raise Retry('incomplete Drive listing')
            out.extend(r.get('files',[])); token=r.get('nextPageToken')
            if not token: return out
            if len(out)>10000: raise Retry('Drive listing limit')
    def read(self,folder,id,limit):
        m=self.meta(id)
        if m.get('trashed') or m.get('parents')!=[folder] or m.get('mimeType','').startswith('application/vnd.google-apps.') or m.get('capabilities',{}).get('canDownload') is not True: raise Reject('invalid Drive file')
        try: size=int(m.get('size',-1))
        except (ValueError,TypeError): raise Reject('invalid Drive size')
        if not 0<size<=limit: raise Reject('Drive size limit')
        b=self.files.get_media(fileId=id,supportsAllDrives=True).execute()
        if not isinstance(b,bytes) or len(b)!=size: raise Retry('Drive read size changed')
        return b
    def ready(self,folder):
        m=self.meta(folder)
        if m.get('mimeType')!='application/vnd.google-apps.folder' or m.get('trashed') or m.get('parents') not in ([self.folders['inbox']],[self.folders['done']]): raise Reject('invalid package folder')
        entries=[x for x in self.children(folder) if x.get('name')=='ready.json']
        if not entries: return None
        if len(entries)!=1: raise Reject('ambiguous ready marker')
        return self.read(folder,entries[0]['id'],4096)
    def move(self,folder,dest):
        target=self.folders[dest]; m=self.meta(folder)
        if m.get('parents')==[target]: return
        if m.get('parents')!=[self.folders['inbox']]: raise Retry('unexpected Drive parent')
        self.files.update(fileId=folder,addParents=target,removeParents=self.folders['inbox'],fields='id,parents',supportsAllDrives=True).execute()
        if self.meta(folder).get('parents')!=[target]: raise Retry('move readback mismatch')
    def location(self,folder):
        p=self.meta(folder).get('parents'); return next((k for k,v in self.folders.items() if p==[v]),None)

class LocalRepo:
    """Atomic mock repository; hashes are simulated commit IDs, not Git SHAs.
    One JSON transaction persists public content and ledger together. No network.
    """
    def __init__(self,path,config=None,articles=None,assets=None):
        self.path=Path(path)
        if not self.path.exists():
            atomic_json(self.path,{'config':config or {'categories':[[c,c] for c in sorted(CATEGORIES)]},'articles':articles or [],'assets':{k:base64.b64encode(v).decode() for k,v in (assets or {}).items()},'ledger':{},'holds':{},'commits':0,'deploy_state':None})
    def load(self): return json_load(self.path.read_bytes())
    def save(self,s): atomic_json(self.path,s)
    @property
    def lock(self): return self.path.with_suffix('.lock')
    @staticmethod
    def fingerprint(s): return digest(canonical({k:s[k] for k in ('config','articles','assets')}))
    def commit(self,s,pid,record):
        s['commits']+=1; record['commit_sha']=digest(canonical([s['commits'],pid,self.fingerprint(s)])); record['fingerprint']=self.fingerprint(s); s['ledger'][pid]=record; self.save(s)
    def audit_candidate(self,s,baseline):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for p,obj in [('config/site.json',s['config']),('content/articles.json',{'articles':s['articles']})]:
                target=root/p; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(canonical(obj))
            for p,b in s['assets'].items():
                target=root/p
                if not target.resolve().is_relative_to(root) or target.is_symlink(): raise Reject('unsafe stored asset')
                target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(base64.b64decode(b))
            errors,_,_=check(root,baseline)
            if errors: raise Reject('audit: '+ '; '.join(errors))

class Publisher:
    def __init__(self,drive,repo,deployer,auditor,approvals=None):
        self.drive=drive; self.repo=repo; self.deployer=deployer; self.auditor=auditor; self.approvals=approvals or {}
    def package(self,folder):
        raw=self.drive.ready(folder)
        if raw is None: return None
        if len(raw)>4096: raise Reject('ready too large')
        ready=json_load(raw)
        if not isinstance(ready,dict) or set(ready)!={'manifest_id','manifest_sha256'} or not isinstance(ready['manifest_id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,150}',ready['manifest_id']) or not isinstance(ready['manifest_sha256'],str) or not SHA.fullmatch(ready['manifest_sha256']): raise Reject('bad ready')
        manifest=self.drive.read(folder,ready['manifest_id'],MAX_MANIFEST)
        if digest(manifest)!=ready['manifest_sha256']: raise Reject('manifest hash mismatch')
        m=json_load(manifest)
        errors=list(Draft202012Validator(json_load(SCHEMA.read_bytes())).iter_errors(m))
        if errors: raise Reject('manifest schema: '+errors[0].message)
        return m,digest(manifest)
    def load_files(self,folder,m):
        ds=[m['article']]+m['assets']; ids=[d['file_id'] for d in ds]; paths=[d['path'] for d in ds]
        if len(set(ids))!=len(ids) or len(set(paths))!=len(paths) or sum(d['size'] for d in ds)>MAX_TOTAL: raise Reject('duplicate files or total size')
        out={}
        for d in ds:
            b=self.drive.read(folder,d['file_id'],MAX_ARTICLE if d['role']=='article' else MAX_FILE)
            if len(b)!=d['size'] or digest(b)!=d['sha256']: raise Reject('file size/hash mismatch')
            if d['role']!='article': asset_check(d['path'],b)
            out[d['path']]=b
        a=json_load(out.pop('article.json')); expected=validate_article(a)
        if expected!={d['path']:d['role'] for d in m['assets']}: raise Reject('asset reference/role mismatch')
        return a,out
    def hold(self,folder,reason,result='HOLD'):
        state=self.repo.load(); state.setdefault('holds',{})[folder]={'reason':str(reason),'status':'HOLD_PENDING'}; self.repo.save(state)
        self.drive.move(folder,'hold')
        if self.drive.location(folder)!='hold': raise Retry('hold readback failed')
        state['holds'][folder]['status']='HOLD'; self.repo.save(state); return result
    def run(self,folder):
        with exclusive(self.repo.lock):
            try: pkg=self.package(folder)
            except Reject as e: return self.hold(folder,e)
            if pkg is None: return 'NOT_READY'
            m,mh=pkg; pid=m['package_id']; s=self.repo.load(); r=s['ledger'].get(pid)
            if r and r['manifest_sha256']!=mh:
                return self.hold(folder,'package_id manifest hash conflict','HOLD_CONFLICT')
            if r and r['status']=='DONE':
                try: self.load_files(folder,m)
                except Reject as e: return self.hold(folder,e)
                self.drive.move(folder,'done')
                if self.drive.location(folder)!='done': raise Retry('duplicate ACK readback failed')
                return 'DUPLICATE'
            # Prevent any new transaction overtaking an unfinished deployment.
            if any(k!=pid and x['status']!='DONE' for k,x in s['ledger'].items()): return 'WAIT_PENDING'
            if not r:
                try:
                    a,files=self.load_files(folder,m); old=next((x for x in s['articles'] if x['id']==a['id']),None)
                    if protected(a,s['config']) or (old and protected(old,s['config'])):
                        # trusted registry is outside the untrusted manifest; exact content binding
                        if self.approvals.get(m.get('approval_ref'))!={'package_id':pid,'manifest_sha256':mh}: raise Reject('protected article requires trusted approval')
                    if m['action']=='create' and old: raise Reject('article ID conflict')
                    if m['action']=='update' and (not old or digest(canonical(old))!=m['expected_article_sha256']): raise Reject('stale or missing update target')
                    other_refs=set()
                    for x in s['articles']:
                        if x['id']!=a['id']:
                            other_refs.add(x.get('image')); other_refs.update(f.get('image') for f in x.get('figures',[]) if isinstance(f,dict))
                    old_refs=set(refs(old)) if old else set()
                    for p,b in files.items():
                        enc=base64.b64encode(b).decode()
                        if p in s['assets'] and s['assets'][p]!=enc and (p in other_refs or p not in old_refs): raise Reject('asset overwrite denied')
                        s['assets'][p]=enc
                    baseline={x['id'] for x in s['articles']}
                    s['articles']=[a]+[x for x in s['articles'] if x['id']!=a['id']]
                    self.repo.audit_candidate(s,baseline)
                    r={'manifest_sha256':mh,'status':'PENDING_DEPLOY','article_id':a['id']}
                    self.repo.commit(s,pid,r)
                except Reject as e:
                    return self.hold(folder,e)
            # Durable state survives deploy/audit/ack failures. Verify exact snapshot.
            s=self.repo.load(); r=s['ledger'][pid]
            if self.repo.fingerprint(s)!=r['fingerprint']: raise Retry('repository changed since staging')
            if r['status']=='PENDING_DEPLOY':
                receipt=self.deployer.deploy(r['commit_sha'],r['fingerprint'])
                if receipt!={'commit_sha':r['commit_sha'],'deployed_site_sha256':r['fingerprint'],'verified':True}: raise Retry('deployment verification failed')
                s['deploy_state']={'commit_sha':r['commit_sha'],'deployed_site_sha256':r['fingerprint'],'recorded_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}; r['status']='AUDIT_PENDING'; self.repo.save(s)
            if r['status']=='AUDIT_PENDING':
                if self.auditor.sync(s['deploy_state'],len(s['articles']))!={'commit_sha':r['commit_sha'],'article_count':len(s['articles'])}: raise Retry('audit sync mismatch')
                r['status']='ACK_PENDING'; self.repo.save(s)
            if r['status']=='ACK_PENDING':
                self.drive.move(folder,'done')
                if self.drive.location(folder)!='done': raise Retry('ACK readback failed')
                r['status']='DONE'; self.repo.save(s)
            return 'DONE'
