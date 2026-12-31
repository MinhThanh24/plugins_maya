import os
import zipfile
from .full_dialog import Review
from .core import portable
from maya import cmds, OpenMayaUI
from maya.app.general.mayaMixin import MayaQWidgetDockableMixin
from .qt import QtCore, QtWidgets as W, getCppPointer, run_modal
from .core import icons, runner, setup_io, store
from .importers import shelf

NAME = "MTMWindow"
CONTROL = NAME + "WorkspaceControl"
_window = None

class Flow(W.QLayout):
    def __init__(self, gap):
        super().__init__()
        self.items, self.gap = [], gap
    def addItem(self, item): self.items.append(item)
    def count(self): return len(self.items)
    def itemAt(self, i): return self.items[i] if 0 <= i < len(self.items) else None
    def takeAt(self, i): return self.items.pop(i) if 0 <= i < len(self.items) else None
    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return self._place(QtCore.QRect(0, 0, w, 0), False)
    def sizeHint(self): return self.minimumSize()
    def minimumSize(self):
        size = QtCore.QSize()
        for i in self.items:
            size = size.expandedTo(i.minimumSize())
        return size
    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, True)
    def _place(self, r, apply):
        x, y, row = r.x(), r.y(), 0
        for i in self.items:
            s = i.sizeHint()
            if x + s.width() > r.right() + 1 and row:
                x, y, row = r.x(), y + row + self.gap, 0
            if apply:
                i.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), s))
            x, row = x + s.width() + self.gap, max(row, s.height())
        return y + row - r.y()

def ask(parent, title, value=""):
    text, ok = W.QInputDialog.getText(parent, "MTM", title, text=value)
    return text.strip() if ok else ""

def confirm(parent, text):
    return W.QMessageBox.question(parent, "MTM", text) == W.QMessageBox.Yes

class Window(MayaQWidgetDockableMixin, W.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName(NAME)
        self.setWindowTitle("MTM")
        self.store = store.Store(os.path.join(cmds.internalVar(userAppDir=True), "mtm_data"))
        self.icon_dir = os.path.join(self.store.folder, "icons")
        self.editing = False
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        self.tabs = W.QTabWidget()
        self.edit = W.QToolButton(text="Edit")
        self.edit.clicked.connect(self.toggle)
        self.tabs.setCornerWidget(self.edit)
        layout.addWidget(self.tabs)
        self.bar = W.QWidget()
        bar = W.QHBoxLayout(self.bar)
        bar.setContentsMargins(0, 0, 0, 0)
        for text, fn in (("Shelf", self.import_shelf), ("Script", self.import_script),
                         ("+Tab", self.add_tab), ("Tab…", self.tab_menu),
                         ("+Group", self.add_group), ("View", self.view_settings),
                         ("Setup…", self.setup_menu)):
            button = W.QPushButton(text)
            button.clicked.connect(lambda _=False, f=fn: f())
            bar.addWidget(button)
        layout.addWidget(self.bar)
        self.refresh()
        if self.store.warning:
            cmds.warning("MTM: " + self.store.warning)

    def tab(self):
        return self.store.data["tabs"][max(self.tabs.currentIndex(), 0)]

    def commit(self):
        try:
            self.store.save()
        except Exception as e:
            W.QMessageBox.critical(self, "MTM", "Không lưu được: %s" % e)
        self.refresh()

    def toggle(self):
        self.editing = not self.editing
        self.refresh()

    def refresh(self):
        data, current = self.store.data, max(self.tabs.currentIndex(), 0)
        size, gap = data["ui"]["icon_size"], data["ui"]["spacing"]
        while self.tabs.count():
            old = self.tabs.widget(0)
            self.tabs.removeTab(0)
            old.deleteLater()
        for tab in data["tabs"]:
            page = W.QWidget()
            column = W.QVBoxLayout(page)
            for group in tab["groups"]:
                title = W.QToolButton(text=group["name"], autoRaise=True)
                if self.editing:
                    title.setText(group["name"] + "  ▾")
                    title.clicked.connect(lambda _=False, g=group: self.group_menu(g))
                column.addWidget(title)
                holder = W.QWidget()
                flow = Flow(gap)
                holder.setLayout(flow)
                for tid in group["tools"]:
                    flow.addWidget(self.make_button(group, tid, size))
                column.addWidget(holder)
            column.addStretch()
            scroll = W.QScrollArea(widgetResizable=True)
            scroll.setWidget(page)
            self.tabs.addTab(scroll, tab["name"])
        self.tabs.setCurrentIndex(min(current, self.tabs.count() - 1))
        self.edit.setText("Done" if self.editing else "Edit")
        self.bar.setVisible(self.editing)

    def make_button(self, group, tid, size):
        tool = self.store.data["tools"][tid]
        b = W.QToolButton(autoRaise=True)
        b.setIcon(icons.icon(tool["icon"], self.icon_dir, tool["name"]))
        b.setIconSize(QtCore.QSize(size, size))
        if self.store.data["ui"].get("show_names"):
            width = max(size + 8, 64)
            b.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
            text = b.fontMetrics().elidedText(tool["name"], QtCore.Qt.ElideRight, width - 6)
            b.setText(text.replace("&", "&&"))
            b.setFixedSize(width, size + b.fontMetrics().height() + 10)
        else:
            b.setFixedSize(size + 4, size + 4)
        b.setToolTip(tool["tooltip"] or tool["name"])
        b.setEnabled(tool["enabled"])
        b.clicked.connect(lambda _=False: runner.run(tool))
        b.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        b.customContextMenuRequested.connect(lambda _: self.tool_menu(group, tid))
        return b

    def tool_menu(self, group, tid):
        tool, ids = self.store.data["tools"][tid], group["tools"]
        menu = W.QMenu(self)
        run = menu.addAction("Run")
        if not self.editing:
            if run_modal(menu, self.cursor().pos()) == run:
                runner.run(tool)
            return
        rename, change = menu.addAction("Rename"), menu.addAction("Change icon")
        builtin = menu.addAction("Icon có sẵn của Maya")
        left, right = menu.addAction("Move left"), menu.addAction("Move right")
        sub = menu.addMenu("Move to")
        targets = {sub.addAction(t["name"] + " / " + g["name"]): g
                   for t in self.store.data["tabs"] for g in t["groups"] if g is not group}
        remove = menu.addAction("Remove")
        a = run_modal(menu, self.cursor().pos())
        if a is None:
            return
        i = ids.index(tid)
        if a == run:
            return runner.run(tool)
        if a == rename:
            name = ask(self, "Tên tool", tool["name"])
            if name:
                tool["name"] = tool["tooltip"] = name
        elif a == change:
            path = W.QFileDialog.getOpenFileName(self, "Icon", "", "Images (*.png *.jpg *.svg)")[0]
            if path:
                tool["icon"] = icons.keep(path, self.icon_dir)
        elif a == builtin:
            names = sorted(cmds.resourceManager(nameFilter="*.png") or []) + sorted(cmds.resourceManager(nameFilter="*.svg") or [])
            name, ok = W.QInputDialog.getItem(self, "MTM", "Gõ tên icon (vd: polyCube.png)", names, 0, True)
            if ok and name in names:
                tool["icon"] = name
        elif a in (left, right):
            ids.pop(i)
            ids.insert(max(0, i + (-1 if a == left else 1)), tid)
        elif a in targets:
            ids.remove(tid)
            targets[a]["tools"].append(tid)
        elif a == remove and confirm(self, "Xóa '%s'?" % tool["name"]):
            ids.remove(tid)
            self.store.prune()
        self.commit()

    def pick_group(self):
        groups = self.tab()["groups"]
        if not groups:
            self.add_group()
        names = ["%d. %s" % (n + 1, g["name"]) for n, g in enumerate(groups)]
        if not names:
            return None
        name, ok = W.QInputDialog.getItem(self, "MTM", "Vào Group", names, 0, False)
        return groups[names.index(name)] if ok else None

    def import_shelf(self):
        try:
            found = shelf.shelves()
            name, ok = W.QInputDialog.getItem(self, "MTM", "Shelf", list(found), 0, False)
            if not ok:
                return
            items = shelf.buttons(found[name])
        except Exception as e:
            return W.QMessageBox.critical(self, "MTM", "Lỗi đọc Shelf: %s" % e)
        if not items:
            return W.QMessageBox.information(self, "MTM", "Không có button. Hãy mở tab Shelf đó trong Maya một lần rồi thử lại.")
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Chọn button (Ctrl/Shift)")
        layout = W.QVBoxLayout(dialog)
        listing = W.QListWidget(selectionMode=W.QAbstractItemView.ExtendedSelection)
        listing.addItems([t["name"] for t in items])
        layout.addWidget(listing)
        ok_button = W.QPushButton("Import")
        ok_button.clicked.connect(dialog.accept)
        layout.addWidget(ok_button)
        if not run_modal(dialog):
            return
        rows = sorted(i.row() for i in listing.selectedIndexes())
        group = self.pick_group() if rows else None
        if group is None:
            return
        tools, errors = self.store.data["tools"], []
        for row in rows:
            item = dict(items[row])
            if any(tools[i]["command"] == item["command"] and tools[i]["name"] == item["name"] for i in group["tools"]):
                continue
            try:
                item["icon"] = icons.keep(item["icon"], self.icon_dir)
            except OSError as e:
                errors.append("%s: %s" % (item["name"], e))
            self.store.add_tool(group, **item)
        self.commit()
        if errors:
            W.QMessageBox.warning(self, "MTM", "Không copy được icon:\n" + "\n".join(errors))

    def import_script(self):
        path = W.QFileDialog.getOpenFileName(self, "Script", "", "Scripts (*.py *.mel)")[0]
        group = self.pick_group() if path else None
        if group is None:
            return
        try:
            with open(path, encoding="utf-8-sig") as f:
                code = f.read()
        except (OSError, UnicodeError) as e:
            return W.QMessageBox.critical(self, "MTM", str(e))
        name = os.path.splitext(os.path.basename(path))[0]
        self.store.add_tool(group, name, code, "mel" if path.lower().endswith(".mel") else "python",
                            source=path, tooltip=name)
        self.commit()

    def add_tab(self):
        name = ask(self, "Tên Tab")
        if name:
            self.store.data["tabs"].append({"name": name, "groups": []})
            self.commit()
            self.tabs.setCurrentIndex(self.tabs.count() - 1)

    def add_group(self):
        name = ask(self, "Tên Group")
        if name:
            self.tab()["groups"].append({"name": name, "tools": []})
            self.commit()

    def rename_delete(self, items, item, keep_one):
        action, ok = W.QInputDialog.getItem(self, "MTM", item["name"], ["Rename", "Delete"], 0, False)
        if not ok:
            return
        if action == "Rename":
            item["name"] = ask(self, "Tên mới", item["name"]) or item["name"]
        elif len(items) <= keep_one or not confirm(self, "Xóa '%s' và tool bên trong?" % item["name"]):
            return
        else:
            items.remove(item)
            self.store.prune()
        self.commit()

    def tab_menu(self):
        self.rename_delete(self.store.data["tabs"], self.tab(), 1)

    def group_menu(self, group):
        self.rename_delete(self.tab()["groups"], group, 0)

    def setup_menu(self):
        menu = W.QMenu(self)
        full = menu.addAction("Export Full Setup…")
        export = menu.addAction("Export setup cơ bản…")
        load = menu.addAction("Import setup / Full Setup…")
        action = run_modal(menu, self.cursor().pos())
        try:
            if action == full:
                self.export_full()
            elif action == export:
                self.export_setup()
            elif action == load:
                self.import_setup()
        except Exception as e:
            W.QMessageBox.critical(self, "MTM", "Lỗi setup: %s" % e)

    def export_full(self):
        review = Review(self.store, self)
        if not run_modal(review):
            return
        path = W.QFileDialog.getSaveFileName(self, "Export Full Setup", "MTM_Setup.mtm", "MTM Setup (*.mtm)")[0]
        if path:
            manifest = portable.export_full(self.store, path, review.report)
            count = sum(len(row["warnings"]) for row in manifest["tools"].values())
            W.QMessageBox.information(self, "MTM", "Đã xuất: %s\n%d cảnh báo" % (path, count))

    def export_setup(self):
        path = W.QFileDialog.getSaveFileName(self, "Export", "my_setup.mtm", "MTM Setup (*.mtm)")[0]
        if not path:
            return
        missing = setup_io.export_setup(self.store, path)
        text = "Đã xuất: " + path
        if missing:
            text += "\nThiếu file icon: " + ", ".join(missing)
        W.QMessageBox.information(self, "MTM", text)

    def import_setup(self):
        path = W.QFileDialog.getOpenFileName(self, "Import", "", "MTM Setup (*.mtm)")[0]
        if not path or not confirm(self, "File setup chứa code sẽ chạy trong Maya.\nBạn có tin nguồn file này?"):
            return
        parent = None
        with zipfile.ZipFile(path) as z:
            manifest = portable.inspect_archive(z)
            size = sum(i.file_size for i in z.infolist())
        if manifest:
            parent = W.QFileDialog.getExistingDirectory(self, "Chọn nơi tạo thư mục setup mới")
            if not parent:
                return
        prompt = "Cách import"
        if parent:
            prompt = "%s\n%.2f MiB • %d tool\n%s" % (
                portable.next_folder(parent), size/1048576, len(manifest["tools"]), prompt)
        choice, ok = W.QInputDialog.getItem(self, "MTM", prompt,
                                            ["Thay thế toàn bộ", "Thêm vào setup hiện tại"], 0, False)
        if not ok:
            return
        result = {}
        backup = setup_io.import_setup(self.store, path, choice.startswith("Thêm"), parent, result)
        self.refresh()
        message = "Đã import. Backup setup cũ:\n" + backup
        if result:
            message += "\n%d tool tại %s\n%d tool cần kiểm tra." % (
                len(manifest["tools"]), result["folder"], len(result["warnings"]))
        box = W.QMessageBox(self)
        box.setWindowTitle("MTM")
        box.setText(message)
        if result.get("warnings"):
            box.setDetailedText("\n".join(name + ": " + issue for name, issues in
                                          result["warnings"].values() for issue in issues))
        run_modal(box)

    def view_settings(self):
        for key, label, low, high in (("icon_size", "Cỡ icon", 16, 96), ("spacing", "Khoảng cách", 0, 20)):
            value, ok = W.QInputDialog.getInt(self, "MTM", label, self.store.data["ui"][key], low, high)
            if ok:
                self.store.data["ui"][key] = value
        options = ["Chỉ icon", "Icon và tên"]
        choice, ok = W.QInputDialog.getItem(self, "MTM", "Hiển thị", options,
                                            int(self.store.data["ui"].get("show_names", False)), False)
        if ok:
            self.store.data["ui"]["show_names"] = choice == options[1]
        self.commit()

def show():
    global _window
    if cmds.workspaceControl(CONTROL, exists=True):
        if _window is not None:
            cmds.workspaceControl(CONTROL, e=True, restore=True, visible=True)
            return _window
        cmds.deleteUI(CONTROL)
    _window = Window()
    _window.show(dockable=True, width=360, height=240, uiScript="import mtm; mtm.restore()")
    return _window

def restore():
    global _window
    parent = OpenMayaUI.MQtUtil.getCurrentParent()
    if _window is None:
        _window = Window()
    pointer = OpenMayaUI.MQtUtil.findControl(NAME) or int(getCppPointer(_window)[0])
    OpenMayaUI.MQtUtil.addWidgetToMayaLayout(int(pointer), int(parent))
