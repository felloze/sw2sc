"""Minimal R2 proof: ck-part features -> SolidCraft design features.

    python tools/ckpart_to_solidcraft.py <part.sldprt> <part.ckpart> <out.solidcraft>

This is intentionally narrow: sketch (lines/circles, common constraints), extrude and offset
planes. It is enough to prove that cadkit's editable history can drive SolidCraft without STEP.
Unsupported features are reported, not silently dropped.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sw2sc import solidcraft


def _std_plane(name: str):
    name = (name or "").lower()
    if name in ("front", "front plane"):
        return [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
    if name in ("top", "top plane"):
        return [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]
    if name in ("right", "right plane"):
        return [0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
    raise ValueError(f"unknown standard plane {name!r}")


def _plane(feature, planes):
    p = feature.get("plane") or {}
    kind = p.get("kind")
    if kind == "std":
        origin, x, y = _std_plane(p.get("id"))
        return {"type": "custom", "plane": {"origin": origin, "x_dir": x, "y_dir": y}}
    if kind == "feature":
        base = planes.get(p.get("id"))
        if base is None:
            raise ValueError(f"plane feature {p.get('id')} not mapped yet")
        return {"type": "custom", "plane": base}
    raise ValueError(f"unsupported plane {p!r}")


def _loops(curves: list[dict]) -> list[list[str]]:
    """One closed loop per connected component; enough for the cube-hole proof."""
    open_curves = [c for c in curves if not c.get("construction")]
    circles = [c for c in open_curves if c["type"] == "circle"]
    lines = [c for c in open_curves if c["type"] == "line"]
    out = [[c["id"]] for c in circles]
    unused = list(lines)
    while unused:
        first = unused.pop(0)
        loop = [first["id"]]
        at = first["b"]
        while unused:
            nxt = next((c for c in unused if c["a"] == at or c["b"] == at), None)
            if nxt is None:
                break
            unused.remove(nxt)
            loop.append(nxt["id"])
            at = nxt["b"] if nxt["a"] == at else nxt["a"]
            if at == first["a"]:
                break
        out.append(loop)
    return out


def convert(part_path: str, ckpart_path: str) -> dict:
    ck = json.load(open(ckpart_path, encoding="utf-8"))
    design, _rep = solidcraft.convert(part_path, feature_tree=False)
    design["features"] = []
    next_id = 4
    ids: dict[str, int] = {}
    planes: dict[str, dict] = {}
    sketch_loops: dict[str, list[list[str]]] = {}
    for f in ck.get("features", []):
        kind = f.get("type")
        if kind == "sketch":
            pts = []
            point_index = {}
            for p in f.get("points", []):
                pid = p["id"]
                out_id = "origin" if pid == "O" else f"p{len(pts)}"
                point_index[pid] = len(pts)
                pts.append({"id": out_id, "pos": [float(p["x"]), float(p["y"])], "fixed": bool(p.get("fixed"))})
            curves = []
            curve_index = {}
            for e in f.get("entities", []):
                eid = e["id"]
                curve_index[eid] = len(curves)
                if e["type"] == "line":
                    curves.append({"id": f"l{len(curves) + 1}", "type": "line",
                                   "a": point_index[e["p1"]], "b": point_index[e["p2"]],
                                   "construction": bool(e.get("construction"))})
                elif e["type"] == "circle":
                    curves.append({"id": f"c{len(curves) + 1}", "type": "circle",
                                   "c": point_index[e["c"]], "r": float(e["r"]),
                                   "construction": bool(e.get("construction"))})
                else:
                    raise ValueError(f"unsupported sketch entity {e['type']}")
            constraints = []
            for k in f.get("constraints", []):
                refs = k.get("refs") or []
                if k["type"] in ("vertical", "horizontal"):
                    constraints.append({"id": k["id"], "type": k["type"], "l": curve_index[refs[0]]})
                elif k["type"] == "equal":
                    constraints.append({"id": k["id"], "type": "equal",
                                        "a": curve_index[refs[0]], "b": curve_index[refs[1]]})
                elif k["type"] == "coincident":
                    constraints.append({"id": k["id"], "type": "coincident",
                                        "p": point_index[refs[0]], "q": point_index[refs[1]]})
                else:
                    raise ValueError(f"unsupported constraint {k['type']}")
            sketch_loops[f["id"]] = _loops(curves)
            fid = next_id
            next_id += 1
            ids[f["id"]] = fid
            design["features"].append({"id": fid, "name": f["id"], "type": "sketch", "suppressed": False,
                                       "plane": _plane(f, planes), "component": 1,
                                       "sketch": {"points": pts, "curves": curves, "constraints": constraints,
                                                  "counters": {"a": 0, "c": sum(c["type"] == "circle" for c in curves),
                                                               "k": len(constraints), "l": sum(c["type"] == "line" for c in curves)}}})
        elif kind == "extrude":
            fid = next_id
            next_id += 1
            ids[f["id"]] = fid
            op = "cut" if f.get("op") == "cut" else "new_body"
            # cadkit's through-cut starts at the sketch plane and goes into the material; the
            # proof's cut sketch is on the top face, so the SolidCraft direction is negative.
            extent = {"direction": "negative" if op == "cut" else "positive"}
            if f.get("end") == "through":
                extent.update({"convention": "total_distance", "distance": "0", "through_all": True})
            else:
                extent.update({"convention": "total_distance", "distance": str(f.get("depth", 0))})
            design["features"].append({"id": fid, "name": f["id"], "type": "extrude", "suppressed": False,
                                       "component": 1, "sketch": ids[f["sketch"]], "operation": op,
                                       "profiles": {"type": "curves", "loops": sketch_loops.get(f["sketch"], [])},
                                       "extent": extent, "body_names": [f["id"]] if op == "new_body" else []})
        elif kind == "plane":
            origin, x, y = _std_plane((f.get("base") or {}).get("id"))
            base = {"origin": origin, "x_dir": x, "y_dir": y}
            off = float(f.get("offset", 0))
            normal = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
            mapped = [base["origin"][i] + normal[i] * off for i in range(3)]
            planes[f["id"]] = {"origin": mapped, "x_dir": x, "y_dir": y}
            fid = next_id
            next_id += 1
            ids[f["id"]] = fid
            design["features"].append({"id": fid, "name": f["id"], "type": "construction_plane", "suppressed": False,
                                       "component": 1,
                                       "plane": {"type": "offset",
                                                 "base": {"type": "custom", "plane": base},
                                                 "distance": str(off)}})
        else:
            raise ValueError(f"unsupported ck-part feature {kind}")
    design["next_id"] = next_id
    return design


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        raise SystemExit(2)
    out = convert(sys.argv[1], sys.argv[2])
    with open(sys.argv[3], "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print(f"wrote {sys.argv[3]}")
