# Roadmap

sw2sc reads SolidWorks files without SolidWorks and rebuilds their **editable feature structure**
in SolidCraft. Success is a feature-tree rebuild whose volume, surface area and bounding box match
the saved solid within 0.1%, followed by geometric evidence (two-way differences natively, or exact
face geometry in the read-only host). Expected sketch dimensions must also survive into the delivered
model. An imported STEP solid is only a fallback and does **not** count; a geometric match with missing
dimensions is not a complete conversion. Report geometry and dimension retention separately.

This file is for choosing and allocating work. `ISSUES.md` holds diagnoses, `docs/clean-room.md`
holds format evidence, and `logs/working-log.md` holds attempted fixes and measurements. Current
benchmark tables belong in `docs/dev-build.md`, not in this allocation queue.

Read `CONTRIBUTING.md` before starting: clean-room sources, privacy, Python/Rust parity, and the
required checks.

## Allocate work without duplicating it

Add a row here before starting a task. Keep the scope narrow enough for someone else to work on a
different row without editing the same feature region.

| Issues | Exact scope | Owner / branch | Status |
|---|---|---|---|
| B-028, F-038 | Resolve the shared `sgPntPntDist` loss first: 195 single-dimension-blocker and 1,434 any-part cases in the private census; verify values and references, then continue down the dimension classes | unassigned — `kimi/public-dev` is not present locally | TBD (resume; earlier work is unreleased) |

- **TBD** means available to claim. **In progress** in this active table requires an owner/branch and a current scope; priority tables below also use `In progress (unreleased)` for work already present in the working copy.
- Do not start work in another row's active scope. Split broad issues by record layout or operation.
- Move a row out of the active table when its work is integrated. Leave the remaining work as TBD.
- Record unsuccessful experiments in the working log so nobody repeats them. An interrupted or
  crashed worker is not an active claim unless someone resumes it.

## Priority 1: shared readers that unlock whole groups

These tasks normally change `sw2sc/features.py`, the corresponding modules under
`plugin/sw2sc-core/src/features/`, and existing tests. Read the records before adding search branches.

| Issues | Work still to do | Status |
|---|---|---|
| F-032, F-044, F-045 | Remaining fillet/chamfer selections, merged faces and full-round fillets. The wider-spaced groups are already fixed. Distinguish unread selections from kernel-rejected fillet surfaces. | In progress (unreleased): F-032 fillets/chamfers and F-044 relations improved; the remaining selections, merged faces and F-045 are still TBD |
| F-006, F-036 | General 3D sketches (`mo3DProfileFeature_c`): read points, curves and references from records. Points done for FTC 10; NIST FTC 10 now fully decoded. Curves and references done for NIST parts; remaining TBD cases. | TBD (remaining cases; FTC 10 fully decoded in 0.18.0, no active branch) |
| F-035 | Remaining extrude end conditions: up-to-next/face and offset references by version. Mid-plane, through-all both ways and offset-from-surface are already written. | In progress (unreleased): those three are done; up-to-next/face remain |
| F-039, B-019, B-020 | Older record numbering for construction centrelines, arc centres and drifted class tags. Keep this separate from rebuild ordering. | TBD (F-039 fixed in 0.18.1; B-019 and B-020 remain) |
| F-036, F-047 | External/derived sketch planes, sketch blocks, missing arc endpoints and centre selection. Re-rank blockers after each reader improvement. | In progress (0.17.3): F-047's region and chain records are decoded, but the missing point positions are not stored in the files; F-036 remains TBD |
| F-034 | Curve patterns with genuinely curved paths or no saved spacing. Straight, uniformly spaced one-line paths are done; do not map other cases to linear patterns by guessing. | TBD |
| F-034 | Split tools stored as face/surface references. The single checked `moCompProfile_c` layout is documented; most unread splits do not use it. | TBD |
| F-034 and related classes | Other mirrors/patterns, helical threads, combine/cavity, surfaces and sheet metal, in blocker-count order. Ribs, rigid body moves and the checked sweep-cut layout are already written (0.18.0/unreleased); sheet metal is a large separate effort, not a quick reader fix. | TBD (remaining classes) |

Sketch text is a known limitation rather than a straightforward reader task: SolidWorks stores the
words, size and placement but not the letter outlines. Do not promise an exact geometric match until
that limitation is resolved or the benchmark explicitly excludes it.

## Priority 2: rebuild search and deterministic diagnosis

These tasks primarily involve `sw2sc/verify.py`, `plugin/sw2sc-core/src/search.rs`, fillet selection
code and `tools/rebuild_triage.py`. Preserve every previously matching regression part.

| Issues | Work still to do | Status |
|---|---|---|
| F-006 | NIST CTC 01 (2018): the latest closest result has 0.6% extra material. Identify the island or cut that does not take using loop and feature-by-feature evidence. | TBD (B-021's arc-bulge hole was fixed in 0.17.1; this rebuild mismatch remains) |
| F-006 | NIST FTC 08: the 2015 save is fully decoded, but rebuilds still miss and some runs time out. Profile the search and prune impossible prefixes; do not call a larger timeout a fix. | TBD |
| F-006, F-035 | NIST CTC 04: all 105 evaluated builds miss. Recheck after end-condition work, then compare holes and cuts against the saved solid. | TBD (offset-from-surface is done; still no match) |
| F-006 | General no-build cases: use `FACE_ID_2001`, mismatch signatures and prefix pruning for reproducible diagnoses instead of longer blind searches. Three newly decoded private fillet cases time out before a complete candidate and need prefix profiling, not a larger timeout. | In progress (unreleased): eval caching (0.18.0) and content-based dead-prefix pruning are implemented in Python and Rust; effect on the real timeouts is unmeasured here, and candidate ordering/profiling remains |
| B-030 | Native-matching revolved geometry rejected by the read-only host's face comparison. Obtain exact non-analytic surface evidence or host support; do not relax the threshold. | TBD |

## Priority 3: operations and kernel-bound geometry

| Issues | Work still to do | Status |
|---|---|---|
| F-046 | Draft and Move Face parity and rebuild matches: agree on the face source, then revisit NIST CTC 03/CTC 05. | In progress (unreleased): Python uses saved-solid face evidence, Rust marks both TBD; 0.18.0 note overstated parity. Remaining NIST failures are F-006 search, not reader proof |
| F-032 | Variable-radius fillets and remaining fillet surfaces, including NIST FTC 07. Radii read from KeyWords; edges need fix (edge_refs returns 1 edge instead of 8). | TBD (no active branch; F-045 remains open) |
| F-034 | Independent Body Move/Copy copies and curved-face draft. Rigid translations/rotations are already written (0.18.0). | TBD |
| B-007, B-009, B-010, B-012, B-013 | Thread-like windings, self-intersecting tori, trimmed cones and unsupported blends: make small public reproductions and establish upstream evidence. | TBD |

Do not patch around a SolidCraft kernel rejection with invented geometry. Use the open-source target
as the checker and prepare an upstream reproduction where the evidence points to its kernel.

## Later: assemblies, configurations and product completion

Core part conversion comes first.

| Issues | Work still to do | Status |
|---|---|---|
| F-005 | Mates → SolidCraft joints; assembly structure itself is already imported. | In progress (unreleased): the Rust importer opens `.sldasm` — `model.rs` (`parse_tree`, `parse_keywords`), `props.rs`, `convert_assembly` and `_source_meta` — with parts and subassemblies linked to designs named after their files (`link_subassemblies`, default on) and geometry embedded; a linked subassembly uses the parent's tree (F-049). Parity on two assemblies: 189/189 files identical for properties, features, configurations and material; 106/106 components identical, including 2,618 feature entries. Part configurations are selectable (F-007/F-013). Still to do: mates, blocked on `Config-0-MatesList`; the pre-2015 `[MS-OLEPS]` property set; and per-configuration arrangements in assemblies. |
| F-007, F-013 | Configurations and geometry beyond the first configuration. | Parts done in 0.20.0 (unreleased). Assemblies now switch child solids and top-level suppression from an optional BOM-derived `configs.json` sidecar (`tools/config_map.py`), with Python/Rust parity and kernel verification. The sidecar now also composes linked subassembly STEP from the child configuration each parent selects. Without it, same-name matching only. A measured `visibility` map from SolidWorks is authoritative for top-level instances; an instance whose visibility changes gets its own feature and suppress column. A named configuration with no saved solid uses its `图纸` twin when present, otherwise the first solid. Still TBD: hidden/visible states the BOM does not expose |
| F-049 | A linked subassembly's geometry composed from the parent's tree, in Python too | Done in 0.20.0 (unreleased) |
| F-012 | Consistent SolidWorks Y-up to SolidCraft Z-up conversion across geometry and placements. Not wanted in the plugin import: the app's global up axis is set to Y where it is used (F-012 in `ISSUES.md`) | TBD |
| F-010, F-022, B-016 | Virtual components, linked-subassembly visibility and component visibility. | TBD |
| F-009 | Component appearances, distinct from Parasolid body/face colours (F-014). | TBD |
| F-017, F-018, F-024 and related issues | Upstream contributions, vault/release workflow and Windows packaging. Follow upstream PDM decisions rather than creating a competing server model. | TBD |

## Choosing between tasks

**B-028 / F-038 dimension retention is the first priority to claim over new TBD feature classes.** Use the
full dimension census to choose shared record/reference fixes; do not substitute geometry-only success.

1. Prefer shared, evidence-backed reader fixes over rare one-off geometry cases.
2. Use `tools/feature_blockers.py` after a batch to re-rank the queue; counts change as readers improve.
3. Keep imported-geometry and feature-tree benchmarks separate.
4. Work in small verified batches. Python and Rust change together.
5. A local model may summarize sanitized reports or review a bounded diff, but it is not format
   evidence and never decides parity or acceptance.

## Gate for every task

1. Add a failing regression test first and watch it fail for the intended reason.
2. Implement the change in both Python and Rust.
3. Pass `python -m unittest discover -s tests` and `cargo test --release -p sw2sc-core`.
4. Build release examples and run `compare_features.py` and `compare_designs.py`: zero new differences.
5. Run the rebuild regression with a before baseline: zero previously matching parts lost.
6. Run affected NIST parts, then all 19 before a dev push. Publish exact measured counts, never
   estimates from partial runs. Private checks publish only aggregate outcomes.
7. Update `logs/working-log.md`, `CHANGELOG.md`, `ISSUES.md` and `docs/dev-build.md` as applicable.
   Update this file only when work becomes available, active, blocked or integrated.
8. Run `python tools/publish.py check`. Private names, paths and geometry stay out of every commit.

## Dev release gate

Push only when a useful batch is complete and the regression gates pass with no new losses. The
release report leads with exact feature-tree matches, then decoded/rebuild counts and remaining
blockers. Imported-solid figures are diagnostics only. Use sanitized diffs and never force-push or
publish branches containing private history.
