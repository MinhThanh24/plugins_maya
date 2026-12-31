import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mtm"))
from core import portable, setup_io
from core.store import Store
from core.runtime import execute


class FullSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "Thư mục gốc"
        self.src.mkdir()
        self.a = Store(str(self.root / "a"))
        self.b = Store(str(self.root / "b"))
        self.archive = str(self.root / "full.mtm")
        self.dest = self.root / "dest"

    def add(self, code, **kwargs):
        return self.a.add_tool(self.a.data["tabs"][0]["groups"][0], "Tool", code, **kwargs)

    def test_move(self):
        icon = self.src / "icon.png"
        icon.write_bytes(b"png")
        (self.src / "helper.py").write_text("value = 42")
        main = self.src / "main.py"
        main.write_text("import helper\nvalue = helper.value\nicon = %r" % str(icon), encoding="utf8")
        self.add("import main\nresult = main.value, main.icon", source="shelf:Tools")
        scan = portable.scan(self.a, search=[str(self.src)])
        portable.export_full(self.a, self.archive, scan)
        self.src.rename(self.root / "hidden")
        for merge in [False, True]:
            setup_io.import_setup(self.b, self.archive, merge, self.dest)
        tools = Store(self.b.folder).data["tools"]
        self.assertEqual(len(tools), 2)
        paths = set()
        for tool in tools.values():
            ns = {}
            execute(tool, ns)
            value, path = ns["result"]
            self.assertEqual(value, 42)
            self.assertEqual(Path(path).read_bytes(), b"png")
            paths.add(path)
            for name in ("main", "helper"):
                sys.modules.pop(name, None)  # Simulate a clean Maya session.
        self.assertEqual(len(paths), 2)

    def test_extra_and_reexport(self):
        path = self.src / "original.py"
        code = "import dep\nresult = __file__, dep.number"
        path.write_text(code)
        tid = self.add(code, source=str(path))
        extra = self.root / "extra"
        extra.mkdir()
        (extra / "dep.py").write_text("number = 123")
        self.assertTrue(portable.scan(self.a, search=[])[tid]["warnings"])
        report = portable.scan(self.a, {tid: [extra]}, search=[])
        self.assertFalse(report[tid]["warnings"])
        portable.export_full(self.a, self.archive, report)
        setup_io.import_setup(self.b, self.archive, False, self.dest)
        portable.export_full(self.b, self.archive, portable.scan(self.b))
        setup_io.import_setup(self.b, self.archive, False, self.dest)
        ns = {}
        execute(self.b.data["tools"][tid], ns)
        self.addCleanup(sys.modules.pop, "dep", None)
        self.assertIn("Setup_02", ns["result"][0])
        self.assertEqual(ns["result"][1], 123)
        self.assertNotIn("__file__", ns)
        self.assertEqual(path.read_text(), code)

    def test_missing_space_and_save_failure(self):
        from unittest.mock import patch
        self.add("pass")
        portable.export_full(self.a, self.archive, portable.scan(self.a))
        self.b.save()
        old = Path(self.b.path).read_bytes()
        with patch.object(self.b, "save", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                setup_io.import_setup(self.b, self.archive, True, self.dest)
        with patch.object(portable.shutil, "disk_usage") as usage:
            usage.return_value.free = 0
            with self.assertRaises(OSError):
                setup_io.import_setup(self.b, self.archive, False, self.dest)
        self.assertFalse(list(self.dest.iterdir()))
        self.assertEqual(Path(self.b.path).read_bytes(), old)
        self.assertFalse(self.b.data["tools"])

    def test_corrupt_archive(self):
        import zipfile
        path = self.src / "file.py"
        path.write_text("pass")
        self.add("pass", source=str(path))
        portable.export_full(self.a, self.archive, portable.scan(self.a))
        with zipfile.ZipFile(self.archive) as z:
            contents = {name: z.read(name) for name in z.namelist()}
        with zipfile.ZipFile(self.archive, "w") as z:
            for name, content in contents.items():
                z.writestr(name, b"evil" if name.startswith("payload/") else content)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            setup_io.import_setup(self.b, self.archive, True, self.dest)
        with zipfile.ZipFile(self.archive, "a") as z:
            z.writestr("../escape.py", b"")
        with self.assertRaises(ValueError):
            setup_io.import_setup(self.b, self.archive, True, self.dest)
        self.assertFalse(list(self.dest.iterdir()))

    def test_cycle_and_shared_files(self):
        (self.src / "aaa.py").write_text("import bbb")
        (self.src / "bbb.py").write_text("import aaa")
        self.add("import aaa")
        self.add("import bbb")
        report = portable.scan(self.a, search=[str(self.src)])
        self.assertEqual([len(r["files"]) for r in report.values()], [2, 2])
        manifest = portable.export_full(self.a, self.archive, report)
        self.assertEqual(len(manifest["files"]), 2)

    def test_paths(self):
        rewrite = portable.rewriter({"C:/Old/a.py": "D:/New/a.py"})
        self.assertEqual(rewrite(r'open("C:\\Old\\a.py")'), 'open("D:/New/a.py")')
        self.assertEqual(rewrite("path=C:/Old/a.py"), "path=D:/New/a.py")
        self.assertEqual(rewrite('"C:/Old/b.py"'), '"C:/Old/b.py"')

    def test_plugin_and_duplicate_names(self):
        other = self.root / "other"
        other.mkdir()
        for folder in [self.src, other]:
            (folder / "plug.mll").write_bytes(b"mock")
            self.add('cmds.loadPlugin("plug")', source="shelf:Tool")
        extras = {key: [folder] for key, folder in zip(self.a.data["tools"], [self.src, other])}
        portable.export_full(self.a, self.archive, portable.scan(self.a, extras))
        result = {}
        setup_io.import_setup(self.b, self.archive, False, self.dest, result)
        self.assertEqual(len(result["warnings"]), 2)
        commands = {tool["command"] for tool in self.b.data["tools"].values()}
        self.assertEqual(len(commands), 2)
        for code in commands:
            self.assertTrue(Path(code.split('"')[1]).is_file())

    def test_conflict(self):
        tool = {"command": "raise AssertionError", "portable": {
            "roots": [str(self.src)], "files": [str(self.src / "unittest.py")]}}
        with self.assertRaisesRegex(RuntimeError, "unittest"):
            execute(tool, {})
        self.assertNotIn(str(self.src), sys.path)
