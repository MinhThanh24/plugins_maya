from .qt import QtWidgets as W
from .core import portable


class Review(W.QDialog):
    def __init__(self, store, parent):
        super().__init__(parent)
        self.store = store
        self.extras = {}
        self.keys = list(store.data["tools"])
        self.setWindowTitle("MTM • Export Full Setup")
        self.resize(850, 560)
        layout = W.QVBoxLayout(self)
        layout.addWidget(W.QLabel("Chọn tool để xem file và cảnh báo. Chỉ xuất file bạn có quyền chia sẻ."))
        self.table = W.QTreeWidget()
        self.table.setHeaderLabels(["Tool", "File", "MiB", "Cảnh báo", "Nguồn"])
        self.table.setRootIsDecorated(False)
        layout.addWidget(self.table)
        self.details = W.QPlainTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details)
        self.summary = W.QLabel()
        layout.addWidget(self.summary)
        buttons = W.QHBoxLayout()
        layout.addLayout(buttons)
        for title, callback in [("Bổ sung thư mục", self.add), ("Bỏ thư mục đã thêm", self.clear),
                                ("Quét lại", self.refresh), ("Xuất…", self.accept), ("Hủy", self.reject)]:
            button = W.QPushButton(title)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        self.table.currentItemChanged.connect(self.show_files)
        self.refresh()

    def key(self):
        item = self.table.currentItem()
        if item:
            return self.keys[self.table.indexOfTopLevelItem(item)]

    def add(self):
        key = self.key()
        if key:
            folder = W.QFileDialog.getExistingDirectory(self, "Bổ sung toàn bộ thư mục cho tool")
            if folder:
                self.extras.setdefault(key, []).append(folder)
                self.refresh()

    def clear(self):
        self.extras.pop(self.key(), None)
        self.refresh()

    def refresh(self):
        current = self.key()
        try:
            report = portable.scan(self.store, self.extras)
            sizes = {p: p.stat().st_size for row in report.values() for p in row["files"]}
        except Exception as e:
            W.QMessageBox.critical(self, "MTM", str(e))
            self.reject()
            raise
        self.report = report
        self.table.clear()
        count = 0
        for key in self.keys:
            tool = self.store.data["tools"][key]
            row = report[key]
            files = row["files"]
            count += len(row["warnings"])
            self.table.addTopLevelItem(W.QTreeWidgetItem([
                tool["name"], str(len(files)), "%.2f" % (sum(sizes[p] for p in files)/1048576),
                str(len(row["warnings"])), tool.get("source", "")]))
        for i in range(4):
            self.table.resizeColumnToContents(i)
        self.summary.setText("%d tool • %d file ngoài • %.2f MiB • %d cảnh báo" %
                             (len(report), len(sizes), sum(sizes.values())/1048576, count))
        self.table.setCurrentItem(self.table.topLevelItem(self.keys.index(current) if current else 0))

    def show_files(self, *_):
        key = self.key()
        if key:
            row = self.report[key]
            self.details.setPlainText("\n".join(
                ["⚠ " + s for s in row["warnings"]] +
                ["+ " + s for s in self.extras.get(key, [])] +
                [str(p) for p in row["files"]]))
