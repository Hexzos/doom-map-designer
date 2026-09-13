# M8.4.5 — Moving Platform Foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

`MovingPlatformConnector` is a static architectural representation composed over the M8.4.1 `VerticalConnector`. It reuses connector identity, `ConnectorStop`, anchors, Deck references, and optional host references. Its high-level platform semantics remain distinct from `LiftPlatform`: it requires no shaft or lift clearance and can operate conceptually in open space.

## Platform and positions

`MovingPlatform` has explicit custom width, depth, and thickness. There are no dimensional presets. Its rectangular footprint is world-axis-aligned. A position anchor Z is the finished walkable top plane; the structural body bottom is derived as `anchor_z - thickness`.

Two or more unique XYZ positions are supported with no maximum. Authoring order defines the intended path and is never Z-sorted: `z=0 → z=256 → z=128` is valid. This differs deliberately from Lift's separate physical-Z view. Same-Deck and cross-Deck positions are valid without a `DeckStack`; creation is always explicit authoring intent.

## Travel path and swept volume

Consecutive positions form linear segments. Each segment derives its XYZ vector, Euclidean distance, vertical delta, and horizontal distance. M8.4.5 demonstrations validate vertical travel, while this semantic/analytical model already represents horizontal or diagonal XYZ segments without changing platform geometry.

`SweptVolume` is an axis-aligned analytical bound containing the platform body at every position and throughout each linear segment. It is not a brush and is never exported as solid geometry. The `.map` receives exactly one convex platform brush at the selected preview position; changing preview does not mutate the path or volume.

Grid 16 and Grid 8 compatibility are informational. Fine custom precision remains valid and can emit a warning. Geometry is never snapped automatically.

## Runtime boundary

M8.4.5 contains no mover entity, script, trigger, button, timing, opening, CSG subtraction, shaft generation, gameplay-clearance guarantee, or AAS claim. The future separation is:

`DMD MovingPlatform semantics → game-specific runtime adapter → Doom 3 mover entities/scripts`

A future adapter may own speed, acceleration, deceleration, wait time, activation, return behavior, and loop mode. None are core fields here. Curved/spline paths and rotation during travel are also deferred.

Historical validation used a local generator (not distributed) to create the deterministic map and JSON report. The demo contains two-position, same-Deck, cross-Deck, and non-monotonic three-position cases inside a larger sealed open test room. Manual DoomEdit load/save and `dmap` validation remains required.
