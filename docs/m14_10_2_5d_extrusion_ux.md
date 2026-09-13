# M14.10 — 2.5D Extrusion UX, Vertical Composition, and AutoSnap

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.10 supplies the beginner-facing `SVG → 2.5D → BRUSH` transition while
retaining the existing Assembly preview and M14.3/M14.5 physical backend. The
published Beta 0.2.0 release is unchanged.

## Express / Auto

The toolbar presents the former Assembly workspace as **2.5D**. Internally the
stable Assembly APIs remain unchanged. Express is the default tab and exposes
only Deck, Height preset, optional Custom Height, Wall Thickness, Preview, and
Generate Deck. It discovers valid resolved Room, Corridor, and Solid objects;
References, unresolved vectors, unsupported geometry, and blocked objects are
not silently included. Construction is inferred as Hollow for Rooms/Corridors
and Solid for Solids.

The centralized preset registry is Low 96, Standard 128 (default), Tall 160,
Large 192, Industrial 256, and Custom. Existing non-preset heights resolve to
Custom without being overwritten merely by opening the project. Standard wall
Thickness is 16. Express Preview applies its complete Deck configuration as one
undoable authoring command, then rebuilds only the lightweight preview.

## Manual / Advanced

Manual reuses the authoritative project selection. Apply to Selected assigns
one preset/custom Height, Wall Thickness, and Z Offset to all compatible
selected vectors in one undo step. Different objects in one Deck may retain
different heights and offsets. The relationship is:

`effective base_z = Deck base_z + object z_offset`

Changing Deck Base Z preserves each object's offset. Configured and pending
counts are shown, and Review Pending selects every unconfigured eligible
object. Generate Deck refuses a Deck with pending or blocked eligible objects;
there is no implicit “configured only” omission.

## Preview and Generate Deck

Preview uses `AssemblyPreviewService` and displays each real footprint with its
individual bottom Z, top Z, and Hollow/Solid representation. Camera navigation,
workspace switching, and preview regeneration do not modify Physical World.
Height/Z configuration legitimately changes authoring state and supports undo.

Generate Deck obtains an existing `PhysicalCommitService` proposal and commits
it through `GeneratePhysicalGeometryCommand`. The operation is transactional,
uses the engine-validated Hollow/Solid backend, runs existing readiness and
brush-safety gates, updates revisions/locks, and remains undoable. It never runs
CSG, MAP export, or `dmap` during preview. Successful generation enables an
explicit **View in Brush** action rather than forcing a workspace transition.

## AutoSnap

AutoSnap is enabled by default in the existing `Snap ▾` menu and uses a
centralized independent 8-pixel screen-space tolerance. During a whole-object
move it considers Vertex↔Vertex, compatible parallel overlapping Edge↔Edge,
and unambiguous Vertex↔Edge translations. The moving preview displays the
resolved exact position and a green transient guide before release. Alt bypasses
both ordinary Authoring Snap and AutoSnap; disabling the menu option disables
AutoSnap.

AutoSnap applies translation only. It never rotates, scales, welds, merges IDs,
changes semantic types, mutates the locked target, creates an OpeningCandidate,
or scans imported geometry globally. Exact aligned geometry is passed through
normal M14.7 boundary analysis, which may then produce an M9 opening. This is
distinct from ordinary Authoring Snap and the explicit Snap Connection repair.

## Validation

The deterministic reference is
`dmd_m14_10_2_5d_extrusion_reference.dmd` (historical local validation project; not distributed).
It remains configured but ungenerated for the manual flow. The validation MAP
is exported from a committed clone and contains five semantic/physical objects,
33 brushes, two downstream opening records, multiple heights, one 32-unit Z
offset, a bent Corridor, a diagonal Corridor, and a Solid.

Automated validation passes 1068 tests, including 12 focused M14.10 tests.
Windows packaged smoke and manual hardware GUI review are separate gates.
DoomEdit load/save and `dmap` must be performed on the new MAP; historical
engine counts must not be reused.

## M14.10.1 Semantic → Physical contract

Semantic types are authoring state, not presentation metadata. With Construction
set to Auto, Room and Corridor resolve to Hollow, Solid resolves to Solid, and
Void creates a persistent `VOID_RESERVATION` with explicit
`EXCLUDE_PHYSICAL_OCCUPANCY` behavior and no exported brush. Construction remains
an independent `AUTO / HOLLOW / SOLID` property. Inspector and Edit-menu bulk
reassignment support Room, Corridor, Solid, and Void as one undoable/redoable,
persistent operation.

Exact Room↔Corridor shared boundaries now reconstruct both physical sides. Room
openings continue through the opening planner; footprint Corridors additionally
run controlled structural CSG on the matching wall brush. Exact straight
connectors derive their cut from the complete shared edge without generic
corner-clearance artifacts. Physical passage width resolves to the Corridor
interior clear width. Its jambs are retained portions of the original host and
terminal walls: no auxiliary connector brushes are created, no corrective overlap
is introduced, and the central passage remains empty. Both square and controlled
diagonal end topology are accepted when these invariants hold. Opening records
declare `physical_csg: BOTH_BOUNDARIES`. The DMD/MAP authoring space is Y-up; SVG Y-down
conversion happens once during import and the SVG viewport now renders that same
Y-up space. MAP export performs no second inversion.

Wall edges use inward miter joins, including diagonal connector terminations and
the L-Corridor turn. Each diagonal is an end plane of an original wall brush,
remains inside the wall-thickness band, and cannot cross the clear passage. No
corner brush is synthesized. This policy applies only to walls; floor and ceiling
decomposition is unchanged.

The SVG/DMD footprint is the authoritative exterior envelope. Hollow wall,
floor, and ceiling thickness is offset inward, never outward across a neighboring
semantic footprint. Consequently only truly coincident source edges are opening
eligible; a gap equal to a historical wall thickness is no longer hidden by
overlapping extrusions.

Create is semantic-first: Create Room, Corridor, Solid, Void, or Reference, then
Rectangle, L Shape, U Shape, Polygon, or Rounded Rectangle. These are deterministic
simple primitives, not a general-purpose Illustrator/Inkscape path editor.

Corridor clearance is estimated as minimum footprint clearance minus twice the
inward wall thickness. Values below 64 DU produce a visible warning with the
calculated clear width. This is conservative authoring guidance, not a player or
AAS traversal guarantee, and it does not silently resize source SVG geometry.

The regenerated validation MAP contains six semantic/physical records, 35 brushes,
two bilateral opening records, one explicit Void reservation, multiple heights,
and one 32-unit Z offset on the disconnected Solid. Its primary bent Corridor is
96 DU wide and retains 64 DU clear after 16 DU inward walls. Automated validation
passes 1075 tests. The previous engine results are superseded; DoomEdit and `dmap`
must be rerun on the regenerated MAP.
