"""Static discovery only. Never import a user's module to locate it."""
import ast
import os
import re
import sys
import tokenize
from pathlib import Path

TEXT = {".py", ".mel", ".json", ".ini", ".cfg", ".xml", ".mod", ".yaml", ".yml", ".txt"}
BINARY = {".dll", ".mll", ".pyd", ".so", ".bundle"}
QUOTED = re.compile(r"""(["'])(.*?)(?<!\\)\1""")
SKIP = {".git", ".svn", "__pycache__", ".venv"}


def read_text(path):
    raw = path.read_bytes()
    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    if path.suffix.lower() == ".py":
        with path.open("rb") as f:
            encoding = tokenize.detect_encoding(f.readline)[0]
    return raw.decode(encoding), encoding


def env_dirs(key):
    return [Path(s) for s in os.environ.get(key, "").split(os.pathsep) if s]


def regular(path):
    try:
        return path.is_file() and not path.is_symlink()
    except (OSError, ValueError):
        return False


def scan(store, extras=None, search=None):
    report = {}
    for key, tool in store.data["tools"].items():
        scanner = Scanner(tool, (extras or {}).get(key, []), search)
        icon = tool["icon"]
        if icon.startswith("file:") and not regular(Path(store.folder) / "icons" / icon[5:]):
            scanner.warn("Thiếu icon: " + icon[5:])
        report[key] = scanner.collect()
    return report


class Scanner:
    def __init__(self, tool, extras, search):
        self.tool = tool
        self.files, self.warnings, self.roots = set(), set(), []
        self.todo = []
        self.extras = [Path(p).absolute() for p in extras]
        self.search = [Path(p).absolute() for p in (sys.path if search is None else search) if p]
        self.scripts = env_dirs("MAYA_SCRIPT_PATH")
        self.plugins = env_dirs("MAYA_PLUG_IN_PATH")
        self.builtin = set(sys.builtin_module_names) | {"maya", "PySide2", "PySide6", "shiboken2", "shiboken6"}
        self.stdlib = Path(os.__file__).parent

    def warn(self, msg):
        self.warnings.add(msg)

    def root(self, folder):
        if folder not in self.roots:
            self.roots.append(folder)

    def add(self, path):
        path = Path(os.path.abspath(str(path)))
        if path in self.files:
            return
        if not regular(path):
            self.warn("Thiếu file: " + str(path))
            return
        self.files.add(path)
        ext = path.suffix.lower()
        if ext in BINARY:
            self.warn("Kiểm tra phiên bản, cài đặt và license: " + path.name)
        if ext in TEXT:
            self.todo.append(path)

    def module(self, name, folder, optional=False):
        if not name or name.split(".")[0] in self.builtin:
            return
        for base in ([folder] if folder else []) + self.roots + self.extras + self.search:
            part = base.joinpath(*name.split("."))
            options = [part / "__init__.py", part.with_suffix(".py"), part.with_suffix(".pyd")]
            found = next((p for p in options if regular(p)), None)
            if found:
                if base == self.stdlib or base == self.stdlib.parent / "DLLs":
                    return
                self.root(base.absolute())
                self.add(found)
                for parent in part.parents:
                    if parent == base:
                        break
                    if regular(parent / "__init__.py"):
                        self.add(parent / "__init__.py")
                return
        if not optional:
            self.warn("Không tìm thấy module: " + name)

    def reference(self, value, folder, plugin=False):
        if not value or len(value) > 1024 or any(c in value for c in "\n\r\0"):
            return
        value = os.path.expandvars(value.replace("\\\\", "\\"))
        path = Path(value)
        if not plugin and not path.is_absolute() and not path.suffix:
            return
        dirs = (self.plugins if plugin else self.scripts)
        bases = ([folder] if folder else []) + self.extras + self.roots + dirs
        candidates = [path] if path.is_absolute() else [base / path for base in bases]
        for candidate in candidates:
            if plugin and not candidate.suffix:
                candidate = candidate.with_suffix(".mll")
            if regular(candidate):
                self.add(candidate)
                if candidate.suffix.lower() in {".py", ".mel"}:
                    self.root(candidate.parent)
                return
        if path.is_absolute() or plugin or path.suffix.lower() in TEXT | BINARY | {".png", ".svg", ".ui", ".ma", ".mb"}:
            self.warn("Kiểm tra đường dẫn: " + value)

    def inspect(self, code, folder, kind):
        if kind == ".py":
            try:
                tree = ast.parse(code)
            except (SyntaxError, ValueError):
                self.warn("Không phân tích được Python, kiểm tra thủ công")
            else:
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for item in node.names:
                            self.module(item.name, folder)
                    elif isinstance(node, ast.ImportFrom):
                        base = folder
                        for _ in range(max(0, node.level - 1)):
                            if base:
                                base = base.parent
                        name = node.module or ""
                        self.module(name, base)
                        for item in node.names:
                            if item.name != "*":
                                self.module((name + "." if name else "") + item.name, base, bool(name))
                    elif isinstance(node, ast.JoinedStr):
                        self.warn("Kiểm tra chuỗi định dạng động")
                    elif isinstance(node, ast.Str):
                        self.reference(node.s, folder)
                    elif isinstance(node, ast.Call):
                        func = getattr(node.func, "attr", getattr(node.func, "id", ""))
                        if func in ("loadPlugin", "import_module", "__import__", "open", "exec", "join"):
                            if node.args and isinstance(node.args[0], ast.Str) and func == "loadPlugin":
                                self.reference(node.args[0].s, folder, True)
                            elif func in ("__import__", "import_module", "exec", "join") or not node.args or not isinstance(node.args[0], ast.Str):
                                self.warn("Kiểm tra tham chiếu động: " + func)
                return
        for _, value in QUOTED.findall(code):
            self.reference(value, folder)
        for line in code.splitlines():
            if "=" in line and kind in {".ini", ".cfg", ".mod", ".txt"}:
                self.reference(line.split("=", 1)[1].strip().strip("'\""), folder)
        for value in re.findall(r'loadPlugin\s+"([^"]+)"', code):
            self.reference(value, folder, True)
        for value in re.findall(r'\bsource\s+"([^"]+)"', code):
            self.reference(value if value.lower().endswith(".mel") else value + ".mel", folder)
        if re.search(r'\b(source|loadPlugin)\s+\$', code):
            self.warn("Kiểm tra đường dẫn MEL động")

    def collect(self):
        tool = self.tool
        source = Path(tool.get("source") or "")
        folder = source.parent if source.is_absolute() else None
        if folder:
            self.root(folder)
            self.add(source)
        for root in tool.get("portable", {}).get("roots", []):
            self.root(Path(root))
        for p in tool.get("portable", {}).get("files", []):
            self.add(Path(p))
        for base in self.extras:
            self.root(base)
            for directory, dirs, names in os.walk(str(base), onerror=lambda e: self.warn(str(e))):
                dirs[:] = [d for d in dirs if d not in SKIP and not (Path(directory) / d).is_symlink()]
                for name in names:
                    if not name.lower().endswith((".pyc", ".mtm")):
                        self.add(Path(directory) / name)
        for code in (tool["command"], tool.get("meta", {}).get("doubleClickCommand")):
            if code:
                self.inspect(code, folder, ".mel" if tool["lang"] == "mel" else ".py")
        while self.todo:
            path = self.todo.pop()
            try:
                self.inspect(read_text(path)[0], path.parent, path.suffix.lower())
            except (OSError, UnicodeError, SyntaxError, LookupError, ValueError):
                self.warn("Không đọc được mã: " + str(path))
        return dict(files=sorted(self.files), roots=self.roots, warnings=sorted(self.warnings))
