"""Offline Phase 2 acceptance tests. Never connects to Drive or remote Git."""
import copy, json, sys, tempfile, unittest, subprocess, shutil
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock, patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import v2_docs_adapter as v2
import manual_runtime as rt
import pull_drive_package as v1
import process_publish_package as regular
import yaml
from check_manual_fence import pending as fence_pending

RAW='''@ID: 20261213-fixture
@TITLE: "인용" (‘괄호’) · 시험
@CATEGORY: news
@DATE: 2026-12-13
@TYPE: 뉴스
@PRIORITY: 50
@SUMMARY: 시험 요약
@TAGS: 하나,둘
@IMAGE: assets/images/fixture.svg
@IMAGE_ALT: 시험
@IMAGE_CAPTION: 시험
@THUMBNAIL_TYPE: infographic
@IMAGE_PLACEMENT: thumbnail-only
@HEADINGS_START
0 | 소제목
@HEADINGS_END
@BODY_START
[0] "인용" (괄호) · 시험
[1] 두 번째 문단
@BODY_END
@SOURCES_START
시험 || https://example.org/test
@SOURCES_END
'''.encode()
IMG=b'<svg width="800" height="450"><rect width="800" height="450"/></svg>'
PID='manual-20261213-fixture'
CFG={'categories':[['news','뉴스'],['column','칼럼']]}

class OfflineGit:
    def __init__(self,root):
        self.root=root
    def latest(self):return 'a'*40
    def checkout(self,sha):pass
    def git(self,*args,**kwargs):return SimpleNamespace(stdout='a'*40+'\n',returncode=0)
    def transact(self,mutate,message):return mutate(self.root,self.latest())

def fixture(root,a,old=None,pid='manual-v1-fixture'):
    for p,o in [('config/site.json',CFG),('content/articles.json',{'articles':[old] if old else []})]:
        f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(v1.canonical(o))
    blobs={}
    def descriptor(id,path,role,b):
        blobs[id]=b
        return dict(file_id=id,path=path,role=role,size=len(b),sha256=v1.digest(b))
    m=dict(schema_version='1.0',package_id=pid,action='update' if old else 'create',article=descriptor('article','article.json','article',v1.canonical(a)),assets=[descriptor('asset'+str(i),p,role,IMG) for i,(p,role) in enumerate(v1.refs(a).items())])
    if old:m['expected_article_sha256']=v1.digest(v1.canonical(old))
    blobs['manifest']=v1.canonical(m);mh=v1.digest(blobs['manifest'])
    d=Mock();d.ready.return_value=v1.canonical(dict(manifest_id='manifest',manifest_sha256=mh))
    d.read.side_effect=lambda folder,id,limit:blobs[id]
    d.folders={'inbox':'inbox'};d.children.return_value=[dict(id='one',name=pid,mimeType=rt.FOLDERS)]
    return d,mh

def validate_cli(root):
    p=root/'scripts/validate.py';p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'scripts/validate.py',p)
    out=subprocess.run([sys.executable,str(p)],cwd=root,capture_output=True,text=True,check=True)
    print(out.stdout.strip())

def ready(raw=RAW,img=IMG,old=None):
    r=dict(schema_version='2.0',mode='docs-direct',package_id=PID,article_id='20261213-fixture',action='create' if old is None else 'update',article_doc_id='fixture-doc-id',approved_source_text_sha256=v1.digest(raw),approved_image_file_id='fixture-image-id',approved_image_filename='fixture.svg',target_image_path='assets/images/fixture.svg',approved_image_size=len(img),approved_image_sha256=v1.digest(img))
    if old is not None:r['expected_article_sha256']=v1.digest(v1.canonical(old))
    r['approval_sha256']=v2.approval(r,r['approved_source_text_sha256'],r['approved_image_sha256'],len(img))
    return r
def verify(r=None,raw=RAW,img=IMG,name='fixture.svg',target=PID,external=None,old=None,cfg=CFG):
    r=r or ready(raw,img,old)
    return v2.verify(r,raw,img,PID,name,target,external or r['approval_sha256'],cfg,old)
class Phase2(unittest.TestCase):
    def reject_raw(self,*variants):
        for raw in variants:
            with self.subTest(raw=raw[:100]),self.assertRaises(v1.Reject):v2.parse(raw)
    def test_TC01(self):
        a,_=verify()
        self.assertIn('·',a['body'][0])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for p,o in [('config/site.json',CFG),('content/articles.json',{'articles':[a]})]:
                f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(v1.canonical(o))
            f=root/a['image'];f.parent.mkdir(parents=True);f.write_bytes(IMG)
            self.assertEqual(rt.check(root,set())[0],[])
            v1.validate_article(a)
            validate_cli(root)
    def test_TC02(self):
        self.reject_raw(RAW.replace(b'@TITLE: '+RAW.split(b'@TITLE: ')[1].splitlines()[0],b'@TITLE:'),RAW.replace(b'https://example.org/test',b''))
    def test_TC03(self):
        for key,value in [('TYPE','news'),('TYPE','위원장 칼럼'),('CATEGORY','column'),('IMAGE_PLACEMENT','top')]:
            line=next(x for x in RAW.splitlines() if x.startswith(('@'+key+':').encode()))
            self.reject_raw(RAW.replace(line,('@'+key+': '+value).encode()))
    def test_TC04(self):
        self.reject_raw(RAW.replace(b'[1]',b'[2]'),RAW.replace(b'@HEADINGS_END',b'0 | duplicate\n@HEADINGS_END'),RAW.replace(b'0 |',b'9 |'))
    def test_TC05(self):
        for img,name in [(b'','fixture.svg'),(IMG,'renamed.svg')]:
            with self.subTest(name=name),self.assertRaises(v1.Reject):verify(ready(),img=img,name=name)
    def test_TC06(self):
        for k,val in [('approved_by','fake'),('expected_article_sha256','a'*64),('article_id','20261213-other')]:
            r=ready();r[k]=val
            with self.subTest(k=k),self.assertRaises(v1.Reject):verify(r)
    def test_TC07(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);a=v2.parse(RAW);d,_=fixture(root,a)
            runtime=rt.Runtime(OfflineGit(root),d,build=validate_cli)
            plan=runtime.select()
            self.assertEqual(plan['status'],'PENDING_DEPLOY')
            self.assertEqual(rt.read(root/'content/articles.json')['articles'],[a])
            d.move.assert_not_called()
    def mock_v2_drive(self):
        d=Mock();d.folders={'inbox':'test-only'}
        packages={}
        for suffix in ('fixture','second','broken'):
            raw=RAW.replace(b'20261213-fixture',('20261213-'+suffix).encode())
            r=ready(raw);r.update(package_id='manual-20261213-'+suffix,article_id='20261213-'+suffix,article_doc_id='doc-'+suffix,approved_image_file_id='img-'+suffix)
            r['approval_sha256']=v2.approval(r,r['approved_source_text_sha256'],r['approved_image_sha256'],len(IMG))
            packages[suffix]=(r,raw)
        d.children.side_effect=lambda folder: [dict(id=s,name=r['package_id'],mimeType=rt.FOLDERS) for s,(r,_) in packages.items()] if folder=='test-only' else [dict(id=packages[folder][0]['article_doc_id'],name='article'),dict(id=packages[folder][0]['approved_image_file_id'],name='fixture.svg'),dict(id='ready-'+folder,name='ready.json')]
        d.meta.side_effect=lambda id: dict(name=packages[id][0]['package_id'],mimeType=rt.FOLDERS,trashed=False) if id in packages else dict(name='fixture.svg',size=str(len(IMG)))
        d.location.return_value='inbox'
        d.ready.side_effect=lambda folder: v1.canonical(packages[folder][0]) if folder!='broken' else b'{}'
        d.read.side_effect=lambda folder,id,limit: IMG
        d.files.get.side_effect=lambda **kw: Mock(**{'execute.return_value':dict(id=kw['fileId'],parents=[kw['fileId'][4:]],trashed=False,mimeType='application/vnd.google-apps.document',modifiedTime='fixed',version='1')})
        d.files.export.side_effect=lambda **kw: Mock(**{'execute.return_value':packages[kw['fileId'][4:]][1]})
        return d,packages
    def test_TC08(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);a=v2.parse(RAW);fixture(root,a)
            d,p=self.mock_v2_drive()
            before={str(x.relative_to(root)):x.read_bytes() for x in root.rglob('*') if x.is_file()}
            env=dict(GITHUB_ACTIONS='true',GITHUB_REPOSITORY='gimpo-rebuilding/magazine',TARGET_PACKAGE_ID=PID,APPROVAL_SHA256=p['fixture'][0]['approval_sha256'])
            def build(candidate):
                self.assertEqual(rt.read(candidate/'content/articles.json')['articles'],[a])
                self.assertEqual((candidate/a['image']).read_bytes(),IMG)
                validate_cli(candidate)
            with patch.dict(os.environ,env),patch.object(rt.Path,'cwd',return_value=root),patch.object(rt,'connect',return_value=d) as connect,patch.object(rt.Runtime,'build_candidate',side_effect=build) as gate,patch.object(rt,'GitTransaction') as git:
                rt.package_preflight()
                connect.assert_called_once_with(True);gate.assert_called_once();git.assert_not_called()
            self.assertEqual(before,{str(x.relative_to(root)):x.read_bytes() for x in root.rglob('*') if x.is_file()})
            d.move.assert_not_called();d.files.update.assert_not_called()
            print('TC08 mock Drive readonly; real adapter and audit/validate; source tree unchanged; moves=0')
    def test_TC09(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);a=v2.parse(RAW);fixture(root,a)
            d,p=self.mock_v2_drive()
            missing=rt.Runtime(OfflineGit(root),d,target='manual-20261213-absent',external='a'*64)
            before={str(x.relative_to(root)):x.read_bytes() for x in root.rglob('*') if x.is_file()}
            with self.assertRaisesRegex(v1.Reject,'target package missing'):missing.select()
            self.assertEqual(before,{str(x.relative_to(root)):x.read_bytes() for x in root.rglob('*') if x.is_file()})
            d.ready.assert_not_called();d.meta.assert_not_called();d.read.assert_not_called();d.move.assert_not_called()
            d.reset_mock()
            runtime=rt.Runtime(OfflineGit(root),d,build=validate_cli,target=PID,external=p['fixture'][0]['approval_sha256'])
            plan=runtime.select()
            self.assertEqual(plan['status'],'PENDING_DEPLOY')
            self.assertEqual(rt.read(root/'content/articles.json')['articles'],[a])
            self.assertEqual({c.args[0] for c in d.ready.call_args_list},{'fixture'})
            self.assertEqual({c.args[0] for c in d.meta.call_args_list},{'fixture','img-fixture'})
            self.assertEqual({c.args[0] for c in d.read.call_args_list},{'fixture'})
            self.assertEqual({c.args[0] for c in d.children.call_args_list},{'test-only','fixture'})
            d.move.assert_not_called();d.files.update.assert_not_called()
            print('TC09 A staged locally; B/C untouched; missing D rejected; moves=0')
    def test_TC11(self):
        r=ready()
        for kwargs in [dict(raw=RAW.replace(b'[1]',b'[1] ')),dict(img=IMG+b' '),dict(name='other.svg'),dict(external='a'*64)]:
            with self.subTest(kwargs=kwargs),self.assertRaises(v1.Reject):verify(r,**kwargs)
        d=Mock();d.folders={'inbox':'inbox'};d.children.return_value=[{'id':'one','name':PID,'mimeType':rt.FOLDERS},{'id':'two','name':'other','mimeType':rt.FOLDERS}]
        runtime=rt.Runtime(Mock(),d,target=PID,external=r['approval_sha256'])
        with patch.object(runtime,'pending',return_value=None),patch.object(runtime,'prepare',side_effect=v1.Reject('UNAPPROVED_EDIT')) as prepare,patch.object(runtime,'quarantine') as quarantine:
            with self.assertRaisesRegex(v1.Reject,'UNAPPROVED_EDIT'):runtime.select()
            prepare.assert_called_once_with('one')
            quarantine.assert_called_once()
            self.assertEqual(quarantine.call_args.args[0],'one')
        d.move.assert_not_called();d.read.assert_not_called();d.ready.assert_not_called()
    def test_TC12(self):
        files=Mock();m=dict(id='doc',parents=['folder'],trashed=False,mimeType='application/vnd.google-apps.document',modifiedTime='before',version='1')
        files.get.return_value.execute.side_effect=[m,dict(m,version='2')]
        files.export.return_value.execute.return_value=RAW
        with self.assertRaisesRegex(v1.Reject,'EXPORT_RACE_DETECTED'):v2.export_checked(files,'doc','folder')
    def test_TC13(self):
        variants=[RAW.replace(b'@CATEGORY:',b'@UNKNOWN: x\n@CATEGORY:'),RAW.replace(b'@CATEGORY:',b'@CATEGORY: news\n@CATEGORY:'),RAW.replace(b'@BODY_END',b'@BODY_START\n@BODY_END'),RAW.replace(b'[1]',b'continuation\n[1]'),RAW.replace(b'2026-12-13',b'2026-02-30'),RAW+b'x'*205000,RAW.replace(b'https://',b'')]
        variants += [RAW.replace(b'@PRIORITY: 50',b'@PRIORITY: '+x) for x in [b'0',b'101',b'abc']]
        tags=next(x for x in RAW.splitlines() if x.startswith(b'@TAGS:'))
        variants += [RAW.replace(tags,b'@TAGS: '+x) for x in [b'a,,b',b'a,a',b'a,b,c,d,e,f,g,h,i,j,k']]
        self.reject_raw(*variants)
        limit=200*1024
        for size in (limit-1,limit,limit+1):
            with self.subTest(svg_bytes=size):
                img=IMG.replace(b'</svg>',b' '*(size-len(IMG))+b'</svg>')
                self.assertEqual(len(img),size)
                if size<=limit:
                    v1.asset_check('assets/images/fixture.svg',img)
                    verify(img=img)
                    print(f'SVG {size} bytes: v1 and v2 accept')
                else:
                    with self.assertRaisesRegex(v1.Reject,'unsafe SVG prolog'):
                        v1.asset_check('assets/images/fixture.svg',img)
                    with self.assertRaisesRegex(v1.Reject,'image size'):
                        verify(img=img)
                    print(f'SVG {size} bytes: v1 and v2 reject')
    def test_TC14(self):
        r=ready();a,proof=verify(r)
        for status in ['PENDING_DEPLOY','AUDIT_PENDING','ACK_PENDING']:
            with self.subTest(status=status),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d,_=fixture(root,a)
                record=dict(proof,package_id=PID,folder_id='one',status=status,mode='docs-direct',fingerprint=rt.fingerprint(root))
                v1.atomic_json(root/rt.path_for(PID),record)
                runtime=rt.Runtime(OfflineGit(root),d,target=PID,external=r['approval_sha256'])
                with patch.object(runtime,'load_v2',return_value=(r,a,{},proof)):
                    self.assertEqual(runtime.select()['status'],status)
                for target,approval in [(PID,'b'*64),('manual-20261213-other',r['approval_sha256'])]:
                    other=rt.Runtime(OfflineGit(root),d,target=target,external=approval)
                    with self.assertRaises(v1.Reject):other.select()
                self.assertEqual(fence_pending(root),[PID])
                p=subprocess.run([sys.executable,str(ROOT/'scripts/check_manual_fence.py')],cwd=root,capture_output=True,text=True)
                self.assertNotEqual(p.returncode,0);self.assertIn(PID,p.stderr)
                d.children.assert_not_called();d.move.assert_not_called()
    def test_TC15a(self):
        old=v2.parse(RAW);old['category']='column'
        with self.assertRaises(v1.Reject):verify(old=old)
    def test_TC15b(self):
        for approval in ['', 'b'*64]:
            with self.subTest(approval=approval),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);a=v2.parse(RAW);a['category']='column';d,_=fixture(root,a)
                runtime=rt.Runtime(OfflineGit(root),d,build=validate_cli,approval_hash=approval)
                with self.assertRaisesRegex(v1.Reject,'protected article requires explicit'):runtime.prepare('one')
                self.assertEqual(rt.read(root/'content/articles.json')['articles'],[])
                self.assertFalse((root/rt.LEDGER).exists())
    def test_TC16(self):
        self.reject_raw(RAW.replace(b'@IMAGE:',b'@FIGURES: x\n@IMAGE:'),RAW.replace(b'assets/images/fixture.svg',b''))
        old=v2.parse(RAW);old['figures']=[{'after':0,'image':'assets/images/other.svg'}]
        with self.assertRaises(v1.Reject):verify(old=old)
    def test_TC17(self):
        for mode in ['create','update','figures','protected']:
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);a=v2.parse(RAW);old=None
                if mode=='update':old=dict(a,title='previous')
                if mode=='figures':a['figures']=[{'after':0,'image':'assets/images/other.svg'}]
                if mode=='protected':a['category']='column'
                d,mh=fixture(root,a,old)
                runtime=rt.Runtime(OfflineGit(root),d,build=validate_cli,approval_hash=mh if mode=='protected' else '')
                plan=runtime.select()
                self.assertEqual(plan['status'],'PENDING_DEPLOY')
                self.assertEqual(rt.read(root/'content/articles.json')['articles'],[a])
                for p in v1.refs(a):self.assertEqual((root/p).read_bytes(),IMG)
    def test_TC18(self):
        for name in ['manual-drive-publish.yml','site-publish-and-deploy.yml']:
            w=yaml.load((ROOT/'.github/workflows'/name).read_text(),Loader=yaml.BaseLoader)
            self.assertEqual(w['concurrency'],{'group':'magazine-main-deploy','cancel-in-progress':'false'})
        rt.assert_unified_fence(ROOT)
    def test_regular_cutoff(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'incoming/publish';p.mkdir(parents=True)
            for slot in ['2026-12-12T18','2026-12-13T08','2026-12-13T18','2026-12-14T08']:(p/(slot+'.json')).write_text('{}')
            self.assertEqual([x['slot'] for x in regular.discover_pending(root)],['2026-12-12T18','2026-12-13T08'])
if __name__=='__main__':unittest.main(verbosity=2)
