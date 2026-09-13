# M8.5 — Deck Import, Assignment & Vertical Placement

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.5 begins at source-independent `IncomingLayout`, not SVG XML. A future SVG parser or native SVG Mode will supply one or more closed 2D regions plus optional Deck, Base-Z, clear-height, thickness, provenance, and source hints.

The workflow is deliberately `ANALYZE → PLAN → REVIEW/AUTO RESOLUTION → COMMIT → EXTRUSION`. Analysis returns an inspectable `DeckImportPlan` and never creates Decks or brushes. Commit is explicit, rejects blocked or mismatched plans, creates an approved Deck when required, and records pre-extrusion semantics on the Level. Geometry remains owned by the existing extrusion pipeline.

Deck identity and Base Z are independent. Normal authoring names (`deck_1`, `deck_2`, …) have no fixed-height formula or ten-Deck ceiling; custom stable IDs are supported. `AUTO` defaults an empty project to Deck 1 and extends an existing Deck for disconnected/non-conflicting local groups. `EXPLICIT` selects an existing or valid proposed Deck. Overlapping Phase-1 layouts produce an inspectable new-Deck/vertical-placement proposal rather than silently sharing occupied Z.

Structural bounds distinguish finished Base Z, floor/structural thickness, clear height, ceiling thickness, and total occupied extent. Current defaults are authoring conveniences, not gameplay requirements. Decision provenance and deterministic diagnostics are preserved for a future GUI.

M8.5.1 provides assignment and explicit commit. Its DoomEdit/dmap checkpoint passed. M8.5.2 adds AABB broad phase followed by actual polygon-region overlap, including concave/disconnected layouts whose aggregate bounds overlap without occupied-area collision. Only local conflicts contribute to AUTO_ABOVE/AUTO_BELOW; CUSTOM_Z remains authoritative but blocks when it leaves an actual structural collision. Direct stacking uses calculated floor, clear-height, and ceiling extents without a universal gap.

M8.5.3 resolves per-region properties through `OBJECT → LAYOUT → DECK → AUTHORING_PROFILE`, exposes those decisions in the plan, and explicitly hands committed layouts to the existing `Solid` extrusion path. Safe resolved plans can be accepted automatically; blocked plans cannot commit. No SVG parser, classifier, GUI, DoorOpening, runtime system, or `.dmd` serialization is implemented here.

Checkpoint policy is mandatory: phase `.map` files are generated only after implementation, automated tests, and regressions pass. M8.5.2 normally produces no map. The final M8.5 map remains gated by M8.5.1 manual validation and complete M8.5.2/M8.5.3 automated validation.
