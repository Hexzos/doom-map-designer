# SVG Structural Suitability

M6.1B separates two questions that are not equivalent:

```text
Valid and compatible SVG != suitable DMD architectural geometry
```

The suitability analyzer consumes the normalized M6.1 document and returns a
machine-readable compatibility report. It does not alter the SVG or create
production vertices, footprints, Rooms, brushes, or maps.

## Import Status

- `READY`: all relevant candidates pass structural checks.
- `READY_WITH_WARNINGS`: conversion may continue after non-blocking notices.
- `PARTIAL`: approved elements may continue while rejected elements are
  skipped.
- `REVIEW_REQUIRED`: structural intent is ambiguous and requires a decision.
- `REJECTED`: a hard document limit or unsuitable geometry prevents safe
  continuation.

Individual elements are classified as `SUPPORTED`,
`SUPPORTED_WITH_WARNING`, `REVIEW_REQUIRED`, `UNSUPPORTED`, or `IGNORED`.
Diagnostics use `INFO`, `WARNING`, `REVIEW`, `ERROR`, and `FATAL` severities
plus stable codes such as `SVG_SELF_INTERSECTION` and
`SVG_ANALYSIS_BUDGET_EXCEEDED`.

The report exposes `can_continue`, `approved_elements`, `review_elements`, and
`rejected_elements` so a later import stage does not need to repeat analysis.

## DMD Safety Limits

All thresholds are centralized in `SVGImportLimits`. Soft limits request review
while hard limits skip an element or reject the document. They cover document
and structural element counts, vertices, edges, path and curve commands, group
and transform depth, overlap checks, and estimated convex decomposition parts.

These are conservative DMD safety and editability thresholds. They are not
claimed to be id Tech 4 or Doom 3 engine limits, and they are deliberately easy
to tune after practical DoomEdit and `dmap` testing.

Complexity is classified deterministically as `SIMPLE`, `MODERATE`, `COMPLEX`,
or `EXCESSIVE`. “Illustration-like complexity” describes measured properties
such as excessive curves, vertices, paths, overlap density, or decomposition
estimates. It does not recognize subject matter or use machine learning.

## Structural Checks

Closed rectangles, polygons, closed paths, circles, and ellipses are treated as
potential structural candidates without assuming that they are Rooms. Open
lines, polylines, and paths remain distinguishable.

Temporary, bounded analysis points support checks for:

- zero area, duplicate/collapsed edges, and invalid bounds;
- self-intersection and tiny edges relative to document scale;
- effective transformed bounds and geometry outside the primary `viewBox`;
- estimated decomposition, Hollow, and Solid suitability.

Curve diagnostics use bounded samples/endpoints only. They do not perform final
curve flattening or production polygonization. A failed Hollow precheck never
silently falls back to Solid; the report presents each possibility separately.

## Spatial Relationships

The analyzer applies effective root/group/element transforms before comparing
closed candidates. A bounding-box broad phase avoids unnecessary detailed
checks, and `max_overlap_checks` prevents unbounded pair analysis.

Relationships are classified as:

- `DISJOINT`
- `TOUCHING`
- `SHARED_EDGE`
- `CONTAINED`
- `PARTIAL_OVERLAP`
- `IDENTICAL`

Touching and shared edges are recorded without being treated as errors.
Containment, partial overlap, and identical geometry require review because
M6.1B cannot safely infer architectural meaning. No boolean operation, merge,
repair, or automatic semantic assignment is performed.

## Pages, Artboards, and Partial Import

The primary SVG canvas and ordinary groups are supported. Application-specific
page or artboard metadata has no universal SVG meaning, so ambiguous metadata
produces `SVG_MULTIPAGE_METADATA` and a recommendation to export intended
artboards separately or add explicit DMD Deck metadata.

Decorative text, images, filters, masks, animation, and similar content are not
structural by default and remain non-fatal when compatible candidates can be
analyzed. Unsupported structural geometry may produce a partial report rather
than rejecting otherwise usable vectors.

Security restrictions from M6.1 remain active: no external entities, scripts,
remote fetches, external file loading, or source mutation.
