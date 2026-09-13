# M10 Production SVG Importer

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M10 provides a GUI-independent Parse -> Analyze -> Plan -> Review/Auto ->
Commit workflow. It accepts DMD-prepared and generic SVG and produces
source-independent normalized regions, semantic interpretations,
IncomingLayouts, DeckImportPlans, Room/Corridor objects, and M9 opening
candidates. Analysis is non-mutating and overlap never directly performs CSG.

## Supported input and coordinates

The production subset includes `rect`, `polygon`, and supported `path`
commands (`M/L/H/V/Z` plus the existing curve adapter's supported cubic,
quadratic, and arc commands). Circles and ellipses use bounded deterministic
approximations. Nested translate, scale, rotate, matrix, and supported skew
transforms compose through the existing parser. Unsupported constructs and
unsafe geometry produce diagnostics rather than being silently ignored.

SVG user units and `px` map 1:1 to DMD units. Document `mm`, `cm`, `in`, `pt`,
and `pc` are parsed explicitly but geometry attributes retain the safe
user-unit/px restriction. No real-world scale is inferred. `viewBox` and the
canonical document-level Y-down to DMD Y-up transform preserve visual
orientation. Existing IDs are retained; missing IDs receive deterministic
document-path/order identities.

## Semantic contract

Precedence is explicit `data-dmd-*` metadata, recognized group/layer names,
fill color, multi-signal geometry inference, user override, then safe fallback.
Supported metadata is `type`, `deck`, `height`, `thickness`, `base-z`, and
`name`. Invalid properties warn and fall back without invalidating otherwise
valid SVG geometry.

Recognized groups include Rooms, Corridors, Ignore, and Deck forms such as
`Deck_1`, `Deck 1`, `deck:1`, and `DMD Deck 1`. The compact fill palette is
ROOM `#4caf50`, CORRIDOR `#2196f3`, and IGNORE `#9e9e9e`. Color never encodes
a Deck. Metadata overrides groups and colors.

Geometry inference combines elongation, compactness, area feasibility, and
spatial context conservatively. Results preserve provenance and HIGH/MEDIUM/LOW
confidence. AMBIGUOUS_SPACE and UNKNOWN remain inspectable; open, degenerate,
self-intersecting, or otherwise unsafe contours become
INVALID_FOR_EXTRUSION. Overrides can change type, display name, Deck, height,
thickness, or Base Z without reparsing.

## Integration and workflows

Each resolved space becomes an IncomingLayout and uses the M8.5 Deck planner;
Deck identity does not imply Z. Object/local values flow into the established
profile fallback. Semantic Room/Corridor objects retain stable source identity.
M9 discovers local OpeningCandidates from the preview objects, but no opening
plan is committed during SVG analysis.

Commit rejects blocking geometry and duplicate source identity, stages all
objects, and restores the original Level on failure. Stable IDs prepare future
reimport, but live synchronization is deferred.

Recommended workflow: use the quickstart/reference layers, colors, and metadata
for deterministic results. Generic workflow: submit valid SVG, inspect inferred,
ambiguous, and unknown results, then apply overrides or safe AUTO resolution.
DMD conventions improve accuracy but are not mandatory.

The templates are [quickstart](../tests/fixtures/legacy/svg/dmd_svg_quickstart.svg) and
[reference](../tests/fixtures/legacy/svg/dmd_svg_reference.svg). Future SVG Mode can consume
the plan for Review/Auto Resolve/Import without adding GUI dependencies to core.

M11 extends this contract with optional `data-dmd-construction` values `auto`,
`hollow`, and `solid`. M10 preserves that metadata; M11 resolves and executes
it. SVG fill, stroke, and stroke-width remain visual/semantic hints and never
directly select construction or structural thickness.
