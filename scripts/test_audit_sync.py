import unittest,json
from sync_audit_drive import manifest,changes,snapshot
class SyncTest(unittest.TestCase):
    def test_change(self):
        old=manifest([{"id":"a","title":"one"},{"id":"b","title":"two"}])
        new=manifest([{"id":"a","title":"changed"},{"id":"c","title":"three"}])
        self.assertEqual(changes(old,new),{"new":["c"],"modified":["a"],"deleted":["b"]})
    def test_key_order(self):
        self.assertEqual(manifest([{"id":"a","title":"one"}]),manifest([{"title":"one","id":"a"}]))
    def test_full_snapshot(self):
        row={"id":"a","title":"기사","body":["첫 문단","둘째 문단"],"image":"assets/a.svg"}
        doc=snapshot("abc",[row],{})
        self.assertIn("둘째 문단",doc); self.assertIn("assets/a.svg",doc)
        state=json.loads(doc.splitlines()[-1].removeprefix("AUDIT_STATE "))
        self.assertEqual(state["sha"],"abc"); self.assertEqual(state["hashes"],manifest([row]));self.assertEqual(state["changes"]["new"],["a"])
    def test_unchanged(self):
        old=manifest([{"id":"a"}]);self.assertEqual(changes(old,old),{"new":[],"modified":[],"deleted":[]})
if __name__=="__main__": unittest.main()
