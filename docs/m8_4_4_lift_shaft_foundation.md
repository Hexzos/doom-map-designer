# M8.4.4 — Lift & Shaft Foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.4.4 adds a static architectural `LiftConnector` built by composition over the M8.4.1 `VerticalConnector`. It reuses `ConnectorStop`; the stored tuple remains authoring order, while `physical_stops` returns a deterministic Z-sorted view. A lift requires two or more uniquely elevated stops, supports any number of stops, and allows same-Deck and cross-Deck associations without requiring a `DeckStack`.

## Model and conventions

`LiftShaft`, `LiftPlatform`, `LiftClearance`, stops, and travel are separate concepts. All dimensions are explicit custom authoring values; no Doom 3 lift presets exist. Shafts are rectangular, world-axis-aligned, and use **inner clear width/depth plus wall thickness** as the authoritative convention. Outer dimensions are derived. Four non-overlapping convex wall brushes form the controlled shell; the larger sealed demo room provides world sealing.

`LiftPlatform` independently owns width, depth, and thickness. Clearance has left, right, front, back, above, and below components; zero is valid but warned, negative values are rejected, and asymmetric values are supported. Platform plus horizontal clearance must fit the inner shaft. At a stop, anchor Z is exactly the finished walkable platform top; its structural body extends downward by platform thickness. Vertical bounds must contain that body and requested above/below clearance at every stop.

Travel is vertical only. Lowest/highest Z and span are derived from physical stops rather than stored. `LiftTravelResolution` distinguishes `EXPLICIT_STOPS`, `SCRIPTED_UNRESOLVED`, and `CUSTOM_EXTERNAL`; known shaft geometry remains independent of unresolved runtime destinations. The generated demo uses explicit stops and one selected static preview stop per lift. Grid 16 and Grid 8 checks are informational and never snap geometry.

## Scope boundary

This milestone is a **static architectural foundation**. It creates no mover entity, script, trigger, button, door/opening, floor cut, wall cut, destructive CSG, AAS claim, or gameplay movement. The intended future boundary is:

`DMD Lift Semantics → game-specific runtime adapter → Doom 3/Quake 4/Prey/custom idTech4 entities and scripts`

That adapter is not implemented here. M8.4.5 MovingPlatform is also not implemented.

The V1 study already established that mover destinations may be script-defined or indirect, multi-stop architecture is necessary, shaft/platform/clearance/travel must remain separate, and corpus evidence does not justify dimensional presets. No map mining or new community research was performed for M8.4.4.

## Demo

Historical validation used a local generator (not distributed). It produces the `.map` and deterministic JSON report under `[historical local artifact; not distributed]`, with a two-stop lift, a three-stop cross-Deck lift whose authoring order differs from physical order, and a same-Deck lift with asymmetric clearance. DoomEdit `Map_LoadFile`, `Map_SaveFile`, and `dmap` validation remains manual and required.
