# Doom Map Designer

## Overview

An extensible visual level design editor focused on Doom 3 and id Tech 4, featuring SVG-based architecture, brush generation, modular construction and procedural design.

Draw a floor plan, preview its volumes and refine the resulting convex brushes in 3D.

## Project status

**Beta 0.3.0** · M20 functional baseline approved. Private review candidate. Public release pending. This development beta has [known test failures](docs/development/testing.md).

## Supported targets

- **Current native support** — Doom 3 is the reference game. DMD exports id Tech 4 MAP files for its toolchain.
- **Potential game adaptations** — A different game would need its own scale, content rules and validation. Compatibility with other games and engines is unverified.
- **Future community extensions** — Contributors can propose profiles, exporters and tools. The beta has no general plugin API.

## Main features

- Draw SVG shapes, import plans and assign Room, Corridor, Solid or Void roles.
- Preview extrusion, inspect openings and edit brush faces, vertices and dimensions.
- Place modules, create horizontal and vertical connections and reuse compatible networks as prefabs.
- Resize a passage or move a room between two opposite corridors with a reversible preview.
- Generate experimental floor plans from a seed and export physical geometry to MAP.

## Screenshots

| SVG Design | Modular construction | Connection editing |
|---|---|---|
| ![Plan](docs/images/design.png) | ![Build](docs/images/build.png) | ![Move room](docs/images/edit.png) |

## Workflow

1. Import [connected-rooms.svg](examples/svg/connected-rooms.svg) in Design. Select all three shapes. Choose **Object Type**. Confirm the two rooms and one corridor.
2. Select Hollow and assign caulk to missing shell materials. Check contacts and the active Deck. Caulk is invisible in game.
3. Click **Extrude** in the inspector. Preview and generate brushes. In Build, select a room group, right-click **Edit Connection** and try Move room.
4. Review the proposal and accept or cancel. Save a .dmd project before exporting MAP. Verify the map in your own compatible editor and engine.

## Requirements

Python 3.11 or later and PySide6. Reference environment: Windows x64, CPython 3.12.10, PySide6 6.11.2. A desktop and OpenGL driver are required. Game data is optional for the examples.

## Installation

From the repository root in PowerShell with Python 3.12:

~~~powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r packaging/requirements-build.txt
$env:PYTHONPATH="$PWD/src;$PWD"
~~~

## Running from source

~~~powershell
.venv/Scripts/python.exe main.py
~~~

## Building

Install a compatible Windows C/C++ toolchain for Nuitka. Activate the environment first.

~~~powershell
.venv/Scripts/Activate.ps1
python scripts/build_windows.py
~~~

Keep the entire dist/windows/DMD.dist directory. Review binary redistribution requirements before sharing a build.

## Testing

Use a disposable checkout. Some integration tests generate local files.

~~~powershell
$env:QT_QPA_PLATFORM="windows"
.venv/Scripts/python.exe -m pytest tests/test_h1.py tests/test_m20_4_h.py -q -p no:cacheprovider
~~~

Separate the [full checkpoint](docs/development/testing.md) from desktop checks.

## Documentation

[Examples](examples/README.md) · [Guía en español](docs/user-guide/start.md) · [Architecture](docs/architecture/core.md) · [Extensibility](docs/architecture/extensibility.md) · [Research](docs/research/index.md) · [History](docs/milestones/history.md)

## Known limitations

Curves, arbitrary intersections and complex room moves have limited support. A registered connection does not prove traversal. Experimental layouts require explicit extrusion. See [validation notes](docs/development/testing.md).

## Roadmap

[Milestones M20–M24](ROADMAP.md). M21 has not started.

## Contributing

Read the [contribution guide](CONTRIBUTING.md) and [engineering rules](AGENTS.md).

## License

[MIT license](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependencies.

## Disclaimer

Independent project. No affiliation with or endorsement by id Software, Bethesda or Microsoft. Doom and related names belong to their respective owners. No commercial maps or game assets are included.
