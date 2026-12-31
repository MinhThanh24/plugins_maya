import os, shutil, uuid
from ..qt import QtCore, QtGui

def find(name):
    if os.path.isfile(name):
        return name
    for folder in os.environ.get("XBMLANGPATH", "").split(os.pathsep):
        path = os.path.join(folder.replace("%B", ""), name)
        if os.path.isfile(path):
            return path
    return ""

def keep(name, folder):
    """Copy a file icon into MTM; Maya resource names are returned unchanged."""
    path = find(name) if name else ""
    if not path:
        return name
    os.makedirs(folder, exist_ok=True)
    new = uuid.uuid4().hex + os.path.splitext(path)[1]
    shutil.copy2(path, os.path.join(folder, new))
    return "file:" + new

def icon(ref, folder, label):
    if ref:
        path = os.path.join(folder, ref[5:]) if ref.startswith("file:") else ":/" + ref
        pix = QtGui.QPixmap(path)
        if not pix.isNull():
            return QtGui.QIcon(pix)
    pix = QtGui.QPixmap(64, 64)
    pix.fill(QtGui.QColor("#4a5a6a"))
    p = QtGui.QPainter(pix)
    p.setPen(QtCore.Qt.white)
    font = p.font()
    font.setPixelSize(28)
    p.setFont(font)
    p.drawText(pix.rect(), QtCore.Qt.AlignCenter, label[:2].upper())
    p.end()
    return QtGui.QIcon(pix)
