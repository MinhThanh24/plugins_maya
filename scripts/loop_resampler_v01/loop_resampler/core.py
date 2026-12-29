"""Maya operations."""
from contextlib import contextmanager
import maya.cmds as cmds
import maya.api.OpenMaya as om
from . import geom

TOL = 1e-3  # cm

class ToolError(RuntimeError):
    pass

@contextmanager
def undo_chunk(name):
    """One undo step per operation; rolled back on failure."""
    if not cmds.undoInfo(query=True, state=True):
        raise ToolError("Undo is disabled. Enable it first.")
    ok = False
    cmds.undoInfo(openChunk=True, chunkName=name)
    try:
        yield
        ok = True
    finally:
        cmds.undoInfo(closeChunk=True)
        if not ok and cmds.undoInfo(query=True, undoName=True) == name:
            cmds.undo()

def _fn(shape):
    sel = om.MSelectionList()
    sel.add(shape)
    return om.MFnMesh(sel.getDagPath(0))

def _selection():
    sel, out = om.MGlobal.getActiveSelectionList(), []
    for i in range(sel.length()):
        try:
            dag, comp = sel.getComponent(i)
            dag.extendToShape()
        except (RuntimeError, TypeError):
            raise ToolError("Select polygon meshes or their components.")
        if not dag.hasFn(om.MFn.kMesh):
            raise ToolError("%s is not a polygon mesh." % dag.partialPathName())
        out.append((dag.fullPathName(), comp))
    if not out:
        raise ToolError("Nothing selected.")
    return out

def _edge_selection():
    out = []
    for shape, comp in _selection():
        if comp.isNull() or comp.apiType() != om.MFn.kMeshEdgeComponent:
            raise ToolError("Select edge loops (double-click an edge; Shift for more).")
        out.append((shape, list(om.MFnSingleIndexedComponent(comp).getElements())))
    return out

def _names(shape, ids):
    return ["%s.e[%d]" % (shape, i) for i in ids]

def _graph(shape):
    """(points, {vertex: {neighbour: edge_id}})"""
    fn = _fn(shape)
    pts = [(p.x, p.y, p.z) for p in fn.getPoints(om.MSpace.kWorld)]
    adj = [{} for _ in pts]
    for e in range(fn.numEdges):
        a, b = fn.getEdgeVertices(e)
        adj[a][b] = adj[b][a] = e
    return pts, adj

def _near(pts, pos):
    return [i for i, p in enumerate(pts) if geom.dist(p, pos) < TOL]

def _link(pts, adj, p, q):
    """(vertex, vertex, edge) joining two positions, or None."""
    for a in _near(pts, p):
        for b in _near(pts, q):
            if b in adj[a]:
                return a, b, adj[a][b]

def _pairs(seq, closed):
    return list(zip(seq, seq[1:] + seq[:1] if closed else seq[1:]))

def _update(shape, chain, closed):
    """Re-find a chain (list of positions) after a loop was added or removed."""
    pts, adj = _graph(shape)
    keep = [p for p in chain if _near(pts, p)]
    out = []
    for p, q in _pairs(keep, closed):
        out.append(p)
        if not _link(pts, adj, p, q):
            mid = geom.lerp(p, q, 0.5)
            if not (_link(pts, adj, p, mid) and _link(pts, adj, mid, q)):
                raise ToolError("Lost track of a loop. The mesh needs a clean quad grid.")
            out.append(mid)
    return out if closed else out + keep[-1:]

def _add_loop(shape, chain, closed):
    """Insert a perpendicular edge loop across the longest segment."""
    pts, adj = _graph(shape)
    p, q = max(_pairs(chain, closed), key=lambda s: geom.dist(*s))
    edge = _link(pts, adj, p, q)[2]
    ring = set(cmds.polySelect(shape, edgeRing=edge, noSelection=True) or [edge])
    cmds.polySplitRing(_names(shape, sorted(ring)), constructionHistory=True,
                       splitType=1, weight=0.5, fixQuads=True)

def _remove_loop(shape, chain, closed):
    """Delete the perpendicular edge loop at the most crowded vertex."""
    pts, adj = _graph(shape)
    links = [_link(pts, adj, p, q) for p, q in _pairs(chain, closed)]
    used = set(l[2] for l in links)
    verts = [l[0] for l in links] + ([] if closed else [links[-1][1]])
    options = []
    for i in range(1, len(chain) if closed else len(chain) - 1):
        across = [e for e in adj[verts[i]].values() if e not in used]
        if len(across) in (1, 2):
            gap = geom.dist(chain[i - 1], chain[i]) + geom.dist(chain[i], chain[(i + 1) % len(chain)])
            options.append((gap, across[0]))
    if not options:
        raise ToolError("No removable cross loop (poles or bare border).")
    edge = min(options)[1]
    loop = set(cmds.polySelect(shape, edgeLoop=edge, noSelection=True) or [edge])
    cmds.polyDelEdge(_names(shape, sorted(loop)), cleanVertices=True)

def resample_loops(count, curved=True):
    """Give every selected loop `count` vertices and space them evenly."""
    jobs = []  # [shape, chain positions, closed, original positions]
    for shape, ids in _edge_selection():
        if cmds.polyInfo(shape, nonManifoldEdges=True) or cmds.polyInfo(shape, nonManifoldVertices=True):
            raise ToolError("Non-manifold geometry. Run Mesh > Cleanup first.")
        fn, (pts, _) = _fn(shape), _graph(shape)
        try:
            chains = geom.order_chains([tuple(fn.getEdgeVertices(e)) for e in ids])
        except ValueError as exc:
            raise ToolError(str(exc))
        for verts, closed in chains:
            if not closed and count < 2:
                raise ToolError("Open chains need at least 2 vertices.")
            if closed and count < 3:
                raise ToolError("Closed loops need at least 3 vertices.")
            chain = [pts[v] for v in verts]
            jobs.append([shape, chain, closed, list(chain)])
    # Topology first: cross loops are shared, so parallel loops stay all-quad.
    for job in jobs:
        for _ in range(500):
            shape, chain, closed = job[:3]
            if len(chain) == count:
                break
            (_add_loop if len(chain) < count else _remove_loop)(shape, chain, closed)
            for other in jobs:
                if other[0] == shape:
                    other[1] = _update(shape, other[1], other[2])
    if any(len(job[1]) != count for job in jobs):
        raise ToolError("These loops cannot all reach %d. Select parallel loops of one grid." % count)
    # Then positions, following each loop's original shape.
    selected = {}
    for shape, chain, closed, original in jobs:
        pts, adj = _graph(shape)
        links = [_link(pts, adj, p, q) for p, q in _pairs(chain, closed)]
        verts = [l[0] for l in links] + ([] if closed else [links[-1][1]])
        path = geom.smooth(original, closed) if curved else original
        for vid, pos in zip(verts, geom.resample(path, count, closed)):
            cmds.xform("%s.vtx[%d]" % (shape, vid), worldSpace=True,
                       translation=[om.MDistance.internalToUI(v) for v in pos])
        selected.setdefault(shape, []).extend(l[2] for l in links)
    cmds.select([n for s, ids in selected.items() for n in _names(s, ids)], replace=True)
    return "%d loop(s) now have %d vertices each." % (len(jobs), count)

def select_parallel():
    """Grow the selected loops to every parallel loop of the same grid."""
    result = []
    for shape, ids in _edge_selection():
        ring = set()
        for e in ids:
            if e not in ring:
                ring.update(cmds.polySelect(shape, edgeRing=e, noSelection=True) or [e])
        loops = set()
        for e in ring:
            if e not in loops:
                loops.update(cmds.polySelect(shape, edgeLoop=e, noSelection=True) or [e])
        result += _names(shape, sorted(loops))
    cmds.select(result, replace=True)
    return "Selected %d edges." % len(result)

def _face_targets():
    """Selected faces (from any component type) or whole meshes."""
    out = []
    for shape, comp in _selection():
        if comp.isNull():
            out.append(shape)
        else:
            mel_list = om.MSelectionList()
            mel_list.add((_fn(shape).dagPath(), comp))
            out += cmds.polyListComponentConversion(mel_list.getSelectionStrings(), toFace=True)
    return out

def triangulate():
    for target in _face_targets():
        cmds.polyTriangulate(target, constructionHistory=True)
    return "Triangulated."

def quadrangulate(angle=30.0):
    for target in _face_targets():
        cmds.polyQuad(target, angle=angle, keepTextureBorders=True, keepHardEdges=True,
                      keepGroupBorders=True, constructionHistory=True)
    return "Quadrangulated (angle %.0f)." % angle
