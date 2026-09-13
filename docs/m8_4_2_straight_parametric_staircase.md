# M8.4.2 Straight Parametric Staircase

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

> **Final M8.4 geometry adjustment:** production stairs use `FLOATING_TREADS`.
> Every step is an independent convex cuboid whose walkable top retains the
> established `source_z + rise ... target_z` sequence. `tread_thickness`
> extends downward from that top and is independent of rise, run, and width.
> Progressively taller floor columns are no longer generated, leaving the
> underside open for later manual supports and detailing.

`StraightStaircase` composes the M8.4.1 `VerticalConnector` identity, Deck and
host references, ordered source/target anchors, and displacement. It adds only
explicit custom `width`, `rise`, and `run`; no Doom 3 dimensional presets exist.

## Exact parameter contract

The anchor Z difference is the authoritative total height. `step_count` means
the number of equal vertical increments (and generated convex step brushes)
required to reach the other anchor. The vertical distance must divide exactly
by `rise`. Required horizontal distance is exactly:

```text
step_count * run
```

It must equal the source-to-target XY distance within the shared `1e-6` DU
tolerance. The generator never adjusts rise, run, anchors, or target Z, never
adds a fractional riser or hidden landing, and rejects zero vertical or zero
horizontal displacement. Downward semantic authoring is preserved while
physical brush generation normalizes from the lower toward the upper anchor.

Anchors form the centerline. Forward is normalized XY displacement; right is
`(-forward_y, forward_x)`. The requested width extends equally by `width/2` on
both sides. Cardinal and arbitrary-angle straight stairs use the same basis.

## Brush construction

Each increment is an independent rectangular convex prism occupying one
horizontal `run`. All prisms share the lower anchor Z as structural bottom;
successive tops are `lower_z + (index + 1) * rise`. Adjacent footprints meet
without gaps, and the final brush surface equals the upper anchor Z exactly.
The target floor acts as the final tread, so no duplicate terminal slab is
generated. Brushes, not patches, form the stair mass.

Rooms and floors are not cut or modified. Demonstrations place stairs in open
validation space; later topology work owns floor holes, wall openings and
DoorOpening integration. Same-Deck and cross-Deck stairs are valid without XY
Deck overlap, DeckStack membership, parenthood, or StackCandidate evidence.

Grid 16 and Grid 8 compatibility are informational calculations over anchors
and parameters. Fine dimensions at or below 4 DU produce
`STAIR_FINE_PRECISION` but remain valid when the brush geometry is valid. No
automatic snapping occurs.

## Scope and evidence

The V1 connector study established that the architecture was ready, but its
candidate extraction did not validate a trustworthy common rise/run/width
family. Values in the demo are therefore authoring examples, not official Doom
3 standards. Structural validity does not claim player, AI, AAS, or
`pm_stepsize` compatibility.

Future editing can replace connector anchors or recreate the immutable
parameter object and regenerate brushes while retaining connector identity.
M8.4.3 may add flights, turns and landings. Railings, collision ramps,
automatic fitting, L/U/spiral stairs, Lift, MovingPlatform and topology cutting
remain outside M8.4.2.
