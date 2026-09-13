# M14.9 — Visual Transforms, Advanced Snap, and Interaction UX

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.9 extends the post-Beta-0.2.0 SVG editor without changing physical brush
generation, hollow/opening backends, MAP serialization, or the frozen release.

## Visual transforms

Object Mode draws a cosmetic selection boundary and fixed-screen-size handles.
Drag the selected body to move it. Drag a side handle to resize one dimension,
a corner handle to scale both dimensions, or the elevated circular handle to
rotate around the object center. Hold Shift during a corner drag for uniform
scaling. Angle snap defaults to exact 15-degree increments, including exact 45°
and 90° results. Inspector width/height/rotation/scale values read the same
authoritative footprint and transform properties used by viewport commands.

Preview is graphical only. Release commits one undoable command; Esc restores
the original preview without dirtying the document or adding history. Invalid
zero-area or self-intersecting final geometry is rejected by the existing SVG
validator. Multiple selected objects expose combined bounds and support an
atomic group move. Group scale and rotation are intentionally deferred. If any
participant is locked or governed by committed-import protection, the entire
group transform is blocked and the status bar explains why.

Node Mode retains its M14.1 operations. Its vertex markers now ignore world
transform scaling and node drags use the same active Authoring Snap resolver.
Transform handles are absent in Node Mode, so they do not compete with nodes.

## Authoring Snap

The compact `Snap ▾` toolbar menu independently enables Grid, Vertex, Edge,
Midpoint, Intersection, and Angle. All are enabled initially. Point acquisition
uses an independent 8-pixel screen-space tolerance (M14.8 picking remains 6
pixels). Candidates within two pixels of the nearest distance form a cohort;
that cohort is ranked deterministically as Vertex, Intersection, Midpoint,
Edge, then Grid, followed by distance, coordinate, and stable source ID. This
keeps a distant high-priority target from defeating a target under the cursor.

Edge snap uses the nearest point on the finite segment. Intersection snap uses
only intersections lying on both finite segments—never distant infinite line
extensions. Acquired candidates display a transient fixed-screen marker and
label and are reported in the status bar. Hold Alt during a drag to bypass all
Authoring Snap temporarily. Markers, labels, and enabled interaction state do
not serialize, dirty the project, or enter undo history.

Authoring Snap guides an active transform. M14.7 **Snap Connection** remains a
separate explicit topology-repair command for an existing micro-gap; import
still performs no implicit welding.

## Inspector stability

The Inspector now hosts its property form in a widget-resizable `QScrollArea`
using `AdjustIgnored` sizing. The outer panel accepts the current dock allocation
instead of propagating the populated form's size hint to the dock manager.
Selection therefore changes content, not splitter or viewport geometry. Long
Room, Corridor, multi-selection, and Node Mode property content scrolls within
the existing dock. This is a content-policy fix, not the M14.11 layout redesign.

## Safety and limitations

- Physical World data is never rebuilt during preview or commit; existing stale
  revision and selective-rebuild rules remain authoritative.
- Single-object scale and rotation handles are implemented; multi-object visual
  scale/rotation remain deferred while atomic multi-object move is supported.
- Arbitrary pivot editing and hover decoration beyond cursor/tooltips are not
  included.
- Navigation-profile-specific remapping remains a documented later refinement.

Automated validation passes 1056 tests, including 10 focused M14.9 tests. No
engine-facing algorithm changed, so DoomEdit/`dmap` validation is not required.
Native hardware GUI review remains the final manual gate.
