# M15.4 Authoring & Runtime Consolidation Report

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Revision

Commit: uncommitted working tree
Branch: pending final audit
Date: 2026-08-30

## Baseline

Automated baseline before M15.4: 1320 passed, 0 failed.
Engine baseline: `ENGINE_VALIDATION_PASS` (10/10 MAPs, zero fatal or degenerate geometry errors).

## Previous False Confidence

M15.3B mixed unit, command and a small number of widget tests. Most Brush
transform assertions invoked `TransformPhysicalGroupsCommand`,
`ExtrudeSemanticProfileCommand` or viewport methods directly. Those tests
proved geometry and undo services but bypassed the actual focus owner,
QAction/QShortcut precedence, active workspace, Tree selection and viewport
event path. Even the initial QTest coverage sent keys directly to an already
focused viewport. It therefore could not detect failures that occur after the
user clicks Project Tree, Inspector or Tools.

Gate A found that Delete/Undo/Redo were window QAction shortcuts while modal
keys lived in viewport `keyPressEvent`. This split routing could steal editing
keys from text/numeric controls and could make runtime behavior depend on the
current focus widget. It also made Undo Create look superficially like Delete.

## Gate A — Runtime Input, Selection, Delete & Undo

Status: PASS (automated Qt runtime); manual sequence remains required.

Routing now uses a window-level editor event filter:

1. Text and numeric editors retain native Delete/Undo.
2. Delete outside an editor dispatches `MainWindow.delete_selected()`.
3. Ctrl+Z exclusively calls `QUndoStack.undo()`.
4. Ctrl+Shift+Z and Ctrl+Y call redo.
5. G/R/S/E/X/Y/Z/Enter/Esc reach the active viewport when Tree, Inspector or
   the visible Tools page owns focus.
6. A focused viewport continues receiving its native event directly.
7. Forwarding occurs only at the focused event receiver, preventing a
   propagated key event from being routed back into the viewport recursively.
8. The application-level filter is removed when its MainWindow closes, so
   successive editor windows do not retain stale Qt routing state.

Viewport and Tree already share stable SemanticObject, PhysicalObject, Brush
and TechnicalEntity IDs through `SelectionService`; Gate A tests now exercise
that mapping by selecting the created physical object through the real tree.

Qt runtime coverage (`test_m15_4_gate_a_runtime_input.py`):

- Mouse-created Brush through the actual Brush viewport.
- Project Tree selection using a real mouse click.
- Delete creates a distinct second undo transaction after Create.
- Ctrl+Z restores the deleted Brush.
- Ctrl+Shift+Z deletes it again.
- G routes from Tree, Inspector and the visible Tools control.
- QLineEdit keeps Delete and Ctrl+Z without mutating the Project.

Result: 5 passed, 0 failed.

Focused compatibility regression:

- Gate A runtime input
- M15.3B axis constraints and modal confirm/cancel
- M14.16 clipboard shortcuts
- advanced visual transforms and snapping

Result: 44 passed, 0 failed.

Manual Gate A sequence:

1. Create a Brush with the Brush drawing tool.
2. Select it once in the viewport, then repeat from Project Tree.
3. Press Delete and verify both model and viewport remove it.
4. Press Ctrl+Z and verify exact restoration.
5. Press Ctrl+Shift+Z and verify removal.
6. Focus Inspector name/numeric fields; verify Delete and Ctrl+Z edit the
   field rather than project geometry.
7. Focus Tree, Inspector (outside a field) and Tools; verify G begins Move.

## Current Status

`M15_4_BLOCKED`

Gate A remains closed. The continuous B–N campaign produced the matrix below.
Do not publish and do not begin M16.

## Continuous Gate B–N Campaign

### Gate B — Brush Transform: FAIL

Qt runtime coverage added in
`test_m15_4_gate_b_brush_transform_runtime.py`: 8 passed. A real Brush can now
be moved with G using Grid 8/16/32 or arbitrary unit displacement when Grid
Snap is disabled. G+X, one-step Undo/Redo, R/S Enter commit, Esc exact cancel
and Brush Safety are exercised through the real viewport.

Two runtime defects were fixed: Brush Mode now receives the shared SnapService,
and non-interactive selection overlays no longer intercept the second click of
a modal G gesture. Gate B nevertheless fails its complete contract because the
Inspector displays physical bounds read-only and does not provide authoritative
Position XYZ, Rotation XYZ and Scale XYZ physical editing.

### Gate C — Components: FAIL

Object/Brush/Face/Edge/Vertex choices are visible. Component command services
exist, but viewport picking only resolves group or Brush IDs. `selected_component`
is assigned only by direct `select_component(index)` calls; Face, Edge and
Vertex cannot be selected and mutated through the required real viewport route.

### Gate D — Extrude / Clip / Split / CSG: FAIL

The geometry services and undoable commands pass their regression tests,
including safe subtract, intersection, merge rejection, split and face
extrusion. Runtime UX remains fixed-step (`Clip X at center`, `Split X at
center`, `Extrude Selected Face · 16 u`) and has no clipping-plane preview,
Keep Front/Back/Both or interactive Target/Cutter assignment. Missing operands
produce diagnostics, but the required interaction is absent.

### Gate E — Technical Entities: FAIL

Point and projected Light data, export, unique naming, commands and Auto Light
services pass automated tests. Brush viewport renders Light helpers. Player
Spawn creation/visualization is absent; Visportal creation is a physical
proposal rather than the complete selectable/persistent runtime lifecycle, and
the viewport does not render it as an editable technical helper.

### Gate F — SVG Profiles in Brush Mode: PASS

Brush Mode exposes `Show Semantic Profiles`. Profiles render with distinct
purple dashed styling, retain SemanticObject identity, accept planar G/R/S and
E with signed X/Y/Z extrusion. Convex and supported concave results become safe
Brush geometry with EXTRUDED_PROFILE provenance while the semantic source is
retained. Invalid/unsupported extrusion rejects explicitly.

### Gate G — SVG Authoring: PASS

The grouped SVG/Profile regression is 87 passed. It covers shared shortcuts,
clipboard, planar axes, visual transforms, grid/snap, node movement, advanced
snap and sticky-vector regressions. Changes commit into authoritative semantic
footprints rather than render-only transforms.

### Gate H — Corner Radius: FAIL

Rounded Rectangle creation stores parametric radius metadata, but no Node Mode
corner selection + Radius preview/commit/cancel command exists. There is also no
physical edge Radius/Segments operation producing validated convex Brushes.

### Gate I — 2.5D UI Consolidation: FAIL

Preview freshness and immutable proposal commit are covered and PREVIEW_STALE is
enforced. The current Tools workflow still exposes dense state and a dominant
Generate action; it has not been reduced to the required primary information
set with all technical construction/material defaults moved into Advanced,
Problems and Output.

### Gate J — Deck from Selection: FAIL

Deck, stacked-deck and connector services exist, but there is no shared
discoverable `Create Deck from Selection` command from SVG and Brush Mode, no
Automatic Safe / Above Previous / Manual placement UI, and no tested reusable
selection API establishing the required second-deck safe margin.

### Gate K — Panel / Layout Recovery: PASS

Existing runtime tests cover panel visibility, maximize/reset independence and
spatial layout recovery. View menu dock actions restore Project, Inspector,
Tools, Materials, Problems, Output, History and Import Review. Reset operates
on UI state and does not mutate Project data or undo history.

### Gate L — Safety / Validation UX: FAIL

Brush Safety, locking and conservative repair services pass automated tests.
The visible Safety page still mixes Hide/Show, Rebuild and repairs, and lacks
the required primary `Validate Selection` and `Validate Physical World`
actions/results. Repair is explicit, but the requested validation-first UX is
not implemented.

### Gate M — Performance / Volume→Shell: FAIL

There is no complete real-pipeline stage instrumentation for normalization,
resolvers, extrusion, hollow, decomposition, candidate, safety, proposal,
viewport, commit and totals over the required scale fixtures. `StructuralShell`
is currently a Brush collection only. No ExtrudedSemanticVolume,
SIMPLE_VOLUME_SHELL strategy or structured inset failure diagnostics exist.

Decision: `KEEP_CURRENT`. This is a conservative non-promotion decision, not an
assertion that CURRENT outperformed an implemented alternative. HYBRID and
VOLUME_SHELL_DEFAULT cannot be justified without physical equivalence,
performance and dmap evidence.

### Gate N — Integrated Runtime / Engine: BLOCKED

1333 tests collect successfully. Focused campaigns pass: Gate A/M15.3B and
related input/transform regressions 44/44; Gate B runtime 8/8; grouped B–E
services 67/67; F/G regressions 87/87; I–L supporting regressions 35/35.
The monolithic suite terminates with a native Windows/Qt access violation before
pytest emits its final summary, so the required zero-failure full-suite receipt
does not exist.

The existing engine receipt remains ENGINE_VALIDATION_PASS: 10/10 MAPs, `.proc`
and `.cm` present where applicable, zero fatal/degenerate errors, and zero leaks
in the required sealed reference fixtures. No new representative M15.4 engine
campaign can be claimed while required B–M runtime products are absent.

## Final Gate Matrix

| Gate | Scope | Automated | Runtime Qt | Engine | Status |
|------|-------|-----------|------------|--------|--------|
| A | Input/Selection/Delete | PASS | PASS | N/A | CLOSED |
| B | Brush Transform | PASS | FAIL | N/A | FAIL |
| C | Components | PASS | FAIL | N/A | FAIL |
| D | Edit/CSG | PASS | FAIL | PASS baseline | FAIL |
| E | Technical | PASS | FAIL | PASS baseline | FAIL |
| F | Profiles in Brush | PASS | PASS | PASS baseline | PASS |
| G | SVG | PASS | PASS | N/A | PASS |
| H | Corner Radius | FAIL | FAIL | N/A | FAIL |
| I | 2.5D UI | PASS | FAIL | N/A | FAIL |
| J | Deck from Selection | FAIL | FAIL | N/A | FAIL |
| K | Layout Recovery | PASS | PASS | N/A | PASS |
| L | Safety/Validate | PASS | FAIL | PASS baseline | FAIL |
| M | Performance/Volume Shell | FAIL | N/A | FAIL | FAIL |
| N | Integrated Validation | BLOCKED | BLOCKED | PASS baseline | BLOCKED |

## One Human QA Checklist

1. Confirm perceived G/R/S movement quality with Snap off and Grid 8/16/32.
2. Confirm Profile visibility and selection discoverability in Brush Mode.
3. Review SVG node editing, handles, multi-selection and sticky-vector behavior.
4. Review panel closing/reopening, dock placement and Reset Interface recovery.
5. Review 2.5D information density and perceived Preview/Generate latency.
6. Do not attempt to approve component picking, interactive Clip, complete CSG
   operands, Player Spawn, Corner Radius, Deck from Selection or Safety-first UX
   until their FAIL items are implemented.

Final milestone status: `M15_4_BLOCKED`.

## M15.4-R Corrective Checkpoint

Status remains `M15_4_BLOCKED`; this is an implementation checkpoint, not the
final M15.4-R matrix.

### P0 — Qt lifecycle: PASS

Root causes were cumulative. `MainWindow.closeEvent` existed twice, so the
later layout-saving definition replaced event-filter cleanup. Closed windows
remained retained by QApplication together with active timers. Repeated
aborted diagnostic processes then remained alive long enough to write fixture
autosaves; later offscreen tests opened an invisible recovery dialog and
appeared to crash/hang.

The close boundary is now unique: it saves layout, stops document/navigation
timers, removes the application event filter and delegates once to Qt. A
50-window lifecycle stress test verifies stopped timers and destroyed QObject
instances. Orphan diagnostic processes and their temporary recovery files were
removed.

Receipt: 1334 passed in 70.53s, pytest exit code 0, ordinary final summary.

### Gate B — Brush Transform: PASS

Root cause: Brush Mode did not receive shared SnapService; selection overlays
could intercept the second modal click; physical Inspector fields were
read-only and semantic-only.

The Inspector now distinguishes geometry-derived Bounds Min XYZ from explicit
Rotation delta XYZ and Scale multiplier XYZ. Numeric edits calculate a real
world transform and dispatch through TransformPhysicalGroupsCommand or
TransformPhysicalBrushesCommand. No persistent fake position/rotation/scale
metadata was added. Undo restores exact planes.

Receipt: 13 Qt runtime tests passed.

### Gate C — Components: PASS

Root cause: component services existed, but viewport picking returned only
group/Brush IDs and `selected_component` could only be populated by a direct
index helper.

`ComponentRef` now contains physical owner, Brush ID, component type,
geometry-derived stable ID and a transient topology index. SelectionService is
authoritative. Orthographic hit testing selects nearest visible Face, Edge or
Vertex using screen-space tolerance; the viewport renders the selected
component. G creates one MovePhysicalFace/Edge/Vertex command and clears the
reference after topology mutation.

Receipt: protected A/axis/profile plus Gate C runtime campaign, 35 passed.

### Remaining corrective work

Gates D, E, H, I, J, L, M1 and N remain open. Protected F, G, K, M2
KEEP_CURRENT and engine 10/10 have not been reclassified.
# Gate D — Interactive geometry closure (M15.4-R2D)

Status: `GATE_D_PASS`.

- Face Extrude remains modal (`E` from a real selected Face), previews without mutation, and commits as one Undo command.
- Clip and Split now acquire an arbitrary line in an orthographic viewport and derive one shared `ClipPlane`. Front/back previews are explicit; Clip supports Keep Front, Keep Back, and Keep Both. Enter/LMB confirmation and Esc/RMB cancellation share the modal interaction contract.
- The physical clipping implementation prunes superseded source planes and validates every result through `PlaneSolidService`; invalid, empty, or non-crossing results are rejected explicitly.
- CSG Subtract now uses stored Target/Cutter operands, exposes Swap, and no longer derives semantic order from selection order. Shell thickness is user-settable.
- Brush Tools are grouped as Create, Transform, Edit, CSG, Technical, and Validate. Fixed-step Clip/Split/Extrude controls were removed from the primary UI.
- Permanent evidence: `tests/test_m15_4r2_gate_d_interactive_geometry.py`; protected Gate B/C/lifecycle bundle: 25 passed.
- Canonical engine fixture: `[historical local artifact; not distributed]` (9 brushes, 46 planes). Real Doom 3 `dmap`: 1 area, 0 leaks, `.proc` and `.cm` generated, no degenerate/fatal geometry.
# M15.4-R2E Gate E Technical Entity Checkpoint

Status: `GATE_E_PASS`; next authorized checkpoint: `M15_4_R2_CONTINUE_TO_GATE_H`. Overall milestone remains `M15_4_BLOCKED`.

## Root causes and reused architecture

The pre-Gate-E implementation mixed four maturity levels: Player Spawn was an implicit exporter-only entity; Point and Projected Lights had services and persistence but fixed-position UI creation; Visportal was only a transient PhysicalProposal; and the Tree/Inspector treated all technical data as a flat light-like record. Gate E retained the existing technical extension, `SelectionService`, `SnapService`, canonical exporter, Create/Move/Delete commands, and M15 Visportal surface policy. No parallel selection, snapping, semantic, or MAP export pipeline was introduced.

## Implementation

- `TechnicalEntityService` now creates authoritative Player Spawn, Point Light, Projected Light, and Visportal records with stable IDs, canonical classnames, origins, specialized properties, and provenance.
- The Technical tab owns real placement controls. Placement is modal, uses orthographic viewport coordinates and shared Grid Snap, selects the created ID, updates Tree/Inspector/helpers immediately, and cancels without an Undo entry.
- Technical helpers are editor-only. Player Spawn uses a 32×32×74u reference volume and forward direction; Point Light shows its radius; Projected Light derives its helper from exported projection vectors; Visportal shows a dedicated translucent plane. Only the Visportal-owned portal surface enters worldspawn.
- Tree selection is grouped under Technical / Player Spawns / Lights / Visportals and resolves the same IDs as viewport picking through `SelectionService`.
- Common technical origin commands drive G and numeric Inspector edits. Player/Projected R is a Z-yaw modal operation; Player S is rejected as `PLAYER_SPAWN_SCALE_NOT_SUPPORTED`. Point radius and Player yaw edits are authoritative and undoable.
- Visportal has a stable authoring record linked to a physical object by `technical_owner_id`. Its specialized create/move/delete commands validate ownership and affect only that owned portal surface; nearby walls, openings, and unrelated brushes are untouched.
- DMD V1 persistence reuses the existing extension round-trip; helpers are reconstructed, never serialized. The canonical exporter suppresses its implicit spawn when an authored Player Spawn exists, exports Player angle/origin and both light variants, and skips Visportal authoring metadata while exporting its owned technical surface.
- Structured validation covers invalid technical class/origin, Player origin/intersection warnings, invalid light radius/projection, invalid portal plane/owner, and unsupported operations.

## Evidence

- Focused visible Qt/runtime/export campaign: `11 passed`.
- Protected P0/A/B/C/D/F/G/K representative campaign: `83 passed`.
- Full suite: `1363 passed in 94.99s`; failed `0`, skipped `0`, exit code `0`, native Qt crash `0`.
- Gate E canonical fixture contains 7 world brushes, 4 engine entities, 32 planes and 1 areaportal. Real Doom 3 dmap produced 1 flooded leaf, 0 leaks, no degenerate/fatal geometry, plus `.proc` and `.cm`.
- Gate D engine regression remained exact: 9 brushes, 46 planes, 10 flooded leafs, 0 leaks, `.proc` and `.cm` present.

## Gate E matrix

| Feature | Create | Select | Transform | Inspector | Delete | Undo | Save/Reload | Export | Engine | Status |
|---------|--------|--------|-----------|-----------|--------|------|-------------|--------|--------|--------|
| Player Spawn | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| Point Light | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| Projected Light | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| Visportal | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

## Remaining limitations

- Gate E guarantees single-object technical transforms. Mixed technical multi-selection is deferred because it was not required and would broaden command semantics.
- Manual Visportal V1 placement is deliberately rectangular and Top-view-only. Arbitrary portal polygons are outside Gate E.
- “Create Visportal from Opening” remains guarded until a resolved Opening owner is selected; it reports `VISPORTAL_INVALID_OWNER` instead of creating an unowned surface.
- dmap proves parser/BSP acceptance, sealing, compiled outputs, and one detected areaportal. It does not by itself prove gameplay visibility quality; that remains a manual in-game observation.

# M15.4-R2H Gate H Corner Radius Checkpoint

Status: `GATE_H_PASS`; R2 status: `M15_4_R2_COMPLETE`. The overall milestone remains `M15_4_BLOCKED`.

## Root cause and architecture

The pre-Gate-H `RadiusCornerCommand` only attached metadata to source node 0; it neither changed the footprint nor provided preview/confirm/cancel. Brush Mode had no physical Edge radius operation. Gate H reuses the R2 modal lifecycle, authoritative Node/`ComponentRef` selections, the existing Undo stack, `PlaneSolidService`, physical-owner model, persistence and canonical MAP exporter. SVG and physical construction intentionally remain separate services.

- SVG uses a true Doom-unit circular-radius convention: tangent distance is `r / tan(interior_angle / 2)`, with a deterministic segmented circular-arc approximation stored in the ordinary footprint. The established `PARAMETRIC_RADIUS` compatibility marker remains, complemented by explicit approximation/segment metadata. Multiple selected nodes are validated atomically before one command mutates geometry.
- Brush Corner Radius accepts one stable selected physical Edge, Radius and Segments. For supported orthogonal axis-aligned convex edges it replaces the two sharp incident planes with tangent arc planes. The result remains one ordinary convex idTech4 Brush, not a mesh, patch or special exporter object. X-, Y- and Z-parallel edges use the same axis-independent calculation.
- Both previews are temporary viewport geometry. Mouse movement changes the Doom-unit radius; numeric entry is exposed by `Edit → Geometry → Corner Radius…`. Enter/LMB commits one command; Esc/RMB discards the preview without an Undo entry.
- The physical command replaces the Brush inside its existing `PhysicalObject`, preserves Brush ID/ownership, inherits the affected surface material and deterministic surface mapping on new tangent faces, and uses the existing `mark_modified` policy to record physical override/provenance for generated geometry. Topology-changing commit clears the stale component selection.

## Safety, persistence and integration

Structured rejection covers invalid/non-finite or non-positive radius, excessive radius, degenerate source corners, self-intersection/topology failure, invalid segment count, unsupported/non-orthogonal physical edges and Brush Safety rejection. No `buffer(0)`, silent clamping or partial commit is used. DMD save/reload preserves the rounded source footprint, semantic identity, physical planes, surface states, ownership and provenance metadata. A four-corner rounded source successfully passes the canonical convex-decomposition profile extrusion path and produces safe physical Brushes.

## Evidence

- Focused Gate H: 11 passed, separated as SVG geometry/Undo (3), physical geometry/orientation/safety (5), persistence/generation (2), and actual Qt runtime (2 tests spanning SVG and Brush preview/confirm/cancel).
- Protected R2 runtime campaign P0/A/B/C/D/E plus H: 53 passed in 12.39 s.
- Full suite final: 1374 collected, 1374 passed, 0 failed, 0 skipped in 76.10 s; exit code 0, native Qt crash 0.
- Gate H real Doom 3 dmap: 7 world brushes, 40 exported planes, 3 entities, 1 area, 8 flooded interior leafs, leaks 0, degenerate 0, fatal 0; `.proc` and `.cm` generated. The authored DMD candidates contain 45 planes before exporter-side canonical plane handling.
- Gate D real dmap regression: exact 9 brushes, 46 planes, 10 flooded leafs, 1 area, leaks 0, degenerate/fatal 0.
- Gate E real dmap regression: exact 7 brushes, 4 entities, 32 planes, 1 areaportal, 1 flooded leaf, 1 area, leaks 0, degenerate/fatal 0.

## Gate H matrix

| Requirement | SVG | Brush | Qt Runtime | Undo | Save/Reload | Safety | Engine | Status |
|-------------|-----|-------|------------|------|-------------|--------|--------|--------|
| Selection | PASS, Node snapshot | PASS, Edge `ComponentRef` | PASS | N/A | N/A | PASS | N/A | PASS |
| Radius input | PASS, Doom units | PASS, Doom units | PASS, numeric + mouse | N/A | PASS | PASS | N/A | PASS |
| Preview | PASS | PASS | PASS, source worlds unchanged | N/A | N/A | PASS | N/A | PASS |
| Confirm | PASS | PASS | PASS, Enter/LMB | PASS | PASS | PASS | PASS | PASS |
| Cancel | PASS | PASS | PASS, Esc/RMB | PASS, no entry | N/A | PASS | N/A | PASS |
| Multi-corner | PASS, atomic | N/A, single physical Edge baseline | PASS | PASS | PASS | PASS | N/A | PASS |
| Segments | controlled source approximation | PASS, 1–32 and tested 4/8 | PASS | PASS | PASS | PASS | PASS | PASS |
| Material preservation | N/A | PASS, affected surface inheritance | PASS | PASS | PASS | PASS | PASS | PASS |
| Provenance | PASS, semantic identity retained | PASS, physical override | PASS | PASS | PASS | PASS | PASS | PASS |
| Invalid radius | PASS | PASS | PASS diagnostics | N/A | N/A | PASS | N/A | PASS |
| Topology validation | PASS | PASS | PASS | N/A | N/A | PASS | PASS | PASS |
| Generation compatibility | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| Export | N/A until generated | PASS, canonical exporter | N/A | N/A | PASS | PASS | PASS | PASS |
| dmap | N/A for raw source | PASS | N/A | N/A | N/A | PASS | PASS | PASS |

## Documented limitations

- Arbitrary diagonal physical edges reject as `CORNER_RADIUS_EDGE_UNSUPPORTED`; axis-aligned X/Y/Z equivalents are supported.
- Physical multi-edge radius is intentionally rejected by the single authoritative `ComponentRef` baseline; SVG multi-corner is supported atomically.
- New tangent faces have valid deterministic inherited mapping, but exact visual UV continuity across the new planes is not claimed.

R2 is complete. The next phase is documented only as `M15.4-R3`, recommended order Gate J → I → L → M1 → N. No R3 work or publication was started.

# M15.4-R3 — Deck / 2.5D / Validation Checkpoint

Status: `GATE_J_PASS`, `GATE_I_PASS`, `GATE_L_PASS`, `M15_4_R3_COMPLETE`.
The overall milestone remains `M15_4_BLOCKED`; Gate M1 and Gate N were not
started.

## Gate J — Create Deck from Selection

The blocker was the absence of one selection-authoritative workflow shared by
semantic SVG and physical Brush objects. `CreateDeckFromSelectionService` now
calculates a non-destructive `DeckProposal`; its command commits the Deck,
assignments and workflow metadata in one Undo transaction while preserving live
project object references. Placement supports Automatic Safe, Above Previous
Deck and Manual, including 8u/16u/32u/custom margins. Automatic Safe resolves
the highest owned physical Z first, then projected semantic Z, then Deck top.
Structured rejection covers empty/incompatible/already-owned selection,
overlap, invalid height/base and unresolved placement. The existing Deck model,
stable IDs, SelectionService, Project Tree, undo stack and DMD V1 extension
round-trip are reused. Empty Deck CRUD remains a separate explicit operation.

Runtime evidence includes SVG and Brush creation through the same command,
Tree/2.5D synchronization, Undo/Redo, save/reload and the mandatory 208u + 16u
= 224u second-Deck case. Focused receipt: 5 passed.

## Gate I — 2.5D consolidation

The blocker was a dense panel whose internal configuration state obscured the
ordinary Deck workflow. The primary surface is now Deck, Height, Wall,
Floor/Ceiling, concise readiness, Preview and Generate. Existing exact controls
remain under Advanced, collapsed by default. The Deck action delegates to Gate
J; 2.5D owns no parallel Deck state. Zero Decks remains valid, multi-Deck/tree
selection synchronizes, and manual Base Z is preserved for compatibility.

Preview remains non-destructive. Any relevant edit invalidates it, and Generate
commits only the exact current proposal; `PREVIEW_STALE` rejects silent
regeneration. One Generate is one Undo transaction. The historical immediate
Generate regression was deliberately migrated to the protected R3 contract:
Preview is required again. Focused receipt: 4 passed.

## Gate L — validation-first UX

The blocker was an undifferentiated Safety surface mixing visibility, analysis
and mutation. Brush tools now expose separate Validate, Visibility and Repair
tabs. `PhysicalValidationService` produces a structured `ValidationReport` for
SelectionService IDs or the complete Physical World, with stable owner IDs,
revision, explicit checks and INFO/WARNING/ERROR/FATAL severity. It reuses
`PlaneSolidService` and Gate E technical validation for finite planes,
convexity, nonzero volume, exportability, Player/Light and Visportal ownership.

Validation creates no command and never repairs. Diagnostics populate Problems
and can reselect their stable owner. Any physical/technical revision marks the
report stale. Rebuild Affected, conservative Merge and Cleanup Wall Junctions
remain explicit secondary commands and retain their existing Undo boundaries.
Focused Gate L receipt: 5 passed; Gate L plus protected technical/Brush bundle:
30 passed.

## Persistence, engine scope and limitations

Deck stable IDs, base/top metadata, placement policy, margins and semantic or
physical assignments survive DMD V1 serialization. Validation reports are
analysis state and intentionally are not persisted. R3 did not change Brush
construction or the canonical MAP exporter, so no generated MAP geometry
changed and the conditional R3 stacked-Deck dmap fixture was not required. The
protected Gate D/E/H engine receipts and existing 10/10 M15 engine baseline
remain authoritative: leaks 0, degenerate 0, fatal 0, `.proc`/`.cm` PASS.

R3 does not add performance instrumentation, integrated Gate N closure,
connectors, stairs, ramps, elevators, M16 work or publication. Those boundaries
remain explicit.

## Evidence and matrix

- Gate J focused: 5 passed.
- Gate I focused: 4 passed.
- Gate L focused: 5 passed.
- Protected P0/A/B/C/D/E/H runtime campaign: 54 passed in 13.09 s.
- Full suite: 1388 collected, 1388 passed, 0 failed, 0 skipped in 76.74 s;
  exit code 0; native Qt crash 0.

| Gate | Service | Qt Runtime | Undo | Persistence | Engine | Status |
|------|---------|------------|------|-------------|--------|--------|
| J | PASS — shared proposal/service | PASS — SVG + Brush + second Deck | PASS — one command | PASS — IDs, placement and assignments | PASS — generator unchanged; protected receipts | PASS |
| I | PASS — existing extrusion proposal/commit | PASS — primary/Advanced/zero/multi Deck | PASS — Generate one command | PASS — existing Deck/config schema | PASS — MAP construction unchanged | PASS |
| L | PASS — structured physical/technical report | PASS — Selection/World/Problems/stale | PASS — Validate zero; Repair one | PASS — report intentionally transient | PASS — Brush Safety/exportability reused | PASS |

Next intended stage only: `M15.4-R4` — Gate M1 performance instrumentation,
then Gate N integrated runtime/persistence/export/engine closure.

# M15.4-R4 — Performance & Integrated Closure

Status: `GATE_M1_PASS`, `GATE_N_PASS`, `M15_4_COMPLETE`. This closes M15.4
only; M15 release/publication and M16 remain separate and were not started.

## Gate M1 — instrumentation architecture and fixtures

An opt-in `PerformanceTrace` uses `perf_counter_ns` and `ContextVar` to record
real production stages with elapsed time, invocation count and structural
metadata. The 2.5D Preview and Generate paths emit separate traces to Output.
Instrumentation wraps the actual semantic resolver, physical proposal,
extrusion, Brush Safety, viewport, commit snapshots, commit and UI refresh; it
does not create a parallel geometry path or add timing labels to ordinary UI.

Six deterministic Qt-path fixtures cover one Room, small relationships, 25
objects, 100 interacting/isolated objects, imported-SVG provenance and a
relationship-heavy Room/Corridor set. Receipts are preserved in
`[historical local artifact; not distributed]` and the original
baseline in `performance_before_receipt.json`.

| Fixture | Objects | Brushes | Preview Before | Preview After | Generate Before | Generate After | Main Hotspot | Change |
|---------|---------|---------|----------------|---------------|-----------------|----------------|--------------|--------|
| P1 Simple | 1 | 6 | 20.03 ms | 11.18 ms | 29.18 ms | 17.59 ms | proposal/refresh | -44% / -40% |
| P2 Small | 6 | 38 | 131.15 ms | 57.02 ms | 203.52 ms | 91.74 ms | proposal/refresh | -57% / -55% |
| P3 Medium | 25 | 157 | 954.57 ms | 378.59 ms | 1586.66 ms | 594.65 ms | resolver/proposal | -60% / -63% |
| P4 Large | 100 | 630 | 11517.28 ms | 3977.20 ms | 18461.63 ms | 6331.19 ms | O(n²) resolver/UI | -65% / -66% |
| P5 Imported | 12 | 75 | 367.09 ms | 115.23 ms | 498.23 ms | 231.41 ms | proposal/refresh | -69% / -54% |
| P6 Relationships | 16 | 101 | 519.12 ms | 179.29 ms | 811.05 ms | 310.86 ms | proposal/UI refresh | -65% / -62% |

BEFORE proved two `DUPLICATED_WORK` issues: generic content changes rebuilt a
complete Assembly BrushProposal, multiplying resolver/proposal/safety passes;
and readiness validated the complete Project once per semantic object. The
safe corrections invalidate the Assembly proposal until explicit Preview and
validate the Project once per readiness batch. `PREVIEW_STALE`, immutable
proposal commit and every Brush Safety check remain intact. Generate commits
the exact Preview proposal and performs no semantic resolver pass.

The resolver remains pairwise and dominates the 100-object fixture. Its output
is correct and the final workload remains usable; no speculative spatial index,
cache, multithreading, decomposition bypass or Volume→Shell change was added.
Structural CI guards assert invocation counts and deterministic Brush output,
not fragile millisecond limits. Regression campaign: 68 passed. M1 full suite:
1390 passed in 73.82 s, failed/skipped 0, exit 0. Decision: `GATE_M1_PASS`.

## Gate N — integrated reference project

The dedicated integrated project contains four semantic objects, two Decks
(Deck 2 at Automatic Safe 224u), four PhysicalObjects, 17 convex Brushes, 105
authored planes and four technical entities. It includes Room adjacency,
Room/Corridor semantics, two vertically separated sealed shells, Face Extrude,
Clip/Split, CSG provenance, physical Corner Radius, Player Spawn, Point Light,
Projected Light and Visportal. Full Deck connectors are intentionally N/A.

The real Qt integration test performs native SVG creation, semantic assignment,
Deck creation, non-destructive Preview, stale rejection, Preview again,
Generate, cross-system Undo/Redo, technical validation, normal save/open and a
post-reload physical group edit with exact Undo/Redo. Project replacement clears
Undo, selection, Preview and validation state. The protected P0–L integrated
campaign passed 78/78, including layout recovery.

The DMD V1 round-trip preserves semantic IDs/geometry, Deck IDs/base Z,
Physical World, technical entities, provenance and overrides. Validation is
clean and non-destructive. The canonical `Doom3MapExporter` is the only MAP
writer; exported technical helpers do not become worldspawn geometry.

Real Doom 3 `dmap` accepted the reference MAP: 17 world brushes, 78 canonical
planes, 4 entities, 1 areaportal, 1 area and 18 flooded leafs; leaks 0,
degenerate 0, fatal 0, warnings 0. `.proc` and `.cm` were generated. AAS is N/A
because it was not requested. This proves portal acceptance, not complete
gameplay visibility quality. Gate D/E/H and the existing 10/10 engine baseline
remain PASS. Artifacts and the machine receipt live under
`[historical local artifact; not distributed]`.

Final full suite: 1391 collected, 1391 passed, 0 failed, 0 skipped in 92.94 s;
exit code 0 and native Qt crash 0.

## Final M15.4 matrix

| Gate | Description | Status |
|------|-------------|--------|
| P0 | Qt Lifecycle | PASS |
| A | Runtime Input / Undo | PASS |
| B | Brush Transform | PASS |
| C | Components | PASS |
| D | Extrude / Clip / Split / CSG | PASS |
| E | Technical Entities | PASS |
| F | Semantic Profiles | PASS |
| G | SVG Authoring | PASS |
| H | Corner Radius | PASS |
| I | 2.5D UI | PASS |
| J | Deck from Selection | PASS |
| K | Layout Recovery | PASS |
| L | Validation UX | PASS |
| M1 | Performance Audit | PASS |
| M2 | Volume→Shell Decision | KEEP_CURRENT |
| N | Integrated Validation | PASS |

Final decision: `M15_4_COMPLETE`. No release, tag, publication, M16 work,
connectors, stairs, ramps, elevators or Volume→Shell reopening was performed.
