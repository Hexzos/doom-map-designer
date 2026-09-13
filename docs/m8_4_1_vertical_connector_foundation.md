# M8.4.1 Vertical Connector Foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

A `VerticalConnector` records explicit DMD authoring intent between world-space
locations. It is not an M8.3 spatial relationship: ABOVE, overlap, stack
candidacy, stack membership, or semantic nesting never creates a connector.

```text
M8.3 Deck_Main / Deck_Upper / calculated relation
                         │
                         ▼
M8.4.1 VerticalConnector
├── ordered ConnectorStops
│   └── world-space ConnectorAnchor (XYZ, Deck, optional host)
├── current Deck relationship query
└── derived displacement
                         │
                         ├── future Staircase
                         ├── future Lift
                         ├── future MovingPlatform
                         ├── future Ramp
                         └── future VerticalShaft
```

## Shared model

Stable connector and stop IDs are independent of display labels. Supported
types are `STAIRCASE`, `LIFT`, `MOVING_PLATFORM`, `RAMP`, `VERTICAL_SHAFT`, and
`GENERIC`. Ladder is deliberately excluded: the DMD plan treats rung/bar
ladders as later architectural/3D-mode elements rather than this generated
connector family.

Anchors are explicit world coordinates. They accept negative coordinates,
reject non-finite coordinates, reference an existing Deck, and may reference a
host Room/Corridor/Solid in that same Deck. They are not host-local and do not
automatically track later host movement. The registry refuses deletion of a
referenced Deck or host instead of silently orphaning metadata.

The first and last ordered stops expose source and target. There is no maximum
stop count, so a future Lift can have arbitrary stops. Authoring order is
preserved; `stops_by_z()` provides a separate physical ordering query.

All motion values are derived from anchors and never cached: `delta_x`,
`delta_y`, signed vertical delta, absolute vertical distance, horizontal
distance, full XYZ displacement, and `UP`/`DOWN`/`LEVEL`. Zero vertical delta,
same-Deck connections, cross-Deck connections, and lateral paths without Deck
XY overlap are valid at the shared-model level. Specialized validators may
later impose narrower rules.

## Separation and future work

`ConnectorSpatialContext` queries the current M8.3 relationship rather than
copying it, so geometry changes cannot leave stale overlap/gap metadata.
Connector creation, anchor replacement, and removal never modify Room,
Corridor, Deck, brush, patch, or `.map` output.

There are no dimensional presets because the connector study established
architecture readiness, not authoritative dimensions. M8.4.2 can consume
source/target anchors and displacement plus explicit custom width/rise/run to
build a straight staircase. Future Lift work must separately model shaft,
platform, clearance, stops, and travel; MovingPlatform must separately model
platform dimensions and travel volume.

M8.4.1 generates only
`[historical local artifact; not distributed]`. It performs no wall,
floor, or ceiling cutting and generates no connector geometry.
