# M13 GUI Foundation and Editor Core

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M13 adds the first desktop editor shell around the authoritative M12 native
project. It uses PySide6, Qt Widgets, `QMainWindow`, dock widgets,
`QGraphicsScene/QGraphicsView`, and `QOpenGLWidget`. Importing backend packages
does not import or initialize Qt.

```text
                  native .dmd
                       |
                  DMDProject (truth)
                 /                  \
       Semantic World          Physical World
                 \                  /
                  DocumentController
                         |
       +-----------------+------------------+
       |                 |                  |
  QUndoStack       SelectionService   Editor services
       |                 |             grid / snap /
       +----------- widgets -------- navigation / transforms
                         |
              SVG | Assembly | Brush | 3D
```

## Application shell and workspaces

`MainWindow` owns File/Edit/View/Create/Tools/Build/Help menus, a workspace and
grid toolbar, status feedback, a dominant central viewport, and dockable
Project, Inspector, Problems, Output, and History panels. The four workspaces
are views over the same project and selection; switching never clones,
serializes, or mutates the project. SVG and Brush use the common 2D viewport.
Assembly and 3D establish a shared OpenGL lifecycle and camera/picking
boundary, not a production renderer.

Window geometry, dock visibility/placement, toolbar state, recent projects,
navigation profile, and autosave interval are application preferences stored
with versioned `QSettings`. They are not `.dmd` content. Project Settings
remain the M12-native identity, units, Deck, authoring profile, metadata,
material-reference, and extension boundaries; M13 adds no speculative V1
fields.

## Commands, history, and dirty state

GUI mutations are `QUndoCommand` instances pushed onto one `QUndoStack`.
Representative commands rename objects, change validated properties, change
Decks, and move semantic footprints. Move samples sharing a gesture ID merge
into one history entry. `beginMacro/endMacro` supplies the compound-command
boundary future generators will use.

The History dock is a `QUndoView` of that exact stack. Dirty state is
`not undo_stack.isClean()`: Save marks the current index clean, Undo back to it
removes the title asterisk, and Redo restores it. Widgets never maintain an
independent dirty flag.

## Selection and contextual presentation

One session-only `SelectionService` synchronizes the Project Tree, all
viewports, and Inspector. Object selection, additive/toggle selection,
clearing, and marquee foundations are present. Future component modes are
represented without persisting selection into project or physical data.
Visibility/lock state is also editor-session data with group propagation.
Visual states remain distinct from source/semantic/physical classifications
and generated provenance.

The Project Tree presents Sources/import sessions and Deck-oriented Rooms,
Corridors, and Solids rather than raw JSON. The contextual Inspector exposes
only real current properties and submits edits as commands. Problems uses a
non-modal object-addressable diagnostic list, while Output contains structured
editor events rather than uncontrolled debug logs.

## Grid, snapping, transforms, and navigation

The canonical grid is `256, 128, 64, 32, 16, 8, 4, 2, 1`, defaulting to 16.
Adaptive 2D rendering selects three or four appropriate levels from zoom rather
than drawing every grid. Grid, deterministic negative/positive coordinate
snapping, nearest-vertex and angle foundations are centralized. EDGE, CENTER,
SURFACE, and GUIDE are reserved modes in the same service.

Transform services keep Move/Rotate/Scale math outside widgets and reserve
World/Local spaces plus Median/Active/Individual/Custom pivots. Navigation
profiles are DMD Standard, CAD/Vector, Blender, and Classic Radiant; switching
bindings is a preference change and never modifies project geometry.

## Native document workflow and recovery

New/Open/Save/Save As delegate to the M12 `DmdProjectStore`. Open and Save are
strictly `.dmd`; SVG is Import and Doom 3 MAP is Export. Existing M10/M11
services remain responsible for SVG resolution and MAP generation.

Autosave runs only for a dirty document and atomically writes a separate
`project.autosave.dmd` (or a controlled temporary recovery location for an
untitled project). It never overwrites the primary file or changes project IDs.
A newer recovery offers Recover, Open Original, or Discard Recovery. Successful
normal Save removes stale recovery state. Recent `.dmd` paths are preferences
and missing entries are disabled gracefully.

## Testing and headless operation

Widget tests set `QT_QPA_PLATFORM=offscreen`; editor/domain tests remain usable
without an interactive OpenGL desktop. The OpenGL visual lifecycle receives a
separate checkpoint rather than making all backend tests depend on a graphics
context. Run the GUI with `python -m dmd.gui` after installing PySide6.

## Future boundaries and limitations

M13 deliberately does not implement complete SVG/node editing, production
Brush or 3D editing, materials/UVs, MAP/OBJ import, new CSG, automatic
visportals, gameplay, movers, AAS, structural generators, or generative detail.
Future CSG and generators must follow proposal → validation → preview → commit
command → Undo/Redo. Brush and 3D modes will continue sharing one Physical
World and one future material domain. Committed SVG imports remain frozen.
