"""Run with mayapy in a disposable MAYA_APP_DIR. No scene is saved."""
import sys
import os
import subprocess
import tempfile
from pathlib import Path
import maya.standalone as standalone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
standalone.initialize()
try:
    from maya import cmds
    from mtm import ui
    from mtm.core import portable, setup_io, runner, store
    from mtm.qt import QtWidgets as W

    if len(sys.argv) == 2:
        for saved in store.Store(sys.argv[1]).data["tools"].values():
            runner.run(saved)
        assert cmds.objExists("mtmMelTest") and cmds.objExists("mtmPyTest")
        print("RESTART_OK")
        sys.exit(0)

    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory(dir=str(Path.cwd())) as dest:
        root = Path(tmp)
        src = root / "scripts"
        src.mkdir()
        script = src / "test.mel"
        script.write_text('createNode transform -name "mtmMelTest";')
        a = store.Store(str(root / "old"))
        group = a.data["tabs"][0]["groups"][0]
        key = a.add_tool(group, "MEL", 'source "test.mel";', "mel")
        py = src / "script.py"
        code = 'from maya import cmds\ncmds.createNode("transform", name="mtmPyTest")'
        py.write_text(code)
        a.add_tool(group, "Python", code, source=str(py))
        archive = str(root / "test.mtm")
        portable.export_full(a, archive, portable.scan(a, {key: [src]}))
        src.rename(root / "offline")
        b = store.Store(str(Path(dest) / "new"))
        setup_io.import_setup(b, archive, False, dest)
        print("Transfer", root.drive, Path(dest).drive)
        for tool in store.Store(b.folder).data["tools"].values():
            runner.run(tool)
        assert cmds.objExists("mtmMelTest") and cmds.objExists("mtmPyTest")
        print("MAYA_RUN_OK")
        env = dict(os.environ, MAYA_APP_DIR=str(Path(dest) / "prefs"))
        subprocess.check_call([sys.executable, "-B", __file__, b.folder], env=env, timeout=90)
        if isinstance(W.QApplication.instance(), W.QApplication):
            dialog = ui.Review(b, None)
            assert dialog.table.topLevelItemCount() == 2
            dialog.close()
            print("REVIEW_OK")
finally:
    standalone.uninitialize()
