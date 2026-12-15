"""A fillet's edges in the rebuilt SolidCraft design (F-032).

SolidWorks names a fillet's edges by the faces meeting there (sw2sc.features._edge_refs): a
face swept by a sketch entity of a feature, or a feature's end face (0 start, 1 end).
SolidCraft names an edge the same way (`F5:side:l3|F5:top`, `model.edges`). What the file's
names don't give directly is which of our sketch curves an entity number is (that numbering is
the sketch's own and isn't decoded in every file) and which end face is SolidCraft's start or
top. Both are solved for: an assignment is kept when every edge SolidWorks names is an edge of
the rebuilt body. All assignments that fit are returned; the rebuild check against the part's
own solid picks between them.
"""
from __future__ import annotations

import itertools
import json
import math
import os
import re
import subprocess

MAX_SOLUTIONS = 40    # assignments kept per fillet
BUDGET = 200_000      # matches tried per start before giving it up (no start: the part keeps its solid)
# a face split in pieces carries `#[its neighbours]`; SolidWorks names every piece by its entity too
_FACE = re.compile(r"F(\d+):(?:side:([A-Za-z]+\d+)(?:#\[[^\]]*\])?|(start|top|bottom|end)(?:#\[[^\]]*\])?|blend\((.*)\))$")
_PATTERN_SUFFIX = re.compile(r"(?:@F\d+\.\d+)+$")


def _split(name: str) -> list:
    """An edge name's two faces: split at the `|` outside parentheses."""
    parts, depth, cur = [], 0, ""
    for ch in name:
        if ch == "|" and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        depth += (ch == "(") - (ch == ")")
        cur += ch
    return parts + [cur]


def _faces(name: str):
    """(kind, feature id, which) for each face: a side from a sketch curve, an end face (start
    or top), or a fillet's blend, named by the edge it rounds."""
    out = []
    for part in _split(name or ""):
        # a face of a pattern / mirror copy carries the copy suffix (`@F7.1`): the base face is
        # what SolidWorks' own face references name
        m = _FACE.match(_PATTERN_SUFFIX.sub("", part))
        if not m:
            return None
        fid = int(m.group(1))
        out.append(("side", fid, m.group(2)) if m.group(2) else ("end", fid, m.group(3)) if m.group(3)
                   else ("blend", fid, m.group(4)))
    return tuple(out) if len(out) == 2 else None


def body_faces(design: dict, cli: str, tmp: str) -> list | None:
    """Every face of the design's bodies as `model.faces` gives it (name, plane_normal for a
    flat one, centroid, point)."""
    from .verify import past_deadline
    if past_deadline():
        return None
    src, out, script = (os.path.join(tmp, n) for n in ("pref.solidcraft", "pref.json", "faces.json"))
    with open(src, "w", encoding="utf-8") as fh:
        json.dump(design, fh)
    try:
        ev = json.loads(subprocess.run([cli, "eval", src], capture_output=True, timeout=300).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    names = [b["name"] for b in ev.get("bodies", []) if b.get("name")]
    if not names:
        return None
    with open(script, "w", encoding="utf-8") as fh:
        json.dump({"commands": [{"command": "model.faces", "params": {"body": n}} for n in names]}, fh)
    if os.path.exists(out):
        os.remove(out)
    try:
        subprocess.run([cli, "run", script, "--in", src, "--results", "--json-out", out], capture_output=True, timeout=300)
        with open(out, encoding="utf-8") as fh:
            res = json.load(fh)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return [face for r in (res if isinstance(res, list) else []) for face in r.get("faces", [])]


_LAST_EDGES: dict = {}


def body_edges(design: dict, cli: str, tmp: str, raw: list | None = None,
               full: list | None = None) -> list | None:
    """Every edge of the design's bodies: (faces, mid point, name). `raw` gets every edge as
    (mid point, name), those whose faces aren't read too (a hole's bore, `F4:bore:side:2`).
    `full` gets the host's record of each edge (start, end, mid, name) for the chamfer fills."""
    from .verify import past_deadline
    if past_deadline():
        return None
    src, out, script = (os.path.join(tmp, n) for n in ("pre.solidcraft", "pre.json", "edges.json"))
    with open(src, "w", encoding="utf-8") as fh:
        json.dump(design, fh)
    try:
        ev = json.loads(subprocess.run([cli, "eval", src], capture_output=True, timeout=300).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    names = [b["name"] for b in ev.get("bodies", []) if b.get("name")]
    if not names:
        return None
    with open(script, "w", encoding="utf-8") as fh:
        json.dump({"commands": [{"command": "model.edges", "params": {"body": n}} for n in names]}, fh)
    if os.path.exists(out):
        os.remove(out)
    try:
        subprocess.run([cli, "run", script, "--in", src, "--results", "--json-out", out], capture_output=True, timeout=300)
        with open(out, encoding="utf-8") as fh:
            res = json.load(fh)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    edges = []
    for r in res if isinstance(res, list) else []:
        for e in r.get("edges", []):
            if e.get("mid") is None:
                continue
            if raw is not None:
                raw.append((e["mid"], e.get("name")))
            if full is not None:
                full.append({"name": e.get("name"), "mid": e["mid"],
                             "start": e.get("start"), "end": e.get("end")})
            fc = _faces(e.get("name"))
            if fc:
                edges.append((fc, e["mid"], e["name"]))
    return edges


def solve(sw_edges: list, sc_edges: list, design_id: dict, sketch_curves: dict, known: list | None = None,
          blends: dict | None = None, ends: list | None = None, all_edges: list | None = None) -> list:
    """Assignments of SolidWorks faces to SolidCraft's that make every edge in `sw_edges` an
    edge of `sc_edges`; each solution is the list of SolidCraft edges (mid point, name), in the
    order SolidWorks lists them, with every assignment that reaches it (the same edges can be
    reached with two entities swapped, and a later fillet may tell them apart). `design_id`:
    SolidWorks feature id -> design feature id; `sketch_curves`: design feature id -> the curve
    ids its faces can come from; `blends`: design id of an earlier fillet -> its edges' names
    (its faces are the rounds of those edges); `known`: the assignments earlier fillets left
    open (an entity number means the same curve in every fillet).

    A constraint search: the edge with the fewest consistent matches goes next, and a branch
    stops as soon as some edge has none. `ends`: for each edge the two faces at its ends; each
    borders a face of the edge, so their SolidCraft faces must share an edge too (`all_edges`:
    every edge of the body, smooth ones included)."""
    blends = blends or {}
    solutions = []
    plain = lambda f: f if f[0] != "side" else ("side", f[1], f[2])  # noqa: E731
    touching = {frozenset(map(plain, fc)) for fc, _m, _n in (all_edges or sc_edges)}
    # (face ref, face ref) pairs that must touch: an edge's end faces border its faces
    borders: dict = {}
    for (a, b), e2 in zip(sw_edges, ends or []):
        for x in e2:
            for y in (a, b):
                if x != y and x[0] == y[0] == "side":
                    borders.setdefault(x, set()).add(y)
                    borders.setdefault(y, set()).add(x)
    # a curve whose face comes in pieces (SolidCraft's `#[...]` names) can be several SolidWorks
    # entities: SolidWorks drew collinear lines where the sketch as read has one
    pieces: dict = {}
    for _fc, _m, name in (all_edges or sc_edges):
        for m in re.finditer(r"F(\d+):side:([A-Za-z]+\d+)(#\[[^\]]*\])", name):
            pieces.setdefault((int(m.group(1)), m.group(2)), set()).add(m.group(3))
    split = {k: len(v) for k, v in pieces.items()}   # a curve in n pieces hosts up to n entities

    def fits(ref, face, amap):
        """The bindings `ref -> face` adds to `amap`, or None if it can't."""
        kind, fid, v = ref
        d = design_id.get(fid)
        if d is None or face[1] != d:
            return None
        if ref in amap:
            return {} if amap[ref] == face else None
        if kind == "side":
            want = "blend" if d in blends else "side"
            pool = blends[d] if d in blends else sketch_curves.get(d, [])
            if face[0] != want or face[2] not in pool:
                return None
            for nb in borders.get(ref, ()):
                if nb in amap and amap[nb] != face and frozenset((face, amap[nb])) not in touching:
                    return None   # SolidWorks says these faces meet; these SolidCraft faces don't
            sharers = [r2 for r2, val in amap.items() if r2 != ref and r2[0] == "side" and r2[1] == fid and val == face]
            # a curve in n pieces can be n entities; and SolidWorks may have drawn as two collinear
            # lines what the sketch as read has as one: an entity next to the one holding the
            # curve (their faces meet, SolidWorks says) may share it
            if len(sharers) >= split.get((face[1], face[2]), 1) and not all(x in borders.get(ref, ()) for x in sharers):
                return None   # other entities have that curve already
            return {ref: face}
        if face[0] != "end":
            return None
        other = amap.get(("end", fid, 1 - v))
        if other is not None and other[2] == face[2]:
            return None       # start and end are two faces
        return {ref: face}

    def kinds_fit(ref, face):
        d = design_id.get(ref[1])
        if d is None or face[1] != d:
            return False
        if ref[0] == "end":
            return face[0] == "end"
        return face[0] == ("blend" if d in blends else "side")

    # each SolidWorks edge's possible SolidCraft edges, by kind and feature alone
    # (an edge SolidWorks gives as one face twice, a cylinder's rim: any edge of that face)
    pool = [[e for e in sc_edges if (kinds_fit(a, e[0][0]) and kinds_fit(b, e[0][1])) or
             (kinds_fit(a, e[0][1]) and kinds_fit(b, e[0][0])) or
             (a == b and (kinds_fit(a, e[0][0]) or kinds_fit(a, e[0][1])))] for a, b in sw_edges]
    work = [0]

    def matches(i, amap, used):
        a, b = sw_edges[i]
        out = []
        for fc, mid, name in pool[i]:
            work[0] += 1
            for f1, f2 in ((fc[0], fc[1]), (fc[1], fc[0])):
                b1 = fits(a, f1, amap)
                if b1 is None:
                    continue
                if a == b:
                    # SolidWorks gives one face for it (a cylinder's rim between its end and its
                    # side): an edge of that face, the other face left open
                    b2 = {}
                else:
                    b2 = fits(b, f2, {**amap, **b1})
                    if b2 is None:
                        continue
                if name in used:
                    # an edge already taken: only by an entity sharing its curve with a neighbour
                    # (two collinear SolidWorks faces, one SolidCraft face, one edge along both)
                    shared = any(r[0] == "side" and any(r2 != r and amap.get(r2) == fb_ for r2 in amap)
                                 for r, fb_ in ((a, f1), (b, f2)))
                    if not shared:
                        continue
                out.append(((mid, name), {**b1, **b2}))
        # faces no other entity has first: sharing a split curve is the exception
        out.sort(key=lambda o: sum(1 for r, fc in o[1].items() if fc in amap.values()))
        return out

    def walk(left, amap, used, picked):
        if len(solutions) >= MAX_SOLUTIONS or work[0] > BUDGET:
            return
        if not left:
            solutions.append(([picked[i] for i in range(len(sw_edges))], amap))
            return
        best = None
        for i in left:
            opts = matches(i, amap, used)
            if not opts:
                return            # this branch can't name that edge
            if best is None or len(opts) < len(best[1]):
                best = (i, opts)
        i, opts = best
        rest = [j for j in left if j != i]
        for e, binds in opts:
            walk(rest, {**amap, **binds}, used | {e[1]}, {**picked, i: e})

    # restarts: each way of placing the most constrained edge is searched on its own budget,
    # so a wrong start that runs long can't starve the right one
    every_edge = list(range(len(sw_edges)))
    for k in known or [{}]:
        firsts = [(i, matches(i, dict(k), frozenset())) for i in every_edge]
        if any(not o for _i, o in firsts):
            continue
        i0, opts = min(firsts, key=lambda x: len(x[1]))
        for e, binds in opts:
            work[0] = 0
            walk([j for j in every_edge if j != i0], {**k, **binds}, frozenset({e[1]}), {i0: e})
            if len(solutions) >= MAX_SOLUTIONS:
                break
    # the same edges reached by different assignments are one answer, keeping the assignments
    groups: dict = {}
    for s, amap in solutions:
        key = frozenset(n for _m, n in s)
        if key not in groups:
            groups[key] = (s, [])
        if amap not in groups[key][1]:
            groups[key][1].append(amap)
    return list(groups.values())


def candidates(prefix: dict, fillet, feats: list, cli: str, tmp: str, known: list | None = None) -> list:
    """The edge sets the fillet `fillet` could round in the design `prefix` (everything before
    it), each with the assignments of SolidWorks faces that reach it. Smooth edges (an arc running on
    from a line) are no fillet's: they are left out."""
    raw: list = []
    full: list = []
    sc = body_edges(prefix, cli, tmp, raw, full)
    _LAST_EDGES.clear()
    _LAST_EDGES.update(key=json.dumps(prefix, sort_keys=True), edges=full)
    if not sc:
        return []
    every = sc
    smooth = _smooth_pairs(prefix)
    sc = [e for e in sc if not (all(x[0] == "side" for x in e[0]) and
                                (e[0][0][1], frozenset((e[0][0][2], e[0][1][2]))) in smooth)]
    by_name = {f["name"]: f for f in prefix["features"]}
    design_id = {f.fid: by_name[f.name]["id"] for f in feats if f.name in by_name}
    sketches = {f["id"]: f for f in prefix["features"] if f.get("type") == "sketch"}
    curves = {}
    for f in prefix["features"]:
        sk = sketches.get(f.get("sketch")) if isinstance(f.get("sketch"), int) else None
        if sk:
            curves[f["id"]] = [c["id"] for c in sk["sketch"]["curves"] if not c.get("construction")]
    blends = {f["id"]: f["edge_names"] for f in prefix["features"] if f.get("type") == "fillet"}
    # side faces whose maker's record gives the sketch curve directly (see sketchread._side_curves):
    # bind them so the search does not have to guess between look-alike profile curves
    decoded = {f.fid: (design_id[f.fid], f.side_curves) for f in feats
               if getattr(f, "side_curves", None) and f.fid in design_id}
    fixed = {}
    for a, b in fillet.edges:
        for ref in (a, b):
            if ref[0] == "side" and ref[1] in decoded:
                d, sc_of = decoded[ref[1]]
                curve = sc_of.get(ref[2])
                if curve:
                    fixed[ref] = ("side", d, curve)
    known_in = known
    if fixed:
        base = known or [{}]
        known_in = [{**k, **fixed} for k in base]
    out = solve(fillet.edges, sc, design_id, curves, known_in, blends, fillet.edge_ends, every)
    if not out and fillet.edges:
        # A referenced side face can be merged into an earlier feature's face in the rebuild
        # (SolidWorks keeps them apart, SolidCraft unites coplanar ones), so its name is gone.
        # Find the edge geometrically: the face that is present (usually the feature's end face)
        # with any side face, then try the combinations.
        has = set()
        for fc, _m, _n in sc:
            for face in fc:
                has.add((face[0], face[1]))
        # an edge whose referenced feature has no face in the body built so far (a feature
        # that cuts nothing, 模柄's 凸台-拉伸2) cannot be picked: leave it out and solve the rest
        edges_use = fillet.edges
        keep = [i for i, (a, b) in enumerate(fillet.edges)
                if all(design_id.get(r[1]) is None or (r[0], design_id[r[1]]) in has for r in (a, b))]
        if keep and len(keep) < len(edges_use):
            edges_use = [edges_use[i] for i in keep]
            ends_use = [fillet.edge_ends[i] for i in keep] if len(fillet.edge_ends) == len(fillet.edges) else []
            out = solve(edges_use, sc, design_id, curves, known, blends, ends_use, every)
        pools = []
        for a, b in ([] if out else edges_use):
            def match(ref, face):
                d = design_id.get(ref[1])
                return d is not None and face[1] == d and face[0] == ref[0]
            def known(ref):
                d = design_id.get(ref[1])
                return d is not None and (ref[0], d) in has
            got = []
            for fc, mid, name in sc:
                for f1, f2 in ((fc[0], fc[1]), (fc[1], fc[0])):
                    ok1 = match(a, f1) if known(a) else (not known(a) and a[0] == "side" and f1[0] == "side")
                    ok2 = match(b, f2) if known(b) else (not known(b) and b[0] == "side" and f2[0] == "side")
                    if ok1 and ok2 and (a[0] != "side" or f1[0] == "side") and (b[0] != "side" or f2[0] == "side"):
                        got.append((mid, name))
            if not got:
                pools = []
                break
            pools.append(got)
        if pools:
            def combine(i, chosen, seen_names):
                if i == len(pools):
                    out.append((list(chosen), []))
                    return
                for mid, name in pools[i]:
                    if name in seen_names:
                        continue
                    chosen.append((mid, name))
                    seen_names.add(name)
                    combine(i + 1, chosen, seen_names)
                    seen_names.discard(name)
                    chosen.pop()
                    if len(out) >= MAX_SOLUTIONS:
                        return
            combine(0, [], set())
    def off_axis(m, p, d):
        w = [m[k] - p[k] for k in range(3)]
        t = sum(w[k] * d[k] for k in range(3))
        return math.sqrt(max(0.0, sum(w[k] * w[k] for k in range(3)) - t * t))
    # the edges its own faces in the part's solid round (each face a cylinder whose axis runs along
    # its edge, 1 to 3 radii from it): the nearest edge to each axis, tried first
    axes = getattr(fillet, "round_axes", None) or []
    if axes:
        got = []
        for p, d, r in axes:
            # (ties, a hole's two rims both a radius off: the one nearer the face's point along the axis)
            along = lambda m, p=p, d=d: abs(sum((m[k] - p[k]) * d[k] for k in range(3)))  # noqa: E731
            # a chamfer's cone: the edge it bevels lies at the cone's own radius (a hole's rim), not
            # the nearest edge (the hole's drill-point edge can be a hair nearer)
            cham = fillet.kind == "chamfer"
            score = (lambda o, r=r: abs(o - r)) if cham else (lambda o: o)  # noqa: E731
            # (a seam, one face meeting itself, is no edge to round)
            near = sorted(((off_axis(mid, p, d), mid, name) for mid, name in raw if len(_split(name or "")) == 2),
                          key=lambda x: (round(score(x[0]), 3), along(x[1])))
            near = [x for x in near if (abs(x[0] - r) <= 0.01 if cham else r * 0.999 <= x[0] <= 3 * r)]
            if not near:
                got = []
                break
            if (near[0][1], near[0][2]) not in got:
                got.append((near[0][1], near[0][2]))
        if got:
            out = [(got, [])] + [o for o in out if sorted(n for _m, n in o[0]) != sorted(n for _m, n in got)]
            return out
    # the edges on the lines the face tags give (the sharp edges it rounds), tried first
    lines = getattr(fillet, "edge_lines", None) or []
    if lines and all(ln is not None for ln in lines):
        got = []
        for (p, d) in lines:
            for _fc, mid, name in every:
                w = [mid[k] - p[k] for k in range(3)]
                t = sum(w[k] * d[k] for k in range(3))
                off = math.sqrt(max(0.0, sum(w[k] * w[k] for k in range(3)) - t * t))
                if off <= 1e-3 and (mid, name) not in got:
                    got.append((mid, name))
        if got and all(any(math.sqrt(max(0.0, sum((m[k] - p[k]) ** 2 for k in range(3)) - sum((m[k] - p[k]) * d[k] for k in range(3)) ** 2)) <= 1e-3
                               for m, _n in got) for p, d in lines):
            tagged = (got, [])
            out = [tagged] + [o for o in out if sorted(n for _m, n in o[0]) != sorted(n for _m, n in got)]
    return out


def _vsub(a, b):
    return [a[k] - b[k] for k in range(3)]


def _vdot(a, b):
    return sum(a[k] * b[k] for k in range(3))


def _vcross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _vunit(a):
    n = math.sqrt(_vdot(a, a))
    return [a[k] / n for k in range(3)] if n > 1e-12 else None


def chamfer_fills(prefix: dict, fillet, edges: list, flip: bool, cli: str, tmp: str,
                  faces: list | None = None) -> dict | None:
    """The extruded fills an added-material (concave-edge) chamfer makes, for one candidate edge
    set. SolidWorks chamfers a concave edge by adding the wedge between the two faces and the
    bevel plane; SolidCraft's chamfer only cuts, so that wedge is written as a boss triangle
    extruded along the edge (`fillchamfer:<name>` read by design.design). None when an edge is
    not concave, its faces are not flat, or its bevel does not fit."""
    if fillet.kind != "chamfer":
        return None
    d1 = fillet.radius_mm
    if fillet.chamfer_mm2 is not None:
        d2 = fillet.chamfer_mm2
    elif fillet.chamfer_deg is not None:
        d2 = d1 * math.tan(math.radians(fillet.chamfer_deg))
    else:
        d2 = d1
    if not d1 or not d2 or d1 <= 0 or d2 <= 0:
        return None
    key = json.dumps(prefix, sort_keys=True)
    full = _LAST_EDGES.get("edges") if _LAST_EDGES.get("key") == key else None
    if full is None:
        full = []
        if body_edges(prefix, cli, tmp, None, full) is None:
            return None
    if faces is None:
        faces = body_faces(prefix, cli, tmp) or []
    by_name: dict = {}
    for face in faces:
        by_name.setdefault(face.get("name"), []).append(face)
    groups: dict = {}
    seen: set = set()
    for mid, name in edges:
        parts = _split(name)
        if len(parts) != 2 or (name, tuple(round(c, 6) for c in mid)) in seen:
            continue
        seen.add((name, tuple(round(c, 6) for c in mid)))
        fa = next((f for f in by_name.get(parts[0], []) if f.get("plane_normal")), None)
        fb = next((f for f in by_name.get(parts[1], []) if f.get("plane_normal")), None)
        if fa is None or fb is None:
            return None
        rec = None
        for r in full:
            if r.get("name") != name or r.get("start") is None or r.get("end") is None:
                continue
            if rec is None or sum((r["mid"][k] - mid[k]) ** 2 for k in range(3)) < \
                    sum((rec["mid"][k] - mid[k]) ** 2 for k in range(3)):
                rec = r
        if rec is None:
            return None
        e = _vunit(_vsub(rec["end"], rec["start"]))
        if e is None:
            return None
        # one direction along the edge for every triangle in the sketch
        big = max(range(3), key=lambda k: abs(e[k]))
        if e[big] < 0:
            e = [-x for x in e]
        nA = _vunit(fa["plane_normal"])
        nB = _vunit(fb["plane_normal"])
        if nA is None or nB is None:
            return None
        vA = _vunit(_vcross(nA, e))
        vB = _vunit(_vcross(nB, e))
        if vA is None or vB is None:
            return None
        if _vdot(vA, _vsub(fa["centroid"], mid)) < 0:
            vA = [-x for x in vA]
        if _vdot(vB, _vsub(fb["centroid"], mid)) < 0:
            vB = [-x for x in vB]
        # a concave edge: each face's inward direction goes along the other's outward normal
        if _vdot(vA, nB) <= 1e-6 or _vdot(vB, nA) <= 1e-6:
            return None
        dA, dB = (d2, d1) if flip else (d1, d2)
        pA = [mid[k] + dA * vA[k] for k in range(3)]
        pB = [mid[k] + dB * vB[k] for k in range(3)]
        ts = []
        for r in full:
            if r.get("start") is None or r.get("end") is None:
                continue
            rp = _split(r.get("name") or "")
            if parts[0] in rp or parts[1] in rp:
                ts.append(_vdot(r["start"], e))
                ts.append(_vdot(r["end"], e))
        if not ts:
            return None
        tmin, tmax = min(ts), max(ts)
        if tmax - tmin <= 1e-9:
            return None
        axis = (1.0, 0.0, 0.0) if abs(e[0]) < 0.9 else (0.0, 1.0, 0.0)
        x = _vunit(_vsub(axis, [e[k] * _vdot(axis, e) for k in range(3)]))
        if x is None:
            return None
        y = _vcross(e, x)
        origin = [tmin * e[k] for k in range(3)]
        tri = [[_vdot(_vsub(p, origin), x), _vdot(_vsub(p, origin), y)] for p in (mid, pA, pB)]
        area2 = (tri[1][0] - tri[0][0]) * (tri[2][1] - tri[0][1]) - \
                (tri[2][0] - tri[0][0]) * (tri[1][1] - tri[0][1])
        if abs(area2) <= 1e-9:
            return None
        if area2 < 0:
            tri = [tri[0], tri[2], tri[1]]
        gk = (tuple(round(c, 9) for c in e), round(tmin, 9), round(tmax, 9))
        if gk not in groups:
            groups[gk] = {"triangles": [], "origin": origin, "x_dir": x, "y_dir": y,
                          "distance": tmax - tmin}
        groups[gk]["triangles"].append(tri)
    if not groups:
        return None
    return {"groups": list(groups.values())}


def chamfer_variants(edges: list, faces: list) -> list | None:
    """The edge groups a one-sided chamfer can be cut in: SolidCraft picks the distance's
    reference face per edge by the face normal, so edges whose side faces point different ways
    need their own `flip`. Group the edges by the sign of the side face's model Z normal and
    return every flip assignment (a list of [(edges, flip), ...]), preferred ones first."""
    by_name: dict = {}
    for face in faces or []:
        if face.get("name"):
            by_name.setdefault(face["name"], face)
    groups = {"pos": [], "neg": [], "zero": []}
    for mid, name in edges:
        parts = _split(name)
        fc = _faces(name)
        if len(parts) != 2 or not fc:
            return None
        if fc[0][0] == "side":
            side = parts[0]
        elif fc[1][0] == "side":
            side = parts[1]
        else:
            return None
        face = by_name.get(side)
        if not face or not face.get("plane_normal"):
            return None
        nz = face["plane_normal"][2]
        key = "pos" if nz > 1e-6 else "neg" if nz < -1e-6 else "zero"
        groups[key].append((mid, name))
    present = [k for k in ("pos", "neg", "zero") if groups[k]]
    if not present:
        return None
    pref = {"pos": [False, True], "neg": [True, False], "zero": [True, False]}
    return [[(groups[k], flip) for k, flip in zip(present, combo)]
            for combo in itertools.product(*(pref[k] for k in present))]


def _smooth_pairs(design: dict) -> set:
    """(extrude id, {curve, curve}) for curves of its sketch that meet tangentially."""
    out = set()
    sketches = {f["id"]: f["sketch"] for f in design["features"] if f.get("type") == "sketch"}
    for f in design["features"]:
        sk = sketches.get(f.get("sketch")) if isinstance(f.get("sketch"), int) else None
        if not sk:
            continue
        pts = [p["pos"] for p in sk["points"]]
        ends = {}
        for c in sk["curves"]:
            if c.get("construction") or c["type"] not in ("line", "arc"):
                continue
            for k in ("a", "b"):
                p = pts[c[k]]
                if c["type"] == "line":
                    q = pts[c["b" if k == "a" else "a"]]
                    t = (q[0] - p[0], q[1] - p[1])
                else:
                    o = pts[c["c"]]
                    t = (-(p[1] - o[1]), p[0] - o[0])
                ends.setdefault((round(p[0], 6), round(p[1], 6)), []).append((c["id"], t))
        for here in ends.values():
            for i, (c1, t1) in enumerate(here):
                for c2, t2 in here[i + 1:]:
                    n = (t1[0] ** 2 + t1[1] ** 2) ** 0.5 * (t2[0] ** 2 + t2[1] ** 2) ** 0.5
                    if n and abs(t1[0] * t2[1] - t1[1] * t2[0]) <= 1e-6 * n:
                        out.add((f["id"], frozenset((c1, c2))))
    return out
