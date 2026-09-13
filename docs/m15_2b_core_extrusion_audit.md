# M15.2B Core Extrusion Audit

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Baseline

- Tests: 1276
- Pass: 1276
- Fail: 0
- Public repository gate: frozen

## Runtime Pipeline

| Stage | Runtime input → output | Validation / rejection | Mutation, ownership, cache and fallback |
|---|---|---|---|
| SVG/native authoring | SVG elements or native points → `SemanticObject.footprint` | finite coordinates, supported SVG geometry, editable-geometry diagnostics | Importer/native commands own source creation. Provenance differs; downstream representation is shared. Authored points are preserved apart from safe normalization. |
| Semantic assignment | `SemanticObject` → resolved display kind | unsupported/reference kinds are not extrudable | Semantic World owns kinds. References remain non-physical until assigned. |
| Deck/configuration | semantic objects → configured height, thickness, construction and Deck identity | current Deck, matching `object.deck_id`, valid positive vertical values, `extrusion_configured` | Undoable authoring commands mutate only Semantic World. |
| Readiness | project + Deck → `ExtrusionReadiness` | one structured result: `READY`, `READY_WITH_WARNINGS`, or `BLOCKED`; records object reason | `ExtrusionReadinessValidator` is authoritative for Preview/Generate proposal requests. No geometry mutation or cache. |
| Spatial/semantic resolution | semantic footprints → resolved construction regions, openings and merged corridors | unresolved references, unsupported multi-region results | `SemanticSpatialResolver` runs on a staged copy. Room/Corridor authority and Corridor unions are semantic policy here, before HOLLOW. |
| Extrusion strategy | resolved object → Room/Corridor/Solid/Void runtime geometry | footprint/construction support and vertical validity | Existing DMD engine (`Room`, `Corridor`, `Solid`); no SVG-specific engine and no second exporter. |
| HOLLOW/SOLID | runtime geometry → candidate brush set | construction-specific invariants | HOLLOW consumes resolved construction. Rectangles/convex solids use the existing direct prism paths; supported concave shapes use decomposition. |
| Brush Safety | candidates → accepted/repaired/rejected brushes | `GeometryRiskAnalyzer`, decomposition and seal checks | Physical safety only. It does not decide semantic ownership, openings, or corridor union. Source SVG is never mutated. |
| Proposal | accepted units → `BrushProposal` | conflicts and blocked units determine `can_commit` | Immutable proposal owns project/Deck identity, source revisions, semantic-resolution version and configuration hash. Physical World remains unchanged. |
| Preview | exact `BrushProposal` → viewport proposal display | same readiness and proposal construction used by Generate | Panel stores `current_proposal`; no physical mutation. The auxiliary assembly scene remains a visual layer, not a second generation path. |
| Generate | stored proposal → transactional commit | project identity and full Deck snapshot hash must still match; otherwise `ProposalStaleError(PREVIEW_STALE)` | `GeneratePhysicalGeometryCommand` commits once, snapshots the whole project, and provides complete undo/redo. No partial commit. |
| Export | Physical World → `.map` | canonical DMD exporter validation | Existing production exporter only. |

There is no fallback that silently repairs authored semantics. Unsupported or invalid geometry is reported and the Physical World stays unchanged.

## Preview / Generate Divergence

Root cause: the old panel Preview called `OpenGLViewport.regenerate_preview()`, which independently proposed `CommitScope.ALL`. Generate instead called `ExtrusionWorkflowService.proposal(project, selected_deck)`, requiring configured objects from the selected Deck. Preview could therefore display 14 brushes belonging to a different object/configuration set while Generate rejected the Deck as unconfigured and collapsed the reason to `GENERATE_DECK_BLOCKED`.

Fix: both buttons now enter `ExtrusionWorkflowService.proposal()`. Preview stores and displays that exact immutable proposal; Generate commits the stored instance. A changed project, Deck configuration, source object, or newly added object on the Deck produces `PREVIEW_STALE` before any mutation.

## Extrusion Readiness

`ExtrusionReadinessValidator` validates the selected Deck and emits eligible/skipped IDs, warnings, blockers and one `ExtrusionObjectDiagnostic` per relevant object. Diagnostics include ID, semantic, Deck, footprint status, construction, Base Z, height, thickness, eligibility, selected strategy and rejection reason. Normal readiness failure uses `ExtrusionBlocked`, not a generic `ValueError`.

`NO_EXTRUSION_CHANGES` remains an authoring-command constructor invariant for an empty change set; it is not a Generate result. `GENERATE_DECK_BLOCKED`, `NO_CONFIGURED_EXTRUSION` and `PREVIEW_EMPTY` are no longer generation fallbacks.

## PhysicalProposal

The existing `BrushProposal` is the DMD PhysicalProposal contract. It now carries `project_id`, `deck_id`, `source_versions`, `semantic_resolution_version` and `configuration_hash` in addition to requested/affected IDs, proposed physical units, accepted brush counts, warnings, blockers/opening records and validity. The hash covers the complete current Deck snapshot so an older preview cannot omit a later object.

## Simple Geometry Matrix

| Geometry | Preview | Generate | Brushes | Result |
|---|---:|---:|---:|---|
| Rectangle Room | pass | pass | > 0 | deterministic HOLLOW |
| Rectangle Solid | pass | pass | 1 | direct prism |
| Triangle Solid | pass | pass | 1 | direct convex prism |
| Convex five-sided Solid | pass | pass | 1 | direct convex prism |
| Room + Corridor | pass | pass | > 0 | resolved opening/shared boundary tests pass |
| Corridor cross | pass | pass | 18 in reference fixture | merged before HOLLOW; zero center walls |
| Room + Room | pass | pass | > 0 | partition preserved; duplicate physical-wall optimization remains deferred |
| Open Solid Wall | pass | pass | > 0 | open-construction path |
| Ten independent rectangles | pass | pass | 10 | atomic commit |

## Semantic Resolver

- Room/Corridor: Room boundary authority, corridor reaches the boundary, and opening records are generated pre-HOLLOW.
- Collinear/partial intervals: segment-level shared intervals are normalized and only overlapping spans participate in suppression/opening rules.
- Corridor/Corridor: compatible regions union before HOLLOW; cross/T/L coverage remains under the M15.2 regression suite.
- Room/Room: semantic identities and partitions are preserved. Automatic reduction to exactly one shared physical wall is intentionally not closed in this milestone.
- Openings: affect the resolved wall interval, not the whole floor, ceiling, or unrelated walls.

## Brush Safety

The M14.15 analyzer, joint resolution, rectilinear decomposition, safety and fidelity diagnostics remain in the sole physical-safety layer. The full regression suite passes; no semantic policy was moved into Brush Safety.

## Imported SVG Parity

After import and semantic assignment, imported and native objects share `SemanticObject`, readiness, semantic resolution, extrusion, Brush Safety, proposal and commit code. Only provenance differs. Existing SVG end-to-end and native-authoring regressions pass.

## DoomEdit / dmap

Earlier M15.2 fixtures have generated `.map` comparison artifacts and user-supplied dmap results include successful BSP/output generation. They do not close M15.2B engine validation: representative maps must be regenerated from this exact revision and rechecked for `.proc`, `.cm`, leaks, degenerate brushes and fatal geometry. No engine binary was invoked automatically here.

## Remaining Unsupported Geometry

- semantic resolution that produces multiple disjoint construction regions for one owner;
- unsupported self-intersections, zero-area/degenerate footprints, and invalid non-finite coordinates;
- complex curved/concave cases outside the currently documented decomposition profiles.

These cases must reject explicitly and transactionally; they are not silently repaired.

## Remaining Risks

- Room↔Room AUTO physical deduplication still may produce two coincident walls; manual removal was accepted as a temporary workflow.
- Fresh DoomEdit/dmap evidence is pending for this exact proposal-pipeline revision.
- The auxiliary assembly-volume preview and brush proposal are both displayed in 2.5D; only the brush proposal is authoritative for Generate.

## STATUS

`M15_2B_BLOCKED`

Do not begin M15.3 automatically. Do not publish the repository.
