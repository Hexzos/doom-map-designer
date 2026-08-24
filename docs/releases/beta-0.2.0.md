# Beta 0.2.0

Beta 0.2.0 marks the transition from DMD's validated geometry backend to a
usable native authoring pipeline. It remains a beta architectural blockout
tool and DoomEdit companion, not a production-ready or feature-complete level
editor.

## Defining workflow

```text
External SVG -> Semantic World -> Deck and construction configuration
             -> Assembly Preview -> explicit Physical commit
             -> Brush Workspace -> native .dmd -> Doom 3 MAP
             -> DoomEdit -> dmap -> BSP and collision output
```

## Changes since Beta 0.1.0

- **M12 — Native projects:** `.dmd` V1, Sources, Semantic World, Physical
  World, deterministic persistence, SVG import sessions, provenance, and
  multi-Deck project state.
- **M13 — GUI foundation:** PySide6 workspaces, Project Tree, Inspector,
  Problems, Output, History, Undo/Redo, autosave/recovery, and grid, snap, and
  navigation foundations.
- **M13.6 — Packaging:** reproducible experimental one-folder Windows build
  and native-GUI validation workflow.
- **M14.0 — Authoring workspaces:** SVG and Assembly workspaces, semantic
  authoring, Decks, construction modes, and non-mutating preview.
- **M14.1 — Vector editing:** controlled object/node operations, geometry
  validation, and simple vector creation.
- **M14.2 — Safety:** authoring locks, revisions, dependency/rebuild planning,
  Brush Safety, structural safety, and Location Zones.
- **M14.3 — Physical commit:** transactional and selective Physical World
  generation with preservation of unaffected geometry.
- **M14.4 — Brush Workspace:** safe manual physical editing and
  `GENERATED_MODIFIED` conflict protection.
- **M14.5 — End-to-end validation:** a generic external SVG imported and
  configured as HOLLOW architecture, saved, reopened, exported, and validated
  in Doom 3 tooling.

## Engine validation

The authoritative M14.5 reference was loaded/saved in DoomEdit and compiled by
`dmap`: DoomEdit **PASS**, `dmap` **PASS**, 18 world brushes, 3 entities, 46
planes, `.proc` **GENERATED**, `.cm` **GENERATED**, collision **PASS**, 0 leaks,
0 degenerate-brush errors, and 0 fatal geometry errors. `node without a volume`
was present as a known non-fatal observation for this intentionally open
validation fixture. M14.6 preserves this engine-validated geometry unchanged.

## Known limitations

Materials/surface authoring, production 3D editing, OBJ and MAP import,
procedural generation, automatic visportals, and complete gameplay tooling are
not implemented. Location Zones are a project-domain foundation and do not yet
provide Doom 3 HUD or `info_location` integration. Windows packaging remains an
experimental reproducible checkpoint rather than a supported installer.

The next development area is **M15 — Materials & Surface Mapping**. Later work
is documented in the [roadmap](../DMD_Roadmap.md).
