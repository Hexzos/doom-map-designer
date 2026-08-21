# Doom 3 Dimensional Study — D0/D1/D2

This study reads an already-extracted local Doom 3 dataset and produces copyright-safe derived measurements. The current local dataset root is `D:\Doom3_DimensionalStudy`, but this path is supplied on the command line and is not a product default.

No original maps, definitions, scripts, navigation data, models, materials, textures, or other game assets are copied into DMD. Output contains numeric measurements, aggregate statistics, class names, source identifiers, and primitive-level provenance only. It does not reconstruct source geometry.

## Evidence authorities

- `CANONICAL_ASSET`: a value explicitly present in an extracted game definition.
- `MEASURED`: an observation calculated from an original asset, with source map/entity/primitive provenance.
- `RECOMMENDED`: a future DMD preset derived from reviewed evidence.

D0/D1 intentionally produce zero `RECOMMENDED` records. Values not explicitly established in assets remain `NOT_FOUND`; remembered or assumed Doom 3 dimensions are not inserted. A later, separately authorized study of the official GPL source will add `CANONICAL_CODE` evidence for player bounds, view height, movement/step constraints, monster bounds, and navigation constants.

## Method

The analyzer recursively discovers assets and processes one `.map` at a time. It records a manifest, parses entities, `brushDef3`, and `patchDef2`, and continues after recoverable malformed/unsupported primitives.

Brush bounds are reconstructed from intersections of plane triplets and retained only when the resulting convex vertices satisfy every brush half-space. Measurements remain floating-point Doom units and are never snapped. A brush is a raw primitive, not an inferred Wall, Room, Corridor, Floor, or Stair.

Patch inventory records grid dimensions, control-point count, bounds, material, and ownership. Patches are visual observations and are not treated as sealing geometry. Entity inventory records actual class frequencies and DEF resolution; player starts contribute origins only, never inferred collision dimensions.

Grid alignment is reported independently for X, Y, and Z against powers of two from 1 through 64. Dimension and Z outputs contain descriptive statistics, percentiles, and recurring exact/near-exact values. Outliers remain present. Results are additionally stratified into `CAMPAIGN`, `MULTIPLAYER`, `TEST_OR_DEVELOPMENT`, and `UNKNOWN`; analytical architecture-family tags remain `UNKNOWN` until configured evidence exists.

## Running

From the repository root on PowerShell:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m dmd.tools.doom3_study `
  --doom3-data 'D:\Doom3_DimensionalStudy' `
  --output 'analysis\doom3_dimensions'
```

To produce a campaign-only analysis, add `--map-classification CAMPAIGN`. The option can be repeated to select multiple classes.

Generated files are:

- `dataset_manifest.json`
- `raw_brush_measurements.csv`
- `raw_patch_measurements.csv`
- `entity_inventory.csv`
- `grid_statistics.json`
- `z_statistics.json`
- `dimension_frequencies.json`
- `canonical_asset_evidence.json`
- `study_summary.json`

## Limitations and roadmap

D0/D1 are raw discovery and measurement. They do not infer architectural semantics or create dimensional presets.

- D2 — Semantic Spatial Reconstruction: reconstruct candidate architectural structures from primitives and entities.
- D3 — Assisted Classification: classify Rooms, Corridors, Doors, Stairs, Platforms, and related structures with confidence/review.
- D4 — Dimensional Statistics: analyze reviewed semantic dimensions, ratios, and clusters.
- D5 — Doom 3 Profile: propose evidence-backed `profiles/doom3_dimensions.json` values.

The study does not implement Decks, Z architecture, stairs, elevators, vertical connectors, terrain, dimensional Room/Corridor/Door presets, or any part of M8.

## D2 semantic spatial reconstruction

D2 consumes the immutable D0/D1 measurements and analyzes campaign maps only. It emits traceable candidates for structural, detail, trim, and sealing brushes; Floors, Ceilings, Walls, Doors and plausible openings; Room, Corridor, Platform, Step, and Stair semantics; local vertical planes; analysis-only connectivity; and patch conventions. Every candidate carries confidence, evidence, source provenance, and diagnostics. Ambiguous or weakly supported cases remain explicit and are added to the review queue.

The reconstruction is intentionally conservative. Surface and volume tests combine brush orientation and proportions, world/entity ownership, nearby entities, wall support, and Door correlation. Equal Z values are clustered locally rather than globally, and are never interpreted as Decks. Platform, Step, and Stair records are preliminary elevation candidates: they do not assert traversal, gameplay function, or a production Z architecture.

Run D2 after D0/D1:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m dmd.tools.doom3_semantics `
  --doom3-data 'D:\Doom3_DimensionalStudy' `
  --analysis 'analysis\doom3_dimensions'
```

The generated D2 files are `semantic_brush_classification.csv`, the Floor/Ceiling/Wall/vertical-plane/Door/Room/Corridor candidate CSVs, `spatial_connectivity.json`, `patch_conventions.json`, `semantic_statistics.json`, `semantic_review_queue.csv`, and `d2_summary.json`. The connectivity document also carries the preliminary Platform, Step, and Stair candidates.

D2 reports measured semantic distributions, not DMD defaults or recommended presets. It produces zero `RECOMMENDED` records, does not copy source assets or full geometry, and requires D3 assisted review before its semantic statistics can be treated as authoritative.

## D3 assisted semantic validation

D3 creates a separate, reproducible review dataset under `analysis/d3/`. It samples D2 candidates across maps, confidence levels, orientations, dimensional modes, common cases, and outliers using a documented seed and stable SHA-256 ordering. Stair candidates are retained exhaustively. Review records preserve D2 classification, confidence, evidence, diagnostics, measurement references, analytical bounds, and available local context.

Review state is one of `UNREVIEWED`, `CONFIRMED`, `REJECTED`, `RECLASSIFIED`, or `UNCERTAIN`. Reclassification preserves the original class and requires a new class. D2 files are hashed before and after generation and are never overwritten. Confirmation and error rates remain `null` until actual human reviews exist, and always report their sample size.

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m dmd.tools.doom3_validation `
  --d2-analysis 'analysis\doom3_dimensions' `
  --output 'analysis\d3'
```

D3 also detects `StackedArchitectureCandidate` records. These require substantially overlapping local XY footprints and separate usable D2 spatial volumes at different Z ranges. Each record includes overlap ratios, vertical gaps, layer signatures, supporting semantic IDs, possible vertical-connection evidence, confidence, and a derived elevation diagram. They are geometric observations only: no Deck labels, Deck numbering, DMD presets, or recommended dimensions are generated.

Classifier feedback is stored separately as unvalidated proposals. A generated review dataset is ready for human-assisted review, but it is not ready for D4 consolidated statistics until actual reviews establish classifier reliability.

## D3.1 rapid visual human validation

D3.1 selects 120 records from the existing D3 population with deterministic stratification. It generates a framework-free local HTML review page, one simplified analytical SVG per record, a machine-readable copy of the selected records, an initially empty results JSONL file, and a summary containing the D4 sanity gate.

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m dmd.tools.doom3_rapid_review `
  --d3-analysis 'analysis\d3' `
  --output 'analysis\doom3_dimensions\d3_1_review'
```

Open `index.html` locally, select a validation state on each card, optionally enter a reclassification and note, then use **Export d3_1_reviews.jsonl**. Browser decisions remain local until explicitly exported. Place the exported file in the pack's `results/` directory and rerun the command to calculate reviewed totals and the D4 gate.

The pack shows only derived bounds, coordinates, dimensional metadata, evidence, provenance, and simplified projections. It does not reproduce textures or source map content, automate DoomEdit, modify D2/D3, assign Deck semantics, or generate presets. The gate remains closed without human results. A repeated rejection/reclassification pattern may block D4; isolated errors do not automatically do so.
