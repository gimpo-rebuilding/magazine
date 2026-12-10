import unittest
from audit_findings import validate_transition,find_row
class FindingsTest(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(validate_transition("ChatGPT","OPEN","IN_PROGRESS","HIGH"))
        self.assertTrue(validate_transition("Gemini","RESOLVED","CLOSED","MEDIUM","a"*40))
    def test_invalid_values(self):
        for severity,status in [("INVALID","OPEN"),("LOW","INVALID")]:
            with self.assertRaises(ValueError):validate_transition("Gemini",None,status,severity)
    def test_no_self_close(self):
        with self.assertRaises(PermissionError):validate_transition("ChatGPT","RESOLVED","CLOSED","HIGH","a"*40)
    def test_no_unverified_resolution(self):
        with self.assertRaises(ValueError):validate_transition("ChatGPT","IN_PROGRESS","RESOLVED","HIGH")
    def test_duplicate(self):
        with self.assertRaises(ValueError):find_row([["A"],["A"]],"A")
    def test_find(self):
        self.assertEqual(find_row([["B"],["A"]],"A"),3)
if __name__=="__main__":unittest.main()
