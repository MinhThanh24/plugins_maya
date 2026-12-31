"""Full .mtm archives. Only extract verified, relative members under a fresh root."""
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath

from .discovery import scan, TEXT, read_text

VERSION = 1


def digest(stream, out=None):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
        if out:
            out.write(chunk)
    return h.hexdigest()


def safe(name):
    path = PureWindowsPath(name)
    if (path.anchor or "\\" in name or ":" in name or path.is_reserved()
            or any(not s or s.endswith((" ", ".")) or PureWindowsPath(s).is_reserved()
                   for s in name.split("/"))):
        raise ValueError("Tên file không hợp lệ: " + name)
    return name


def validate_zip(z):
    seen = set()
    for item in z.infolist():
        key = safe(item.filename).casefold()
        if key in seen or stat.S_ISLNK(item.external_attr >> 16):
            raise ValueError("File trùng hoặc liên kết: " + key)
        seen.add(key)


def export_full(store, path, report):
    files = sorted({p for row in report.values() for p in row["files"]})
    target = Path(path).resolve()
    if target in files or target == Path(store.path).resolve():
        raise ValueError("Không thể ghi đè file nguồn")
    bases = {}
    for p in files:
        bases.setdefault(p.anchor, []).append(str(p.parent))
    for row in report.values():
        for root in row["roots"]:
            if any(root in p.parents for p in row["files"]):
                bases[root.anchor].append(str(root))
    bases = {k: (i, Path(os.path.commonpath(v))) for i, (k, v) in enumerate(bases.items())}
    names = {}
    for p in files:
        i, base = bases[p.anchor]
        names[p] = safe("payload/%d/%s" % (i, p.relative_to(base).as_posix()))
    tools = {}
    for key, row in report.items():
        roots = []
        for root in row["roots"]:
            for p in row["files"]:
                if root in p.parents:
                    dest = Path(names[p]).parents[len(p.relative_to(root).parts)-1]
                    if dest.as_posix() not in roots:
                        roots.append(dest.as_posix())
                    break
        tools[key] = dict(files=[names[p] for p in row["files"]], roots=roots,
                          warnings=list(row["warnings"]))
    sources = {v: k for k, v in names.items()}
    for key, tool in store.data["tools"].items():
        icon = tool["icon"]
        if icon.startswith("file:"):
            name = safe(icon[5:])
            src = Path(store.folder) / "icons" / name
            if src.is_file():
                sources["icons/" + name] = src
            elif "Thiếu icon: " + name not in tools[key]["warnings"]:
                tools[key]["warnings"].append("Thiếu icon: " + name)
    manifest = dict(version=VERSION, tools=tools, files={})
    with tempfile.TemporaryDirectory(dir=str(target.parent)) as tmp:
        archive = Path(tmp) / "full.mtm"
        with zipfile.ZipFile(str(archive), "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("config.json", json.dumps(store.data, ensure_ascii=False))
            for name, src in sources.items():
                if src.resolve() == target or src.is_symlink():
                    raise ValueError(str(src))
                with src.open("rb") as f, z.open(name, "w", force_zip64=True) as out:
                    checksum = digest(f, out)
                manifest["files"][name] = dict(source=src.as_posix(), sha256=checksum,
                                               size=z.getinfo(name).file_size)
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        with zipfile.ZipFile(str(archive)) as z:
            validate_zip(z)
            if z.testzip():
                raise ValueError("Gói bị lỗi")
        os.replace(str(archive), str(target))
    return manifest


def inspect_archive(z):
    validate_zip(z)
    if "manifest.json" not in z.namelist():
        return None
    m = json.loads(z.read("manifest.json").decode("utf8"))
    if m["version"] != VERSION or set(z.namelist()) != set(m["files"]) | {"manifest.json", "config.json"}:
        raise ValueError("Manifest không hợp lệ")
    for name, info in m["files"].items():
        if not name.startswith(("payload/", "icons/")) or z.getinfo(name).file_size != info["size"]:
            raise ValueError(name)
    return m


def next_folder(parent):
    i = 1
    while True:
        path = Path(parent).absolute() / ("Setup_%02d" % i)
        if not os.path.lexists(str(path)):
            return path
        i += 1


def rewriter(mapping):
    # Only whole path literals, never a drive-wide or substring replacement.
    pattern = re.compile(r"""(?P<quote>['"])(?P<body>[^'"\r\n]+)(?P=quote)|(?P<assign>^[ \t]*[^=\r\n]+=[ \t]*)(?P<plain>[^'"\r\n]+)$""", re.M)
    table = {os.path.normcase(k): v for k, v in mapping.items()}

    def replace(match):
        path = match.group("body") or match.group("plain")
        key = os.path.normcase(path.replace("\\\\", "\\").strip())
        if key not in table:
            return match.group()
        q = match.group("quote") or ""
        new = table[key]
        if q:
            new = new.replace(q, "\\" + q)
        return (match.group("assign") or "") + q + new + q
    return lambda text: pattern.sub(replace, text)


def local_rewriter(names, final, rewrite):
    # Resolve MEL source and plugin names only inside the owning tool's files.
    aliases = {}
    for name in names:
        path = Path(name)
        if path.suffix.lower() not in (".mel", ".mll", ".bundle", ".so"):
            continue
        for key in (path.name, path.stem):
            aliases.setdefault(key.casefold(), set()).add((final / name).as_posix())
    pattern = re.compile(r"""(\b(?:source\s+|loadPlugin\s*(?:\(\s*)?))(["'])([^'"\r\n]+)\2""")

    def resolve(match):
        choices = aliases.get(match[3].casefold(), set())
        if len(choices) != 1:
            return match[0]
        return match[1] + match[2] + next(iter(choices)) + match[2]
    return lambda code: pattern.sub(resolve, rewrite(code))


def unpack(z, m, data, folder, final):
    if set(m["tools"]) != set(data["tools"]):
        raise ValueError("Danh sách tool không khớp")
    if sum(i.file_size for i in z.infolist()) > shutil.disk_usage(str(folder)).free:
        raise OSError("Không đủ dung lượng")
    paths = {}
    for name, info in m["files"].items():
        path = folder / name
        path.parent.mkdir(exist_ok=True, parents=True)
        with z.open(name) as f, path.open("xb") as out:
            if digest(f, out) != info["sha256"]:
                raise ValueError("Sai SHA-256: " + name)
        if name.startswith("payload/"):
            source = info["source"]
            if not PureWindowsPath(source).is_absolute() and not source.startswith("/"):
                raise ValueError(source)
            paths[source] = (final / name).as_posix()
            parent = Path(source).parent
            dest = (final / name).parent
            while dest != final / "payload" and parent != parent.parent:
                paths[parent.as_posix()] = dest.as_posix()
                parent, dest = parent.parent, dest.parent
    rewrite = rewriter(paths)
    issues = {}
    owners = {}
    local = {}
    for key, row in m["tools"].items():
        local[key] = local_rewriter(row["files"], final, rewrite)
        for name in row["files"]:
            owners.setdefault(name, []).append(key)
    for name in m["files"]:
        path = folder / name
        if name.startswith("payload/") and path.suffix.lower() in TEXT:
            try:
                text, encoding = read_text(path)
                variants = {local[k](text) for k in owners.get(name, [])}
                updated = variants.pop() if len(variants) == 1 else rewrite(text)
                if variants:
                    issues[name] = "Kiểm tra file dùng chung: " + name
                if updated != text:
                    path.write_bytes(updated.encode(encoding))
            except (UnicodeError, LookupError, SyntaxError):
                issues[name] = "Không sửa được mã hóa: " + name
    for key, tool in data["tools"].items():
        row = m["tools"][key]
        for name in row["files"]:
            if name not in m["files"] or not name.startswith("payload/"):
                raise ValueError(name)
        roots = []
        for root in row["roots"]:
            if not safe(root).startswith("payload/") or not (folder / root).is_dir():
                raise ValueError(root)
            roots.append(str(final / root))
        tool["portable"] = dict(roots=roots, files=[str(final / n) for n in row["files"]])
        row["warnings"].extend(issues[n] for n in row["files"] if n in issues)
        tool["command"] = local[key](tool["command"])
        meta = tool.get("meta", {})
        if meta.get("doubleClickCommand"):
            meta["doubleClickCommand"] = local[key](meta["doubleClickCommand"])
        src = tool.get("source", "")
        if os.path.isabs(src):
            tool["source"] = paths.get(Path(src).as_posix(), "embedded")
