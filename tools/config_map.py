"""Turn a per-configuration BOM CSV into an offline sidecar map for an assembly.

    python tools/config_map.py <bom.csv> <assembly.SLDASM>

The CSV has one row per configuration and child (`父文件名`, `父配置`, `子文件名`, `子配置`, `状态`).
Any BOM exporter can produce it; the converter itself never starts SolidWorks. This writes
`<assembly>.SLDASM.configs.json` beside the assembly:

    {"configs": {"<assembly configuration>": {"<child basename>": {"config": "...", "state": "..."}}},
     "assemblies": {"<parent basename>": {"<parent configuration>": {"<child basename>": ...}}}}

`configs` is the top-level assembly's map; `assemblies` keeps the same shape for every parent so
linked subassemblies can compose their STEP from the right child configurations. The sidecar is
private data and stays with the SolidWorks files.
"""
from __future__ import annotations

import csv
import json
import os
import sys


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    csv_path, assembly = sys.argv[1], sys.argv[2]
    top = os.path.basename(assembly).lower()
    configs: dict[str, dict] = {}
    assemblies: dict[str, dict] = {}
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            parent = os.path.basename(row.get("父文件名") or "")
            name = os.path.basename(row.get("子文件名") or "")
            if not parent or not name:
                continue
            child = name.lower()
            entry = {"file": name, "config": row.get("子配置") or "",
                     "state": row.get("状态") or "normal"}
            # All parents, keyed for nested subassembly composition.
            pcfg = assemblies.setdefault(parent.lower(), {}).setdefault(row.get("父配置") or "", {})
            prev = pcfg.get(child)
            if prev is None or (prev.get("state") == "suppressed" and entry["state"] == "normal"):
                pcfg[child] = entry
            if parent.lower() != top:
                continue
            cfg = configs.setdefault(row.get("父配置") or "", {})
            prev = cfg.get(child)
            if prev is None or (prev.get("state") == "suppressed" and entry["state"] == "normal"):
                cfg[child] = entry
    out = assembly + ".configs.json"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"configs": configs, "assemblies": assemblies}, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"{len(configs)} configurations, {len(assemblies)} parents -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
