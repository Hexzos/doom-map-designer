# M14.0 SVG workspace and Assembly pipeline foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Scope and responsibility

M14.0 turns the SVG and ASSEMBLY shells into one pre-production pipeline while
leaving BRUSH and 3D as future workspace boundaries.

The SVG workspace owns imported-source visualization, semantic review and
correction, naming, Deck assignment, construction configuration, numeric
height/thickness/Base Z authoring, unresolved objects, and readiness
diagnostics. It does not own brushes, CSG, materials, lighting, detail, or
runtime entities.

The ASSEMBLY workspace owns a derived technical view of intended extrusion,
Deck separation, Hollow/Solid representation, connector/exclusion markers,
selection, Deck isolation, and overlap diagnostics. It is not a second project
model and does not create physical geometry.

## Source, Semantic, and Physical

- **Source** is SVG provenance represented by `SourceRecord` and
  `ImportSession`: path, source identity, transform, lifecycle, decisions, and
  provenance.
- **Semantic** is designer intent represented by persistent `SemanticObject`
  records and relationships.
- **Physical** remains the independent `PhysicalWorld` of brushes and openings.

The Project Tree exposes Sources separately, then organizes semantic objects
by Deck and contextual category. Assembly reads Semantic state. It never uses
preview objects as authoritative Physical objects.

## Import lifecycle and protection

The existing lifecycle remains `IMPORTED → RESOLVED → PREVIEW → COMMITTED`.
The tree marks committed sources with a lock, active authoring sources with a
dot, and imported/unresolved sources with a question mark. Committed objects
are disabled in the contextual Inspector, and M14 semantic/configuration and
transform commands reject mutation with `COMMITTED_IMPORT_FROZEN`.

Committed and editable imports can coexist. Multiple SVG sources can target
one Deck, and one SVG import can contain objects on multiple Decks. Source
files are not watched or silently reimported.

## Semantic authoring standard foundation

The GUI vocabulary is ROOM, CORRIDOR, SOLID, OPENING, DOOR, STAIR, LIFT,
MOVING_PLATFORM, CRAWLSPACE, SHAFT, VOID, and REFERENCE. Existing backend
`STRUCTURAL_SOLID` records are presented as SOLID and stored in their existing
canonical form; M10 classification is not redesigned.

The authority order remains metadata, group/layer semantics, semantic color,
geometry/topology, inference, and user review. Inspector resolution and
confidence fields display only persisted backend values. A missing confidence
is reported as “Not provided,” never invented.

Area/footprint semantics use closed filled geometry where available.
Transitions use marker/line styling. Fill versus stroke does not encode
construction. Semantic type and construction mode are independent.

The 2D language combines fill, outline style, semantic label, selection
outline, and readiness/source-state tooltip; color is not the sole cue.

## Contextual Inspector and commands

The Inspector exposes real fields only: name, semantic type, source/source ID,
resolution, confidence, import state, Deck, construction, height, thickness,
Base Z, readiness, diagnostics, and persistent DMD ID. Reference objects hide
extrusion controls, and transition/non-volume types hide irrelevant
construction fields.

AUTO, HOLLOW, and SOLID remain the construction modes. AUTO resolves to a
Hollow preview for Rooms, Corridors, Crawlspaces, and Shafts, and a Solid
preview for solids. It is never inferred from SVG fill/stroke.

Deck identity and Base Z remain separate persistent fields. Numeric changes
accept exact finite values and do not clamp to speculative metric presets.
Semantic, Deck, construction, height, thickness, Base Z, and move operations
use the M13 undo stack. Overrides are persisted under the semantic object's
existing extensible properties boundary. Multi-edit uses one undo macro.

## Readiness and Import Review

`AuthoringReadinessService` first invokes native `.dmd` integrity validation,
then checks authoring requirements: supported/resolved semantic, resolved Deck,
valid construction, finite positive volume dimensions, finite Base Z, valid
closed area geometry, valid import transform, and no declared blocking import
conflict.

Object states are RESOLVED, BLOCKED, or COMMITTED. Committed indicates source
protection, while `ready` independently indicates whether a derived preview is
possible. Unresolved objects remain visible under the Project Tree's
Unresolved branch and can be assigned a semantic type with undo/redo.

Import Review is non-modal. It shows every semantic object, its state,
readiness summary, and diagnostics; activating an entry selects the object.
Problems uses the same readiness results plus derived Assembly overlap
diagnostics.

## Derived Assembly preview

`AssemblyPreviewService` adapts authoritative semantic records into immutable
preview volumes. Bounds use the object's footprint, Base Z, height, Deck ID,
and resolved construction. Hollow intent is represented as `HOLLOW_SHELL`,
Solid intent as `SOLID_VOLUME`; Reference objects are not extruded, Void is an
exclusion marker, Opening/Door are distinct markers, and supported connector
types use reserved connector volumes.

The technical OpenGL-widget view labels each object with name, Deck, and
representation. It supports all-Deck view, Deck isolation/visibility,
selection highlighting, project framing, and non-persistent camera navigation.
Same-volume XY/Z conflicts produce preview diagnostics. Valid stacked XY
coincidence on separated Deck heights is not flattened into a false Z
conflict.

Assembly rebuilding takes and verifies a Physical World snapshot. Switching
workspaces, changing authoring values, isolating Decks, framing, or navigating
does not create or mutate brushes. The disabled “Generate Brush Geometry”
control marks the future explicit transaction boundary without claiming
functionality.

The preserved future contract is SVG → Assembly → Validate → explicit Commit
→ Physical World → frozen source. Opening Assembly or Brush Mode never commits.

## Persistence and validation checkpoint

The focused reference is `tests/fixtures/legacy/projects/dmd_m14_reference.dmd`. It contains
committed, editable, and unresolved imports; three Decks; multiple SVGs on one
Deck; one SVG on multiple Decks; Room, Corridor, Solid, Reference, and
unresolved semantic records. It reuses existing SVG examples rather than
adding another SVG asset.

Automated tests cover edit/undo/redo, compound changes, committed protection,
grid-snapped movement, selection synchronization, readiness, Import Review,
multi-Deck preview, Hollow/Solid distinction, non-destructive regeneration,
save/reopen, unknown extensions, and deterministic persistence.

For a visible manual checkpoint, launch `python -m dmd.gui`, open the M14
reference, follow the Room edit/undo/redo and unresolved-resolution flow,
switch to Assembly, isolate each Deck, return to SVG, save/reopen, and verify
that Physical World counts remain unchanged. Hardware-rendered visual quality
requires this manual desktop check; automated tests use Qt offscreen mode.

## Current limitations

- SVG production node/path editing, rotate/scale gestures, advanced CAD snaps,
  and live external-source synchronization are not implemented.
- Assembly is a technical bounds/intent preview, not production mesh,
  material, lighting, or CSG rendering.
- Opening/Door and connector preview depends on semantic footprints already
  present in `.dmd`; no runtime entities or movement are created.
- Deck Manager, clipping/cutaways, physical commit, Brush editing, and 3D
  detail authoring remain later milestones.
- No Doom 3 metric presets, procedural Brush systems, lights, or generative
  detail were introduced.

M14.0 changes no physical brush generation, topology, Hollow/Opening backend,
or `.map` serialization. Engine validation and a validation `.map` are not
required and were not produced.
