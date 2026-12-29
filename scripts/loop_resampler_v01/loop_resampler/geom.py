"""Pure-Python curve maths (no Maya imports)."""
import math

def dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))

def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))

def order_chains(links):
    """[(a, b)] -> [(ordered_nodes, is_closed)]; branching raises ValueError."""
    adj = {}
    for a, b in links:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    if any(len(n) > 2 for n in adj.values()):
        raise ValueError("Selection branches. Select loops that do not cross each other.")
    seen, out = set(), []
    for node in sorted(adj, key=lambda n: (len(adj[n]), n)):
        if node in seen:
            continue
        chain = []
        while node is not None:
            chain.append(node)
            seen.add(node)
            node = next((n for n in sorted(adj[node]) if n not in seen), None)
        out.append((chain, len(chain) > 2 and chain[0] in adj[chain[-1]]))
    return out

def smooth(pts, closed, steps=16):
    """Dense Catmull-Rom curve through pts, so new vertices follow the curvature."""
    n, out = len(pts), []
    for i in range(n if closed else n - 1):
        ids = [i - 1, i, i + 1, i + 2]
        ids = [k % n if closed else min(max(k, 0), n - 1) for k in ids]
        p0, p1, p2, p3 = [pts[k] for k in ids]
        for s in range(steps):
            t = s / float(steps)
            out.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                       + (3 * b - a - 3 * c + d) * t ** 3)
                for a, b, c, d in zip(p0, p1, p2, p3)))
    return out if closed else out + [pts[-1]]

def resample(points, count, closed):
    """count points evenly spaced by arc length; start (and open end) preserved."""
    path = list(points) + ([points[0]] if closed else [])
    lengths = [dist(a, b) for a, b in zip(path, path[1:])]
    step = sum(lengths) / float(count if closed else count - 1)
    out, seg, start = [], 0, 0.0
    for i in range(count):
        d = i * step
        while seg < len(lengths) - 1 and start + lengths[seg] < d:
            start += lengths[seg]
            seg += 1
        t = (d - start) / lengths[seg] if lengths[seg] else 0.0
        out.append(lerp(path[seg], path[seg + 1], min(max(t, 0.0), 1.0)))
    return out
