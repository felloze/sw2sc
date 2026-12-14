"""Check that a vault import's links resolve where SolidCraft looks for them.

    python plugin/tools/check_vault_links.py <source folder> [--cli PATH] [--compare] [--keep]

The import runs without a feature-tree rebuild (the same mock the vault tests use), so every part
keeps its imported solid and a whole folder takes seconds instead of minutes. The script writes
one design per part and subassembly, then checks that each assembly link

* names a file that exists beside the imported design, and
* carries that file's SHA-256,

and asks solidcraft-cli to evaluate each assembly design. A link that SolidCraft cannot follow is
reported as an eval error rather than assumed away: the importer hands over one design, so the
linked designs have to be written by `vault import` and saved with it. --compare imports the same
tree again with linking off and pairs every body by volume and centre of mass, which is how F-049
(with a subassembly's own file used for its placements) showed up as millimetres off.

Read only on `source`; the vault is temporary unless --keep is given. Private geometry is printed
only as counts, never written into the repository.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from sw2sc import solidcraft, vault, verify  # noqa: E402


def _eval(cli: str, design: str) -> tuple[dict | None, str]:
    try:
        r = subprocess.run([cli, "eval", design], capture_output=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    try:
        out = json.loads(r.stdout.decode("utf-8", "replace"))
    except ValueError:
        out = None
    err = r.stderr.decode("utf-8", "replace").strip()
    return out, (f"exit {r.returncode}: {err}" if r.returncode and err else err)


def _bodies(out: dict | None) -> list[dict]:
    if not out:
        return []
    return [{"name": b.get("name"), "volume": b.get("volume_mm3"), "com": b.get("center_of_mass")}
            for b in out.get("bodies", []) if b.get("bbox")]


def _body_offsets(linked: list[dict], embedded: list[dict]) -> tuple[float, list[dict]]:
    """Worst centre-of-mass offset in mm after pairing bodies by volume, plus the embedded bodies
    with no linked counterpart. A hidden placement is left out of a linked STEP by design, so the
    caller checks those bodies against the design's hidden paths before calling one lost."""
    left = list(embedded)
    worst = 0.0
    for b in linked:
        v = b.get("volume") or 0
        candidates = [c for c in left if c.get("volume") is not None
                      and abs(v - c["volume"]) <= 1e-3 * max(abs(v), abs(c["volume"]), 1.0)]
        # Identical parts repeat: pair by position among the bodies with the same volume, not by
        # whichever one the list happens to offer first (which made good designs look metres off).
        a = b.get("com")
        match = min(candidates, key=lambda c: math.dist(a, c["com"]) if a and c.get("com") else 0.0,
                    default=None)
        if match is None:
            continue
        left.remove(match)
        c = match.get("com")
        if a and c:
            worst = max(worst, math.dist(a, c))
    return worst, left


def _hidden_components(design: dict) -> set:
    """Every component at or below a hidden placement, where the embedded design still writes its
    body but a linked STEP leaves it out."""
    occs = {o["id"]: o for o in design.get("occurrences", [])}
    children: dict[int, set] = {}
    for o in occs.values():
        children.setdefault(o["parent"], set()).add(o["component"])
    seen = set()
    queue = [occs[p[-1]]["component"] for p in (design.get("visibility") or {}).get("hidden_occurrences", [])
             if p and p[-1] in occs]
    while queue:
        c = queue.pop()
        if c in seen:
            continue
        seen.add(c)
        queue.extend(children.get(c, set()) - seen)
    return seen


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--cli", default=verify.find_cli())
    ap.add_argument("--compare", action="store_true", help="also import with linking off and compare bodies")
    ap.add_argument("--verbose", action="store_true", help="print each body's volume and centre when they differ")
    ap.add_argument("--keep", action="store_true", help="keep the temporary vault (printed at the end)")
    a = ap.parse_args()
    source = os.path.abspath(a.source)
    if not os.path.isdir(source):
        ap.error(f"not a folder: {source}")
    if not a.cli or not os.path.isfile(a.cli):
        ap.error("solidcraft-cli not found; pass --cli PATH")

    tmp = tempfile.mkdtemp(prefix="sw2sc-linkcheck-")
    vault_dir = os.path.join(tmp, "vault")
    print("source:", source)
    print("cli:", verify.fmt_version(verify.cli_version(a.cli)), a.cli)
    with mock.patch("sw2sc.verify.find_cli", return_value=None):
        res = vault.import_tree(source, vault_dir, log=lambda *_: None, use_git=False)
    print(f"import: {res.converted} designs, {res.unchanged} unchanged, {len(res.failed)} failed")
    for rel, why in res.failed:
        print("  FAILED", rel, why)
    index = vault._load_index(vault_dir)["items"]
    problems = list(res.failed)
    assemblies = [k for k, it in index.items() if it.get("type") == "assembly" and "failed" not in it]
    evals: dict[str, dict | None] = {}
    for drel in sorted(assemblies):
        with open(os.path.join(vault_dir, drel), encoding="utf-8") as fh:
            design = json.load(fh)
        links = design.get("links") or {}
        for cid, link in sorted(links.items(), key=lambda kv: int(kv[0])):
            target = os.path.normpath(os.path.join(os.path.dirname(os.path.join(vault_dir, drel)), link["path"]))
            if not os.path.isfile(target):
                problems.append(f"{drel}: link {cid} -> {link['path']} is missing at {target}")
            elif vault.sha256_file(target) != link.get("file_sha256"):
                problems.append(f"{drel}: link {cid} -> {link['path']} has the wrong SHA-256")
        out, note = _eval(a.cli, os.path.join(vault_dir, drel))
        evals[drel] = out
        errors = [s.get("error") for s in (out or {}).get("timeline", []) if s.get("error")]
        bodies = _bodies(out)
        print(f"eval {drel}: {len(links)} links, {len(bodies)} bodies, "
              f"volume {(out or {}).get('total', {}).get('volume_mm3')}, "
              f"{len(errors)} feature errors")
        for e in errors[:3]:
            problems.append(f"{drel}: feature error: {str(e)[:200]}")
        if out is None:
            problems.append(f"{drel}: eval failed: {note[:300]}")
        elif note:
            print("  stderr:", note[:300])
    if a.compare:
        other = os.path.join(tmp, "embedded")
        with mock.patch("sw2sc.verify.find_cli", return_value=None):
            plain = vault.import_tree(source, other, log=lambda *_: None, use_git=False,
                                      link_subassemblies=False, copy_other=False)
        problems += [f"embedded import failed: {rel}: {why}" for rel, why in plain.failed]
        for drel in sorted(assemblies):
            out, note = _eval(a.cli, os.path.join(other, drel))
            if out is None:
                problems.append(f"embedded eval of {drel} failed: {note[:300]}")
                continue
            linked_bodies, plain_bodies = _bodies(evals.get(drel)), _bodies(out)
            worst, leftovers = _body_offsets(linked_bodies, plain_bodies)
            with open(os.path.join(other, drel), encoding="utf-8") as fh:
                plain_design = json.load(fh)
            hidden = _hidden_components(plain_design)
            missing = []
            for body in leftovers:
                name = body.get("name") or ""
                cid = next((f.get("component") for f in plain_design.get("features", [])
                            if f.get("name") and (name.startswith(f["name"]) or f["name"].startswith(name))
                            and f.get("component") is not None), None)
                if cid not in hidden:
                    missing.append(name or f"volume {body.get('volume')}")
            print(f"compare {drel}: worst centre offset {worst:.6g} mm, unpaired bodies {len(missing)}, "
                  f"hidden bodies left out {len(leftovers) - len(missing)}")
            if a.verbose and (worst > 1e-3 or missing):
                print("  linked :", [(b.get("name"), b.get("volume"), b.get("com")) for b in linked_bodies])
                print("  embedded:", [(b.get("name"), b.get("volume"), b.get("com")) for b in plain_bodies])
            if worst > 1e-3 or missing:
                problems.append(f"{drel}: linked design differs from embedded: {worst:.6g} mm, "
                                f"unpaired bodies: {missing[:4]}")
    print(f"problems: {len(problems)}")
    for p in problems[:20]:
        print("  -", p)
    if a.keep:
        print("vault kept at:", vault_dir)
    else:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
