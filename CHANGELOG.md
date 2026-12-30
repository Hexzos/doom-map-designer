# Changelog

## Beta 0.3.0 — Interface redesign and modular construction

[Compare the September 13, 2026 revision with the consolidated beta](https://github.com/Hexzos/doom-map-designer/compare/6e431dc9b9a87522e112050a1eda36284f8b7130...299f9fb8682187cd8b1d03fc6ed0f9e59575aa63). The September revision was the last update to the original branch after the Beta 0.2.5 tag. This section covers the work that followed through M20.

### A new editing workflow

- **Design** keeps the project hierarchy on the left and combines the shape catalog, tool settings and contextual help in the Inspector. Draw a **Box** once and assign its meaning later. **Object Type** can classify multiple shapes.
- **Build and Precision** bring construction and detailed brush editing into the 3D workflow. Switch selection levels to work on a grouped room, a single brush or a face. Orbit the camera to inspect a placement without discarding its preview.
- **Smaller windows** use an adaptive Inspector, toolbar overflow and viewport-sized manipulation handles. Collapse and reopen the Inspector while placing a module. Use **Cancel** to discard the proposal.
- **Preview and feedback** let you inspect proposed geometry before accepting. Changes that invalidate the proposal require another check. Accepted edits use the document’s Undo/Redo history.

[Design screenshot](docs/images/design.png) · [Build screenshot](docs/images/build.png) · [Editing a connection](docs/images/edit.png)

### From floor plan to connected spaces

- **SVG and extrusion.** Generate an experimental floor plan from a repeatable seed. Review the shapes, repair supported contacts and run [Connect / Preflight](docs/user-guide/connections.md) before extrusion. The full check runs on request.
- **Architectural tools.** Preview Box Arrays, raised floors, lowered ceilings, wall projections, supports and modular stairs. Edit dimensions, contours, vertices and faces locally.
- **Modular construction.** Place presets in occupied projects, extend connected rooms from intact walls and branch from compatible straight corridors. Horizontal and vertical connections support multi-level layouts. Compatible networks on one Deck can be reused as prefabs.
- **Connection editing.** Resize a passage or move a central room between two opposing corridors with [Edit Connection](docs/user-guide/edit-connection.md). Direct 3D changes require groups that can be reconstructed safely. Connectivity alone does not certify player traversal.
- **3D authoring.** Import OBJ meshes, work with materials and place lights, player starts and Visportals.

### Adaptive performance

- DMD now checks which logical processors it can use and how much RAM is free before preparing brush geometry. Large batches can use up to 16 processes including the main process. Small or memory-constrained batches stay local.
- Both viewports share cached solid measurements. The cache adapts from 512 to 32,768 entries according to available memory.
- Connection previews, Accept and Undo/Redo reuse immutable data and copy less project state. See [measurements and limitations](docs/research/performance.md).

### Running the beta

The [Windows launcher](README.md#quick-start-on-windows) prepares a local Python environment and supports running, testing and building from source. Existing project formats are retained. See [known test failures](docs/development/testing.md) and the [milestone history](docs/milestones/history.md).

## Beta 0.2.5 — September 2026 baseline

The [September 12 tag](https://github.com/Hexzos/doom-map-designer/tree/v0.2.5) predates the [September 13 physical CSG update](https://github.com/Hexzos/doom-map-designer/commit/6e431dc9b9a87522e112050a1eda36284f8b7130). The earlier editor already supported vector design, extrusion and physical editing. The workflow and tools described above arrived in the consolidated Beta 0.3.0.
