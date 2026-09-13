# M15.2 Semantic Resolution, Precision Editing & Technical Entity Audit

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Baseline and scope

M15.2 is corrective work on the existing DMD semantic and physical pipelines. It does not introduce a second exporter or mutate imported SVG source geometry. The automated baseline before this work was 1,244 passing tests. DoomEdit and `dmap` remain the authority for final engine acceptance.

## Semantic resolver

Room–Corridor contact now resolves as `AUTHORITATIVE_BOUNDARY`: the Room retains its structural wall while the coincident Corridor boundary interval is marked for suppression. Each interval records owner, peer, source edge, XY segment, Z interval, disposition and imported/native provenance.

Corridor–Corridor overlap resolves as `MERGED_REGION` under `AUTO_OPTIMIZED`; exact duplicate Corridors retain both semantic sources while one physical duplicate is suppressed. `PRESERVE_DOUBLE_WALL` disables that suppression. Room–Room overlap resolves as `PRESERVE_PARTITIONS`; no automatic union or passage is created.

The physical proposal stage only suppresses sources named by an explicit exact-overlap decision. Invalid geometry is not silently discarded and therefore still blocks the whole transaction.

Current limitation: the interval model and policies are authoritative, but general polygonal union and arbitrary multi-interval wall materialization remain conservative. DMD does not claim complete Boolean construction for every rotated or concave Corridor intersection.

## Openings and Corridor termination

`PASSAGE` begins at playable floor Z and preserves a lintel at least as deep as the participating wall thickness. `FULL_HEIGHT` is an explicit alternative. A free, axis-aligned rectangular Corridor uses the native orthogonal shell builder and receives flat caps at both free ends; this removes the diagonal residual caused by routing a trivial rectangle through polygon miter reconciliation.

## Free camera

The old renderer used a fixed 420-pixel focal length and multiplied it by navigation zoom. This mixed movement and lens state and made aspect changes visually inconsistent. DMD now stores a vertical FOV (default 75°, supported UI range 50–100°), derives focal length from viewport height, separates wheel movement from FOV, and clips against explicit near/far distances.

## Editing and technical entities

Brush editing exposes OBJECT and NODE as the primary modes. NODE changes component selection and is not Ungroup. Group/Ungroup and Lock/Unlock are contextual operations. Selection dimensions are available in SVG and physical orthographic views. Smart alignment adds center and edge candidates but never lets a zero-correction guide mask a more useful vertex/edge snap.

Lights are selectable and movable as OBJECT entities in Top, Front and Side projections. Origin and radius remain independent, persist through `.dmd`, and use undoable commands. Auto Light Set V1 creates a non-mutating proposal, applies dimension/height-aware spacing, exposes coverage status, and commits the accepted set as one undo transaction. It is intentionally not a photometric simulator.

Creating or selecting a Visportal adds/selects only its own technical physical object; it does not replace or filter unrelated brush models.

## Validation

Run:

```powershell
$env:PYTHONPATH='src'
# Historical generator is not distributed; use the maintained regression tests.
.\.venv\Scripts\python.exe -m pytest -q
```

Generated fixtures and the machine-readable manifest live in `[historical local artifact; not distributed]`. Load each representative map in DoomEdit, save it, run `dmap`, and record `.proc`/`.cm`, leak, degenerate-brush and fatal-geometry results before marking engine validation complete.

## Semantic blocker correction

Manual validation exposed that the first M15.2 fixtures were constructed from independent raw `room()` shells. The runtime proposal also classified `MERGED_REGION` and shared intervals without making those results authoritative inputs to Corridor HOLLOW generation. Room/Corridor openings were applied to the Room, while the Corridor was reconstructed afterward from its complete raw boundary. Corridor intersections therefore retained internal walls.

The corrected runtime order is:

```text
Authored geometry
→ explicit semantic-pair dispatch
→ shared-boundary and overlap resolution
→ ResolvedCorridorConstruction
→ partitioned floor/ceiling regions + exterior boundary segments
→ Room opening segmentation
→ HOLLOW brush materialization
→ Brush Safety
```

`ResolvedCorridorConstruction` records source-owned floor regions and split boundary segments classified as `EXTERIOR_BOUNDARY` or `MERGED_INTERNAL_BOUNDARY`. Floors and ceilings are partitioned across overlapping Corridor sources; only union-exterior segments generate walls. Room polygons participate only as authoritative blockers for Corridors with an actual `AUTHORITATIVE_BOUNDARY` relationship. Source vectors are unchanged.

Room/Corridor AUTO now uses the complete usable shared interval, suppresss the coincident Corridor boundary before brush generation, and segments the authoritative Room wall into side fragments and lintel. Room/Room pairs are explicitly excluded from AUTO opening generation. `PRESERVE_DOUBLE_WALL` bypasses Corridor union materialization.

Automated occupancy assertions verify zero wall intersections through the Room/Corridor passage and zero center obstruction in a Corridor cross. Minimal fixtures now include centered and partial-side connections, Room–Corridor–Room, cross, T junction, arbitrary angle, connected/free end, Room adjacency, and Preserve Double Wall. Engine status remains pending until these regenerated maps are revalidated in DoomEdit and `dmap`.
