# Doom 3 Vertical Connector Study — V1

## Method and scope

V1 did not repeat D1–D5. It reused 3,400 Step candidates, 58 Stair groups, 678
static platform-proportion candidates, raw per-entity brush bounds, canonical
entity evidence, and D5.1 decisions. Twenty original campaign maps were
revisited for targeted `func_elevator` and named lift/platform mover spawnargs.
Geometry correlation reused D1 measurements. Historical profiles and production
DMD code were not changed.

## Staircases

The D2 grouping weakness was confirmed. Fifty-seven groups are LOW confidence;
one is REVIEW_REQUIRED; none simultaneously demonstrate sequential XY
adjacency, progressive elevation, regular rise, regular run, and consistent
width. Therefore V1 reports no validated common rise, run, width, total rise,
step count, landing pattern, or Grid 16/8 compatibility. This is a negative
research result: the 58 groups must not seed presets. Original geometry needs a
future face/material/walkability review before numeric synthesis.

## Lifts and moving platforms

V1 isolated 82 semantically targeted mover entities across 20 maps, including
32 `func_elevator` entities and named lift/platform movers. No case supplied the
complete required correlation of entity semantics, associated recoverable
platform geometry, explicit vertical displacement, and architectural shaft or
access context. Script-defined destinations and model indirection are common.
Consequently lift and moving-platform measurement files contain no validated
population and no dimensional preset is proposed.

Shaft dimensions, platform dimensions, clearance, stops, and travel remain
separate schema concepts. Missing travel is recorded as unresolved and never
fabricated. Empty vertical space is not classified as a shaft.

## Community cross-validation

Doom 3 documentation identifies `pm_stepsize` and the separate AAS workflow but
does not establish a verified numeric stair convention in the reviewed pages.
Doom 3 mover tutorials corroborate script-driven movement and careful mover
origin alignment. Dark Mod sources corroborate multi-state elevators and
scripted platforms only as `IDTECH4_PRACTICE`; their examples are not Doom 3
scale evidence. No false dimensional consensus was found.

## DMD synthesis

V1 safely informs field separation, Custom/unresolved modes, multi-stop-capable
data design, and later dmap/AAS validation. It does not safely inform Compact,
Standard, Wide, Industrial, or Large dimensional presets. Player, AI, and AAS
limits remain `UNCONFIRMED`. Ladders are explicitly excluded.

Ready to inform M8.4 architecture: **YES**. Ready to inform M8.4 dimensional
presets: **NO**.
