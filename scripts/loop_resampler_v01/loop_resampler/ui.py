import itertools
import maya.cmds as cmds
import maya.OpenMayaUI as omui
try:
    from PySide6 import QtCore, QtWidgets
    from shiboken6 import wrapInstance
except ImportError:
    from PySide2 import QtCore, QtWidgets
    from shiboken2 import wrapInstance
from . import core

STYLE = """
QWidget { background:#444; color:#ddd; font-size:11px; }
QPushButton { background:#5d5d5d; border:1px solid #2b2b2b; padding:4px 8px; }
QPushButton:hover { background:#6a6a6a; } QPushButton:pressed { background:#1d1d1d; }
QGroupBox { border:1px solid #2b2b2b; margin-top:8px; padding-top:8px; font-weight:bold; }
QSpinBox, QDoubleSpinBox { background:#2b2b2b; }
"""
_window, _serial = None, itertools.count()

class Window(QtWidgets.QWidget):
    def __init__(self, parent):
        super(Window, self).__init__(parent, QtCore.Qt.Window)
        self.setWindowTitle("Loop Resampler v01")
        self.setStyleSheet(STYLE)
        self.resize(300, 280)
        self.pending = None
        main = QtWidgets.QVBoxLayout(self)

        count = QtWidgets.QSpinBox()
        count.setRange(2, 500)
        count.setValue(16)
        curved = QtWidgets.QCheckBox()
        curved.setChecked(True)
        form = self.group(main, "Resample")
        form.addRow("Vertex count", count)
        form.addRow("Follow curvature", curved)
        action = lambda: core.resample_loops(count.value(), curved.isChecked())
        self.buttons(form, [("Select Parallel Loops", lambda: self.apply(core.select_parallel))])
        self.buttons(form, [("Preview", lambda: self.preview(action)),
                            ("Apply", lambda: self.apply(action)), ("Cancel", self.cancel)])

        angle = QtWidgets.QDoubleSpinBox()
        angle.setRange(0, 180)
        angle.setValue(30)
        form = self.group(main, "Fix Topology")
        form.addRow("Quad angle", angle)
        # These keep an active preview, so you can fix its result before accepting.
        self.buttons(form, [
            ("Triangulate", lambda: self.fix(core.triangulate)),
            ("Quadrangulate", lambda: self.fix(lambda: core.quadrangulate(angle.value())))])
        main.addStretch()
        self.status = QtWidgets.QLabel("Ready.")
        self.status.setWordWrap(True)
        main.addWidget(self.status)

    def group(self, parent, title):
        box = QtWidgets.QGroupBox(title)
        parent.addWidget(box)
        return QtWidgets.QFormLayout(box)

    def buttons(self, form, items):
        row = QtWidgets.QHBoxLayout()
        for text, slot in items:
            button = QtWidgets.QPushButton(text)
            button.clicked.connect(lambda *_, s=slot: s())
            row.addWidget(button)
        form.addRow(row)

    def run(self, action):
        name = "LR_%d" % next(_serial)
        try:
            with core.undo_chunk(name):
                self.status.setText(action())
            return name
        except Exception as exc:
            self.status.setText("Error: %s" % exc)
            cmds.warning("Loop Resampler: %s" % exc)

    def cancel(self):
        if self.pending:
            if cmds.undoInfo(query=True, undoName=True) == self.pending:
                cmds.undo()
                self.status.setText("Preview cancelled.")
            else:
                self.status.setText("Scene changed; use Ctrl+Z.")
        self.pending = None

    def preview(self, action):
        self.cancel()
        self.pending = self.run(action)

    def apply(self, action):
        self.cancel()
        self.run(action)

    def fix(self, action):
        self.pending = None
        self.run(action)

    def closeEvent(self, event):
        self.cancel()
        super(Window, self).closeEvent(event)

def show():
    global _window
    if _window is not None:
        _window.close()
        _window.deleteLater()
    _window = Window(wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget))
    _window.show()
    return _window
