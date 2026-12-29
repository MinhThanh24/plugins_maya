"""Read-only access to Maya shelves. Never modifies the source shelf."""
from maya import cmds, mel

def shelves():
    top = mel.eval("$mtmTmp = $gShelfTopLevel")
    return {n: top + "|" + n for n in cmds.tabLayout(top, q=True, childArray=True) or []}

def buttons(path):
    result = []
    for child in cmds.shelfLayout(path, q=True, childArray=True) or []:
        b = path + "|" + child
        if not cmds.shelfButton(b, q=True, exists=True):
            continue
        q = lambda flag: cmds.shelfButton(b, q=True, **{flag: True}) or ""
        label = q("label") or q("annotation") or child
        result.append(dict(name=label, command=q("command"), lang=q("sourceType") or "mel",
                           icon=q("image"), tooltip=q("annotation") or label,
                           source="shelf:" + path.split("|")[-1],
                           meta={"doubleClickCommand": q("doubleClickCommand")}))
    return result
