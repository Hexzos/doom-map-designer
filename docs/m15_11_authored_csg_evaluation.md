# M15.11 evaluation — authored Polygon / Polyline → CSG

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

Status: evaluation only; authored-guide CSG is not enabled or declared complete.
The texture-sizing UI is a separate implemented correction in this change.

## Evidence / blockers

1. PhysicalCSGService.subtract/intersect currently operate on axis-aligned
   bounding boxes. _bounds validates convex safety but does NOT reject
   non-axis-aligned input. Brush Safety alone therefore does not prove Boolean
   correctness.
   Reproduction: triangular prism [(0,0),(256,0),(0,256)], Z 0..32;
   cutter box X/Y 200..216, Z -1..33. The cutter is outside the triangle.
   Current subtraction reports accepted with four brushes and the result
   contains (240,240,16), which the original target does not contain.
   This is an existing service defect, not a safe foundation for polygon CSG.
2. PhysicalProposalCommand records full before state and deterministic after
   state, but removes entire owning objects of selected brush IDs. Applying it
   unchanged to one component can remove unselected group siblings.
3. CSGOperandContext has physical target/cutter IDs, not an authored guide role,
   multiple targets, or a non-destructive authored-guide proposal lifecycle.
4. Brush-authored path records preserve nodes/plane/closed state, but the SVG
   corner-radius service is not an existing radius adapter for those records.
   Radius metadata must be explicitly adapted, not inferred from point colors
   or silently flattened into the authoritative source.

## Proposed reuse, without a second engine

| Requested pipeline | Existing pieces / required adaptation |
| --- | --- |
| Closed Polygon → cutter | Read retained authored record; validate planar contour; reuse Footprint2D, decompose_to_convex and _profile_prism. Do not call CreateAuthoredPathBrushCommand: that commits source and physical geometry. Temporary candidates must remain transient. |
| Open Polyline → planes | Reuse ClipPlane and PhysicalCSGService.split_plane; derive one plane per segment from the stored working plane, not the current camera. Process source segment order and current fragments deterministically. |
| Working planes | XY extrudes/cuts along Z; XZ along Y; YZ along X. Bottom/Back/Right display flips do not change stored coordinates. |
| Through Target | Aggregate selected target bounds on the extrusion axis; use [minimum-margin, maximum+margin]. Margin must be documented against existing tolerances and verified on large/off-grid targets. No infinite or fixed-span cutter. |
| Concave polygon | Reuse safe convex decomposition for temporary cutter candidates. Extend Boolean operations inside the existing PhysicalCSGService using its plane clipping primitives; never substitute AABBs for the source contour. |
| Corner radius | Preserve exact metadata and original nodes; adapt existing adaptive planar approximation to a copied candidate. Reject unsupported radius records explicitly until that adapter is validated. |
| Shared services | PhysicalCSGService, ClipPlane, PlaneSolidService, decomposition/profile prism, BrushAuthoringProposal, and snapshot-based undo commands. |
| Safety | Validate source intersections/short edges; validate each cutter and fragment; check occupancy/volume and overlaps as well as convexity. Reject microscopic/degenerate outcomes and define explicit empty-result behavior. |
| Provenance | CSG_DERIVED result with authored source ID, original target brush IDs and operation. Preserve source record and unselected siblings/semantic ownership. |
| Preview | Explicit Source Guide / Target Brushes / Operation; temporary fragment overlay; no project mutation. One active proposal with Accept/Cancel. |
| Undo/Redo | One independent accepted command. Store exact before/after target replacement and provenance; redo must not recompute CSG. |
| Packaged runtime | Not executed for authored-guide CSG because no implementation was enabled. A–L acceptance cases from the request remain pending. |
| Unsupported now | Authored polygon Boolean adapter, arbitrary convex Boolean correctness, concave multi-cutter Boolean composition, multi-segment/multi-target authored split orchestration, radius adapter, transient preview and subset-safe commit. |

## Recommended implementation order

1. Fix and regression-test non-axis Boolean correctness within the existing
   service; protect unselected siblings in result commits.
2. Add authored source/target adapters and non-destructive proposal lifecycle.
3. Implement open path plane splitting and closed polygon Through Target
   subtraction; only expose Split/Intersect once validated.
4. Test all three planes, concavity, source retention, radii, off-grid data,
   cancellation, exact Undo/Redo and canonical MAP export, then packaged/manual
   runtime and Doom 3 validation.

Stable SVG movement, Grid, AutoSnap-disabled state, Smart Guides and FOV
were not changed. No CSG behavior was modified as part of this evaluation.
