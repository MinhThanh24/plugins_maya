import logging
import __main__
from .runtime import execute
from maya import cmds, mel

def run(tool):
    cmds.undoInfo(openChunk=True, chunkName=tool["name"])
    try:
        if tool["lang"] == "mel":
            mel.eval(tool["command"])
        else:
            execute(tool, __main__.__dict__)
    except Exception as e:
        logging.getLogger("mtm").exception("Tool failed: %s", tool["name"])
        cmds.warning("MTM: '%s' lỗi: %s (xem Script Editor)" % (tool["name"], e))
    finally:
        cmds.undoInfo(closeChunk=True)
