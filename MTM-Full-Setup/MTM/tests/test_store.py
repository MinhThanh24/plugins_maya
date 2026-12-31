import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "mtm", "core"))
from store import Store

class StoreTest(unittest.TestCase):
    def test_roundtrip_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(d)
            tid = s.add_tool(s.data["tabs"][0]["groups"][0], "Cube", "polyCube", "mel")
            s.save(); s.save()
            self.assertIn(tid, Store(d).data["tools"])
            with open(s.path, "w") as f:
                f.write("{broken")
            r = Store(d)
            self.assertIn(tid, r.data["tools"])
            self.assertTrue(r.warning)

if __name__ == "__main__":
    unittest.main()
