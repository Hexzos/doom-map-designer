# DMD SVG Import

## M7.2 Parametric Curve Preservation

The optional M7.2 curve adapter consumes the structured `SVGPathCommand`
objects produced by the existing M6 parser; it does not parse path strings a
second time. `M/m`, `L/l`, `H/h`, `V/v`, and `Z/z` create parametric linear
paths. `A/a` preserves corrected elliptical-arc center geometry, rotation,
large-arc/sweep selection, and transformed ellipse basis vectors. `Q/q` and
`T/t` preserve quadratic Béziers; `C/c` and `S/s` preserve cubic Béziers,
including SVG-defined reflected-control behavior.

Multiple subpaths remain separate and open paths remain open. Provenance
records element, subpath, command index/type, original values, and relative
state. Effective nested transforms are applied exactly once to endpoints,
controls, centers, and ellipse basis vectors, including non-uniform and
negative scales.

Parametric segments expose deterministic `point_at(t)`, `tangent_at(t)`, exact
curve bounds, and bounded numerical length queries. Rounded rectangles,
circles, and ellipses also have an explicit curve-preserving path. The legacy
M6 production topology converter remains available and unchanged for callers
requiring linear circle approximation or straight production footprints.

M7.2 does not define production tessellation, curved Room/Corridor extrusion,
or Doom 3 patches. Curve-containing structural objects remain
`CURVE_EVALUATION_DEFERRED` until a later milestone explicitly evaluates them.
M6.1B document and complexity limits still gate parametric import.

## SVG to DMD Coordinate Orientation

SVG's initial visual coordinate convention uses a top-left origin with `+Y`
downward. DMD normalizes imports into its architectural XY convention so the
source drawing retains the same visible top/bottom arrangement in XY Top. SVG
hierarchy transforms are resolved first; one document-level
`SVGToDMDCoordinateTransform` then reflects Y using the viewBox interval. A
non-zero `viewBox.min_y` is preserved. If no viewBox exists, an explicit
document height provides the reference.

When neither reference is available, DMD does not guess an extent: it preserves
legacy coordinates and emits `SVG_DMD_ORIENTATION_UNRESOLVED`. The same
conversion object transforms linear points, curve endpoints and controls, arc
centers, and ellipse basis vectors. Reflected arc orientation and closed
production winding are normalized deliberately. The exporter, extrusion,
adaptive resolver, and source SVG remain unchanged and unaware of SVG axis
conventions.

M6.1 provides a safe, version-aware document parser and compatibility layer.
It reads SVG structure into DMD-owned data classes for inspection by later
milestones. M6.1B classifies structural suitability, and M6.2 can convert only
approved elements into production `Vertex` and `Edge` topology. The SVG
pipeline still does not create footprints, architectural objects, brushes, or
`.map` files.

## Version and Compatibility Policy

- SVG 1.0 and SVG 1.1 are supported for compatible geometry.
- SVG 2 and SVG documents without an explicit version are supported.
- SVG 2 is recommended for new DMD-oriented documents because it provides a
  modern basis for transforms and future authoring conventions.
- All supported versions normalize into the same internal document model; DMD
  does not maintain separate geometry engines for SVG 1.x and SVG 2.

This is a deliberately limited compatibility profile, not a claim of complete
support for every historical SVG feature.

## Initial DMD SVG Profile

The following elements are structurally relevant in M6.1:

- `<svg>` and nested `<g>` containers;
- `<rect>`, including `x`, `y`, `width`, `height`, `rx`, and `ry`;
- `<polygon>` and open `<polyline>` point lists;
- `<line>`, `<circle>`, and `<ellipse>` primitives;
- `<path>` commands `M`, `L`, `H`, `V`, `C`, `S`, `Q`, `T`, `A`, and `Z`,
  including their relative forms.

The parser preserves IDs, `data-dmd-*` attributes, group ancestry,
`preserveAspectRatio`, `transform-origin`, and `transform-box`. Root, group,
and element transforms are parsed as affine matrices. Supported transform
functions are `translate`, `scale`, `rotate`, `skewX`, `skewY`, and `matrix`.
CSS transform-origin and transform-box layout semantics are preserved but not
applied yet.

Root dimensions retain their raw text, numeric value, and unit. Recognized
units are unitless values, `px`, `mm`, `cm`, `in`, `pt`, and `pc`. No physical
or Doom-unit scale conversion occurs in M6.1. `viewBox` is represented by its
four numeric fields and must have positive width and height.

## Geometry Versus Appearance

Visual rendering behavior such as fills, strokes, gradients, filters, masks,
opacity, and blending is outside this structural profile. Attributes remain
available in the normalized raw attribute mapping where applicable, but DMD
does not render them.

Unsupported elements such as text, images, animation, and foreign content are
ignored with structured warnings. Supported siblings continue to parse when it
is safe to do so.

## Security

Parsing is local and non-executing. DMD rejects documents containing `DOCTYPE`
or entity declarations, ignores scripts, does not fetch external URLs or files,
and does not load a browser or SVG rendering engine. External references may be
preserved as attributes and are reported, but are never followed.

## Current Limitations

M6.1 does not flatten curves, polygonize circles or rounded rectangles, resolve
CSS layout semantics, interpret DMD metadata, or convert SVG coordinates into
Doom units. Those operations belong to later reviewed milestones. The profile
described here is DMD's supported subset, not a new SVG standard.

## M6.2 Production Topology

The conversion gate consumes the M6.1B compatibility report. `SUPPORTED` and
`SUPPORTED_WITH_WARNING` elements may convert automatically;
`REVIEW_REQUIRED` elements are deferred unless the caller explicitly enables
them, while `UNSUPPORTED` elements are never converted.

Supported production conversion is:

- non-rounded `rect`: closed Vertex/Edge topology;
- `polygon`, including compatible concave polygons: closed topology;
- `polyline` and `line`: open topology;
- `circle` and `ellipse`: bounded straight-edge approximations using the
  shared DMD circle approximation logic;
- straight path subpaths using `M`, `L`, `H`, `V`, and `Z`: independent open
  or closed topology objects.

Rounded rectangles and path subpaths containing `C`, `S`, `Q`, `T`, or `A`
are explicitly deferred with structured diagnostics. Curves are not silently
discarded.

The coordinate policy is deterministic: effective SVG root/group/element
transforms are applied first, SVG X maps to DMD X, and SVG Y maps to DMD Y.
The configurable `units_per_svg_unit` scale is then applied exactly once. Its
neutral default is `1.0` for numeric preservation and does not assert physical
equivalence between SVG units and Doom units. Optional grid snapping is off by
default and uses the DMD 16-unit grid unless configured otherwise.

Conversion removes near-duplicate consecutive coordinates and optionally
simplifies strictly collinear intermediate vertices. Closed topology is
normalized counter-clockwise. Snapping that collapses an edge is rejected
rather than repaired. Stable Vertex, Edge, and topology IDs plus SVG element
ID, element type, group path, and `data-dmd-*` metadata preserve provenance.

M6.2 deliberately stops at production `Vertex` and `Edge` collections. It does
not construct `Footprint2D`, infer Room/Corridor/Solid/Deck semantics, extrude
Z geometry, or invoke the Doom 3 exporter.

## M6.3 Production Footprints

M6.3 promotes eligible closed M6.2 topology into the existing production
`Footprint2D` model. It does not reparse SVG and does not create an
SVG-specific footprint class. Open lines, polylines, and path subpaths remain
unchanged in a separate open-topology collection for future path systems.

The adapter verifies actual Edge connectivity rather than trusting the closed
flag: every endpoint must exist, every Vertex must have one incoming and one
outgoing Edge, and traversal must produce exactly one closed loop. Independent
closed path subpaths therefore become independent Footprints; containment does
not create holes or inner rings.

Construction reuses the M6.2 production `Vertex` and `Edge` objects and their
stable IDs. `Footprint2D` performs its normal area, winding, bounds,
self-intersection, and topology validation. Convex and compatible concave
boundaries are accepted without decomposition. Imported Footprints can be sent
directly to the existing geometry complexity analyzer.

SVG transforms, import scale, snapping, duplicate cleanup, and collinear
simplification are not applied again. M6.3 only normalizes winding defensively
when necessary. Source element ID/type, group path, `data-dmd-*` metadata, and
M6.1B relationship references remain in an external provenance wrapper.
Contained, overlapping, identical, and shared-edge Footprints remain separate;
no boolean or semantic resolution occurs.

After promotion, the Footprint is first-class editable DMD geometry and works
with existing operations such as `move_vertex` and `split_edge`. Editing it
does not modify the source SVG. Re-import synchronization is not implemented.

The optional `import_svg_to_footprints` helper orchestrates parsing,
suitability, topology conversion, and Footprint promotion only. M6.3 does not
create Projects, Levels, Decks, Rooms, Corridors, Solids, Z extrusion, brushes,
or `.map` output.

## M6.4 Semantic Classification

M6.4 classifies imported closed Footprints as semantic candidates without
instantiating runtime architectural objects. Classification follows this
priority:

```text
element data-dmd-type
→ nearest inherited group data-dmd-type
→ conservative group/geometry context
→ UNKNOWN and review
```

The initial semantic enum contains `ROOM`, `CORRIDOR`, `SOLID`, and `UNKNOWN`.
Supported `data-dmd-type` values are case-insensitive `room`, `corridor`, and
`solid`. Unknown values remain unresolved with `SVG_UNKNOWN_DMD_TYPE`. Child
metadata overrides inherited group metadata, with conflicts reported rather
than silently discarded.

Candidates record a stable ID and name, the production Footprint, SVG
provenance, metadata, classification source, optional heuristic confidence,
production geometry analysis, and machine-readable diagnostics. Name priority
is `data-dmd-name`, SVG element ID, then a deterministic fallback.

Heuristics are centralized in `SVGSemanticHeuristics`. An obvious elongated
convex Hollow-compatible footprint may become a medium-confidence Corridor; a
general convex footprint with balanced bounds may become a medium-confidence
Room when fallback is enabled. Ambiguous or concave unannotated geometry stays
`UNKNOWN`. Solid inference is disabled; explicit metadata is preferred.
Recognized group IDs such as `rooms`, `corridors`, and `solids` are weak,
low-confidence context only.

Explicit intent never overrides production geometry validity. Room and
Corridor require the existing M5 Hollow precheck, while Solid requires its
Solid precheck. Unsuitable requested intent is preserved in diagnostics but is
not accepted as a valid semantic type. Partial and identical overlaps retain
review status; containment and shared-edge relationships remain attached and
are not assigned architectural meaning.

The semantic profile currently interprets:

- `data-dmd-type`
- `data-dmd-name`

The following values remain preserved for later milestones and are not applied:

- `data-dmd-deck`
- `data-dmd-z`
- `data-dmd-height`
- `data-dmd-material`
- `data-dmd-connector-id`
- `data-dmd-connector-mode`

Open topology is deferred from Room/Corridor/Solid classification. M6.4 does
not create runtime Room, Corridor, Solid, Deck, Connector, Z, extrusion,
brushes, or `.map` output. `import_svg_semantics` only orchestrates the existing
pipeline through semantic candidates.

## M6.5 Runtime Object Materialization

M6.5 materializes approved semantic candidates into the existing production
`Room`, `Corridor`, and `Solid` classes. It does not introduce SVG-specific
runtime object types. `UNKNOWN` and review-required candidates remain unresolved
by default; an explicit advanced API option is required to materialize reviewed
candidates, and semantic types never silently fall back to another object type.

Rooms use `Room.from_footprint`, Solids use their production Footprint
constructor, and Corridors can now optionally use `Corridor.from_footprint`.
The legacy rectangular Corridor API and its endpoint behavior remain unchanged.
Generic imported Corridors retain arbitrary compatible convex or concave closed
Footprints and do not infer endpoint Connectors or Connections.

All runtime objects reference the same editable production `Footprint2D`
created earlier in the pipeline. Editing a Vertex therefore changes the runtime
object's geometry while leaving the source SVG untouched. A separate
provenance registry records deterministic runtime ID, source document, element
ID/type, group path, semantic candidate ID, classification source, and all
`data-dmd-*` metadata for future re-import comparison.

Materialization defaults are centralized in `SVGMaterializationDefaults`:

- Room, Corridor, and Solid height: `256`
- base Z: `16`
- wall, floor, and ceiling thickness: existing DMD defaults (`16`)

`data-dmd-height` is now interpreted as a finite positive numeric override. An
invalid value blocks materialization with `SVG_INVALID_DMD_HEIGHT`; it is not
silently replaced. These attributes remain preserved but unapplied:

- `data-dmd-deck`
- `data-dmd-z`
- `data-dmd-material`
- `data-dmd-connector-id`
- `data-dmd-connector-mode`

Before construction, the materializer repeats existing M5 Hollow feasibility
for Room/Corridor and Solid feasibility for Solid. It creates no Project,
Level, Deck, automatic Connection, Opening, light, brush, extrusion output, or
`.map`. `import_svg_runtime_objects` returns every pipeline stage and the
runtime object collection without assembling a level.

## M6.6 Single-Level Doom 3 Export

M6.6 is the first supported end-to-end structural path:

```text
supported architectural SVG
→ suitability gate
→ editable DMD topology and Footprints
→ semantic candidates
→ runtime Room / Corridor / Solid
→ production Level and Project
→ existing extrusion systems
→ Doom3MapExporter
→ Doom 3 Version 2 .map
```

One SVG document creates one production Level named deterministically from the
source filename. Eligible objects are assigned to one production `deck_0` with
base Z `16`. Their existing explicit runtime Z remains `16`, so vertical
resolution is consistent without applying Deck height twice. This default Deck
is only a minimal single-layer context, not multi-Deck SVG import.

Non-default `data-dmd-deck` values are deferred rather than flattened.
`data-dmd-z` and `data-dmd-material` remain preserved but unapplied and produce
explicit diagnostics. The materialized `data-dmd-height` value is consumed
without reparsing SVG metadata.

Before Level insertion, production M5 Hollow/Solid feasibility is repeated,
brush generation is attempted through each runtime object, and brush planes and
volume are checked for finite, non-degenerate output. Invalid objects are
skipped. Valid partial input may still export with `PARTIAL` status; failures
retain a named pipeline stage from parse through export.

Export order is deterministic: Rooms, Corridors, and Solids are grouped by
runtime type and sorted by deterministic runtime ID within each group. The map
contains one `info_player_start` and one diagnostic light positioned relative
to the first valid Room. These entities support inspection and are not SVG
semantics.

The exporter reads only production Project/Level/runtime geometry. Editing an
imported Footprint before export changes the generated map without rereading or
modifying the source SVG. Provenance remains in the DMD import result and is not
serialized into Doom 3 map text.

Generate the reference files with:

```text
# Historical generator is not distributed; use the maintained regression tests.
```

Input: `tests/fixtures/legacy/svg/dmd_m6_6_end_to_end.svg`
Output: `[historical local artifact; not distributed]`

Current limitations are intentional: one Level, one default Deck, no automatic
Room/Corridor Connections or Openings, no CSG, no vertical connectors, no
stairs/elevators, no multi-Deck SVG placement, and no GUI. Manual DoomEdit and
`dmap` validation remain authoritative; Python validation does not establish
that a map is leak-free.
