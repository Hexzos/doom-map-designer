# Doom Map Designer

## Overview

An extensible visual level design editor focused on Doom 3 and id Tech 4, featuring SVG-based architecture, brush generation, modular construction and procedural design.

Draw a floor plan, preview its volumes and refine the resulting convex brushes in 3D.

## Project status

**Beta 0.3.0** · M20 functional baseline approved. This development beta has [known test failures](docs/development/testing.md).

## What changed since September 2026?

**Beta 0.3.0 redesigns the editor around the viewport.** The Project tree stays on the left. The Inspector on the right brings the tool catalog and settings together. If you used Beta 0.2.5, start here.

| To… | In the redesigned editor |
|---|---|
| Draw a room or corridor | In **Design**, draw a **Box** or another closed shape. Assign **Room** or **Corridor** with **Object Type**, then preview **Extrude**. |
| Extend a layout | In **Build**, choose a free position for a preset or select compatible walls for **Connect Rooms**. Inspect the preview before accepting. |
| Edit a grouped room | In **Precision**, switch from **Object** to **Brush** or **Face** to work on one component. |
| Make space on a small screen | Collapse the Inspector during placement. Use **…** for toolbar actions that do not fit. |

[Full Beta 0.3.0 changes since September 13](CHANGELOG.md) · [Quick start](#quick-start-on-windows)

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

## Performance on different hardware

DMD automatically adjusts geometry processing to **available CPU cores, free RAM and scene complexity**. Small edits stay in the main process to avoid startup overhead. For large batches of uncached brushes, DMD can distribute solid analysis across multiple cores. Both viewports reuse the results, and the cache shrinks when less memory is available.

No manual tuning is required. See the [performance notes](docs/research/performance.md) for limits and measurements.

## Screenshots

| SVG Design | Modular construction | Connection editing |
|---|---|---|
| ![Plan](docs/images/design.png) | ![Build](docs/images/build.png) | ![Move room](docs/images/edit.png) |

## Workflow

1. Import [connected-rooms.svg](examples/svg/connected-rooms.svg) in Design. Select all three shapes. Choose **Object Type**. Confirm the two rooms and one corridor.
2. Select Hollow and assign caulk to missing shell materials. Check contacts and the active Deck. Caulk is invisible in game.
3. Click **Extrude** in the inspector. Preview and generate brushes. In Build, select a room group, right-click **Edit Connection** and try Move room.
4. Review the proposal and accept or cancel. Save a .dmd project before exporting MAP. Verify the map in your own compatible editor and engine.

## Quick start on Windows

1. Install [Python 3.12 for Windows](https://www.python.org/downloads/windows/) (64-bit, full installer with pip and the Python launcher). A desktop and an OpenGL driver are required.
2. Choose **Code → Download ZIP** on GitHub and extract the whole archive into a writable folder, or clone the repository. Open the folder containing `main.py`.
3. Double-click **dmd.cmd**. The first run creates a local `.venv` and downloads PySide6. Keep the console open until the editor starts. Later launches reuse the environment.

Try the [examples](examples/README.md) without installing Doom 3. Compiling an executable is optional.

## Installation and running from source

From PowerShell in the project root, choose the command you need. No activation or system-wide Python packages are required.

| Command | Result |
|---|---|
| `.\dmd.cmd setup` | Prepare and check the runtime without opening the editor |
| `.\dmd.cmd run` | Prepare if needed and start DMD |
| `.\dmd.cmd test` | Install developer dependencies and run focused project, license and packaging tests |
| `.\dmd.cmd build` | Install build dependencies, compile and run the packaged smoke test |

For a manual setup with Python 3.12, run these commands instead of the launcher.

~~~powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install PySide6==6.11.2
.venv/Scripts/python.exe main.py
~~~

## Building

Use Windows x64 and Python 3.12. The builder uses PySide6 Deploy and Nuitka. Install Visual Studio Build Tools with Desktop development with C++ and a Windows SDK, or allow Nuitka to fetch its supported compiler. The build configuration permits automatic tool downloads. The first build can take several minutes with little console output.

~~~powershell
.\dmd.cmd build
~~~

Run `dist/windows/DMD.dist/DMD.exe` and keep the entire DMD.dist folder together. The builder checks project opening, saving and reloading. Review [third-party terms](THIRD_PARTY_NOTICES.md) before distributing binaries.

## Troubleshooting

- If Python is missing, try `py -3.12 --version` or `python --version` in a new terminal. An embedded Python distribution can lack venv support.
- If the source folder moved or .venv was built with another interpreter, use a fresh extraction and run setup again. Keep your projects separately.
- If installation fails, check access to PyPI. For a build failure, check compiler availability and use a short writable path. Run the batch command from PowerShell to keep the diagnostic visible.
- To report a startup issue, include the first error and Python version. Remove personal paths and any private project data.

## Testing

Run `.\dmd.cmd test` first to install the test dependencies. Use a disposable checkout. Some integration tests generate local files.

~~~powershell
$env:PYTHONPATH="$PWD/src;$PWD"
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

Read the [contribution guide in English](CONTRIBUTING.md#english) or [Español](CONTRIBUTING.md#español) and [engineering rules](AGENTS.md).

## License

[MIT license](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependencies.

## Disclaimer

Independent project. No affiliation with or endorsement by id Software, Bethesda or Microsoft. Doom and related names belong to their respective owners. No commercial maps or game assets are included.
