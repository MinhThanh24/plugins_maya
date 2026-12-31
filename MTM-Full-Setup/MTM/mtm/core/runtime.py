import os
import sys
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def environment(tool, namespace):
    info = tool.get("portable", {})
    roots = info.get("roots", [])
    source = tool.get("source", "")
    missing = object()
    old = namespace.get("__file__", missing)
    added = []
    try:
        if os.path.isabs(source):
            namespace["__file__"] = source
        for root in reversed(roots):
            if root not in sys.path:
                sys.path.insert(0, root)
                added.append(root)
        for file in info.get("files", []):
            path = Path(file)
            if path.suffix.lower() not in (".py", ".pyd"):
                continue
            for root in roots:
                if Path(root) not in path.parents:
                    continue
                parts = path.relative_to(root).with_suffix("").parts
                name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
                if name and name in sys.modules:
                    loaded = getattr(sys.modules[name], "__file__", None)
                    if not loaded or Path(loaded) != path:
                        raise RuntimeError("Module đã nạp từ vị trí khác: " + name + ". Khởi động lại Maya.")
        yield
    finally:
        for root in added:
            if root in sys.path:
                sys.path.remove(root)
        if old is missing:
            namespace.pop("__file__", None)
        else:
            namespace["__file__"] = old


def execute(tool, namespace):
    with environment(tool, namespace):
        exec(compile(tool["command"], namespace.get("__file__") or "<MTM>", "exec"), namespace)
