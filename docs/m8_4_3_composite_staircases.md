# M8.4.3 Composite Staircases

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

> **Final M8.4 geometry adjustment:** both flights use uniform-thickness
> `FLOATING_TREADS`, and the landing is an independent suspended brush with the
> same configurable tread thickness. Landing top elevation and flight endpoint
> conventions remain unchanged.

`CompositeStaircase` composes two `StairFlight` values and one rectangular
`StairLanding`. Every flight delegates brush generation to the manually
validated M8.4.2 `StraightStaircase`; there is no second step algorithm.

Supported shapes are `L_SHAPED` and `U_SHAPED`. L stairs rotate the second
flight 90 degrees LEFT or RIGHT relative to the normalized `initial_heading`.
U stairs reverse it 180 degrees and offset the second centerline laterally by
`width + flight_gap`; zero and positive custom gaps are valid.

Width, rise, run, landing depth and gap are explicit custom parameters. Landing
width equals stair width for L shapes as a DMD composition convenience. For U
shapes the landing spans both flight widths plus the gap laterally and uses the
custom landing depth perpendicular to that span. None of these values is a
Doom 3 preset.

Total steps retain the M8.4.2 vertical-increment convention and exact
divisibility rule. An explicit first-flight count leaves the remainder to the
second. Balanced mode uses `floor(total/2)` first, so an odd total gives the
larger remainder to flight two (11 → 5 + 6). Each flight must contain at least
one step.

The physical lower endpoint, normalized initial heading, split and dimensions
derive all internal anchors. Landing elevation is `lower_z + first_steps *
rise`. External source/target anchors remain authoritative, and generation is
rejected if the resolved endpoint differs by more than `1e-6` DU. No parameter
or anchor is adjusted automatically. Semantic downward direction is retained
while physical construction normalizes upward.

The landing is one finite convex prism with the same structural bottom as the
lower staircase and a top exactly at the flight junction. Flight 1 terminates
and flight 2 begins at that elevation. Composite geometry is additive convex
brush composition—never a concave brush, patch or CSG subtraction.

Same-Deck and cross-Deck composition require neither DeckStack membership nor
XY overlap. Grid 16/8 checks and fine-precision warnings remain informational;
there is no snapping. Successful structural generation makes no gameplay,
player, AI or AAS claim.

Future work may generalize the list-shaped `StairFlight`/`StairLanding`
composition to more than two flights, multiple landings, arbitrary turn
sequences, automatic fitting, stairwell cutting and 3D handles. M8.4.3 does not
implement those features, winders, spiral/curved stairs, railings, Lift or
MovingPlatform.
