"""The assembly parity check: what the reference writes, and how a port's design compares.

    python plugin/tools/compare_assembly.py reference ASM.SLDASM OUT.json [--link]
    python plugin/tools/compare_assembly.py compare REF.json RUST.json

`reference` converts one assembly with `sw2sc.convert` and prints what it made. It runs the assembly
path only: parts keep their inline solid and no feature tree is rebuilt, which is what makes it take
seconds rather than the 300 s per part a part conversion spends searching. `--link` takes the same
`link_for` route the vault does, so both shapes of the same assembly can be compared.

`compare` reports the differences between two designs of one assembly. Structure comes first: the
component and occurrence sets, their parents and names, the feature ids, the links, the hidden paths
and `next_id`. STEP text is compared by length and by the first character that differs, because the
two implementations round a coordinate's last digit apart now and then. Writes nothing; run it on the
design the plugin produced and the design this script produced from the same folder.

Both modes of one private assembly stay private: this prints, it does not record.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sw2sc import model, solidcraft  # noqa: E402

HERE = None


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def link_for(path):
    """(path of the linked design, hash) for one referenced file, as the plugin answers it: named
    after the file beside the design, hashed over the SolidWorks file. The vault instead names the
    design it wrote and hashes that file; either way the geometry is the converter's to write, from
    the tree of the file being converted (F-049)."""
    name = model.basename(path)
    return name + ".solidcraft", _sha(path)


def reference(argv):
    global HERE
    src = os.path.abspath(argv[0])
    out = argv[1]
    link = "--link" in argv[2:]
    HERE = os.path.dirname(src)
    design, rep = solidcraft.convert(src, HERE, True, link_for if link else None, feature_tree=False)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(design, fh, ensure_ascii=False, indent=1)
    st = rep.stats
    print(f"{'linked' if link else 'embedded'} -> {os.path.basename(out)}")
    print("  stats:", {k: st[k] for k in sorted(st)})
    print("  features:", len(design.get("features", [])), "links:", len(design.get("links", {})),
          "next_id:", design.get("next_id"), "warnings:", len(rep.warnings))
    for w in rep.warnings[:5]:
        print("    -", w)


def _brief(d):
    return {
        "components": len(d.get("components", [])),
        "occurrences": len(d.get("occurrences", [])),
        "features": len(d.get("features", [])),
        "links": len(d.get("links", {})),
        "hidden": len((d.get("visibility") or {}).get("hidden_occurrences", [])),
        "next_id": d.get("next_id"),
        "step_bytes": sum(len(f.get("step", "")) for f in d.get("features", [])),
        "mapped_items": sum(f.get("step", "").count("MAPPED_ITEM(") for f in d.get("features", [])),
    }


def _compare_coll(a, b, coll, problems):
    ai = {x["id"]: x for x in a.get(coll, [])}
    bi = {x["id"]: x for x in b.get(coll, [])}
    if set(ai) != set(bi):
        problems.append(f"{coll} ids: only-first {sorted(set(ai) - set(bi))[:5]} only-second {sorted(set(bi) - set(ai))[:5]}")
    for k in sorted(set(ai) & set(bi)):
        x, y = dict(ai[k]), dict(bi[k])
        if coll == "occurrences":  # the same rotation stored a digit apart is the same placement
            ta, tb = x.pop("transform", None), y.pop("transform", None)
            close = ta == tb or (isinstance(ta, list) and isinstance(tb, list)
                                 and all(abs(p - q) < 1e-6 for ra, rb in zip(ta, tb) for p, q in zip(ra, rb)))
            if not close:
                problems.append(f"occurrence {k}: transform differs")
        if x != y:
            keys = {k2: (str(x.get(k2))[:40], str(y.get(k2))[:40]) for k2 in set(x) | set(y) if x.get(k2) != y.get(k2)}
            problems.append(f"{coll} {k}: {keys}")


def compare(argv):
    with open(argv[0], encoding="utf-8") as fh:
        a = json.load(fh)
    with open(argv[1], encoding="utf-8") as fh:
        b = json.load(fh)
    print("reference:", _brief(a))
    print("compared :", _brief(b))
    problems = [f"{key}: {a.get(key)!r} vs {b.get(key)!r}" for key in ("format", "name", "units") if a.get(key) != b.get(key)]
    for coll in ("components", "occurrences"):
        _compare_coll(a, b, coll, problems)
    fa = {x["id"]: x for x in a.get("features", [])}
    fb = {x["id"]: x for x in b.get("features", [])}
    if set(fa) != set(fb):
        problems.append(f"feature ids: only-first {sorted(set(fa) - set(fb))[:5]} only-second {sorted(set(fb) - set(fa))[:5]}")
    for k in sorted(set(fa) & set(fb)):
        x, y = dict(fa[k]), dict(fb[k])
        sa, sb = x.pop("step", ""), y.pop("step", "")
        if x != y:
            keys = {k2: (str(x.get(k2))[:40], str(y.get(k2))[:40]) for k2 in set(x) | set(y) if x.get(k2) != y.get(k2)}
            problems.append(f"feature {k}: {keys}")
        if sa != sb:
            if len(sa) != len(sb):
                problems.append(f"feature {k}: STEP length {len(sa)} vs {len(sb)}")
            else:
                at = next((i for i in range(len(sa)) if sa[i] != sb[i]), 0)
                problems.append(f"feature {k}: STEP differs at {at}: {sa[max(0, at - 40):at + 40]!r} vs {sb[max(0, at - 40):at + 40]!r}")
    la, lb = a.get("links", {}), b.get("links", {})
    if set(la) != set(lb):
        problems.append(f"link components: only-first {sorted(set(la) - set(lb))[:5]} only-second {sorted(set(lb) - set(la))[:5]}")
    for k in sorted(set(la) & set(lb)):
        if la[k]["path"] != lb[k]["path"] or la[k]["feature"] != lb[k]["feature"] or la[k]["file_sha256"] != lb[k]["file_sha256"]:
            problems.append(f"link {k}: {la[k]} vs {lb[k]}")
    if (a.get("visibility") or {}) != (b.get("visibility") or {}):
        problems.append("visibility differs")
    if (a.get("metadata") or {}).keys() != (b.get("metadata") or {}).keys():
        problems.append(f"design metadata keys: {sorted(set(a.get('metadata') or {}) ^ set(b.get('metadata') or {}))[:6]}")
    else:
        diff = [k for k in a.get("metadata") or {} if (a["metadata"][k] if not isinstance(a["metadata"][k], dict) else sorted(a["metadata"][k]))
                != (b["metadata"][k] if not isinstance(b["metadata"][k], dict) else sorted(b["metadata"][k]))]
        if diff:
            problems.append(f"design metadata values differ under: {diff[:6]}")
    print(f"problems: {len(problems)}")
    for p in problems[:40]:
        print("  -", p)
    return 1 if problems else 0


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("reference", "compare"):
        print(__doc__)
        return 2
    return compare(sys.argv[2:]) if sys.argv[1] == "compare" else reference(sys.argv[2:])


if __name__ == "__main__":
    raise SystemExit(main())
