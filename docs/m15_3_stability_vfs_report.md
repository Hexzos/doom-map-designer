# M15.3 Stability & VFS Report

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Baseline

- Tests: 1284
- Pass: 1284
- Fail: 0
- Repository publication: frozen and not performed

## Project Lifecycle

- New: `DocumentController.replace_project()` is the single replacement boundary. Ten consecutive New operations retain no Deck or undo history from earlier projects.
- Open: Project B replaces Project A; only B-owned data remains.
- Undo isolation: replacement clears `QUndoStack`, so Undo cannot resurrect the prior project.
- Stale objects: selection, visibility/lock state, clipboard, Auto Light proposal, 2.5D proposal, project panels and viewports reset on replacement.

## Deck Lifecycle

- Create: existing undoable `CreateDeckCommand`; UI selection stores `deck_id` in combo item data.
- Rename: undoable `RenameDeckCommand`, exposed in 2.5D.
- Delete: empty Deck deletion is direct. A populated Deck requires explicit “Delete Deck and Contents”.
- Undo/Redo: complete project-owned Deck state is restored atomically.
- Save/Reload: Deck IDs/names/base Z remain in the existing DMD persistence contract.
- Dangling references: delete-with-contents removes owned semantics, generated/manual Deck-bound physical objects, technical entities, relationships and transient resolver/proposal caches.
- Last Deck policy: zero Decks is valid; no automatically-created Deck is specially protected.

## Free View

- World up: `(0, 0, +1)`.
- Camera up: `right × forward`.
- Handedness: DMD world is right-handed; screen Y inversion occurs only in projection.
- Root cause: Free View used `forward × right`, negating the camera-up basis and visually reflecting Z.
- Result: higher world Z projects above lower world Z. Geometry, Base Z, HOLLOW and exporter were not changed.

## Lights

- Placement: candidates are filtered against the actual Room/Corridor polygon, including supported concave footprints; bounding-box centre is no longer trusted blindly.
- Vertical placement: strictly between playable floor and ceiling underside.
- Movement: existing `TransformTechnicalEntityCommand` remains undoable.
- Delete: `DeleteTechnicalEntitiesCommand` removes the project-model entity transactionally and supports undo/redo.
- Persistence: technical entities continue through DMD serialization and MAP export.
- Auto Light: accepted lights remain ordinary technical entities with initial-placement provenance only.
- Null footprint: missing/invalid owner now produces `AUTO_LIGHT_NO_VALID_REGION` through `AutoLightBlocked`, not `AttributeError`/`NoneType`.

## Material UI Ownership

- SVG: physical Material Browser hidden.
- 2.5D: physical Material Browser hidden; construction/generation controls remain separate.
- Brush/3D: physical material and surface editing owns the Material Browser.

## VFS

- DirectoryArchive: indexed loose files through the common `ArchiveSource` interface.
- Pk4Archive: ZIP-compatible central-directory indexing and on-demand entry reads; no extraction.
- Precedence: Mod > Mod Base > Base; loose files override archives in their root; later lexically ordered PK4s override earlier ones deterministically.
- Cache: metadata/material signatures use path/source/size/mtime and `reload()` reconstructs sources.
- Security: canonical relative forward-slash paths; absolute paths, drives and traversal rejected. Invalid/corrupt archives are local diagnostics.
- Offline: absent Game Root is nonfatal and reports configuration diagnostics.

## Material Registry

Material discovery and texture resolution use VFS operations only. Winning material declarations retain VFS provenance and shadowed sources; missing authored material names remain unchanged and diagnostic-only.

## Texture Preview

TGA, JPG/JPEG and DDS virtual paths resolve to bytes through VFS, including PK4 entries. No extraction occurs. Unknown decoder/extension state is `PREVIEW_UNSUPPORTED`, distinct from material validity.

## M15.2B Regression

All automated tests remain green, including single Preview→Proposal→Generate ownership, freshness and transactional commit. M15.2B itself is not yet manually accepted.

## Custom SVG Regression

Existing SVG import, semantic assignment, Deck configuration, proposal and physical-generation regressions pass together with repeated project replacement tests.

## Public Repository Readiness

- Ready: no official PK4/DDS/TGA assets were found by repository file scan; PK4 tests synthesize tiny DMD-owned archives at runtime; `THIRD_PARTY_NOTICES.md` exists; `git diff --check` reports no whitespace errors.
- Blockers: `LICENSE` is absent; worktree contains extensive uncommitted/untracked milestone work; manual screenshots/build instructions/limitations require final review; M15.2B and M15.3 manual QA are pending.
- Proprietary content audit: no proprietary Doom 3 asset package detected. Local Game Root remains editor configuration.

## Remaining Risks

- DoomEdit/dmap must validate representative maps from the exact final revision.
- Free View orientation, picking and technical helpers require visual manual QA in a shown OpenGL/QPainter viewport.
- Real Doom 3 PK4 precedence and supported image decoding require local-installation QA; automated tests use synthetic archives.
- Room↔Room one-wall AUTO physical optimization remains the acknowledged M15.2B blocker.

## STATUS

`M15_3_BLOCKED`

Do not publish. Do not start M16.
