# Beta 0.1 Architecture Summary

Beta 0.1.0 establishes one deterministic, transactional path from semantic SVG
input to editable id Tech 4 world brushes:

```text
SVG source
  -> M10 geometry + semantic import
  -> M8 Deck/Z assignment
  -> M11 construction planning
  -> existing Hollow or Solid generation
  -> M9 relationship/opening planning
  -> atomic Level commit + validation
  -> existing Doom 3 map serialization
```

Each stage keeps analysis separate from mutation. Source identity and semantic
provenance survive the pipeline; Deck placement owns vertical decisions;
construction metadata selects HOLLOW, SOLID, or AUTO independently of SVG fill
and stroke; and SVG overlap can only propose an opening rather than directly
performing CSG. Physical work is staged on a cloned Level and becomes visible
only when the complete build succeeds.

The Beta reference exercises two Rooms, one Corridor, two physical passages,
and one non-rectangular structural Solid. Identical source and settings produce
byte-equivalent reports and map output. DoomEdit/`dmap` validation confirms the
result is consumable by the target engine toolchain.

See [M9](m9_openings_csg_architecture.md), [M10](m10_svg_importer.md), and
[M11](m11_svg_to_brush_pipeline.md) for the detailed contracts and boundaries.
