import json, logging, os, shutil, uuid

VERSION = 1
log = logging.getLogger("mtm")

def default():
    return {"version": VERSION, "tools": {},
            "tabs": [{"name": "Main", "groups": [{"name": "General", "tools": []}]}],
            "ui": {"icon_size": 32, "spacing": 2}}

def validate(d):
    if not isinstance(d, dict) or d.get("version") != VERSION:
        raise ValueError("Unsupported config version")
    if not isinstance(d["tools"], dict) or not d["tabs"] or not isinstance(d["ui"], dict):
        raise ValueError("Bad config structure")
    for tab in d["tabs"]:
        tab["name"]
        for group in tab["groups"]:
            group["name"]
            group["tools"] = [i for i in group["tools"] if i in d["tools"]]
    return d

class Store:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.folder = folder
        self.path = os.path.join(folder, "config.json")
        self.warning = ""
        self.data = self._load()

    def _load(self):
        for path in (self.path, self.path + ".bak"):
            if not os.path.exists(path):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    return validate(json.load(f))
            except Exception as e:
                log.exception("Cannot load %s", path)
                shutil.copy2(path, path + "." + uuid.uuid4().hex[:6] + ".broken")
                self.warning = "Config lỗi: %s (đã giữ bản sao .broken)" % e
        return default()

    def save(self):
        validate(self.data)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    validate(json.load(f))
                shutil.copy2(self.path, self.path + ".bak")
            except Exception:
                log.warning("Old config invalid, keeping previous backup")
        os.replace(tmp, self.path)

    def add_tool(self, group, name, command, lang="python", icon="", tooltip="", source="custom", meta=None):
        tid = uuid.uuid4().hex
        self.data["tools"][tid] = dict(name=name, command=command, lang=lang, icon=icon,
                                       tooltip=tooltip, source=source, enabled=True, meta=meta or {})
        group["tools"].append(tid)
        return tid

    def prune(self):
        used = {i for t in self.data["tabs"] for g in t["groups"] for i in g["tools"]}
        self.data["tools"] = {k: v for k, v in self.data["tools"].items() if k in used}
