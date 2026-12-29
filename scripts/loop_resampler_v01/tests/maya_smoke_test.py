"""Run in the Script Editor (Python). Creates new scenes: save your work first."""
import maya.cmds as cmds
from loop_resampler import core

def check(name, action, faces):
    cmds.file(new=True, force=True)
    cmds.undoInfo(state=True)
    cmds.polyCylinder(name="c", subdivisionsAxis=8, subdivisionsHeight=3, subdivisionsCaps=0)
    try:
        with core.undo_chunk("t"):
            action()
        got = cmds.polyEvaluate("c", face=True)
        print("%s %s (faces %d, expected %d)" % ("PASS" if got == faces else "FAIL", name, got, faces))
    except Exception as exc:
        print("FAIL %s: %s" % (name, exc))

def loops(count):
    cmds.select("c.e[8:23]")  # the two middle loops
    core.resample_loops(count)

# Side faces = 3 * count, plus 2 caps.
check("add", lambda: loops(12), 38)
check("remove", lambda: loops(6), 20)
check("parallel", lambda: (cmds.select("c.e[8:15]"), core.select_parallel(), core.resample_loops(10)), 32)
check("triangulate", lambda: (cmds.select("c"), core.triangulate()), 60)
def quads():
    cmds.select("c")
    core.triangulate()
    cmds.select("c")
    core.quadrangulate()

cmds.file(new=True, force=True)
cmds.polyCylinder(name="c", subdivisionsAxis=8, subdivisionsHeight=3, subdivisionsCaps=0)
quads()
print("%s quadrangulate" % ("PASS" if cmds.polyEvaluate("c", face=True) < 60 else "FAIL"))
