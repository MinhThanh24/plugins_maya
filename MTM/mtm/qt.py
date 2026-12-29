"""PySide6 (Maya 2025+) or PySide2 (Maya 2022-2024)."""
try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from shiboken6 import getCppPointer
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets
    from shiboken2 import getCppPointer

def run_modal(obj, *args):
    method = getattr(obj, "exec_", None) or getattr(obj, "exec")
    return method(*args)
