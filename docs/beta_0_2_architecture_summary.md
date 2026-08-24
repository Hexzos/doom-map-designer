# Beta 0.2 Architecture Summary

Beta 0.2.0 freezes the first validated native authoring architecture:

```text
Native Project
├── Sources
│   └── SVG
├── Semantic World
├── Assembly (derived preview only)
└── Physical World
    └── Doom 3 MAP export
```

## Authoring and physical separation

The core rule is `SVG / Semantic World != Physical World`. Imported or created
semantic geometry represents design intent. Assembly is derived and must not
mutate Physical World. Physical generation is an explicit, validated,
transactional commit. A committed semantic source is locked; editing after an
explicit unlock advances its authoring revision and makes its physical result
stale. DMD does not automatically regenerate the full map.

## Revisions, rebuild, and preservation

Authoring and physical revisions expose whether geometry is current or
`PHYSICAL_STALE`. DMD supports Rebuild Selected, Rebuild Affected, and Rebuild
All. Affected expansion follows direct structural boundaries, and unrelated
physical geometry is preserved byte-equivalently where possible. This
selective contract is foundational for later materials, assets, generators,
lighting, and environmental detail.

## Provenance and conflicts

Physical objects distinguish `GENERATED_PHYSICAL`, `GENERATED_MODIFIED`, and
`MANUAL_PHYSICAL`. Manual edits to generated geometry produce explicit
divergence. Semantic regeneration must not silently overwrite generated-
modified or manual geometry; the proposal reports a rebuild conflict instead.

## Persistence

The native `.dmd` V1 document persists identity, coordinate system, Decks,
Sources, import sessions, Semantic World, Physical World, openings, locks,
revisions, provenance, and namespaced extensions. Serialization is
deterministic and validated before state replacement. A committed Physical
World can be reopened and exported without access to the original SVG.

Location Zones provide persistent project-domain grouping. Doom 3
`info_location`/HUD integration remains future work.

The validated reference and evidence are documented in
[M14.5](m14_5_svg_hollow_end_to_end.md). Future architecture begins with
[M15](DMD_Roadmap.md) and is not part of Beta 0.2.0.
