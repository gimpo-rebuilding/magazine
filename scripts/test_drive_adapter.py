import unittest
from unittest.mock import Mock
from pathlib import Path
import yaml
from pull_drive_package import DriveAPI,Reject,Retry
class DrivePortTest(unittest.TestCase):
    def setUp(self):
        self.s=Mock(); self.f=self.s.files.return_value; self.d=DriveAPI(self.s,'inbox','done','hold')
    def test_list_pagination(self):
        self.f.list.return_value.execute.side_effect=[{'files':[{'id':'a'}],'nextPageToken':'n'},{'files':[{'id':'b'}]}]
        self.assertEqual(self.d.children('inbox'),[{'id':'a'},{'id':'b'}]); self.assertEqual(self.f.list.call_args.kwargs['pageToken'],'n')
    def test_list_incomplete(self):
        self.f.list.return_value.execute.return_value={'incompleteSearch':True}
        with self.assertRaises(Retry): self.d.children('inbox')
    def test_download(self):
        self.f.get.return_value.execute.return_value={'parents':['folder'],'mimeType':'application/json','size':'3','capabilities':{'canDownload':True}}; self.f.get_media.return_value.execute.return_value=b'abc'
        self.assertEqual(self.d.read('folder','id',3),b'abc')
    def test_reject_wrong_parent(self):
        self.f.get.return_value.execute.return_value={'parents':['other'],'mimeType':'application/json','size':'3','capabilities':{'canDownload':True}}
        with self.assertRaises(Reject): self.d.read('folder','id',3)
        self.f.get_media.assert_not_called()
    def test_reject_oversize(self):
        self.f.get.return_value.execute.return_value={'parents':['folder'],'mimeType':'application/json','size':'4','capabilities':{'canDownload':True}}
        with self.assertRaises(Reject): self.d.read('folder','id',3)
        self.f.get_media.assert_not_called()
    def test_move_and_readback(self):
        self.f.get.return_value.execute.side_effect=[{'parents':['inbox']},{'parents':['done']}]; self.d.move('f','done'); self.assertEqual(self.f.update.call_args.kwargs['addParents'],'done'); self.assertEqual(self.f.update.call_args.kwargs['removeParents'],'inbox')
    def test_move_readback_mismatch(self):
        self.f.get.return_value.execute.side_effect=[{'parents':['inbox']},{'parents':['inbox']}]
        with self.assertRaises(Retry): self.d.move('f','done')
    def test_idempotent_move(self):
        self.f.get.return_value.execute.return_value={'parents':['done']}; self.d.move('f','done'); self.f.update.assert_not_called()
class WorkflowTest(unittest.TestCase):
    def test_workflow_preflight_and_lock(self):
        p=Path(__file__).resolve().parents[1]/'.github/workflows/manual-drive-publish.yml'; d=yaml.load(p.read_text(),Loader=yaml.BaseLoader)
        self.assertEqual(d['on']['workflow_dispatch']['inputs']['preflight_only']['default'],'true')
        self.assertEqual(d['concurrency'],{'group':'magazine-main-deploy','cancel-in-progress':'false'})
        pre=d['jobs']['preflight']; pub=d['jobs']['publish']
        self.assertEqual(pre['permissions'],{'contents':'read'}); self.assertIn('inputs.preflight_only == true',pre['if'])
        self.assertIn('inputs.preflight_only == false',pub['if']); self.assertIn('MANUAL_PUBLISH_ENABLED',pub['if'])
        self.assertFalse(any('deploy-pages' in x.get('uses','') or 'git push' in x.get('run','') for x in pre['steps']))
        self.assertEqual(pre['steps'][0]['with']['persist-credentials'],'false')
        self.assertEqual(pre['steps'][1]['with']['python-version'],'3.12'); self.assertEqual(pub['steps'][1]['with']['python-version'],'3.12')
        runs=' '.join(x.get('run','') for x in pub['steps'])
        for c in ('prepare','verify','audit','ack'): self.assertIn('scripts/manual_runtime.py '+c,runs)
        self.assertIn('steps.deployment.outcome',next(x['if'] for x in pub['steps'] if x.get('name','').startswith('Verify live')))
if __name__=='__main__': unittest.main()
