# Doom 3 Dimensional Profile — D5.1 Review

Profile 1.1.0, schema 1.0.0. The schema version is introduced because D5 had no explicit version fields; D5.1 adds dimension classes, Door authoring semantics, reviewed Hollow/Grid sections, and future-requirement fields. The historical D5 profile remains unchanged.

## D5 audit

All 20 D5 recommendations were reviewed: {'CONFIRMED': 7, 'REFINED': 9, 'DOWNGRADED': 3, 'RECLASSIFIED': 1, 'NEW_D5_1_RECOMMENDATION': 4}. Thickness values were downgraded from a preferred default to independent 8/16/32 recommended ranges. Corridor profiles now preserve measured width-height co-occurrence.

## Grid

8 DU is the general structural authoring resolution; 16 DU is a coarser modular resolution. Both are recommendations, not engine requirements. Allowed precision remains broader, warning states are semantic, and unsupported numeric thresholds are not invented. Grid is independent from thickness.

## Hollow

Future shells require convex pieces, clean touching boundaries, minimized overlap/fragmentation, opaque brush sealing, adaptive snapping, and independent wall/floor/ceiling thickness. Orthogonal geometry favors strong grid compatibility; curved evaluated points retain necessary precision. No production code changed.

## Rooms and Corridors

Room values remain DMD authoring presets derived primarily from original-game distributions. Corridor choices use measured co-occurring width-height pairs and exclude 32 DU from stable baseline use.

## Door authoring profile

| Profile | Clear width | Clear height | Authority | Confidence | Intended use | Gameplay minimum? |
|---|---:|---:|---|---|---|---|
| COMPACT | 64 | 96 | DMD_RECOMMENDATION | MEDIUM/EXPERIMENTAL | technical or compact opening | NO |
| STANDARD | 96 | 128 | DMD_RECOMMENDATION | MEDIUM | general authoring baseline | NO |
| WIDE | 128 | 128 | DMD_RECOMMENDATION | MEDIUM/EXPERIMENTAL | wider industrial circulation | NO |
| LARGE | 128+ | 160+ | DMD_RECOMMENDATION | LOW/EXPERIMENTAL RANGE | large industrial architecture | NO |

DoorOpening remains distinct from DoorLeaf, DoorFrame, DoorTrack, DoorModel, and DoorMover. Architectural reservation has no universal dimension. SVG lines locate host-boundary intent; Z derives from the host floor and semantic height. Topology-aware shell generation is preferred to blind CSG subtraction. Visportal assistance is optional future work. Gameplay clearance remains insufficient.

## Steps, patches, and vertical architecture

Step/Stair presets remain blocked. Patch 3x3 is a default starting control grid, never a universal limit or sealing surface. Stacked architecture remains contextual; an 8-DU relationship may be slab thickness, and observed depth is not a Deck limit.

## Future systems

The profile records requirements for SVG/Hollow, Door semantics and Z, optional visportals, vertical architecture, decorators, damaged decoration, and terrain. None are implemented here.
