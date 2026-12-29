# -*- coding: utf-8 -*-
"""
High Low Tools v1.2 for Autodesk Maya
- Auto-rename two selected polygon meshes using polygon face counts.
- Store Bake Groups in the Maya scene using network nodes and message connections.
- Bake pairs are explicitly assigned: select exactly one High and one Low, then Add Pair.
- Group rename updates object names while preserving the stored relationships.

Compatible with Maya Python 2/3 environments where PySide2 or PySide6 is available.
Save this file as high_low_tools.py and run it from Maya's Script Editor (Python tab):
    import high_low_tools
    high_low_tools.show()
"""

from __future__ import print_function

import re
import uuid

import maya.cmds as cmds
import maya.api.OpenMaya as om

try:
    from PySide6 import QtWidgets, QtCore
    _QT = 6
except ImportError:
    from PySide2 import QtWidgets, QtCore
    _QT = 2

try:
    from shiboken6 import wrapInstance
except ImportError:
    from shiboken2 import wrapInstance

from maya import OpenMayaUI as omui


WINDOW_OBJECT = "HighLowToolsWindow"
GROUP_NODE_PREFIX = "HLT_BakeGroup_"
PAIR_NODE_PREFIX = "HLT_BakePair_"


def maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    if ptr is None:
        return None
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def short_name(node):
    return node.split("|")[-1]


def unique_name(base):
    """Return a Maya-safe unique transform name."""
    base = base.strip() or "Mesh"
    base = re.sub(r"[\s:|]+", "_", base)
    if not cmds.objExists(base):
        return base
    i = 1
    while cmds.objExists("{}_{:02d}".format(base, i)):
        i += 1
    return "{}_{:02d}".format(base, i)


def mesh_shape(transform):
    shapes = cmds.listRelatives(transform, shapes=True, noIntermediate=True,
                                fullPath=True, type="mesh") or []
    return shapes[0] if shapes else None


def face_count(transform):
    shape = mesh_shape(transform)
    if not shape:
        raise RuntimeError("'{}' is not a polygon mesh transform.".format(short_name(transform)))
    return int(cmds.polyEvaluate(shape, face=True))


def selected_mesh_transforms():
    selection = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    result = []
    for item in selection:
        if cmds.nodeType(item) == "mesh":
            parents = cmds.listRelatives(item, parent=True, fullPath=True) or []
            if parents:
                item = parents[0]
        if cmds.nodeType(item) == "transform" and mesh_shape(item):
            if item not in result:
                result.append(item)
    return result


def ensure_string_attr(node, attr, value=""):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType="string")
    cmds.setAttr(node + "." + attr, value, type="string")


def ensure_message_attr(node, attr, multi=False):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, attributeType="message", multi=multi)


def connected_transform(pair_node, attr):
    plug = pair_node + "." + attr
    found = cmds.listConnections(plug, source=True, destination=False, type="transform") or []
    return found[0] if found else None


def group_nodes():
    return cmds.ls(GROUP_NODE_PREFIX + "*", type="network") or []


def group_display_name(node):
    if cmds.attributeQuery("groupName", node=node, exists=True):
        return cmds.getAttr(node + ".groupName") or short_name(node)
    return short_name(node)


def pairs_for_group(group_node):
    pair_plug = group_node + ".pairs"
    indices = cmds.getAttr(pair_plug, multiIndices=True) or []
    pairs = []
    for index in sorted(indices):
        connected = cmds.listConnections(
            "{}[{}]".format(pair_plug, index),
            source=True, destination=False, type="network"
        ) or []
        if connected:
            pairs.append(connected[0])
    return pairs


def pair_label(pair_node):
    if cmds.attributeQuery("pairLabel", node=pair_node, exists=True):
        return cmds.getAttr(pair_node + ".pairLabel") or "A"
    return "A"


def safe_connect_message(source_node, destination_plug):
    source_plug = source_node + ".message"
    existing = cmds.listConnections(destination_plug, source=True, destination=False) or []
    for item in existing:
        try:
            cmds.disconnectAttr(item + ".message", destination_plug)
        except Exception:
            pass
    cmds.connectAttr(source_plug, destination_plug, force=True)


def create_group_node(name):
    node = cmds.createNode("network", name=unique_name(GROUP_NODE_PREFIX + "Group"))
    ensure_string_attr(node, "groupName", name)
    ensure_message_attr(node, "pairs", multi=True)
    return node


def create_pair_node(group_node, high, low, label):
    pair_node = cmds.createNode("network", name=unique_name(PAIR_NODE_PREFIX + label))
    ensure_string_attr(pair_node, "pairLabel", label)
    ensure_message_attr(pair_node, "high")
    ensure_message_attr(pair_node, "low")
    ensure_message_attr(pair_node, "owner")
    safe_connect_message(high, pair_node + ".high")
    safe_connect_message(low, pair_node + ".low")
    safe_connect_message(group_node, pair_node + ".owner")

    indices = cmds.getAttr(group_node + ".pairs", multiIndices=True) or []
    next_index = max(indices) + 1 if indices else 0
    cmds.connectAttr(pair_node + ".message",
                     "{}.pairs[{}]".format(group_node, next_index), force=True)
    return pair_node


def rename_transform(node, new_name):
    if not node or not cmds.objExists(node):
        return None
    return cmds.rename(node, unique_name(new_name))


class HighLowToolsWindow(QtWidgets.QDialog):
    def __init__(self, parent=maya_main_window()):
        super(HighLowToolsWindow, self).__init__(parent)
        self.setObjectName(WINDOW_OBJECT)
        self.setWindowTitle("High Low Tools")
        self.setMinimumWidth(390)
        self.setWindowFlags(self.windowFlags() ^ QtCore.Qt.WindowContextHelpButtonHint)
        self._current_group = None
        self._build_ui()
        self.refresh_groups()

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self.tabs = QtWidgets.QTabWidget()
        root.addWidget(self.tabs)

        # Auto Rename tab
        rename_tab = QtWidgets.QWidget()
        rename_layout = QtWidgets.QVBoxLayout(rename_tab)
        rename_layout.setSpacing(7)

        info = QtWidgets.QLabel("Select exactly two polygon mesh objects.")
        info.setWordWrap(True)
        rename_layout.addWidget(info)

        self.selection_list = QtWidgets.QListWidget()
        self.selection_list.setMaximumHeight(82)
        rename_layout.addWidget(self.selection_list)

        refresh_btn = QtWidgets.QPushButton("Load Current Selection")
        refresh_btn.clicked.connect(self.refresh_selection)
        rename_layout.addWidget(refresh_btn)

        rename_layout.addWidget(QtWidgets.QLabel("Base Name (defaults to the High object name)"))
        self.base_name_edit = QtWidgets.QLineEdit()
        self.base_name_edit.setPlaceholderText("Optional - e.g. Weapon_Body")
        rename_layout.addWidget(self.base_name_edit)

        self.rename_preview = QtWidgets.QLabel("High / Low result will appear here.")
        self.rename_preview.setWordWrap(True)
        rename_layout.addWidget(self.rename_preview)

        rename_btn = QtWidgets.QPushButton("Auto Rename")
        rename_btn.setMinimumHeight(30)
        rename_btn.clicked.connect(self.auto_rename)
        rename_layout.addWidget(rename_btn)
        rename_layout.addStretch(1)
        self.tabs.addTab(rename_tab, "Auto Rename")

        # Bake Groups tab
        group_tab = QtWidgets.QWidget()
        group_layout = QtWidgets.QVBoxLayout(group_tab)
        group_layout.setSpacing(7)

        group_layout.addWidget(QtWidgets.QLabel("Bake Groups stored in the Maya scene"))
        self.group_list = QtWidgets.QListWidget()
        self.group_list.currentItemChanged.connect(self.on_group_changed)
        group_layout.addWidget(self.group_list)

        create_row = QtWidgets.QHBoxLayout()
        self.new_group_edit = QtWidgets.QLineEdit()
        self.new_group_edit.setPlaceholderText("New group name")
        create_row.addWidget(self.new_group_edit)
        create_btn = QtWidgets.QPushButton("Create")
        create_btn.clicked.connect(self.create_group)
        create_row.addWidget(create_btn)
        group_layout.addLayout(create_row)

        group_layout.addWidget(QtWidgets.QLabel("Pairs (select one High and one Low in the viewport)"))
        self.pair_list = QtWidgets.QListWidget()
        self.pair_list.setMinimumHeight(115)
        group_layout.addWidget(self.pair_list)

        add_pair_btn = QtWidgets.QPushButton("Add Pair From Selection (2 objects)")
        add_pair_btn.clicked.connect(self.add_pair)
        group_layout.addWidget(add_pair_btn)

        rename_group_row = QtWidgets.QHBoxLayout()
        self.group_name_edit = QtWidgets.QLineEdit()
        self.group_name_edit.setPlaceholderText("New group/base name")
        rename_group_row.addWidget(self.group_name_edit)
        rename_group_btn = QtWidgets.QPushButton("Rename Group")
        rename_group_btn.clicked.connect(self.rename_group)
        rename_group_row.addWidget(rename_group_btn)
        group_layout.addLayout(rename_group_row)

        remove_pair_btn = QtWidgets.QPushButton("Remove Selected Pair")
        remove_pair_btn.clicked.connect(self.remove_pair)
        group_layout.addWidget(remove_pair_btn)

        note = QtWidgets.QLabel(
            "Tip: Add each High/Low relationship as a pair. Reuse the same mesh "
            "in multiple pairs for one-to-many relationships. Rename Group numbers "
            "members on a side when that side contains multiple meshes."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #999999;")
        group_layout.addWidget(note)
        self.tabs.addTab(group_tab, "Bake Groups")

        bottom = QtWidgets.QHBoxLayout()
        refresh_all = QtWidgets.QPushButton("Refresh")
        refresh_all.clicked.connect(self.refresh_all)
        bottom.addWidget(refresh_all)
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.close)
        bottom.addWidget(close_btn)
        root.addLayout(bottom)

        self.setStyleSheet("""
            QDialog { background-color: #3b3b3b; color: #dddddd; }
            QLabel { color: #dddddd; }
            QLineEdit, QListWidget, QTabWidget::pane {
                background-color: #2b2b2b; color: #dddddd;
                border: 1px solid #555555; padding: 3px;
            }
            QPushButton {
                background-color: #555555; color: #eeeeee;
                border: 1px solid #666666; padding: 5px 8px;
            }
            QPushButton:hover { background-color: #666666; }
            QPushButton:pressed { background-color: #444444; }
            QTabBar::tab {
                background: #444444; color: #dddddd;
                padding: 6px 12px; border: 1px solid #555555;
            }
            QTabBar::tab:selected { background: #606060; }
        """)

    def _message(self, title, message, icon=QtWidgets.QMessageBox.Information):
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(message)
        box.setIcon(icon)
        box.exec_() if hasattr(box, "exec_") else box.exec()

    def refresh_selection(self):
        self.selection_list.clear()
        meshes = selected_mesh_transforms()
        for mesh in meshes:
            try:
                count = face_count(mesh)
                self.selection_list.addItem("{}  |  {:,} faces".format(short_name(mesh), count))
            except Exception as exc:
                self.selection_list.addItem("{}  |  {}".format(short_name(mesh), exc))
        if len(meshes) != 2:
            self.rename_preview.setText("Select exactly 2 polygon mesh objects.")
        else:
            counts = [(m, face_count(m)) for m in meshes]
            high = max(counts, key=lambda x: x[1])[0]
            low = min(counts, key=lambda x: x[1])[0]
            base = self.base_name_edit.text().strip() or short_name(high)
            self.rename_preview.setText(
                "Preview: {}_High  /  {}_Low".format(base, base)
            )

    def auto_rename(self):
        meshes = selected_mesh_transforms()
        if len(meshes) != 2:
            self._message("Auto Rename", "Please select exactly two polygon mesh objects.",
                          QtWidgets.QMessageBox.Warning)
            return
        counts = [(m, face_count(m)) for m in meshes]
        if counts[0][1] == counts[1][1]:
            self._message("Auto Rename", "Both objects have the same face count. Cannot determine High and Low.",
                          QtWidgets.QMessageBox.Warning)
            return
        high = max(counts, key=lambda x: x[1])[0]
        low = min(counts, key=lambda x: x[1])[0]
        base = self.base_name_edit.text().strip() or short_name(high)
        base = re.sub(r"_(High|Low)$", "", base, flags=re.IGNORECASE)
        base = re.sub(r"[\s:|]+", "_", base)
        cmds.undoInfo(openChunk=True, chunkName="HighLowAutoRename")
        try:
            # Rename low first to avoid name collisions in common suffix cases.
            rename_transform(low, base + "_Low")
            rename_transform(high, base + "_High")
        finally:
            cmds.undoInfo(closeChunk=True)
        self.refresh_selection()
        self._message("Auto Rename", "Renamed:\n{}_High\n{}_Low".format(base, base))

    def refresh_groups(self):
        current = self._current_group
        self.group_list.blockSignals(True)
        self.group_list.clear()
        selected_row = -1
        nodes = sorted(group_nodes(), key=lambda n: group_display_name(n).lower())
        for i, node in enumerate(nodes):
            item = QtWidgets.QListWidgetItem(group_display_name(node))
            item.setData(QtCore.Qt.UserRole, node)
            self.group_list.addItem(item)
            if node == current:
                selected_row = i
        self.group_list.blockSignals(False)
        if nodes:
            self.group_list.setCurrentRow(selected_row if selected_row >= 0 else 0)
        else:
            self._current_group = None
            self.pair_list.clear()

    def on_group_changed(self, current, previous):
        self._current_group = current.data(QtCore.Qt.UserRole) if current else None
        self.refresh_pairs()

    def refresh_pairs(self):
        self.pair_list.clear()
        if not self._current_group or not cmds.objExists(self._current_group):
            return
        for pair in pairs_for_group(self._current_group):
            high = connected_transform(pair, "high")
            low = connected_transform(pair, "low")
            label = pair_label(pair)
            high_name = short_name(high) if high and cmds.objExists(high) else "<missing High>"
            low_name = short_name(low) if low and cmds.objExists(low) else "<missing Low>"
            item = QtWidgets.QListWidgetItem("{} : {}  ->  {}".format(label, high_name, low_name))
            item.setData(QtCore.Qt.UserRole, pair)
            self.pair_list.addItem(item)

    def create_group(self):
        name = self.new_group_edit.text().strip()
        if not name:
            self._message("Bake Groups", "Enter a group name.", QtWidgets.QMessageBox.Warning)
            return
        node = create_group_node(name)
        self._current_group = node
        self.new_group_edit.clear()
        self.refresh_groups()

    def add_pair(self):
        if not self._current_group or not cmds.objExists(self._current_group):
            self._message("Bake Groups", "Create or select a Bake Group first.",
                          QtWidgets.QMessageBox.Warning)
            return
        meshes = selected_mesh_transforms()
        if len(meshes) != 2:
            self._message("Bake Groups", "Select exactly two polygon meshes: one High and one Low.",
                          QtWidgets.QMessageBox.Warning)
            return
        counts = [(m, face_count(m)) for m in meshes]
        if counts[0][1] == counts[1][1]:
            self._message("Bake Groups", "The two objects have equal face counts; cannot identify High/Low.",
                          QtWidgets.QMessageBox.Warning)
            return
        high = max(counts, key=lambda x: x[1])[0]
        low = min(counts, key=lambda x: x[1])[0]

        # Prevent exact duplicate relationship in this group.
        for pair in pairs_for_group(self._current_group):
            if connected_transform(pair, "high") == high and connected_transform(pair, "low") == low:
                self._message("Bake Groups", "This High/Low relationship is already in the group.",
                              QtWidgets.QMessageBox.Warning)
                return

        existing = pairs_for_group(self._current_group)
        used_labels = set(pair_label(pair) for pair in existing)
        label = None
        for index in range(26):
            candidate = chr(ord("A") + index)
            if candidate not in used_labels:
                label = candidate
                break
        if label is None:
            index = 1
            while "Pair{:02d}".format(index) in used_labels:
                index += 1
            label = "Pair{:02d}".format(index)
        create_pair_node(self._current_group, high, low, label)
        self.refresh_pairs()

    def rename_group(self):
        if not self._current_group or not cmds.objExists(self._current_group):
            self._message("Bake Groups", "Select a Bake Group first.", QtWidgets.QMessageBox.Warning)
            return

        base = self.group_name_edit.text().strip()
        if not base:
            self._message("Bake Groups", "Enter a new group/base name.", QtWidgets.QMessageBox.Warning)
            return
        base = re.sub(r"_(High|Low)$", "", base, flags=re.IGNORECASE)
        base = re.sub(r"[\\s:|]+", "_", base)

        pairs = pairs_for_group(self._current_group)
        if not pairs:
            self._message("Rename Group", "This Bake Group has no High/Low relationships.",
                          QtWidgets.QMessageBox.Warning)
            return

        # Build unique High/Low members from the explicitly stored relationships.
        high_nodes = []
        low_nodes = []
        high_seen = set()
        low_seen = set()

        for pair in pairs:
            high = connected_transform(pair, "high")
            low = connected_transform(pair, "low")

            if high and cmds.objExists(high):
                high_uuid = (cmds.ls(high, uuid=True) or [high])[0]
                if high_uuid not in high_seen:
                    high_seen.add(high_uuid)
                    high_nodes.append((high_uuid, high))

            if low and cmds.objExists(low):
                low_uuid = (cmds.ls(low, uuid=True) or [low])[0]
                if low_uuid not in low_seen:
                    low_seen.add(low_uuid)
                    low_nodes.append((low_uuid, low))

        if not high_nodes or not low_nodes:
            self._message("Rename Group", "The group must contain at least one valid High and one valid Low.",
                          QtWidgets.QMessageBox.Warning)
            return

        # Naming rule:
        # one member on a side -> base_High / base_Low
        # multiple members on a side -> base_High_01... / base_Low_01...
        desired = []
        for index, (key, node) in enumerate(high_nodes, 1):
            suffix = "_High_{:02d}".format(index) if len(high_nodes) > 1 else "_High"
            desired.append((key, node, base + suffix))

        for index, (key, node) in enumerate(low_nodes, 1):
            suffix = "_Low_{:02d}".format(index) if len(low_nodes) > 1 else "_Low"
            desired.append((key, node, base + suffix))

        cmds.undoInfo(openChunk=True, chunkName="HighLowRenameGroup")
        renamed = 0
        try:
            ensure_string_attr(self._current_group, "groupName", base)

            # Temporarily rename all members first so existing names do not collide
            # with the final names during a multi-object rename.
            temp_nodes = []
            for key, node, final_name in desired:
                if not cmds.objExists(node):
                    continue
                temp_name = "__HLT_TMP_{}".format(uuid.uuid4().hex[:10])
                temp_nodes.append((key, cmds.rename(node, temp_name), final_name))

            for key, temp_node, final_name in temp_nodes:
                if cmds.objExists(temp_node):
                    cmds.rename(temp_node, unique_name(final_name))
                    renamed += 1
        finally:
            cmds.undoInfo(closeChunk=True)

        self.group_name_edit.clear()
        self.refresh_groups()
        self.refresh_pairs()
        self._message(
            "Rename Group",
            "Group renamed to '{}'.\\n{} unique mesh objects renamed.\\n\\n"
            "Naming rule: one object on a side uses _High/_Low; multiple objects "
            "on a side use numbered suffixes _01, _02, etc.\\n"
            "All stored High/Low relationships are preserved.".format(base, renamed)
        )

    def remove_pair(self):
        item = self.pair_list.currentItem()
        if not item:
            self._message("Bake Groups", "Select a pair to remove.", QtWidgets.QMessageBox.Warning)
            return
        pair = item.data(QtCore.Qt.UserRole)
        if pair and cmds.objExists(pair):
            cmds.delete(pair)
        self.refresh_pairs()

    def refresh_all(self):
        self.refresh_selection()
        self.refresh_groups()


_WINDOW = None


def show():
    """Show or raise the High Low Tools window."""
    global _WINDOW
    try:
        if _WINDOW is not None:
            _WINDOW.close()
            _WINDOW.deleteLater()
    except Exception:
        pass
    _WINDOW = HighLowToolsWindow()
    _WINDOW.show()
    _WINDOW.raise_()
    _WINDOW.activateWindow()
    return _WINDOW
