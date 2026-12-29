"""Export/import the whole MTM setup as one .mtm (zip) file."""
import copy, json, os, time, uuid, zipfile
from .store import validate

def export_setup(store, path):
    """Return the names of tools whose copied icon file is missing."""
    missing = []
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("config.json", json.dumps(store.data, indent=2, ensure_ascii=False))
        for tool in store.data["tools"].values():
            if tool["icon"].startswith("file:"):
                name = tool["icon"][5:]
                src = os.path.join(store.folder, "icons", name)
                if not os.path.isfile(src):
                    missing.append(tool["name"])
                elif "icons/" + name not in z.namelist():
                    z.write(src, "icons/" + name)
    os.replace(tmp, path)
    return missing

def read_setup(path):
    with zipfile.ZipFile(path) as z:
        data = validate(json.loads(z.read("config.json").decode("utf-8")))
    for tool in data["tools"].values():
        for key in ("name", "command", "lang", "icon", "tooltip"):
            if not isinstance(tool[key], str):
                raise ValueError("Bad tool field: " + key)
        tool["enabled"]
    for key in ("icon_size", "spacing"):
        int(data["ui"][key])
    return data

def import_setup(store, path, merge):
    """Back up the current setup, then merge or replace. Return the backup path."""
    data = read_setup(path)
    backup_dir = os.path.join(store.folder, "backups")
    os.makedirs(backup_dir, exist_ok=True)
    backup = os.path.join(backup_dir, "before_import_%s_%s.mtm" % (time.strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:4]))
    export_setup(store, backup)
    icon_dir = os.path.join(store.folder, "icons")
    os.makedirs(icon_dir, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        available = set(z.namelist())
        for tool in data["tools"].values():
            if not tool["icon"].startswith("file:"):
                continue
            entry = "icons/" + tool["icon"][5:]
            if entry not in available:
                tool["icon"] = ""
                continue
            new = uuid.uuid4().hex + os.path.splitext(os.path.basename(entry))[1]
            with open(os.path.join(icon_dir, new), "wb") as f:
                f.write(z.read(entry))
            tool["icon"] = "file:" + new
    old = copy.deepcopy(store.data)
    try:
        if merge:
            ids = {i: uuid.uuid4().hex for i in data["tools"]}
            store.data["tools"].update({ids[i]: t for i, t in data["tools"].items()})
            for tab in data["tabs"]:
                for group in tab["groups"]:
                    group["tools"] = [ids[i] for i in group["tools"]]
                store.data["tabs"].append(tab)
        else:
            store.data = data
        store.save()
    except Exception:
        store.data = old
        raise
    return backup
