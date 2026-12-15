# Changelog

Versions follow [semantic versioning](https://semver.org). The version is in `VERSION`.
Each release has a survey log in `logs/survey-<version>.md`.

## [Unreleased]

### Fixed
- **`模柄.SLDPRT` rebuilds its feature tree.** Its second hole's 3D placement sketch (`3D草图3`) had a drifted class tag read as the hole class; KeyWords' `3D` sketch type now restores it (`mo3DProfileFeature_c`), so `M4 螺纹孔1` gets its tap-drill size (Ø3.3 × 10) from the sketch block and the derived cosmetic threads (`moDerivedCosmeticThread_c`) stay absorbed annotations. Features that do nothing in the part's saved solid (a cut pointing away, a hole/pattern whose point misses the body) are kept as no-op paths in the rebuild search, and the volume pruning guard (`first_scale`) no longer disables itself when a part has no scale feature. A chamfer whose stored edge list names faces of a feature absent from the built body (模柄's `倒角2` also lists two edges of the no-op `凸台-拉伸2`) drops those edges and solves the rest, so the two chamfered rims of the outer cylinder match the solid.
- **Construction centre lines in a sketch upgraded from pre-2015 SolidWorks stay construction.** A pre-2015 sketch carried into a 2015+ stream keeps the old positional point numbering in its segment records, so reading them as `point id - 1` missed the two centre lines of `上模板.SLDPRT` `草图1`; they were emitted as solid lines cutting the 50×50 square into four parts and the extrude warned about a split contour. Both Python and the Rust plugin now try both readings per sketch and keep the one matching more already-read edges (ties follow the file age).
- **Hole Wizard holes in localized (Chinese) files and a file's later holes read again.** Hole Wizard parameters are matched by SolidWorks' own names and the table had only English/European spellings; Simplified Chinese files (`上模板.SLDPRT`: `通孔孔直径`, `通孔孔深度`, `柱形沉头孔直径`, `柱形沉头孔深度`, `通孔螺纹孔钻头直径`, `通孔螺纹孔钻头深度`, and the countersink/tip counterparts) came out as `hole's size not read`. And the second Hole Wizard record of a file carries a class tag that can drift onto another class (`moCompEdge_c`, `moDisplayRadialDim_c`, `moFromEndSpec_c`), so `M6 螺纹孔1` came out as "not converted yet"; the KeyWords recovery now reclassifies a named record whose `<HoleWizard>` name matches as a hole (`moHoleWzd_c`), in Python and the Rust plugin. A part with an extrude, a 4× M5 counterbore pattern and an M6 tapped hole (`上模板.SLDPRT`) now rebuilds its whole 7-feature tree and matches its solid (volume/area and face-by-face). The plugin's loss report also no longer sends an empty item message the host refuses (an absorbed profile sketch with no reason now says so), which was failing the import after a successful rebuild.
- **Offset Entities of arcs outside the sketch become SolidCraft's own sketch offsets.** `衔铁.SLDPRT`'s cut sketch (`草图3`) offsets the two circles of `草图2` (OFFSETEDGE relations, type 16, with the source arcs backed up in the sketch, and two `sgOffsetDim` dimensions of 0.025 mm). That dimension class and the backed-up sources were not read at all, so the sketch came out as two circles with no constraints and no position. The reader now links each OFFSETEDGE circle to its backed-up source arc (which the geometry must confirm) and reads the offset dimensions after the `sgOffsetDim` class record; the writer projects each source circle from the earlier sketch (`project` link, the counterpart of SolidWorks' external reference) and writes the outputs as `offset_distance`-driven `offsets` (`草图3_D1`, `草图3_D2`), so the sketch solves fully constrained (0 DOF). The design JSON is written directly this way in both Python and the Rust plugin (no `solidcraft-cli` roundtrip needed); `_renumbered_features` / `renumbered_features` renumber a link's source sketch id. Type-16 relations no longer materialize construction curves from curve records whose ids only collide with their entity handles. Other offset sketches of the same family (e.g. `轭铁.SLDPRT` 草图7, whose sources are not backed up) stay as before, apart from losing those spurious curves.
- Fillet radii are written as numeric expressions (`"0.1"`) instead of model-parameter references (`圆角1_D1`), and the unused fillet model parameters are no longer emitted. All other feature sizes (extrude depths, chamfer distances, hole sizes, draft/offset distances, sheet-contour distances) are literals too; only sketch dimensions remain driving model parameters. Feature property fields in SolidCraft now show actual values.
- Fillet/chamfer face references from a revolved feature: when one record tag carries both sketched faces and end faces, entity numbers above 1 are no longer all classified as SolidWorks start/top faces. `铁心.SLDPRT` now rebuilds all five native features (revolve + two fillets + chamfer) and matches its saved solid, instead of reporting `no build to compare`.
- Face-level shape checks normalize the axis sign of torus and cone faces as well as planes and cylinders, so a rebuilt fillet face with the opposite torus axis sign matches its saved-solid reference instead of failing with `face check: no matching rebuilt face`.

### Removed
- The configuration sidecar is gone: `tools/config_map.py` and `<assembly>.SLDASM.configs.json` are no longer read by Python or the plugin, and the generator has been deleted. Child configurations now come from each placed reference's `swConfigurationName` in `COMPINSTANCETREE`; hidden/suppressed placements come from the same tree. Per-configuration visibility is no longer available from an external map and is not claimed; `ThirdPtyStore/VisualStates` is still undecoded.

### Added (plugin)
- **The importer opens `.sldasm`.** `convert_assembly` (Rust) ports the assembly branch of
  `solidcraft.convert` with `link_for=None`: `parse_tree` reads the file's own
  `swXmlContents/COMPINSTANCETREE` (a hand-rolled element scanner, no XML crate), one component is
  made per definition and one occurrence per placement with the metre→mm matrix, the rigidity
  check and the Gram-Schmidt repair, hidden and suppressed placements become
  `visibility.hidden_occurrences` paths, and every part's saved solid is embedded as a STEP import
  feature in its own component. Referenced parts are read through the host (`input_folder`);
  subassemblies are not read at all, because the top file already holds their structure.
- **Parity with the reference implementation on a real assembly:** 106 components, 138 placements,
  26 parts with geometry, 153 bodies, 0 failed — the same counts `python -m sw2sc convert` reports
  for that file, and identical when opened in SolidCraft (243 bodies, 15,557.654 mm³, 17,315 faces,
  no timeline error, both ways). It took 3.5 s in the plugin against 4.1 s in Python.
- `sw2sc/props.rs`: `from_custom_xml` (port of `props.py`), reading the `UserDefinedProperties`
  section of `docProps/custom.xml` — attributes, `itertext` joined across children (a linked
  property writes its `FPVals` text onto the value), named and numeric entities resolved, control
  characters dropped, a repeated name keeping its first position and taking the later value as a
  Python dict does. `convert_assembly` now splits those into well-known component metadata
  (`description`, `part_number`, `revision`, `author`, `organization`, `project`) and free
  `properties`, on each component and on the design, as `solidcraft._split_props` does. Checked
  against the reference on every file of both fixtures: **189 of 189 identical**, and for the
  mechanical assembly all 27 components carry the same properties and the same well-known
  metadata as the Python design. The pre-2015 `[MS-OLEPS]` route is not ported: it needs code-page
  tables this crate has no dependency for, and none of the 189 files uses it — a pre-2015 assembly
  imports without its custom properties.
- `sw2sc/model.rs`: `parse_keywords` (port of `model.parse_keywords`) — the document's own feature
  tree in id order, its configuration names and its material — with the same exclusions the
  reference makes: the system entries (`History`, `Notes`, `MateGroup`, …), the three standard
  planes, a feature named `…___EndTag___`, and the line an assembly writes for each placed
  component (a `Type` of `"<name>-"`). `DissectableChildren` yields the ids it can read, and a
  `Dimension`'s value is its `text` — the characters before its first child, which is not all the
  text below it. `Elem` now carries its content range, which is what makes both of those readable.
- `convert_assembly` writes `_source_meta` for every component and for the design:
  `source_file`, `configuration`, `solidworks_version`, `container`, `material`,
  `configurations` and the feature tree, cut from the tail by a quarter at a time until the list
  fits 60 KiB and warning once per cut, as the reference does. Checked against it over every file
  of both fixtures: **189 of 189 identical** (properties, features, configurations, material), and
  in the converted design all **106 components of the public assembly carry the same metadata and
  the same properties** as the Python one — 2,618 feature entries between them — with the same
  design-level metadata keys. `plugin test` passed 5 of 5 with its pinned counts unmoved.
- **The assembly now links, as the vault does.** `convert_assembly` takes `link_for(name, bytes)`,
  the port of the `link_for` argument of `solidcraft.convert`: a part links to a design named after
  its own file, and a subassembly becomes **one component** whose bodies come from a STEP assembly
  of the parts under it, so a linked subassembly's children no longer repeat as components and
  placements of the top design. `sw2sc/stepasm.rs` writes that file (port of `stepasm.py`): each
  part's entities copied with their numbers shifted and its own product block dropped, one
  `REPRESENTATION_MAP` per distinct part and one `MAPPED_ITEM` per placement. `sw2sc/sha.rs` is a
  dependency-free SHA-256 for the `file_sha256` each link carries, taken over the SolidWorks file
  the link stands for. `link_subassemblies` (default on) switches it off; off is the design above.
- The importer hands over one design and cannot write the others, so those links name
  `<file>.solidcraft` beside it and stay unfollowable until each part and subassembly has been
  imported and saved there too. The geometry is embedded as well, which is what the opened design
  shows, and the loss report says so in one item rather than leaving it to be discovered.
- **A linked subassembly's bodies are placed from the parent's tree, not the subassembly's own
  file** (F-049): the top file's `COMPINSTANCETREE` holds the placement the top document shows, and
  the two differ on real files. Measured in the kernel against the same design with linking off,
  every body of the plugin's linked design sat where the unlinked one puts it, while the old
  reference path (the sub's own design) left several bodies millimetres away. **F-049 is now fixed
  in Python too:** `solidcraft._tree_leaves` composes the linked STEP from the parent's tree, as the
  plugin does, and `vault.asm_link` is gone — `vault.import_tree` links each part and subassembly to
  the design it wrote, with that design's hash. Measured in the kernel after a vault import: all
  bodies of two private assemblies sat within 1e-13 mm of their embedded counterparts, with one
  hidden placement omitted from linked geometry by design.
- `plugin/package/sw2sc/tests/`, run by `solidcraft-cli plugin test` on the real host and its real
  limits: two assemblies, the file-reach probe (`probe_files`), the folder-boundary refusal, and a
  part import that must keep passing. The SolidWorks files themselves are copied in by hand and
  stay out of git.
- **The assembly case no longer pins counts.** The public connector sample those numbers came from
  is not on this machine, and the assemblies in the folder now are private, so `assembly.json` asks
  only that the design opens with no failed feature, as `machine.json` does, and
  `assembly_embedded.json` covers the same file with linking switched off. Parity is checked
  locally: `plugin/tools/compare_assembly.py` (new) converts the same folder both ways with
  `sw2sc.convert(path, folder, True, link_for, feature_tree=False)` and compares two designs of one
  assembly field by field. Done that way on both
  assemblies, components, placements, feature ids, links, hidden paths and `next_id` agree in every
  case, in both modes; what remains apart is the last digits of numbers inside the part STEP, which
  the unlinked path already differed by before any of this.
- `plugin/tools/check_vault_links.py` (new): imports a folder into a temporary vault without a
  feature-tree rebuild, checks that every link names a file beside the design and carries that
  file's SHA-256, evaluates each assembly with `solidcraft-cli`, and with `--compare` imports again
  with linking off and pairs every body by volume and centre of mass. Run on two private assemblies:
  25 designs, no failed conversions, no missing links, no feature errors, no body out of place.
- Vault paths work when the source and the vault sit on different drives: `commonpath` used to
  raise instead of answering false in `import_tree` and the GUI's folder check. Both now use one
  containment helper that treats another drive as outside.
- Test harness fixes for this Windows box: the GUI server tests bypass the machine-wide Windows
  proxy for loopback requests instead of receiving its 404, and `part_runner` writes progress
  through the console encoding with replacement rather than raising on a kernel epsilon in a GBK
  console. All 207 Python tests pass here now (40 skipped).
- **Part configurations are converted, not just named** (F-007/F-013). KeyWords' `<Configuration
  id>` maps each name to its `Config-N-*` streams, so Python and Rust read that configuration's
  saved solid and feature stream instead of always the first. A part with more than one solid now
  writes one import feature per configuration and a SolidCraft configuration table with one row per
  SolidWorks name, its active row set; the feature tree is left out for those parts. Assemblies get
  configuration rows with names only. Checked on a private two-configuration part in both the
  Python and plugin paths: the same names, suppressed features and rows, and in the kernel the two
  configurations measure different solids, switching correctly when a row is activated.
- Assemblies carry that switching into linked parts: when an assembly configuration has the same
  name as a configuration of a part, the part's saved solid for that name is written as another
  import feature and selected by the assembly's configuration table. Python and Rust produce the
  same columns and cells; in the kernel, switching `4102E` changed the measured volume while the
  default row was unchanged. This is name matching, not a decoded per-occurrence map: a
  configuration whose only difference is which components are shown still does not change the
  model.
- Assembly configuration switching could use an optional offline sidecar (superseded in this Unreleased cycle: the sidecar and its generator were removed):
  `tools/config_map.py` turns a per-configuration BOM CSV into
  `<assembly>.SLDASM.configs.json` with each child's configuration, suppression state and an
  optional per-instance `visibility` map. Python and the plugin read that JSON directly; neither
  starts SolidWorks, and no COM code is shipped. The sidecar carries every parent assembly, so a
  linked subassembly composes its STEP from the child configuration each parent selects. An
  instance whose visibility changes gets its own component and Import feature plus a suppress
  column, so the shell is hidden in `默认`/`4102E`/`铆动簧`, visible in `4102E双脚`/`铆触点`;
  all three PINs are visible in `4102E`, `PIN:2` is hidden in `4102E双脚`, and `PIN:3` is hidden
  in `默认`/`铆动簧`/`铆触点`. A named configuration with no saved solid uses its `图纸` twin
  when one exists (`4102A-铆触点装配` → `4102A-铆触点图纸`), otherwise the first solid. Rows
  without a sidecar still use same-name matching only. Both paths produce identical 13-column
  tables and no global hidden block.
- **Correction to the 0.18.0 Draft/Move Face claim (F-046):** that release note said both paths
  converted those features using faces found from the part's own solid. The current tree does not:
  Python still fills `final_planes` from `_tagged_faces` (saved-solid evidence), while Rust marks
  `draft`/`moveface` as TBD in `features/read.rs` after the honesty revert. `ISSUES.md` and
  `ROADMAP.md` treat F-046 as in progress until the two paths agree; the NIST CTC03/05 failures are
  rebuild/search work, not proof of a reader fix.
- Rebuild search now prunes by the content of the partial build, not only by its sketch planes:
  the choices and picked faces of features already built, the planes of their sketches and the
  relaxation/constraint pass all form the key. A partial build that stopped once is skipped when a
  later branch reaches the same state, in Python and Rust. Synthetic prefix-state tests were added
  in both languages; the real timeout set is not present here, so no speed claim is made.
- Referenced subassembly files are read for their metadata and then dropped from the cache rather
  than held, so a tree costs memory only for its parts; `definitions_read` counts every definition,
  as Python's does. A file that opens but will not parse now drops its bytes too instead of keeping
  them for nothing.
- `tests/machine.json`: an owner-supplied assembly whose parts are **modelled** (thin bends,
  fillets) rather than imported bodies — the case asks only that it opens with no failed feature,
  since a private model's counts stay out of the repository. Measured locally against
  `python -m sw2sc convert` on that same file: every count agrees, the two designs measure
  identically in the kernel with no failed feature either way, and the host peaked at 164 MB of all
  the cases run together against the manifest's 1024 MiB ask (Python: 77 MB for the same file).
- `sw2sc/model.rs`: `Tree`, `parse_tree` and the file-name helpers, port of `model.py`. Depth
  rather than a DOM: `parse_tree` walks every element and the direct children of each `swModel`,
  so a flat scan with each element's depth is enough. An end tag with no open partner closes the
  innermost element instead of leaving everything after it too deep (`ElementTree` would refuse
  the document outright); three tests cover the layout, the depth and the broken markup.

### Measured (SolidCraft 0.63.0 host behaviour, from those cases)
- A path leaving the opened file's folder is refused **and ends the import**:
  `permission_denied: input_folder: ../outside.sldprt is not a plain path inside the folder`. The
  guest cannot catch it, so a converter must never probe for a file it is unsure about.
- An option the entry does not declare in `input_schema` is refused before the run starts:
  `is not an input of this entry`.
- `log.log` out of an importer run does not reach `plugin test --out`'s journal (the file comes out
  empty); the loss report and the error text are the only channels to the user.
- An import has no design-size limit (`plugins.md`: "a design as large as the file the user chose
  needs"), so the 256 MiB hand-over ceiling reported in issue #1 against SolidCraft 0.49.0 no
  longer applies. Importer components are capped at 64 MiB, with `deadline_ms` up to 600000.
- Importer runs are outside the command plugin's 256-host-call ceiling, and a manifest that asks
  for more memory than the user's ceiling (default 128 MiB) needs `--plugin-limits` on the command
  line or Preferences › Plugins.

## [0.19.0] - 2026-12-12

### Investigated
- Follow-up to the reported missing-feature issue. Sketch-relation and dimension handle
  resolution was audited against the samples' own stored dimension values: the canonical
  entity-numbering space the writer resolves through is confirmed (99.5% agreement across
  the deciding cases; an alternate numbering the file also contains is documented as a
  decoy), the decode gaps found on the way are fixed below, and the residual rebuild
  mismatches are characterised as geometric rather than decode-level (see ISSUES.md).


### Added
- A sweep cut whose path lies in the profile's plane — which SolidCraft's sweep refuses, and a
  sharp mitre fails its boolean — is built by sweeping a synthetic profile square to the path at
  its start, so the native sweep computes the mitre exactly (B-033; Python and Rust). This decodes
  the sweep from the record; it does not read the saved solid.
- The vault window works on macOS and Linux (F-048): folder dialogs (`osascript`; `zenity` or
  `kdialog`), Show in Finder or the file manager, finding and opening SolidCraft, and example paths
  and wording that fit the system. Tested with stand-in system commands; see the working log.
- `tools/convert_sample.py --cycle` runs shuffled chunks that cover a whole model set before
  reshuffling; `--cycles` bounds a run and `--include` pins selected regressions. A persistent
  baseline does not learn new losses. `--exe` selects a copied converter without locking the build
  output. The native converter can write the final design, and each result counts expected versus
  delivered sketch dimensions without including private names in
  the aggregate console summary.
- `tools/feature_blockers.py --dimensions-only` separately censuses saved-but-unread dimensions,
  dimensions rejected by the writer and losses during shared-sketch contour selection, using the
  existing per-part timeout and memory limits. `--sample N --seed S` gives a fast, reproducible
  reader/writer check without running the geometric search.
- Construction lines and centrelines in pre-2015 sketches (F-039). A segment record's
  start/end references are positions in the point-record list in these files, not `point id - 1`
  as in 2015+ files; the reader now remaps by position and matches records to lines by their end
  points. 2015+ files are unchanged. Python and Rust stay in parity, with zero feature and design
  differences on the pre-2015 samples.

### Fixed
- Honesty revert: the decode path no longer sources feature geometry from the part's saved solid.
  Surface cuts, boundary surfaces, body deletes, ribs, drafts, move-faces and 3D-placed holes were
  being reconstructed from the saved solid (the answer) rather than decoded from the feature
  records — which inflated the conversion/rebuild counts and would silently produce wrong geometry
  on files where the face-tagging differs. That sourcing is removed (Python and Rust); those
  features are TBD with honest reasons until decoded from the records, and the solid is used only
  for import bodies and rebuild validation. Honest re-measurement: 27 of 198 sample parts rebuild
  (was reported as 29) and 20 of 22 sample holes convert (was 22); dimension censuses essentially
  unchanged. The reconstruction code is kept, unused, for the genuine record-based decode
  (working-log 277).
- Construction arcs and circles no longer bound an extrude's profile. The loop finder already
  skipped construction lines but included construction arcs and circles, so a sketch whose
  dimension references had materialized construction copies of its arcs (a boundary surface's
  sector, a repeated contour) produced degenerate two-arc loops and the extrude fell back to a
  wrong region. Python and Rust (working-log 270).
- Two distinct lines with an exact directed `sgAnglDim` value now produce an angle constraint and
  a degree-valued model parameter. Duplicate, unresolved or mismatched line references remain rejected
  (B-028).
- Dimension handles whose class tag's high byte exceeds `0x80` are no longer discarded. The raw
  handle reader now accepts the full high-bit tag range in Python and Rust, restoring previously
  dropped circle, line and point references (B-028).
- Named `edgeRadiusObject_c` records become fillets only when the file's own feature list confirms
  that type, sharing the existing radius and edge-reference reader rather than guessing from shape.
  Checked against three independent private layouts. Their rebuild-search timeouts remain F-006;
  no exact-match gain is claimed (B-029).
- Repeated sketches can now use different contours for different bosses/cuts. Saved circular edges
  resolve ambiguous centres and arc senses, `FACE_ID_2001` identifies each feature's contours, and
  shared-sketch clones are filtered and ordered independently (B-026). Python and Rust.
- A metric-matching rebuild now needs geometric proof, not just volume/area/box agreement. Native
  conversion checks candidate-minus-reference and reference-minus-candidate volumes. If a boolean
  is unavailable, exact face surface/area/centre evidence is required; it never overrides a measured
  mismatch. SolidCraft's read-only host always uses that face check, and its timed evaluator now
  forwards the host-specific policy. Identical/shifted-solid tests and real-host verification (B-027).
- Shared-sketch dimensions survive contour selection: the current repeated parameter is read,
  handles stop at the next parameter, validated radius/diameter records are recovered, references
  are renumbered, required reference lines stay construction geometry, and unrelated points are
  removed. Point/point and point/line dimensions are written only when their geometry agrees with
  the saved value, without substituting horizontal, vertical and Euclidean meanings for one another.
  Point references use ordered ID+1, direct-ID and record-position readings only when each has a
  unique geometric match, rather than mixing interpretations and rejecting the dimension. Arc-only
  unresolved references, other line-to-line layouts and offsets remain tracked in B-028. Two distinct
  parallel lines with an exactly matching saved separation now become parallel and point-line-distance
  constraints; single-line, non-parallel and mismatched cases remain rejected.
- Dimension recovery now preserves original point-record order through contour filtering and merges
  points already decoded by the general entity reader when external classes move their coordinates
  beyond the legacy scanner window. Repeated parameter objects inherit classes only with compatible
  raw handles. Operands stop after the first contiguous handle sequence. Classless parameters are
  accepted only from decoded operands and exact measures, including point, point-to-line and
  parallel-line dimensions. Arc-centre distances and unique saved line lengths are supported;
  ambiguous alternatives remain rejected (B-028, B-030, B-031).
- Saved sketch relations retain their primary `ID+1` reading whenever it validates. Direct and
  positional fallbacks are written only when exactly one reading satisfies the relation's geometric
  checks. Accepted relations rose from 519 to 824 in the matched 40-model census, with no model-level
  losses (B-032).
- A sketch with no decoded plane returns a named pending result instead of raising an exception or
  inventing a plane, in both Python and Rust.
- Verification: matched private dimension coverage is 330/413, 591/711, 591/725 and 483/833 across
  four samples. Five of five previously successful native models still rebuild with 23/23 dimensions
  against SolidCraft CLI 0.51.2. Accepted sketch relations reach 859 with no model-level losses.
  Latest full-suite runs: 171 Python tests (5 skipped) and 63 Rust tests pass. No private names,
  paths, geometry or per-file results are included.

## [0.18.0] - 2026-11-27

This release expands editable feature-tree conversion and fixes a serious rebuild-memory failure.
Rust previously allocated every sketch-plane combination before trying one: 293,932,800,000
combinations in one public NIST case, driving a conversion to **43 GB**. The search now iterates
lazily, and the process watchdog terminates a conversion and its process tree when its memory cap is
exceeded. The complete 356-part public batch finished with **zero memory-limit terminations**.

### Release verification

- **21 of 22 regression parts rebuild, with zero losses.** PartT8 is restored by using only the
  file-selected fillet edges; the timeout and 0.1% match threshold are unchanged.
- Full public structural batch: **29 of 356 exact feature-tree rebuilds (8.1%)**, up from 26.
  All 12 previous crashes are cleared; no previous match is lost.
- NIST: **0 of 19 exact matches**, 12 fully decoded rebuild attempts and 7 reader-blocked parts.
  This is unchanged in success rate; imported-solid fallbacks are not counted.
- Private release sample: **6 of 40 exact rebuilds**, no losses, crashes or memory-limit events.
  Only this aggregate is public; names, paths, geometry and per-file results remain local.
- **120 Python tests pass (5 skipped); all 19 Rust tests pass.** Python/Rust parity is zero
  differences on 54 public files and 43 designs. Checks used SolidCraft CLI 0.50.0.
- See `logs/survey-0.18.0.md` for the measured release summary. The remaining long private scan is
  diagnostic work and is not needed to validate this release.

### Added
- `tools/process_limit.py` adds a watchdog that checks working-set memory and terminates a
  conversion and its process tree if `--memory-mb` is exceeded (default 8192 MiB). Timeout and
  memory-limit results include the reason; large output is drained without deadlocking the watcher.
- `tools/convert_sample.py` accepts a whole folder as well as a list, skips lock files, and takes
  `--timeout` for long per-part conversion runs. JSONL results are flushed after every part and
  aggregate progress prints every ten parts. Files over 250 MB run singly by default to limit
  memory pressure; ordinary files keep the selected `--jobs` count.
- The unattended check queue can run a rotating private external sample alongside the existing
  long sample, with a commit-derived seed, eight jobs and a separate regression baseline. Private
  filenames and paths stay in the private check directory; only aggregate outcomes go in public logs.
- `tools/feature_check.py` and `tools/rebuild_triage.py` rebuild parts in parallel with `--jobs`
  (default 20), preserving report order and per-part errors. Process-based regression tests cover
  the new runners. Triage's default per-part budget is now 300 seconds (was 90), with a CLI
  regression test for the default. `tools/feature_blockers.py` reads parts with `--jobs` (default 20), with per-part
  timeouts, memory caps and optional incremental JSONL output, so one difficult file cannot hold up
  or erase the rest of a full-folder census.
- Body and face colours from Parasolid `SDL/TYSA_COLOUR` / `SDL/TYSA_COLOUR_2` attributes are
  written as AP214 presentation styles in STEP, with identical RGB styles shared. Python and Rust.
- Body moves (`moMoveCopyBody_c`) convert to SolidCraft's move: translation and rotation are
  written as a rigid matrix, with the original translation-only form kept for identity rotations.
  Python and Rust. Independent body copies remain to be done.
- Ribs (`moRib_c`) convert to SolidCraft's rib: the wall's sides, thickness and free-edge profile
  are read from the rib's own faces in the part's solid (ported from cadkit-kernel
  `ck-swedit/src/rib.rs`, MIT; see THIRD_PARTY_NOTICES.md); its side and whether its ends run on
  to the body are chosen in the rebuild. Python and Rust.

### Fixed
- Fillets use only the edge set selected in the SolidWorks file (`tangent_chain: false`), rather than
  adding SolidCraft's tangent-propagated edges. PartT8 matches again through Python and Rust within
  the normal 300-second budget, restoring the 21-of-22 regression baseline (B-023). The match
  threshold and search timeout are unchanged.
- Straight, uniformly spaced `moCurvePattern_c` features now convert as linear patterns when the
  record uniquely references an unused one-line path sketch. The line and sketch plane supply the
  direction; count and spacing are required. Two public parts become fully decoded; unspaced and
  genuinely curved cases remain TBD. Python and Rust.
- Mid-plane extrudes (`moEndSpec_c` type 6) are read from the file and written as symmetric
  total-distance extrudes, with only the symmetric direction offered to the rebuild search.
  Other end conditions keep their previous behavior. Python and Rust; layout checked against
  public samples with help from cadkit-kernel.
- Linear patterns whose KeyWords contain one consecutive `FIX_n` spacing/count pair now read those
  values instead of becoming TBD. Two public parts, with five such patterns each, are now fully
  decoded. Ordinary `D1`/`D3` dimensions remain unchanged. Python and Rust.
- Through-all bosses no longer index a nonexistent previous feature when an imported body precedes
  them; the search checks `i > 0` before using it. All 12 GrabCAD crashes now return normal results,
  and three are exact rebuilds. The full 356-part result rises from 26 to **29 exact matches (8.1%)**,
  with no previous match lost.
- The Rust rebuild search no longer allocates every sketch-plane combination before starting:
  combinations are iterated lazily, like Python's `itertools.product`. One NIST part had
  293,932,800,000 combinations and previously exhausted memory in seconds.
- The main rebuild search budget is now 300 seconds in Python and Rust (was 240), matching the
  triage default. One previously timed-out regression part matches again.
- Revolves and revolved cuts are included at their own place in the sequential rebuild, and the
  material bounds account for later revolves. Previously the design writer emitted them but the
  rebuild skipped them. Python and Rust, with rebuild tests; older unread centrelines remain F-039.
- SolidWorks 2012 saves whose standard planes are kept in `Contents/Config-0` (the five NIST CTC
  2012 parts) now have their feature trees read: the stream's start number is the one that lets
  the most records be told apart. Feature names are read where the node tag's class number is past
  255 (0x81..), which brings in features the numbering found but didn't name (FTC 06/08/09 2015
  saves gain patterns, revolves, fillets; FTC 08 2015 now has no unconverted feature). Python and Rust.
- Sketches whose curve handles carry tags the stream's numbering doesn't give (the numbering
  drifted before the first sketch, and no sketch brings the handle classes in to learn them from)
  now read their lines and arcs: NIST FTC 06 (2018 and 2015 saves), FTC 08 and FTC 09 (2015).
  FTC 06's Boss-Extrude1 and Revolve1 convert. Python and Rust.
- Draft and Move Face (offset) convert: the angle or distance from the file, the faces (and a
  draft's neutral plane and pull) found from where they end up in the part's own solid; written
  as SolidCraft `draft` and `offset_face`, in Python and the Rust port.
- A cut that keeps its profile and takes the rest (SolidWorks' flip side to cut) is tried in the
  rebuild search, emulated as a cut of a large square with the sketch's loops as its holes.
### Fixed
- Hole Wizard holes whose placement sketch the record numbering missed now convert: KeyWords'
  placement sketches (`Type="Sketch"`, no `Dissectable`) are recovered, a 3D placement sketch's
  points are read from its own point records, and a hole's sizes are read past its 3D sketch
  (NIST FTC 06, 07, 09, 10).
- Features whose class tag has lost its high bit (the numbering ran past it: FTC 09 and FTC 08's
  2015 saves, the FrameBracket sample) are recovered by name instead of dropped; their first
  extrudes were missing from the tree.
- Fillet and chamfer edges whose own faces aren't numbered 1…N in order are read from the group
  each edge is written in (header `04 00 00 00 00 02 00 00`): FTC 09's chamfers (both saves),
  FTC 08's Fillet4/5, and 29 fillets and chamfers across the NIST and GrabCAD parts.
- A hole's placement sketch gets plane candidates from the hole's own cylinders in the part's
  solid (ported from cadkit-kernel's `hole.rs`, MIT OR Apache-2.0; see THIRD_PARTY_NOTICES.md):
  holes on a model face (FTC 09) no longer have only a standard plane to try.
- Parameter names that would start with a digit (Hole Wizard names such as `15/64 (0.23438)
  Diameter Hole1`) start with `_`: SolidCraft read the leading digits as a number and the hole
  failed with "unknown parameter".
- Chamfers of round edges (a hole's rim): their own cone faces in the part's solid say which
  edge (the one at the cone's radius, nearest the cone along its axis; hole bores, seams left
  out). The search tries a pattern's directions in order of how much they change the solid, so a
  direction that puts copies off the part comes last.
- Parameter values saved by SolidWorks 2012 (2 zero bytes after `FF FF FF FF`, not 4 and an
  empty text field): the five NIST CTC 2012 saves' Hole Wizard holes, fillets and chamfers convert.
- Fillet and chamfer edge groups whose four face references have wider, varying spacing now read
  sequentially, skipping header-shaped bytes inside a reference. NIST CTC 02's Fillet3 (both saves)
  and FTC 06's Fillet2 (2015 and 2018) convert. Python and Rust.
- Linear and circular patterns found by name (KeyWords `LPattern`, `CirPattern`) are recovered
  (FTC 06, 08 and 09's 2015 saves).
### Fixed
- Sketches in files saved before about 2010 are read: their point records are marked `FF FF 07 00`
  where later files write `FF FF 1F 00`. Of 149 parts blocked on sketch reading, 15 no longer have
  a sketch whose curves weren't read (71 to 56); 2 of them now rebuild to match their solid.
- An arc handle tag whose two-point curves all fail to find a centre is read again as the line
  class (the class numbering drifted by one; a hex bolt's edges): kept where fewer curves are left
  unread. Python and Rust.
- Where reading a sketch's curves from its points' handles leaves some unread, its curve records
  are read instead (with help from cadkit-kernel): each names its ends, and an arc or circle its
  centre, by position in the point list. In the 149-part set: unread-sketch parts 56 to 47, parts
  with an arc of no centre 38 to 22, none worse; the A2773 bolt now rebuilds to match.
- Split features (`moSplit_c`) go into the feature tree as SolidCraft's Split Body: the plane
  the record names (or a straight line of the sketch before it), keeping both pieces, the first
  or the second, chosen in the rebuild search (Python and Rust port).

### Changed
- STEP output is smaller (issue #1): point coordinates, knots and weights are written to 12
  significant digits (1e-9 mm on a metre-sized part) instead of 17; a curve or surface whose knots
  would become equal keeps them in full. The largest GrabCAD sample: 39.5 MB to 33.8 MB (-14%).
  Python and Rust writers both.

### Added
- Sketch planes: face plane references with a flag byte and no FF block are read, and shared
  sketches (`SketchN<k>`) take their base sketch's geometry and plane (55 of 93 plane-blocked
  parts now have every plane, was 8). Python and Rust.
- `tools/publish.py`: `check` finds personal data (home and cloud-folder paths, e-mail addresses,
  and the private names and words kept in a private folder outside the repository); `export`
  writes the repository into a clone of the public one with private names replaced by fixed
  aliases, then checks it. Nothing is committed or pushed by it.
- `tools/checks.py`: a check queue that follows a branch and runs the whole suite on each new
  commit in a checkout of its own (build, parity, tests, regression set, and the long sample run
  while idle), with a report per commit; `tools/rebuild_set.py` and `tools/convert_sample.py`
  run the regression set and the sample.
- `ROADMAP.md` and `CONTRIBUTING.md`: where help is most useful, which recent fixes need checking
  on more files, and the rules for contributing.
- The public repository's CI build and release workflow, version stamping and LICENSE.
- **Scale** (`moScale_c`) comes across as SolidCraft's scale: its x, y and z factors from the
  record (KeyWords lists no dimension for it), the point it scales about (the origin, the solid's
  centre of mass or the middle of its box) chosen by the rebuild check. Before a scale, the
  search's volume bounds and box check are off: the solid is still to change size.

### Fixed
- Lengths from KeyWords (thin extrudes, shells, domes, pattern spacings, threads) are in the
  document's units and rounded for display: they are now taken exact from the feature's record,
  so inch parts no longer come out 25.4 times too small.
- An extrude whose depth is only in KeyWords is built to that depth, not tried as through all.
- A sketch whose plane reference is written after it is tried on that plane too.
- The rebuild search no longer retries every combination of later sketches' planes when an early
  sketch's plane is wrong: plane sets that repeat a prefix that already failed are skipped.
- An extrude whose sketch isn't found is TBD (the plugin stopped on it).
- A partial build smaller than the part, with nothing left that adds material, is dropped: a
  boss read as a cut no longer passes because it changed the solid.
- An extrude whose sketch plane reads through the origin is also tried starting at a face of the
  body so far (SolidCraft's `start_offset`): sketches on faces whose plane isn't stored, or on a
  pocket's floor.
- An arc whose centre was read at the wrong point is given the sketch point that makes the lines
  meeting it tangent.
- A thin cut kept under the plain cut class gets its wall from KeyWords' `D5`.
- An extrude or revolve whose sketch has no curves read is TBD instead of building nothing.
- A boss whose sketch has a loop reaching past the part (a stray circle read with the outline) is
  also tried without it.
- Hole Wizard holes: a tapped hole's `Thread Major Dia.` where it has no drill diameter, and the
  `Diameter`, `Depth`, `C-Bore Diameter`, `C-Bore Depth` names some files use.
- A Hole Wizard hole whose record names no size takes it from its default name (`M3 Clearance
  Hole1`, `M3 Tapped Hole1`, `Tap Drill for M2 Tap1`) with the ISO 273 and ISO 261 tables.
- A Hole Wizard hole placed by a 3D sketch: its points are read and drilled on the plane through them.
- Every part is rebuilt in sequence: plain extrude-and-cut parts now also get a boss read as a cut,
  starts from a face and stray loops left out.
- A circle whose radius matches none of its sketch's circle dimensions is centred on the point at
  a dimensioned radius from its through-point.
- A fillet whose edge the file gives as one face twice (a cylinder's rim) is matched to that face's edges.
- An extrude whose sketch has no curves of its own (edges of the model it selects) is tried as an extrude of each
  flat face of the body so far, its sketch a projection of that face.
- Datum targets and coordinate systems are kept in the tree, making no solid.
- Fillet edges are found from the part's own face tags (with help from cadkit-kernel): the edge each
  fillet face of the saved solid rounds, whatever the sketch's curve numbering.
- Rolling-ball fillets whose ball fills both supports (a pipe bent round a corner) are built as the tube round
  their spine, and full rounds between parallel faces as half circles, instead of a fitted approximation.
- STEP knots a rounding error apart are merged.

### Changed
- Features kept in the tree that make no solid (unused sketches, reference axes, cosmetic
  threads, combines) are `kept` in the tree summary, and the plugin's import report lists them
  as information instead of among the features not converted.
- Sketch text says why it isn't converted: SolidWorks keeps the words, their size and place, not
  the letters' outlines, so SolidCraft's own lettering can't be matched to the solid exactly.

## [0.17.3] - 2026-11-23

A sketch's chain record is read, and a rebuild that doesn't match now says what shape its cause
has.

### Added
- **A sketch's chain record is read and kept.** `moSketchChain_c` — 196 parts write one, at the end
  of the sketch — is a `u16` count and then that many `u32` point ids: the points a chain runs
  through, in order, in the sketch's own numbering (Bucket's 12 are its 12 lines' points,
  spring_holder_v1's 10, PartT_7's 18, 19, 20, 17). Kept on `Sketch.chain`. It is a different
  numbering from the region's curves, which is why the two records looked unrelated. It does not
  settle F-047, and the lead is now spent: the points Bucket's and PartT_7's chains name but the
  reader lacks (3, 18), and Rocker Arm's missing arc ends (9, 11), have no record of their own
  anywhere in the sketch, so the file stores no position for them to be read from.

- **A rebuild that doesn't match is signed by the shape of its cause.** `verify.mismatch_signature`
  reads the numbers a candidate came out with and names the first thing to look at: too much
  material points at a loop taken as an island or a cut that didn't take, too little at a missing
  feature or a wrong direction, the same volume with a different area at a missing or wrong fillet
  or chamfer, and a box that moved on its own at the placement. A design that doesn't build is
  signed by what stopped it. `feature_check` writes it in the report's notes (`too much material
  (+12.2%): a loop is an island, or a cut didn't take`), and the closest attempt is kept
  (`verify.LAST`) so the numbers signed are the best the search reached, not its last try.

### Fixed
- **Opening a large pre-2015 file could take minutes.** Finding where its numbering starts
  numbered the whole feature stream for each of up to 600 starts; only the stream up to where
  `moRefPlane_c` is brought in decides it, so only that is numbered now (the same start on all
  33 old samples, which now read in 3.3 s together).
- **The rebuild search spun on parts built in sequence.** It stepped through every set of extrude
  directions (3 ** extrudes, billions for 20 extrudes) only to skip each, until the 240 s budget
  ran out; one set is taken now, as the directions are chosen feature by feature anyway.
- **The tests took hours and four failed.** The vault tests imported whole trees with the rebuild
  search on every part; they now import without it (the rebuild has its own tests), so they are
  quick and the same every run. `test_archive` failed to load under `discover`. All 80 tests
  pass in 94 s.

### Added (plugin)
- **`plugin/`: a SolidCraft importer plugin** (Rust, WebAssembly) that opens `.sldprt` files with
  their feature tree, checked against the part's own solid through SolidCraft's `evaluate`
  interface. A port of this converter: the same reading on all 199 sample parts, the same
  designs, the same rebuilds on the 22 compared. `plugin/build.ps1` builds `plugin/sw2sc.zip`.

### Results
- **Full feature check over `samples/slippad-solidworks` (35 parts) on 0.47.0:
  10 rebuilt and matching, 19 rebuilt without a match, 4 not fully decoded, 2 pre-2015**
  (`logs/survey-0.17.3.md`, `logs/feature-check-0.17.3.md`). Every part has the same result as
  0.17.2, part for part — what this release should do, since the chain is kept as data and
  nothing in the rebuild path reads it.
- The signatures are what the report gains: 8 of the 19 mismatches name the shape of their cause,
  the other 11 `no build to compare` (the search spent its budget before evaluating a candidate).
- F-047 is no further forward: its chain lead is spent (see the issue).

## [0.17.2] - 2026-11-23

A rebuild check now says which SolidCraft checked it, and refuses to be believed otherwise.

### Added
- **The kernel a rebuild used is recorded, and checked.** SolidCraft is built most days, and a
  check tool silently took whichever `solidcraft-cli` it found first — the installed 0.44.1
  while the checkout stood at 0.47.0. `verify.kernel_status` compares the CLI with the checkout
  beside it (its version, and the binary's build time against the checkout's last commit) and
  gives the reason when it is behind. `feature_check` and `rebuild_triage` write that line into
  their reports and warn on stderr; a conversion records it in the design's metadata
  (`rebuild_check`) and warns (B-022).

- **Sketch regions are read and kept.** A sketch's `moSketchRegion_c` names the curves of the
  region SolidWorks made, each with its tag resolved through the file's own class table
  (`Sketch.region`). Kept as data: the tag is `sgArcHandle` for circles too, so it does not by
  itself tell an arc read from one point from a circle (F-047, still open).

- **A tie between two 0.47.0 CLIs is no longer the installed copy's.** The app updates itself,
  so `find_cli` could take `C:\Program Files\SolidCraft` while the report named the checkout
  build. A build from a checkout now outranks an installed copy at the same version, an
  installed copy is reported stale, and `feature_check` passes the CLI it reports into the
  rebuild. It also prints each part as it goes instead of only at the end.

### Results
- **Full feature check over `samples/slippad-solidworks` (35 parts) on 0.47.0:
  10 rebuilt and matching, 19 rebuilt without a match, 4 not fully decoded, 2 pre-2015**
  (`logs/survey-0.17.2.md`, `logs/feature-check-0.17.2.md`). Against the 0.17.0 report, 11 parts
  that stopped on an unread feature now decode, and 4 more rebuild and match; none regressed.
- Refreshed to today's `main` (0.47.0, commit 1f8df8628) and rebuilt `solidcraft-cli`. Boom still
  rebuilds from its tree and matches its solid exactly; PartT8, bearing_3x6x2 and
  Top_modular_aperture_v2 still match. The idler arms' R1 outline fillet is still refused, now
  with the wall measured at 0.906 mm: their arc is right, and what SolidWorks rounds over the
  hole's face the kernel will not yet do.

## [0.17.1] - 2026-11-23

A hole at a rounded end came across as a lump.

### Fixed
- A sketch's loops are nested by each arc's real curve, not by its chord. A hole inside an arc
  that bulges outward (Boom's fourth pin hole, in a 2.275 mm round end) fell outside its
  outline and was extruded as an island: a solid lump where SolidWorks has a hole (B-021).

### Results
- Boom (CAT wheel loader) now rebuilds from its feature tree and matches its solid exactly:
  sketch, an extrude, a 4-edge fillet, a through-all cut and a pin — 4413.955 mm3, 4491.51 mm2.

## [0.17.0] - 2026-11-19

Chamfers and Hole Wizard holes come across, and features the file's numbering hid are found.

### Added
- **Chamfers** become SolidCraft chamfers on the edges SolidWorks chamfered: distance (`D1`) and
  angle or second distance, tried on both sides where the two differ.
- **Hole Wizard holes** become SolidCraft holes (SolidCraft has the feature: simple, drilled,
  counterbore, countersink), drilled at the hole's placement-sketch points, with SolidWorks'
  sizes ("Hole Dia.", "C'Sink Dia.", "C'Sink Angle" …) as model parameters. Blind or through
  all, and the side, are settled by the rebuild check.
- **Features KeyWords lists as extrudes, holes and cuts** (`<Extrusion>`, `<HoleWizard>`,
  `<Cut>`) are recovered by name when the record numbering misses them; an extrude KeyWords
  types as a boss or a cut is read as that. `moCut_c` reads as a cut-extrude.
- Parts with fillets, chamfers or holes are rebuilt feature by feature: each extrude only the
  ways that change the solid and keep it inside the part's own box, so parts with many
  extrudes no longer run out of tries.

### Fixed
- Six files crashed the reader after 0.16.0's recovery (a recovered feature had no record).
- SolidCraft names an extrude's far face `bottom` too; edges on it weren't found.
- Circles whose handle class the numbering doesn't know (one point per curve) are read.
- A hole's sketch follows the feature-id remap when the rebuild joins the converted part.

### Results
- 16 parts rebuild from their feature tree and match their solid (14 in 0.16.0), among them
  Top_beltSupportRim (a 70-degree chamfer) and Top_modular_aperture (Hole Wizard countersinks).

## [0.16.0] - 2026-11-19

Fillets come across as SolidCraft fillets, on the edges SolidWorks rounded.

### Added
- **Fillets** are read from the file: the radius (a model parameter, `Fillet1_D1`) and the
  edges, which SolidWorks names by the faces meeting there (a face swept by a sketch curve of a
  feature, an end face, an earlier fillet's face). sw2sc rebuilds the part up to the fillet in
  SolidCraft, lists its edges by SolidCraft's own names (`F5:side:l3|F5:top`) and works out
  which edges are SolidWorks': which sketch curve each SolidWorks entity number is, which end
  face is the start, consistently across all the part's fillets. The fillet is written with
  those edges and names, and the part is kept only if it still matches its own solid.
- **Features the record numbering missed** (88 fillets in the samples, and chamfers and others)
  are now found by their name from KeyWords' feature list, so they keep their place in the tree
  instead of disappearing; a missed fillet is read as any other.
- Sketch text marks its sketch TBD (it isn't converted yet).
- A part whose own solid imports as open faces (no volume) is checked by its area and box.

### Results
- 14 distinct parts rebuild from their feature tree and match their solid (13 in 0.15.1, now PartT8 too); none lost.
- PartT8 (griper robot) is the first part with fillets rebuilt from its tree: sketch, extrude,
  a 60-edge and a 12-edge fillet, matching its solid.
- The idler arms' outline fillet (R1 all round) is refused by SolidCraft ("not supported yet:
  the fillet is larger than the faces beside its edges allow"), so they keep their solid.

## [0.15.1] - 2026-11-19

### Changed
- **Offsets are SolidCraft offsets.** A SolidWorks Offset Entities now becomes SolidCraft's own
  associative offset (Sketch > Offset), driven by one offset dimension with the SolidWorks
  parameter (`Sketch2_D4`), instead of a parallel and a distance per line. solidcraft-cli makes
  the offset from the loop it follows; it's kept when its curves are the ones SolidWorks drew
  and the part still matches its solid, else the 0.15.0 constraints stay. Extrudes that used the
  loop use the offset's curves.

### Results
- Part K: one offset dimension holds the outer loop; the sketch is at 0 degrees
  of freedom, and D4, D3 and D2 each rebuild the part as SolidWorks would.

## [0.15.0] - 2026-11-19

Sketches stay where SolidWorks put them: construction lines, the origin and offsets come across.

### Added
- **Construction lines** are read from the sketch's segment records (where their numbering
  checks out against the curves already read) and written as SolidCraft construction lines,
  kept out of profiles. A centre rectangle keeps its diagonals, so the relations putting the
  origin on them now hold the sketch on the origin.
- **Offsets** (Sketch > Offset Entities, the `D4` of Part K): SolidCraft has no
  offset constraint, so each offset line is written parallel to its partner at a distance
  driven by the offset's parameter (`Sketch2_D4`), and each offset arc concentric with its
  partner and tangent to the lines it meets. Changing `Sketch2_D4` moves the whole loop.
- Revolves try construction lines (centrelines) first as their axis.

### Results
- Part K's sketch is fully constrained (0 degrees of freedom), centred on the
  origin, with the outer loop 3 mm off the inner one all the way round.
- The 13 parts that rebuild still match their solid; 121 constraints in all (was 93).

## [0.14.0] - 2026-11-19

Sketch dimensions and relations come across with the feature tree.

### Added
- **Sketch dimensions** become SolidCraft driving dimensions, each with a model parameter named
  after the SolidWorks one (`D1@Sketch2` is `Sketch2_D1`): distances between points, radii and
  diameters. Only dimensions SolidWorks lists for the sketch are used, and only where the stored
  value matches what it measures.
- **Sketch relations** become SolidCraft constraints: horizontal, vertical, tangent, parallel,
  perpendicular, coincident, point on a curve, midpoint, the corner where two lines meet,
  equal, collinear, concentric, symmetric, points level or plumb. A relation is written only
  when everything it names was read and it holds in the sketch; relations to projected model
  geometry (the origin, an axis, a model edge) are left out for now.
- **Extrude depths** are model parameters too (`Boss_Extrude1_D1`), so changing one in
  SolidCraft rebuilds the part.
- If a sketch's constraints ever made the rebuild differ from the solid, the part keeps its
  features without them instead of falling back to the imported solid.
- Revolves are read and tried (they don't rebuild to a match yet, so those parts keep their
  solid). The rebuild check uses the newest `solidcraft-cli` it finds, by its `--version`.

### Results
- The 13 sample parts that rebuild from their feature tree still match their solid, now with
  93 constraints and their sketch dimensions. Part K: 27 constraints and the
  dimensions D1 = 50, D2 = 150, D3 = R3 plus the 20 mm depth.

## [0.13.0] - 2026-11-19

Parts come across with their own feature tree where it is decoded.

### Added
- **Feature trees (F-006, in progress).** sw2sc reads a part's features from its own feature
  stream: sketches (points, lines, arcs, circles and the plane or face they are on), extrudes
  and cut-extrudes (depth, direction), added planes, and imported bodies. When every feature of
  a part is decoded and SolidCraft's `solidcraft-cli` is on the PC, the part is rebuilt from
  those features and kept only if its volume, surface area and size match the solid SolidWorks
  saved; the part then opens in SolidCraft as editable sketches and extrudes. Otherwise it keeps
  its exact imported solid, as before.
- Every part's design records its feature tree in the sw2sc metadata: each feature's name,
  kind, and whether it converted or is **TBD** (with the SolidWorks class it would need), in its
  place in the tree.
- Files from before 2015 and from 2015 on, in any language (feature names are not used).
- Tools for the work: `tools/feature_check.py` (rebuild and compare every part in some
  folders), `feature_stats.py`, `feature_blockers.py`, `feature_debug.py`, `feature_survey.py`,
  `archive_check.py`. How the format was worked out, wrong turns included, is in
  `logs/working-log.md`.

### Results
- Over the three sample sets (199 parts): 13 parts rebuild from their feature tree and match
  their solid; 71 are imported bodies (no tree in SolidWorks either) and convert as imports; 2
  rebuild but don't match yet; the other 113 keep their imported solid with their tree recorded
  and the unconverted features marked TBD. Most common TBD: fillets, revolves, chamfers, Hole
  Wizard holes, mirrors.

## [0.12.0] - 2026-11-18

Folders in the vault, and imports that check the folder first.

### Added
- **Folders** in the vault window: a folder tree beside the designs, with New folder, Rename
  and Remove, and a Folder picker in each design's details (or drag a design onto a folder).
  Folders sort what the window shows; files stay where the import put them, so links,
  releases and the next import keep working. They are kept in `folders.json` and each
  change is a Git commit. A design starts in the folder its SolidWorks file came from.
- **Copy the folder's other files too**: untick it (or `--designs-only`) to import only the
  SolidWorks files.

### Fixed
- An import now checks the folder first and asks before going on (B-011) when it is a
  personal or whole-drive folder (Documents, Desktop, the user folder), holds few SolidWorks
  files among many others, is very large, or is a different project than the vault holds
  (whose designs the import would remove). The command line refuses unless given `--yes`.
- SolidCraft's own lock files (`.~name.lock`) are no longer imported.
- An import never overwrites the vault's own `folders.json`, `roles.json` or `workflow.json`.

### Results
- An import of a whole Documents folder (17.2 GB, 18 SolidWorks files among 19,238) was
  stopped and its copies removed; the vault's history was untouched. The check now refuses it.
- On a copy of a 40-design vault, folders were made, designs moved (picker and API) and each
  change committed. Dragging could not be checked with the test browser.

## [0.11.0] - 2026-11-18

Open in the SolidCraft window you already have.

### Added
- **Open** and **Open in SolidCraft** send the design to a SolidCraft window that is already
  open, through its local control channel (`doc.open`), instead of starting another window.
  SolidCraft puts it in a new tab and only ever replaces a blank design. A new window starts
  when none answers: none open, the channel turned off, an older app, or a stale token.
- `"reuse_window": false` in `~/.sw2sc-gui.json` always starts a new window.

### Results
- Tests use a stand-in control server: open sent with the token, fallback on no app and on a
  refused token. The SolidCraft window open on this PC answered a read-only request on port
  27878 with its token file.

## [0.10.0] - 2026-11-13

Open designs in SolidCraft.

### Added
- **Open in SolidCraft** on the selected design in the vault window.
- **Open** on each release: the release is pulled out of Git into a temporary folder first,
  so you see exactly what was released; changes there don't touch the vault.
- The window finds the SolidCraft app on the PATH, in its install folders and in a build in
  `C:\dev\solidcraft`, and uses the newest one. The `solidcraft` entry in
  `~/.sw2sc-gui.json` picks one yourself. Only designs the vault lists can be opened.

### Results
- The SolidCraft desktop app 0.40.1 was built from source on this PC (Rust 1.98.0, about 16
  minutes). It opened the vault's `Assem4` with all 23 links found.
- From the window, Open started SolidCraft 0.40.1 on the design, and Open on release A started
  it on the pulled-out copy. A path outside the vault was refused.

## [0.9.0] - 2026-11-12

Approver roles.

### Added
- `roles.json` in a vault names the **admins** (they change the roles) and the **approvers**
  (they release and reject). Anyone can still submit and start a new revision.
- **Four-eyes** rule (optional): an approver can't release something they submitted. A
  whole-assembly release then can't submit and release in one go; it lists what blocks it.
- Who is acting is the logged-in account (`DOMAIN\user` on Windows), never a typed name, in
  both the window and the command line. History records that account.
- A vault without roles stays open, as before. The first person to set roles up becomes the
  first admin. A vault always keeps at least one admin.
- Every change to the roles is a Git commit.
- Command line: `vault roles <vault>` shows them; `add-approver`, `remove-approver`,
  `add-admin`, `remove-admin` and `four-eyes on|off` change them.
- Window: "You are ..." with your roles; a Roles panel (admins can add and remove people and
  turn four-eyes on or off); Release and Reject show only for approvers, and everyone else
  sees who the approvers are.

### Changed
- `--by` is gone from the command line: the account is taken from the system.
- A damaged `roles.json` blocks releasing until it is fixed, rather than opening the vault.

### Limits
- This guards against mistakes, not against someone determined: anyone who can write the
  vault's files can change them. Git history shows any such change.

## [0.8.0] - 2026-11-12

Release a whole assembly.

### Added
- **Release with everything it contains**: releases an assembly and every part and
  subassembly in it that isn't Released yet. Parts go first, then the assemblies that use
  them. Items In Work are submitted and released in the same step, and their history says so.
  Items already Released are left at their revision.
- **Submit with everything it contains**: moves the assembly and everything in it that is In
  Work to In Review, for a team that reviews before releasing.
- Both show what they will do first and change nothing until confirmed. Both are all or
  nothing: one blocked item (Obsolete, or failed to convert) stops the whole step.
- One Git commit for the whole step, and a Git tag for each item released.
- Command line: `vault release-all` and `vault submit-all`, with `--dry-run` to preview.

### Changed
- The workflow checks a step, applies it in memory and records it once, so a single release
  and a whole-assembly release are recorded the same way.

### Results
- Slip-Pad `Assem4`: 40 items released in one step (one commit, 40 tags). After one part
  changed, the next release of `Assem4` released only the 4 items at rev B and left 36 alone,
  done from the window.

## [0.7.0] - 2026-11-12

Release states.

### Added
- Every part and assembly in a vault has a state and a revision: In Work, In Review,
  Released (and Obsolete when it leaves the source folder). `workflow.json` keeps them.
- Actions: submit (In Work to In Review), reject (back to In Work, with a reason), release
  (In Review to Released), and revise (Released to the next revision, In Work). Revisions
  count A, B ... Z, AA; a SolidWorks revision property is the first label when it has one.
- Rules: an assembly can't be released until everything it contains is Released.
- Import keeps the states. An item that changes, or that contains an item that changed, goes
  back to In Work; if it was Released, its next revision starts.
- Each change records who, when and a comment, and is a Git commit. Each release is also a
  Git tag, and `vault get` (or **Get this release** in the window) writes that release and
  everything it contained, exactly as released, to a folder.
- Command line: `vault status`, `vault submit`, `vault reject`, `vault release`,
  `vault revise`, `vault get`.
- Window: State and Rev columns; on the selected item, the action buttons with a comment and a
  name, what still blocks a release, each contained item's state, the state history and the
  releases.

### Fixed
- The window's server no longer shares its port with another server (B-017).

### Results
- Released the idler assembly and its four parts, then changed one part in the source. The
  re-import moved the part and the assembly to rev B In Work and left the other parts
  Released. Release A came back byte for byte, and SolidCraft found all its links unchanged.

## [0.6.0] - 2026-11-12

Vault window.

### Added
- `Vault.cmd` (double-click) or `python -m sw2sc gui` opens the vault window in the browser.
  It runs on this PC only: it listens on 127.0.0.1 and needs a token made for each run.
- Import a folder: Browse buttons open Windows' folder dialog, the options match the command
  line, and the import shows its progress. The last folders are remembered.
- Vault contents: search by name, part number or description, sort any column, and select an
  item to see its properties, everything it contains (with quantities through every level),
  where it is used, its conversion notes and the import history. Show in Explorer opens the
  vault or a design.
- `vault import --embed-subassemblies` keeps subassemblies inside each assembly, as before 0.5.0.

### Results
- Driven in a browser: imported the Slip-Pad tree into a new vault from the window, searched,
  and followed where-used and contains links. Requests without the token, with a wrong token
  or from another host name are refused (tested).

## [0.5.0] - 2026-11-12

Linked subassemblies.

### Added
- In a vault, a subassembly is linked to its own design instead of being repeated inside
  every assembly that uses it. It is one linked component, the form SolidCraft's Insert Design
  gives a linked assembly. Its geometry is a STEP assembly that places each of its parts with a
  mapped item (`stepasm.py`); a part placed many times is stored once in it.
- Assemblies import bottom-up, so each subassembly's design exists before its parent links to
  it. A loop between assemblies is reported and left embedded.
- Re-import follows the chain: a changed part reconverts its subassemblies and every assembly
  above them, and nothing else.

### Results
- Slip-Pad `Assem4`: 23 components instead of 39, 4 subassembly links. SolidCraft 0.40.1 opens
  it with no errors, finds all 23 links, and Update Links reads them all.
- `vault bom` multiplies through levels: 4 bobbin assemblies x 4 bearings = 16 bearings.
- GrabCAD tree: 167 designs, none failed. In the wheel loader, steam engine and office-suite
  assemblies SolidCraft finds every link (subassemblies included) and Update Links fails none.

### Limits
- SolidCraft shows a linked subassembly as one part today (F-022). Its parts stay listed in
  `vault.json`, `vault bom` and `vault where-used`.

## [0.4.0] - 2026-11-12

Vault import.

### Added
- `sw2sc vault import <source> <vault>`: converts a folder tree into a vault of SolidCraft
  designs. Folders are mirrored, each part and assembly becomes its own design, assemblies
  link to their part designs with SolidCraft's own link format, and other files are copied.
- `vault.json` and `VAULT.md`: the index of properties, revisions, uses and where-used.
- Git history: each import is one commit. Running it again converts only the changed files
  and the assemblies that link to them.
- `sw2sc vault where-used` and `sw2sc vault bom`, through all levels of nested assemblies.
- `docs/vault.md`.

### Changed
- STEP text no longer carries the time it was written, so the same part always gives the
  same design and an unchanged part shows no change in Git.
- A referenced part found in several folders resolves to the copy nearest the assembly.
- The validator checks design links.

### Results
- Slip-Pad tree: 40 designs in about 10 seconds. SolidCraft 0.40.1 finds every link, sees it
  as unchanged, and Update Links reads all of them.
- GrabCAD tree (7 projects): 167 designs and 100 other files, none failed. In the wheel-loader
  assembly SolidCraft finds all 15 links.

## [0.3.0] - 2026-11-12

Fillets.

### Changed
- Rolling-ball fillet surfaces are built from their definition instead of fitted through
  boundary points: the spine is solved to lie exactly at the blend offsets from both supporting
  surfaces, and each cross-section runs between the spine point's feet on those surfaces.
- Closest-point projection for every surface type, including fillets on fillets, cliff-edge
  fillets (a zero-radius blend stands for the cliff edge) and offsets.
- B-spline supports are continued along their border tangents, since a fillet can run past the
  patch its support is stored on.
- Intersection-curve edges are densified and each point is put exactly on both surfaces.
- Exact B-spline edge curves are trimmed to the piece the edge uses.

### Results
- In a 4-part check, fillet faces more than 0.1 mm from their edges went from 72 of 85 to 0.
- SolidCraft 0.40.1 reads 296 of 399 solids as closed (was 273); 142 of 185 part files come in
  fully closed (was 136). 42 of the remaining open solids are one part (Tyre, B-012).

## [0.2.0] - 2026-11-12

Geometry: parts now carry their solids.

### Added
- `parasolid.py`: reader for the Parasolid neutral-binary data inside SolidWorks parts, written
  from the published XT Format Reference, including the per-file schema edits newer versions use.
- `xtgeom.py`: Parasolid nodes to a neutral B-rep. Exact for planes, cylinders, cones, spheres,
  tori, B-spline surfaces and curves, lines, circles, ellipses, and offsets of those. Fitted
  B-splines for intersection curves, curves on surfaces, rolling-ball blends, swept and spun
  surfaces.
- `step.py`: STEP AP214 writer (millimetres). `nurbs.py`: evaluation, interpolation, trimming.
- `geometry.py`: finds bodies in `Config-N-Partition` and in `FeatureBodies/LocalBodies`
  (newer files keep one Parasolid part per body there).
- Each part component gets an Import feature holding its STEP text. `--no-geometry` skips it.
- `tools/check_steps.py` opens every STEP file in SolidCraft's CLI; `tools/selfcheck.py`
  measures edge-to-surface gaps without SolidCraft.

### Fixed
- ZLB streams over 1 MiB are split into chunks; all chunks are now read (B-006).

### Results
- All 186 sample part geometries parse to the last byte; 185/185 parts with geometry export to
  STEP and open in SolidCraft 0.40.1 without errors.
- SolidCraft reads 273 of 399 solids as closed bodies; 136 of 185 part files come in fully
  closed. The rest open as surfaces or with faces missing (see B-007 to B-010).
- 34,207 faces converted: 1,184 are fitted approximations, 28 left out.

## [0.1.0] - 2026-11-11

First version: structure migration.

### Added
- Clean-room readers for both SolidWorks containers: pre-2015 compound files (`cfb.py`) and the
  2015+ record format (`swfile.py`).
- Assembly tree from `COMPINSTANCETREE`: nested subassemblies, shared definitions, instance
  numbers, placements, hidden/suppressed/virtual/BOM flags.
- Feature tree, material and configurations from `KeyWords`.
- Custom properties from `docProps/custom.xml` (2015+) and OLE property sets (older).
- SolidCraft writer (format `solidcraft/28`): components, occurrences, hidden placements,
  component metadata and properties.
- Validator mirroring SolidCraft's open checks (`validate.py`).
- CLI: `convert`, `inspect`, `survey`. Unit tests.

### Results
- 207/207 sample files (40 Slip-Pad, 167 GrabCAD; 111 pre-2015, 96 2015+) convert and validate.
  See `logs/survey-0.1.0.md`.
