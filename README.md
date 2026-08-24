# Doom Map Designer — Beta 0.2.0

Doom Map Designer (DMD) is an open-source level-design and blockout tool
initially focused on Doom 3, id Tech 4, DoomEdit, and dhewm3.

DMD adds an architectural design layer before traditional 3D level editing. A
designer creates the main layout as 2D vector geometry; DMD interprets that
geometry, applies vertical information along the Z axis, generates volumetric
id Tech 4 brush geometry, and exports an editable `.map`. The result can then be
refined in DoomEdit or another compatible id Tech 4 editor.

DMD is a companion to DoomEdit, not a replacement for it.

Current milestone: **Beta 0.2.0**. This release is the first validated native
authoring pipeline: DMD imports an external SVG, preserves semantic Rooms and
Corridors in a `.dmd` project, configures Deck and HOLLOW/SOLID construction,
derives an Assembly preview, explicitly commits safe physical brushes, supports
selective rebuild and Brush Workspace edits, and exports a Doom 3 `.map`.
The reference passed DoomEdit and `dmap` with BSP and collision output.
See the [Beta 0.2 architecture summary](docs/beta_0_2_architecture_summary.md)
and [Beta 0.2.0 release notes](docs/releases/beta-0.2.0.md).

## Workflow

```text
Import SVG
    ↓
Review semantics and assign Deck
    ↓
Configure HOLLOW / SOLID
    ↓
Assembly Preview
    ↓
Generate Physical
    ↓
Brush Workspace
    ↓
Save native .dmd
    ↓
Export Doom 3 .map
    ↓
DoomEdit / Doom 3
```

## Available now

- native deterministic `.dmd` projects with Semantic and Physical Worlds;
- PySide6 desktop GUI, workspaces, Project Tree, Inspector, Problems, Output,
  History, Undo/Redo, autosave, and recovery;
- production SVG import and controlled vector authoring;
- semantic types, Deck assignment, HOLLOW/SOLID construction, and Assembly Preview;
- geometry, Brush, and structural safety with locks and revisions;
- explicit physical commit, selective rebuild, and provenance-aware preservation;
- Brush Workspace editing for generated and manual physical geometry;
- Location Zones as project-domain organization;
- Doom 3 MAP export validated through DoomEdit/`dmap`.

## Beta limitations and roadmap

Materials and surface mapping, production 3D editing, OBJ import, MAP import,
procedural generation, automatic visportals, and complete gameplay tooling are
not implemented. Location Zones do not yet provide Doom 3 `info_location`/HUD
integration. These are planned capabilities, not Beta 0.2.0 features. See the
[roadmap](docs/DMD_Roadmap.md); the next milestone is M15 — Materials & Surface
Mapping.

## Desktop GUI

The M13 editor foundation uses PySide6 and Qt Widgets around the native `.dmd`
project model. Install the project dependencies and launch it with:

```powershell
python -m dmd.gui
```

The initial GUI provides native New/Open/Save/Save As, dockable Project and
Inspector panels, SVG/Assembly/Brush/3D workspace shells, shared selection,
Undo/Redo, grid/snapping foundations, and safe autosave recovery. See
[M13 GUI Foundation](docs/m13_gui_foundation.md). Backend modules such as
`dmd.project` remain independent from Qt initialization.

The goal is to let designers concentrate first on layout, scale, navigation,
connectivity, spatial organization, and vertical relationships instead of
manually constructing every initial brush in a 3D editor.

## Why Doom Map Designer Exists

Level design often moves through several separate stages: conceptual sketches
or floor plans, a refined 2D layout, recreation as a 3D blockout or greybox,
and detailed work inside the engine editor. Existing 2D planning tools,
grid-based level generators, brush editors, 3D blockout tools, and vector
design applications can each support parts of this process. Related tools and
workflows exist, but they often address individual stages of the pipeline
rather than keeping the 2D architectural design and generated 3D blockout
within a single parametric workflow.

As a result, designers may still need to redraw or translate an approved layout
between applications before it becomes editable level geometry. DMD aims to
reduce that manual reconstruction by treating the 2D vector layout as editable
architectural source geometry—not merely as a visual reference:

```text
Concept / 2D Vector Layout
        ↓
Doom Map Designer
        ↓
Semantic Geometry Interpretation
        ↓
Z Extrusion
        ↓
Editable Structural Blockout
        ↓
id Tech 4 .map
        ↓
DoomEdit / compatible editor
        ↓
Detailed Level Development
```

The long-term goal is to preserve design intent while reducing the need to
recreate conceptual layouts from scratch during the transition to 3D. DMD
handles architectural planning and blockout generation; DoomEdit remains the
place for detailed geometry, lighting, entities, scripting, gameplay, and
final polish.

DMD can analyze nested SVG boundaries and use optional template visual
conventions to identify structural, Solid, Opening and Deck-region semantic
candidates without relying solely on geometry inference. These remain
reviewable 2D import semantics: M7.4B does not yet perform CSG holes or
multi-Deck generation. See [DMD Visual Semantic Profile v1](docs/DMD_Visual_Semantic_Profile.md).

DMD supports constant-width curved Corridors defined from parametric
centerlines containing straight, arc and Bézier segments, evaluated into
editable Doom 3 brush geometry. This does not imply automatic Room connections
or smooth patch-based Corridors. See [Curved Corridors](docs/DMD_Curved_Corridors.md).

DMD can export id Tech 4 patch surfaces and optionally pair smooth curved
visual patches with structurally reliable brush-based Room and Corridor
geometry. Patches do not replace sealing geometry or constitute a complete
patch-editing system. See [Patch and Hybrid Architecture](docs/DMD_Patch_Hybrid_Architecture.md).

## 2D Vector Philosophy

DMD is designed around vector geometry viewed primarily from above:

```text
X = horizontal axis
Y = horizontal axis
Z = vertical axis generated or configured by DMD
```

SVG is the planned primary vector interchange format. DMD can currently parse
supported SVG structure, report whether its vectors are suitable, and convert
approved closed elements into its internal editable `Footprint2D` geometry.
DMD can classify those Footprints as Room, Corridor, Solid, or unresolved
semantic candidates while preserving explicit DMD metadata. Approved
candidates can be materialized as editable production Room, Corridor, and
Solid objects. DMD can export the resulting single-Level structural blockout as
a Doom 3 Version 2 `.map` through its supported architectural SVG profile and
suitability validation. This is not general-purpose SVG-to-map conversion.

DMD is not a general SVG-to-3D converter. It targets vector geometry suitable
for architectural level blockout. Complex illustrations, logos, traced
artwork, and excessively detailed vectors may be rejected or partially
accepted to protect map validity and editability.

## Footprints, Extrusion, and Editable Geometry

DMD performs a controlled architectural extrusion of 2D geometry:

```text
SVG / 2D Geometry
        ↓
Footprint XY
        ↓
Extrusion Definition
        ↓
Z Height
        ↓
Structural Shell
        ↓
Floor + Walls + Ceiling
        ↓
Brush Geometry
        ↓
.map
```

The generated result remains normal id Tech 4 brush geometry and can be edited
after export.

Navigable spaces such as Rooms and Corridors are modeled as hollow
structural shells:

```text
Room
├── Floor
├── Walls
└── Ceiling
```

These elements remain semantically distinct inside DMD even when all of them
are ultimately serialized as brushes. This distinction will support different
materials, openings, doors, vents, templates, validation rules, SVG metadata,
and geometry-processing behavior.

Rectangular Corridors are now implemented as intentionally open structural
shells containing one Floor, one Ceiling, and two side Walls. Their semantic
`start` and `end` endpoints can independently receive optional structural caps:

```text
Corridor
├── Floor
├── Ceiling
├── Side Walls
├── Start Cap (optional)
└── End Cap (optional)
```

Both endpoints are open by default (`start_cap = False`, `end_cap = False`). A
cap closes the Corridor endpoint with a Wall; it is not an Opening, Connector,
Door, portal, or visportal. The current implementation supports X and Y axis
alignment. For X, Start/End are the minimum/maximum X endpoints; for Y, they
are the minimum/maximum Y endpoints. Future Corridors may instead originate
from centerlines, footprints, or SVG geometry and support corners, diagonals,
curves, rings, and vertical transitions.

An axis-aligned Corridor can also be placed automatically between two Rooms.
The placement uses the facing exterior Room-wall boundaries, centers the
Corridor within the shared transverse interior range, and calculates its
length from the Room positions. Such a Corridor is Open/Open and touches both
Room shells precisely. The placement-only API can preserve intact walls, while
the structural connection API also creates the matching Room Openings.

Room walls now support one rectangular Opening per affected wall. An Opening
is defined in wall-local horizontal coordinates and world Z, and the wall is
generated directly as positive Left, Right, Top, and (when elevated) Bottom
fragments around it. Room-to-Room Corridor connections create aligned Openings
on both facing walls, producing a navigable structural passage. The generic
Opening model is intended to support future Doors, Windows, and Vents, but
those systems are not implemented.

Connectors and Connections provide the logical model behind this geometry:

- a **Connector** is a world-space connection interface owned by a Room or
  Corridor, with a position, facing normal, usable width, and usable height;
- a **Connection** is an exclusive validated relationship between two aligned,
  equally sized Connectors with opposing normals;
- an **Opening** is the physical absence and reconstruction of Wall geometry;
- a **Corridor** is the architectural space joining regions.

Corridors expose persistent Start and End Connectors, Rooms may own multiple
wall Connectors, and Levels can retain Connections. These are internal DMD
semantics and do not create Doom entities. Doors and visportals may later be
associated with a Connection, but neither is implemented.

### Floor

`Floor` is the physical lower structural surface of a space. It does not mean
an architectural level or storey. Its current default thickness is 16 Doom
units.

### Wall

`Wall` represents vertical structural geometry. The model associates a Wall
with a 2D edge so future geometry generation can support diagonal walls,
irregular rooms, polygons, curve approximations, and imported SVG geometry—not
only North/South/East/West rectangular walls.

### Ceiling

`Ceiling` is the physical upper structural surface. Although Floor and Ceiling
may use similar brush geometry, they remain separate semantic concepts.

## Project, Level, and Deck

The conceptual hierarchy is:

```text
Project
│
├── Level
│   ├── Decks
│   ├── Objects
│   │   ├── Rooms
│   │   ├── Corridors
│   │   ├── Walls
│   │   ├── Openings
│   │   └── Other geometry
│   └── Generated Geometry
│
└── Level
```

- **Project** represents a complete DMD project, mod, campaign, or map
  collection. The current model can contain Levels and retains direct Room
  ownership for compatibility with the initial milestones.
- **Level** represents a single map and is intended to become the logical unit
  exported as an id Tech 4 `.map`.
- **Deck** is a logical vertical section of a Level. It organizes elevation; it
  is not physical geometry.

In short, `Deck != Floor`. A Deck currently stores a `base_z`, while full
object-to-Deck elevation resolution is planned:

```text
Deck 1: base_z = 384

Room A: z_offset = 0  → effective_z = 384
Room B: z_offset = 64 → effective_z = 448
```

## Geometry Interpretation

Topology alone will not determine the meaning of imported geometry. The
planned model distinguishes hollow spaces, solid volumes, and open wall paths:

```text
2D Geometry
│
├── Closed Shape
│   ├── Hollow Space
│   │   ├── Room
│   │   ├── Corridor
│   │   └── Chamber
│   └── Solid Volume
│       ├── Pillar
│       ├── Platform
│       ├── Structural Block
│       └── Other solid geometry
│
└── Open Path
    └── Wall Geometry
```

Solid-volume extrusion and production SVG topology interpretation are
implemented for supported validated profiles; ambiguous or unsupported input
remains reviewable or blocked rather than being guessed aggressively.

A closed valid shape may eventually represent an extrudable area, but DMD must
first determine whether the intended operation is Hollow, Solid, or something
else. An open path must not automatically become a Room; it is intended to
become a `WallPath` that produces Wall geometry. Invalid or ambiguous geometry
should enter a validation or missing-data workflow instead of being guessed
aggressively.

## SVG Metadata Philosophy

Future SVG files may carry optional DMD-specific metadata such as:

```xml
data-dmd-type="room"
data-dmd-name="Control Room"

data-dmd-deck="1"
data-dmd-z="0"
data-dmd-z-offset="64"
data-dmd-height="256"

data-dmd-wall-thickness="16"
data-dmd-floor-thickness="16"
data-dmd-ceiling-thickness="16"
```

These names illustrate the intended format; the SVG metadata specification is
still subject to change.

```text
More useful metadata
        ↓
Less interpretation required
        ↓
More automatic import
```

When required information is absent, the planned application should group
missing properties into one review workflow rather than display a separate
popup for every field.

## Grid and Convexity

The current design default is a 16-Doom-unit grid. The GUI provides controlled
grid and snapping foundations so generated and edited structural geometry stays
predictable for subsequent DoomEdit work.

id Tech 4 brushes are convex. Arbitrary concave footprints will therefore need
future decomposition:

```text
Convex Footprint
        ↓
Simple Brush Geometry

Concave Footprint
        ↓
Convex Decomposition
        ↓
Multiple Brushes
```

Concave decomposition is a planned geometry system, not a current feature.

## Current Technical Target

```text
Game: Doom 3
Engine: id Tech 4
MAP format: Version 2
Brush format: brushDef3
Primary editor: DoomEdit
Development/testing source port: dhewm3
```

Doom 3 is the only current target. Support for other Doom games, id Tech 4
games, or engines may be considered later but is outside the present scope.

## Current Development Status

Implemented and tested in the current codebase:

- rectangular Room generation;
- hollow Room shells containing Floor, four Walls, and Ceiling;
- explicit structural roles for Floor, Wall, and Ceiling;
- rectangular footprints and extrusion definitions;
- Project, Level, and Deck base models;
- basic multi-Deck vertical layouts using `base_z`, per-object `z_offset`, and
  explicit-Z compatibility;
- editable Vertex/Edge topology and hollow extrusion of closed convex 2D
  footprints, including diagonal Walls;
- selected concave Hollow footprints through validated convex decomposition,
  geometry feasibility analysis, and initial convex/concave Solid extrusion;
- editability-oriented merging of concave structural surfaces into fewer,
  larger convex brush regions where valid;
- multiple Rooms aggregated into one brush collection;
- axis-aligned Corridors with independently optional Start and End Caps;
- Doom 3 `Version 2` and `brushDef3` serialization;
- a single `worldspawn` containing continuously indexed brushes;
- basic `info_player_start` and light export.

The initial generated Room and the two-Room test map have been opened and
visually validated in DoomEdit. The current two-Room example is available at
`examples/generated/dmd_m1_two_rooms.map`.

## What DMD Is

DMD aims to become:

- a 2D-to-3D level blockout tool;
- a vector-based architectural designer;
- an id Tech 4 `.map` generator;
- a DoomEdit companion tool;
- a rapid spatial prototyping tool;
- a way to reduce repetitive early brush construction.

## What DMD Is Not

DMD is not intended to replace DoomEdit or another compatible id Tech 4
editor. Final materials, detailed brush work, patch meshes, lighting, entity
placement, gameplay scripting, AI setup, GUIs, models, effects, optimization,
and final polish remain editor-side work.

```text
DMD
 ↓
Architectural Blockout
 ↓
Export .map
 ↓
DoomEdit
 ↓
Detailed Level Development
```

## Planned Development

Planned work is separate from the implemented functionality above. The general
direction is:

```text
Level Model
    ↓
Multiple Rooms
    ↓
Corridors
    ↓
Connectors / Openings
    ↓
Decks / Vertical Layout
    ↓
Generic 2D Footprints
    ↓
Extrusion Architecture
    ↓
Hollow / Solid Geometry
    ↓
SVG Import
    ↓
Curved Geometry
    ↓
Validation
    ↓
    Leak Detection Assistance
    ↓
    Materials and production 3D workflows
```

The authoring stages through the desktop UI are available in Beta 0.2.0. Later
materials, asset import, generation, and production 3D stages remain planned.

DMD includes a parametric boundary foundation and supports chamfer/polygonal
bevel operations on compatible `Footprint2D` corners. DMD can preserve
supported SVG arcs and Bézier paths as parametric boundary geometry for later
structural evaluation. This does not introduce native smooth patch geometry.

DMD can adaptively linearize supported parametric SVG curves into editable
production geometry while respecting configurable geometry and complexity
limits. These curves remain polygonal brush approximations, not native smooth
id Tech 4 patches.

SVG imports use a canonical document-level coordinate conversion so their
visual top/bottom arrangement is preserved in DMD's XY workspace.

DMD supports Room boundaries containing parametric SVG arcs and Bézier curves,
which are adaptively evaluated into editable Doom 3 brush geometry.

DMD can detect and safely repair selected small topology gaps while preserving
larger or explicitly intentional openings for review.

## Windows executable

M13.6 provides a reproducible, one-folder Windows build based on the official
PySide6 deployment tool and pinned Nuitka 4.1.1. From a prepared development
environment, build the final native GUI application with:

```powershell
.\.venv\Scripts\python.exe scripts\build_windows.py --mode gui --clean
```

The expected executable is `dist/windows/DMD.dist/DMD.exe`. Build and
distribution directories are local artifacts and are not committed. See
`docs/m13_6_windows_executable.md` for prerequisites, diagnostic builds,
automated checks, and the native-GUI manual validation checklist.

Leak detection is planned as assistance, not as a guarantee that generated
maps are leak-free. Future validation may identify open or incomplete geometry,
invalid footprints, shells that cannot be formed, potential leaks, invalid
brushes, disconnected geometry, missing metadata, and invalid SVG topology.

## Design Philosophy

### Accessible Blockout

Designers should be able to establish the main architecture without manually
constructing every initial brush.

### Open Formats

DMD prefers interoperable formats such as SVG and Doom 3 `.map`.

### DoomEdit Remains Important

DMD creates the architectural foundation; DoomEdit remains responsible for
detailed level development.

### Designer Control

DMD should not aggressively guess ambiguous geometry. Explicit metadata should
take priority over inference.

### Editable Output

Generated `.map` geometry should remain normal id Tech 4 geometry that can be
edited after export.

### Incremental Development

New geometry systems should be introduced in small, testable milestones and
validated in DoomEdit.

## Long-Term Vision

Doom Map Designer aims to give level designers a workflow closer to
architectural drafting: design spaces in 2D, define their vertical
relationships, generate the structural 3D blockout, and continue detailed
development inside the engine editor.

The purpose is not to automate level design itself. It is to automate the
repetitive volumetric translation from a 2D layout into editable id Tech 4
blockout geometry.

## Open Source and Contributions

DMD is intended as an open-source project. Contributions, testing, technical
feedback, id Tech 4 mapping knowledge, and geometry research may be welcomed as
the project matures. A formal contribution process has not yet been published.

## License

A project license has not yet been finalized.

## Disclaimer

Doom Map Designer is an independent community/open-source project. It is not
affiliated with or endorsed by id Software, Bethesda Softworks, ZeniMax Media,
or the developers of dhewm3. Doom, Doom 3, id Tech, and related names belong to
their respective owners.
