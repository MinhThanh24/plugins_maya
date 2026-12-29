# -*- coding: utf-8 -*-
"""
Maya Rename Tool - Inline Batch Rename (giao diện cổ điển Maya)
For Autodesk Maya 2025. Run in Script Editor (Python tab).
"""

import maya.cmds as cmds

try:
    from PySide6 import QtWidgets, QtCore, QtGui
    from shiboken6 import wrapInstance
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui
    from shiboken2 import wrapInstance

import maya.OpenMayaUI as omui
import maya.api.OpenMaya as om2
import maya.api.OpenMayaUI as omui2


WINDOW_NAME = "mayaRenameToolWindow"
OVERLAY_NAME = "mayaRenameToolOverlay"
MAX_EDGES = 6000  # Mesh nặng hơn mức này chỉ vẽ khung bao để không giật
BOX_EDGES = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3),
             (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
_DIALOG = None


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None


def selected_objects():
    return cmds.ls(selection=True, long=True, objectsOnly=True) or []


def node_uuid(node):
    values = cmds.ls(node, uuid=True) or []
    return values[0] if values else None


def node_from_uuid(uid):
    values = cmds.ls(uid, long=True) or []
    return values[0] if values else None


def leaf_name(node):
    return node.rsplit("|", 1)[-1]


def mesh_shapes(node):
    """Các mesh hiển thị của node (kể cả con nếu là group)."""
    if cmds.nodeType(node) == "mesh":
        return [node]
    return cmds.listRelatives(node, allDescendents=True, type="mesh",
                              noIntermediate=True, fullPath=True) or []


def world_wireframe(node, box):
    """Trả về danh sách (points, edges) trong không gian world."""
    parts, total = [], 0
    for shape in mesh_shapes(node):
        sel = om2.MSelectionList()
        sel.add(shape)
        mesh = om2.MFnMesh(sel.getDagPath(0))
        total += mesh.numEdges
        if total > MAX_EDGES:
            parts = []
            break
        parts.append((mesh.getPoints(om2.MSpace.kWorld),
                      [mesh.getEdgeVertices(i) for i in range(mesh.numEdges)]))
    if not parts:
        corners = [om2.MPoint(box[x], box[y], box[z])
                   for x in (0, 3) for y in (1, 4) for z in (2, 5)]
        parts = [(corners, BOX_EDGES)]
    return parts


class HighlightOverlay(QtWidgets.QWidget):
    """Lớp trong suốt phủ lên viewport để vẽ viền phát sáng và tên object.
    Không tạo node, không đổi selection, không ảnh hưởng Undo."""
    def __init__(self, dialog):
        super(HighlightOverlay, self).__init__(maya_main_window())
        self.setObjectName(OVERLAY_NAME)
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint |
                            QtCore.Qt.WindowTransparentForInput |
                            QtCore.Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        self.dialog = dialog
        self.color = "#00e5ff"
        self.line_width = 2
        self.field = None
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.clear()

    def track(self, field):
        self.field = field
        self.state = None
        self.timer.start(40)  # bám theo camera và object
        self.tick()

    def clear(self):
        self.field = None
        self.state = None
        self.box = None
        self.parts = []
        self.path = QtGui.QPainterPath()
        self.anchor = None
        self.label = ""
        self.timer.stop()
        self.hide()

    def tick(self):
        try:
            self._update()
        except Exception as exc:
            self.clear()
            cmds.warning("Rename Tool highlight: %s" % exc)

    def _update(self):
        if self.field is None:
            return
        node = node_from_uuid(self.field.uid)
        if not node:
            self.clear()
            return

        view = omui2.M3dView.active3dView()
        viewport = wrapInstance(int(view.widget()), QtWidgets.QWidget)
        if not viewport.isVisible() or viewport.window().isMinimized():
            self.hide()
            return

        box = cmds.exactWorldBoundingBox(node)
        camera = view.getCamera()
        inverse = camera.inclusiveMatrixInverse()
        cam_name = camera.fullPathName()
        ortho = cmds.getAttr(cam_name + ".orthographic")
        near = cmds.getAttr(cam_name + ".nearClipPlane")
        width, height = viewport.width(), viewport.height()
        # Màn hình HiDPI: pixel của Maya khác pixel của Qt
        sx = width / float(view.portWidth())
        sy = height / float(view.portHeight())

        def project(point):
            if not ortho and (point * inverse).z > -near:
                return None  # nằm sau camera
            x, y = view.worldToView(point)[:2]
            return (x * sx, height - y * sy)

        center = om2.MPoint((box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0,
                            (box[2] + box[5]) / 2.0)
        corners = [project(om2.MPoint(box[x], box[y], box[z]))
                   for x in (0, 3) for y in (1, 4) for z in (2, 5)]
        origin = viewport.mapToGlobal(QtCore.QPoint(0, 0))
        name = leaf_name(node)
        typed = self.field.text().strip()
        label = name if typed in ("", name) else "%s  \u2192  %s" % (name, typed)

        state = (box, corners, project(center), origin.x(), origin.y(),
                 width, height, label, self.color,
                 self.dialog.frameGeometry().getRect())
        if state != self.state:
            if box != self.box:
                self.box = box
                self.parts = world_wireframe(node, box)
            self.state = state
            self.label = label
            self.anchor = project(center)
            self.path = QtGui.QPainterPath()
            for points, edges in self.parts:
                screen = [project(p) for p in points]
                for a, b in edges:
                    if screen[a] and screen[b]:
                        self.path.moveTo(*screen[a])
                        self.path.lineTo(*screen[b])
            self.setGeometry(origin.x(), origin.y(), width, height)
            self.update()
        if not self.isVisible():
            self.show()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        # Không vẽ đè lên cửa sổ Rename Tool
        frame = self.dialog.frameGeometry()
        frame.moveTopLeft(self.mapFromGlobal(frame.topLeft()))
        painter.setClipRegion(QtGui.QRegion(self.rect()).subtracted(
            QtGui.QRegion(frame)))

        # Hiệu ứng phát sáng: nét rộng mờ bên dưới, nét mảnh đậm bên trên
        base = self.line_width
        for line_width, alpha in ((base * 4.5, 45), (base * 2.5, 100),
                                  (base, 255)):
            color = QtGui.QColor(self.color)
            color.setAlpha(alpha)
            painter.strokePath(self.path, QtGui.QPen(color, line_width))

        if not self.anchor:
            return
        x, y = self.anchor
        font = painter.font()
        font.setPixelSize(14)
        font.setBold(True)
        painter.setFont(font)
        metrics = QtGui.QFontMetrics(font)
        w = metrics.boundingRect(self.label).width() + 20
        top = self.path.boundingRect().top() if not self.path.isEmpty() else y
        lx = min(max(x - w / 2.0, 4), self.width() - w - 4)
        ly = min(max(top - 44, 4), self.height() - 30)
        tag = QtCore.QRectF(lx, ly, w, 26)

        painter.setPen(QtGui.QPen(QtGui.QColor(self.color), 2))
        painter.drawLine(QtCore.QPointF(tag.center().x(), tag.bottom()),
                         QtCore.QPointF(x, y))
        painter.drawEllipse(QtCore.QPointF(x, y), 4, 4)
        painter.setBrush(QtGui.QColor(20, 22, 26, 230))
        painter.drawRoundedRect(tag, 5, 5)
        painter.setPen(QtGui.QColor("#ffffff"))
        painter.drawText(tag, QtCore.Qt.AlignCenter, self.label)


class RenameLineEdit(QtWidgets.QLineEdit):
    """A single-click editable row. Tab commits and moves to the next row."""
    def __init__(self, owner, uid, text):
        super(RenameLineEdit, self).__init__(text)
        self.owner = owner
        self.uid = uid
        self.setStyleSheet(self.owner.line_style())

    def focusInEvent(self, event):
        super(RenameLineEdit, self).focusInEvent(event)
        self.setStyleSheet(self.owner.line_style(active=True))
        self.owner.set_active(self)

    def focusOutEvent(self, event):
        self.owner.commit_field(self)
        super(RenameLineEdit, self).focusOutEvent(event)
        self.setStyleSheet(self.owner.line_style())

    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self.owner.commit_field(self)
            self.clearFocus()
            self.owner.overlay.clear()
            return
        if event.key() == QtCore.Qt.Key_Escape:
            node = node_from_uuid(self.uid)
            if node:
                self.setText(leaf_name(node))
            self.clearFocus()
            self.owner.overlay.clear()
            return
        super(RenameLineEdit, self).keyPressEvent(event)


class MayaFrame(QtWidgets.QWidget):
    """Khung gập/mở giống frameLayout trong Attribute Editor."""
    def __init__(self, title, stretch=False):
        super(MayaFrame, self).__init__()
        self.stretch = stretch
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(2)

        self.header = QtWidgets.QToolButton()
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setChecked(True)
        self.header.setArrowType(QtCore.Qt.DownArrow)
        self.header.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.header.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                  QtWidgets.QSizePolicy.Fixed)
        self.header.setStyleSheet(
            "QToolButton { background: #5d5d5d; border: none; "
            "font-weight: bold; padding: 3px 4px; text-align: left; }")
        self.header.toggled.connect(self.set_open)
        outer.addWidget(self.header)

        self.body = QtWidgets.QWidget()
        self.layout_ = QtWidgets.QVBoxLayout(self.body)
        self.layout_.setContentsMargins(8, 4, 8, 6)
        self.layout_.setSpacing(5)
        outer.addWidget(self.body)
        self.set_open(True)

    def set_open(self, opened):
        self.header.setArrowType(QtCore.Qt.DownArrow if opened
                                 else QtCore.Qt.RightArrow)
        self.body.setVisible(opened)
        grow = opened and self.stretch
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred,
                           QtWidgets.QSizePolicy.Expanding if grow
                           else QtWidgets.QSizePolicy.Maximum)


class MayaRenameDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(MayaRenameDialog, self).__init__(parent)
        self.setObjectName(WINDOW_NAME)
        self.setWindowTitle("Maya Rename Tool")
        self.setMinimumSize(360, 480)
        self.resize(400, 620)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Window)
        self.highlight_color = "#5285a6"  # xanh chọn mặc định của Maya
        self.fields = []
        self._refreshing = False
        self.overlay = HighlightOverlay(self)
        self._build_ui()
        self.refresh_list()
        self.job = cmds.scriptJob(event=["SelectionChanged", self.refresh_list],
                                  protected=True)

    def closeEvent(self, event):
        if self.job and cmds.scriptJob(exists=self.job):
            cmds.scriptJob(kill=self.job, force=True)
        self.overlay.clear()
        self.overlay.deleteLater()
        super(MayaRenameDialog, self).closeEvent(event)

    def hideEvent(self, event):
        # Nhấn Escape trên cửa sổ chỉ ẩn dialog, nên tắt highlight ở đây
        self.overlay.clear()
        super(MayaRenameDialog, self).hideEvent(event)

    def line_style(self, active=False):
        # Dòng thường dùng nguyên style của Maya, chỉ tô viền dòng đang sửa
        if not active:
            return ""
        return ("QLineEdit { border: 1px solid %s; padding: 1px; }"
                % self.highlight_color)

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        menu_bar = QtWidgets.QMenuBar(self)
        edit_menu = menu_bar.addMenu("Edit")
        edit_menu.addAction("Refresh List").triggered.connect(self.refresh_list)
        edit_menu.addAction("Reset Settings").triggered.connect(self.reset_fields)
        help_menu = menu_bar.addMenu("Help")
        help_menu.addAction("Hướng dẫn").triggered.connect(self.show_help)
        root.setMenuBar(menu_bar)

        # --- Danh sách object ---
        objects = MayaFrame("Objects", stretch=True)
        self.count_label = QtWidgets.QLabel("0 object(s) selected")
        objects.layout_.addWidget(self.count_label)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QtWidgets.QWidget()
        self.list_layout = QtWidgets.QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(3, 3, 3, 3)
        self.list_layout.setSpacing(2)
        self.list_layout.addStretch()
        self.scroll.setWidget(self.list_host)
        objects.layout_.addWidget(self.scroll, 1)
        root.addWidget(objects, 1)

        # --- Đổi tên hàng loạt ---
        bulk = MayaFrame("Batch Rename")
        form = self._form()
        self.base_name = QtWidgets.QLineEdit()
        self.base_name.setPlaceholderText("Để trống = giữ tên hiện tại")
        self.prefix = QtWidgets.QLineEdit()
        self.suffix = QtWidgets.QLineEdit()
        form.addRow("Tên mới:", self.base_name)
        form.addRow("Prefix:", self.prefix)
        form.addRow("Suffix:", self.suffix)

        number_row = QtWidgets.QHBoxLayout()
        self.numbering = QtWidgets.QCheckBox("Bật")
        self.start = QtWidgets.QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setValue(1)
        self.digits = QtWidgets.QSpinBox()
        self.digits.setRange(1, 8)
        self.digits.setValue(3)
        number_row.addWidget(self.numbering)
        number_row.addStretch()
        for text, spin in (("Từ:", self.start), ("Số chữ số:", self.digits)):
            label = QtWidgets.QLabel(text)
            spin.setEnabled(False)
            label.setEnabled(False)
            self.numbering.toggled.connect(spin.setEnabled)
            self.numbering.toggled.connect(label.setEnabled)
            number_row.addWidget(label)
            number_row.addWidget(spin)
        form.addRow("Đánh số:", number_row)
        bulk.layout_.addLayout(form)
        root.addWidget(bulk)

        # --- Hiển thị ---
        display = MayaFrame("Display")
        form = self._form()
        self.color_btn = self._swatch(self.choose_color)
        form.addRow("Màu dòng:", self.color_btn)
        self.update_color_preview()

        glow_row = QtWidgets.QHBoxLayout()
        self.glow_check = QtWidgets.QCheckBox("Bật")
        self.glow_check.setChecked(True)
        self.glow_check.toggled.connect(self.toggle_glow)
        self.glow_btn = self._swatch(self.choose_glow_color)
        glow_row.addWidget(self.glow_check)
        glow_row.addWidget(self.glow_btn)
        glow_row.addStretch()
        form.addRow("Viền 3D:", glow_row)
        self.update_glow_button()

        size_row = QtWidgets.QHBoxLayout()
        self.size_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.size_slider.setRange(1, 10)
        self.size_slider.setValue(self.overlay.line_width)
        self.size_label = QtWidgets.QLabel("%d px" % self.overlay.line_width)
        self.size_label.setMinimumWidth(36)
        size_row.addWidget(self.size_slider, 1)
        size_row.addWidget(self.size_label)
        self.size_slider.valueChanged.connect(self.set_glow_size)
        form.addRow("Độ dày:", size_row)
        display.layout_.addLayout(form)
        root.addWidget(display)
        root.addStretch()

        # --- Hàng nút dưới cùng kiểu option box ---
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(4)
        for text, slot in (("Rename All", self.bulk_rename),
                           ("Reset", self.reset_fields),
                           ("Close", self.close)):
            button = QtWidgets.QPushButton(text)
            button.setMinimumHeight(26)
            # Không cho Enter trong ô nhập vô tình bấm nút
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            buttons.addWidget(button, 1)
        root.addLayout(buttons)

    def _form(self):
        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        form.setSpacing(5)
        return form

    def _swatch(self, slot):
        button = QtWidgets.QPushButton()
        button.setFixedSize(60, 18)
        button.setAutoDefault(False)
        button.clicked.connect(slot)
        return button

    def show_help(self):
        QtWidgets.QMessageBox.information(
            self, "Maya Rename Tool",
            "Chọn object trong Viewport hoặc Outliner.\n"
            "Click vào tên để sửa.\n"
            "Tab / Enter / chuyển dòng: lưu tên.\n"
            "Escape: hủy nội dung đang sửa.")

    def update_color_preview(self):
        self.color_btn.setStyleSheet(
            "background: %s; border: 1px solid #222;" % self.highlight_color)

    def choose_color(self):
        color = QtWidgets.QColorDialog.getColor(
            QtGui.QColor(self.highlight_color), self, "Active row color"
        )
        if color.isValid():
            self.highlight_color = color.name()
            self.update_color_preview()
            for field in self.fields:
                field.setStyleSheet(self.line_style(field.hasFocus()))

    def toggle_glow(self, enabled):
        if not enabled:
            self.overlay.clear()

    def set_glow_size(self, value):
        self.overlay.line_width = value
        self.size_label.setText("%d px" % value)
        self.overlay.update()

    def update_glow_button(self):
        self.glow_btn.setStyleSheet(
            "background: %s; border: 1px solid #222;" % self.overlay.color)

    def choose_glow_color(self):
        color = QtWidgets.QColorDialog.getColor(
            QtGui.QColor(self.overlay.color), self, "Màu viền 3D")
        if color.isValid():
            self.overlay.color = color.name()
            self.update_glow_button()

    def set_active(self, field):
        if self.glow_check.isChecked() and not self._refreshing:
            self.overlay.track(field)
        for other in self.fields:
            if other is not field:
                other.setStyleSheet(self.line_style())

    def refresh_list(self, *_):
        if self._refreshing:
            return
        self._refreshing = True
        self.overlay.clear()
        try:
            for field in self.fields:
                self.list_layout.removeWidget(field)
                field.deleteLater()
            self.fields = []

            # Remove the stretch while inserting rows, then add it back.
            while self.list_layout.count():
                item = self.list_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            selection = selected_objects()
            for node in selection:
                uid = node_uuid(node)
                if not uid:
                    continue
                field = RenameLineEdit(self, uid, leaf_name(node))
                field.setToolTip(node)
                self.list_layout.addWidget(field)
                self.fields.append(field)

            self.list_layout.addStretch()
            self.count_label.setText("%d object(s) selected" % len(self.fields))
        finally:
            self._refreshing = False

    def commit_field(self, field):
        node = node_from_uuid(field.uid)
        if not node:
            return
        new_name = field.text().strip()
        if not new_name:
            field.setText(leaf_name(node))
            return
        if new_name == leaf_name(node):
            return
        try:
            result = cmds.rename(node, new_name)
            field.setText(leaf_name(result))
            field.setToolTip(result)
        except Exception as exc:
            cmds.warning("Rename Tool: Không thể đổi tên object: %s" % exc)
            current = node_from_uuid(field.uid)
            if current:
                field.setText(leaf_name(current))

    def bulk_rename(self):
        selection = selected_objects()
        if not selection:
            cmds.warning("Rename Tool: Hãy chọn ít nhất một object.")
            return

        base = self.base_name.text().strip()
        prefix = self.prefix.text()
        suffix = self.suffix.text()
        use_number = self.numbering.isChecked()
        start = self.start.value()
        digits = self.digits.value()

        plan = []
        for index, node in enumerate(selection):
            core = base if base else leaf_name(node)
            number = str(start + index).zfill(digits) if use_number else ""
            plan.append((node_uuid(node), prefix + core + suffix + number))

        renamed = 0
        cmds.undoInfo(openChunk=True, chunkName="BatchRename")
        try:
            for uid, new_name in plan:
                node = node_from_uuid(uid)
                if not node:
                    continue
                try:
                    cmds.rename(node, new_name)
                    renamed += 1
                except Exception as exc:
                    cmds.warning("Rename Tool: %s" % exc)
        finally:
            cmds.undoInfo(closeChunk=True)

        self.refresh_list()
        cmds.inViewMessage(
            amg="Rename Tool: <hl>%d</hl> object đã đổi tên." % renamed,
            pos="topCenter", fade=True
        )

    def reset_fields(self):
        self.base_name.clear()
        self.prefix.clear()
        self.suffix.clear()
        self.numbering.setChecked(False)
        self.start.setValue(1)
        self.digits.setValue(3)


def show_rename_tool():
    global _DIALOG
    try:
        if _DIALOG:
            _DIALOG.close()
            _DIALOG.deleteLater()
    except Exception:
        pass
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.objectName() in (WINDOW_NAME, OVERLAY_NAME):
            widget.close()
            widget.deleteLater()
    _DIALOG = MayaRenameDialog(maya_main_window())
    _DIALOG.show()
    _DIALOG.raise_()
    _DIALOG.activateWindow()


show_rename_tool()
