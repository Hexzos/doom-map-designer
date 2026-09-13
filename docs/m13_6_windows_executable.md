# M13.6 Windows executable packaging

## Outcome

DMD has one canonical Windows packaging pipeline: `scripts/build_windows.py`.
It uses Qt's official `pyside6-deploy` frontend with Nuitka 4.1.1 in
`standalone` mode. The release form is a reliable one-folder application, not
a one-file self-extractor.

The final executable is:

```text
dist/windows/DMD.dist/DMD.exe
```

The bundle is a local build artifact. `build/`, `dist/`, and the official
tool's intermediate `packaging/deployment/` directory are ignored; no binary
is committed.

## Prerequisites

- 64-bit Windows and Python 3.11 or newer.
- A project virtual environment with the project and PySide6 dependencies.
- Network access on the first build so the official tools can obtain the
  pinned Nuitka release and cached Windows compiler/dependency tools.
- Enough free space and several minutes for the first C compilation.

No Visual Studio `dumpbin` installation is required by this pipeline. Its
absence produces an advisory warning from `pyside6-deploy`; the configuration
explicitly declares `OpenGLWidgets`, and the resulting bundle is checked for
the Windows Qt platform plugin and launched by the packaged smoke test.

These instructions build from a public source checkout. A future downloadable
release would instead provide a complete prebuilt `DMD.dist` folder and its
own release checksums/notices; no downloadable binary is claimed here and the
EXE is not tracked in Git.

## Compile the Python application into DMD.exe

From the repository root, create the environment once and install the project:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts\build_windows.py --mode gui
```

The canonical script compiles/packages the Python modules and classes together
through PySide6/Nuitka; classes are not compiled individually. Close DMD first
so Windows does not lock the output files. After source edits, run the build
again: an existing EXE does not automatically incorporate those edits.

Keep the complete `dist/windows/DMD.dist` folder, not only `DMD.exe`.
The script includes README, THIRD_PARTY_NOTICES and the project LICENSE and
runs packaged smoke by default. This is not a certification of third-party
license compliance or manual UI acceptance.

Beta 0.2.5 uses machine version `0.2.5` and Windows version `0.2.5.0`.
Older local binaries retain their old version until rebuilt.

## Optional clean build

From the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\build_windows.py --mode gui --clean
```

`--clean` removes only the repository-scoped Windows build, distribution, and
deployment-intermediate directories. The script derives product/file version
`0.2.5.0` from the current package version `0.2.5`, builds without a console window,
normalizes the binary name to `DMD.exe`, and automatically runs the packaged
smoke test.

For command inspection without compilation:

```powershell
.\.venv\Scripts\python.exe scripts\build_windows.py --mode gui --clean --dry-run
```

## Diagnostic build

The secondary developer build uses the same entry point and bundle policy but
forces a console window:

```powershell
.\.venv\Scripts\python.exe scripts\build_windows.py --mode diagnostic --clean
```

Its artifact is `dist/windows/DMD-dev.dist/DMD-dev.exe`. A later clean release
build replaces it. M13.6 validated this diagnostic form successfully; it is
not required in the final release directory.

## Automated packaged validation

Unless `--skip-smoke` is explicitly supplied, the build script launches the
new executable from a temporary working directory outside the repository. It
copies the M12 reference project to a path containing spaces and a Unicode
character, then verifies:

- frozen startup and clean shutdown;
- main window, core docks, and the four workspace views;
- `.dmd` open with stable project, source, object, extension, and format data;
- selection, dirty state, undo, redo, history, grid changes, and workspace
  switching;
- Save As to an external path;
- EXE-to-development-runtime `.dmd` interoperability.

The build also includes
`PySide6/qt-plugins/platforms/qwindows.dll`. Runtime logs are written through
Qt's per-user local application-data location as `dmd.log`; they are never
written beside the executable. Application resources must be located through
`dmd.gui.runtime.resource_path`, although M13.6 has no DMD-owned binary assets
to bundle.

## Icon policy

No suitable DMD-owned application icon exists, so the project configuration
does not specify one. `pyside6-deploy` 6.11.2 automatically supplies its own
placeholder when the icon field is empty. Creating and wiring a licensed DMD
icon remains an explicit later packaging task; the placeholder is not claimed
as DMD branding.

## Native GUI manual validation

Automated tooling cannot honestly validate a visible hardware-rendered desktop
session. The final artifact is therefore `READY_FOR_MANUAL_VALIDATION`, not a
claimed visual pass. On a normal Windows desktop:

1. Double-click `dist/windows/DMD.dist/DMD.exe` and confirm that no console
   window appears.
2. Confirm that the main window, menu bar, toolbar, status bar, docks, tabs,
   and central workspace render normally at 100% and a high-DPI scale.
3. Open `tests/fixtures/legacy/projects/dmd_m12_reference.dmd`; verify the Project,
   Inspector, Problems, Output, and History docks.
4. Exercise selection, rename, undo/redo, grid controls, and SVG/ASSEMBLY/BRUSH/
   3D workspace changes.
5. Use Save As to a directory containing spaces and non-ASCII characters,
   reopen the saved file, and confirm stable content.
6. Close the application and confirm that no `DMD.exe` process remains.

## Troubleshooting

- **Qt platform plugin error:** keep the entire `DMD.dist` folder together;
  do not copy `DMD.exe` by itself. Confirm that `qwindows.dll` exists under the
  bundled `PySide6/qt-plugins/platforms` directory.
- **First build asks for/downloads tools:** use the canonical script. It passes
  Nuitka's noninteractive cached-download consent and pins Nuitka 4.1.1.
- **Startup failure:** inspect `%LOCALAPPDATA%/DoomMapDesigner/DMD/dmd.log`.
  Build `--mode diagnostic` to retain console diagnostics as well.
- **Stale output:** rebuild with `--clean`; do not manually merge old and new
  standalone folders.
- **Moved executable fails:** distribute the complete `DMD.dist` directory.

## Verified M13.6 evidence

- Pre-change baseline: 883 tests passed.
- Final regression: 889 tests passed.
- Diagnostic packaged smoke: PASS.
- No-console packaged smoke: PASS.
- Qt Windows platform plugin: present.
- Alternate working directory and space/Unicode project paths: PASS.
- Historical M13.6 executable metadata: product/file version `0.1.0.0`.
- Native hardware GUI: `READY_FOR_MANUAL_VALIDATION`.

The machine-independent record is
`[historical local artifact; not distributed]`.
