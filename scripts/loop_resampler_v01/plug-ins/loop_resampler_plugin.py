import maya.api.OpenMaya as om

def maya_useNewAPI():
    pass

class Command(om.MPxCommand):
    def doIt(self, args):
        import loop_resampler
        loop_resampler.show()

def initializePlugin(obj):
    om.MFnPlugin(obj, "Loop Resampler", "01").registerCommand("loopResampler", Command)

def uninitializePlugin(obj):
    om.MFnPlugin(obj).deregisterCommand("loopResampler")
