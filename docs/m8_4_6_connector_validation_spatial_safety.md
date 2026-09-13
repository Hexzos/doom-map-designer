# M8.4.6 — Connector Validation & Spatial Safety

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.4.6 adds deterministic, non-mutating spatial validation across Straight Staircase, Composite Staircase, Lift/Shaft, and MovingPlatform. It introduces no connector type and changes no generated geometry.

## Architecture

```text
CONNECTOR SEMANTICS
        |
        v
GENERATED / PREVIEW GEOMETRY
        |
        + RESERVED SPACE
        + HOST / DECK CONTEXT
        |
        v
M8.4.6 VALIDATION
        |-- DOMAIN
        |-- HOST
        |-- SPATIAL
        `-- CROSS-CONNECTOR
                 |
                 v
           DIAGNOSTICS

No mutation
```

Domain validity remains owned by each connector constructor; the orchestration layer does not duplicate staircase, lift, or platform rules. Host validation checks existence, Deck agreement, and conservative anchor placement. Anchor classifications are `INSIDE`, `ON_BOUNDARY`, `NEAR_BOUNDARY`, and `OUTSIDE`. This is explicitly `BOUND_BASED`, not exact polygon containment.

## Structural and reserved bounds

Brush bounds are derived from their convex plane intersections. Straight-stair occupancy aggregates every step; composite occupancy aggregates both flights and the landing. Lift structural bounds derive from the four shaft wall brushes, while its reserved bound is the separate inner clear volume. MovingPlatform preview bounds derive from its single brush and its reserved bound directly reuses the M8.4.5 analytical swept volume.

None of these analytical occupancy/reserved bounds are exported as worldspawn solids. Generated brushes remain derived preview/structural output; connector semantics remain authoritative.

Expected source/target host contact is excluded from unrelated-structure checks. Positive-volume bounds overlap with unrelated architecture produces a connector-specific diagnostic. Boundary-only contact is not treated as intersection. Cross-connector reserved overlaps are conservative warnings, except two independent overlapping lift spaces, which are conflicts. Pieces belonging to one connector are never cross-compared.

## Diagnostics and limitations

Diagnostics carry severity, code, connector and optional object/path IDs, bounds, message, suggestion, `fallback_applied=false`, and `analysis=BOUND_BASED`. Results distinguish domain, host, and spatial status; project results provide per-connector details, cross-connector diagnostics, and deterministic counts.

AABB broad-phase overlap can report conservative likely conflicts and cannot establish exact CSG collision. No exact Boolean engine, automatic repair, movement, resizing, reassignment, opening, or CSG is performed. Deck relationships provide context only and are not validity prerequisites.

Future Brush Mode may expose reserved volumes and conflicting brushes. Future 3D Mode may visualize valid/warning/conflict states as green/yellow/red. Those interfaces and corrections remain manual and are outside this milestone. The product flow remains `SVG Mode → Brush Mode → 3D Mode → .map → DoomEdit`.

Historical validation used a local generator (not distributed) for the deterministic JSON report. It contains a separated valid case for every implemented connector family plus isolated debug cases for unrelated stair, lift, moving-platform, host, and cross-connector conflicts. No M8.4.6 map is required because production geometry did not change.
