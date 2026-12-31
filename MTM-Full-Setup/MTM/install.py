"""Drag this file into the Maya viewport."""
import os, shutil, sys

def onMayaDroppedPythonFile(*_):
    from maya import cmds, mel
    src = os.path.join(os.path.dirname(__file__), "mtm")
    dst = os.path.join(cmds.internalVar(userScriptDir=True), "mtm")
    for root, _, files in os.walk(src):
        target = os.path.join(dst, os.path.relpath(root, src))
        os.makedirs(target, exist_ok=True)
        for name in files:
            shutil.copy2(os.path.join(root, name), target)
    for name in [n for n in sys.modules if n == "mtm" or n.startswith("mtm.")]:
        del sys.modules[name]
    shelf = cmds.tabLayout(mel.eval("$mtmTmp = $gShelfTopLevel"), q=True, selectTab=True)
    children = cmds.shelfLayout(shelf, q=True, childArray=True) or []
    if not any(cmds.shelfButton(c, q=True, exists=True) and cmds.shelfButton(c, q=True, label=True) == "MTM" for c in children):
        cmds.shelfButton(parent=shelf, label="MTM", annotation="Maya Toolset Manager",
                         image="commandButton.png", imageOverlayLabel="MTM",
                         sourceType="python", command="import mtm; mtm.show()")
    cmds.confirmDialog(title="MTM", message="Đã cài. Nếu đang cập nhật, hãy restart Maya.")
