"""Offline Phase 2 acceptance tests. Never connects to Drive or remote Git."""
import copy, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import v2_docs_adapter as v2
import manual_runtime as rt
import pull_drive_package as v1
import process_publish_package as regular
import yaml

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
CFG={'categories':[['news','뉴스']]}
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
        d=Mock();d.ready.return_value=None
        runtime=rt.Runtime(Mock(),d)
        self.assertIsNone(runtime.prepare('fixture'))
        self.assertFalse(runtime.target)
    def test_TC11(self):
        r=ready()
        for kwargs in [dict(raw=RAW.replace(b'[1]',b'[1] ')),dict(img=IMG+b' '),dict(name='other.svg'),dict(external='a'*64)]:
            with self.subTest(kwargs=kwargs),self.assertRaises(v1.Reject):verify(r,**kwargs)
        d=Mock();d.folders={'inbox':'inbox'};d.children.return_value=[{'id':'one','name':PID,'mimeType':rt.FOLDERS},{'id':'two','name':'other','mimeType':rt.FOLDERS}]
        runtime=rt.Runtime(Mock(),d,target=PID,external=r['approval_sha256'])
        self.assertEqual(runtime.target_folder(),'one');d.move.assert_not_called();d.read.assert_not_called()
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
        large=b'<svg>'+b' '*(201*1024)+b'</svg>'
        self.assertLess(len(large),2*1024*1024)
        with self.assertRaisesRegex(v1.Reject,'unsafe SVG prolog'):v1.asset_check('assets/images/fixture.svg',large)
        with self.assertRaises(v1.Reject):verify(img=large)
        print('SVG 201 KiB: v1 and v2 reject; contract mismatch')
        self.fail('v2 contract allows SVG up to 2 MiB; current asset_check rejects 201 KiB')
    def test_TC14(self):
        r=ready();a,proof=verify(r)
        runtime=rt.Runtime(Mock(),Mock(),target=PID,external=r['approval_sha256'])
        for status in ['PENDING_DEPLOY','AUDIT_PENDING','ACK_PENDING']:
            record=dict(proof,package_id=PID,folder_id='one',status=status,commit_sha='a'*40)
            with self.subTest(status=status),patch.object(runtime,'load_v2',return_value=(r,a,{},proof)):
                runtime.verify_resume(record)
                with self.assertRaises(v1.Reject):runtime.verify_resume(dict(record,approval_sha256='b'*64))
                with self.assertRaises(v1.Reject):runtime.verify_resume(dict(record,package_id='other'))
    def test_TC15a(self):
        old=v2.parse(RAW);old['category']='column'
        with self.assertRaises(v1.Reject):verify(old=old)
    def test_TC15b(self):
        a=v2.parse(RAW);a['category']='column'
        self.assertTrue(v1.protected(a,CFG))
        runtime=rt.Runtime(Mock(),Mock())
        self.assertEqual(runtime.approval_hash,'')
    def test_TC16(self):
        self.reject_raw(RAW.replace(b'@IMAGE:',b'@FIGURES: x\n@IMAGE:'),RAW.replace(b'assets/images/fixture.svg',b''))
        old=v2.parse(RAW);old['figures']=[{'after':0,'image':'assets/images/other.svg'}]
        with self.assertRaises(v1.Reject):verify(old=old)
    def test_TC17(self):
        a=v2.parse(RAW)
        self.assertEqual(v1.validate_article(a),{a['image']:'thumbnail'})
        a['figures']=[{'after':0,'image':'assets/images/other.svg'}]
        self.assertEqual(len(v1.validate_article(a)),2)
        a['category']='column';self.assertTrue(v1.protected(a,CFG))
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
