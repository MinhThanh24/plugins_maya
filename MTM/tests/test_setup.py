import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "mtm"))
from core.store import Store
from core.setup_io import export_setup, import_setup

class SetupTest(unittest.TestCase):
    def test_move_to_new_machine(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Store(os.path.join(d, "a")), Store(os.path.join(d, "b"))
            os.makedirs(os.path.join(a.folder, "icons"))
            with open(os.path.join(a.folder, "icons", "x.png"), "wb") as f:
                f.write(b"png")
            a.add_tool(a.data["tabs"][0]["groups"][0], "Cube", "polyCube", "mel", "file:x.png")
            path = os.path.join(d, "s.mtm")
            self.assertEqual(export_setup(a, path), [])
            import_setup(b, path, False)
            tool = next(iter(Store(b.folder).data["tools"].values()))
            self.assertEqual(tool["command"], "polyCube")
            self.assertTrue(os.path.isfile(os.path.join(b.folder, "icons", tool["icon"][5:])))
            import_setup(b, path, True)
            self.assertEqual((len(b.data["tools"]), len(b.data["tabs"])), (2, 2))

if __name__ == "__main__":
    unittest.main()
