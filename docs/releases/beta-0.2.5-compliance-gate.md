# Beta 0.2.5 — final third-party and provenance gate

Audit date: 2026-09-12. Internal milestone: M15.10. This is a bounded
engineering compliance review, not legal advice and not a release record.
No staging, commit, tag, publication, runtime change, or EXE rebuild occurred.

## Exact public selection

`scripts/public_source_selection.py --report-dir build/public-selection`
selected 517 files: 336 tracked and 181 currently untracked public working
files. It excludes 429 tracked private/local files and reports 9810 ignored
local files. No selected path starts with `analysis/`, `examples/`, `build/`,
or `dist/`. The exact list is the generated local `public-files.txt`; counts
are evidence for this audit date, not a permanent repository promise.

## Dependency and license inventory

| Component | Role | License evidence | Source-repository consequence | Binary consequence |
| --- | --- | --- | --- | --- |
| PySide6 6.11.2 | sole declared runtime dependency | installed metadata: `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`; Qt commercial option separately available | dependency is referenced, not vendored; preserve factual notice | bundled PySide6/Qt requires applicable notices, license texts, corresponding-source access/offer, and verified replacement/relinking information under the selected Qt option |
| PySide6 Essentials/Addons 6.11.2; Shiboken6 6.11.2 | PySide6 transitive runtime | installed package metadata reports the same expression | not vendored in source selection | audit the exact collected modules/plugins and their third-party notices |
| pytest 9.1.1 | declared test/development dependency | installed metadata: MIT | no runtime obligation; retain license on redistribution of pytest itself | not intended in GUI bundle; verify final inventory |
| setuptools >=77 | PEP 517 build backend | declared in `pyproject.toml`; local distribution metadata was unavailable | fetched for source/package build; **REQUIRES MANUAL VERIFICATION** for a redistributed build environment | not intended in GUI bundle |
| Nuitka 4.1.1 | pinned packaging compiler | installed AGPLv3 metadata plus Nuitka Runtime Library Exception | compiler is not vendored | exception permits qualifying generated target code under chosen terms; audit bundled generated/runtime components |
| CPython, OpenSSL, libffi, Microsoft runtimes | components observed in the existing local standalone bundle | filenames alone do not establish exact versions/terms | absent from selected source | **REQUIRES MANUAL VERIFICATION** against the final rebuilt bundle |

`iniconfig`, `pluggy`, `packaging`, `Pygments`, and `colorama` were observed in
the development environment, but are not DMD runtime imports or direct project
requirements. They should not clutter the application notice unless a final
distribution actually includes them. No selected source imports Shapely,
NumPy, Pillow, PyOpenGL, Requests, or another undeclared runtime package.

Sources used: `pyproject.toml`, installed `.dist-info/METADATA`, installed
Nuitka `LICENSE-RUNTIME.txt`, `packaging/pysidedeploy.spec`, import scan, and
the existing local bundle inventory. Authoritative references are linked from
`THIRD_PARTY_NOTICES.md`.

## PySide6 / Qt determination

For the source repository, PySide6/Qt code is not vendored. The project keeps
its MIT license separate and identifies PySide6/Qt and their licensing options
in `THIRD_PARTY_NOTICES.md`.

For `DMD.exe`, dynamic DLL collection does not by itself finish LGPL
compliance. Before binary distribution, assemble and test a package containing
the applicable LGPL/Qt/PySide license texts, prominent notice,
corresponding-library-source access or valid offer, installation and
replacement/relink instructions, and all notices required by the precise Qt
modules/plugins and other components in the final bundle. Confirm in practice
that recipients can exercise the applicable replacement rights. The existing
local 0.2.0.0 bundle contains no discoverable license file beyond
`THIRD_PARTY_NOTICES.md` and is not approved for redistribution.

## Notices, identity, and documentation

`THIRD_PARTY_NOTICES.md` now separates source and binary obligations, identifies
direct versus packaging/test dependencies, cites Qt/Nuitka sources, and states
that MIT does not license third-party game content. README already describes
DMD as independent and not affiliated with or endorsed by id Software.

LICENSE contains the standard MIT text, including its disclaimer, with
`Copyright (c) 2026 Hexzos`. README and `pyproject.toml` consistently identify
MIT. Machine version is `0.2.5`; human-facing version is Beta 0.2.5; M15.10
remains an internal milestone. Remaining `0.2.0` references inspected are
historical fixtures/releases or a deliberate version-conversion test.

Selected public documentation contains no image/media asset, personal absolute
path, or link into the private `analysis/`/`examples/` trees. It summarizes
external technical findings in project wording; excluded raw research remains
private. Relative Markdown link validation found zero broken links.

The Windows build guide works from the selected tree, uses the retained test
fixture for smoke validation, distinguishes source compilation from a future
download, and says that no EXE is tracked. It does not require private analysis
or examples.

## Fixture provenance

- `tests/reference_maps/*`: **DMD/HEXZOS AUTHORED TEST FIXTURE**. Owner-created
  DoomEdit geometry; only MAP primitives, coordinates, matrices, and material
  identifiers; no game asset payload or copied game-map geometry.
- `tests/fixtures/legacy/svg/dmd_manual_test.svg`: **DMD/HEXZOS AUTHORED**.
  Simple Illustrator-exported paths/shapes, no embedded asset.
- Remaining `tests/fixtures/svg/*`, root fixture SVGs, and patch MAP:
  **SYNTHETIC** DMD regression inputs.
- Remaining `tests/fixtures/legacy/svg/*`: **DMD/HEXZOS AUTHORED** test geometry.
- `legacy/projects/*` and `legacy/generated/*`: **GENERATED BY DMD** from
  owner-authored/synthetic inputs; historical test contracts, not game maps.
- `community_policy/review.json`: **DMD/HEXZOS AUTHORED** paraphrased test-policy
  summaries; no substantial copied external passage.
- `community_policy/sources.json`: **SYNTHETIC** authority identifiers only.

The exhaustive directory-level classification is maintained in
`tests/fixtures/README.md`. No retained fixture remains `UNCERTAIN`.

## Security and validation

Bounded scans over the exact 517-file selection found zero high-confidence
credential signatures, zero personal absolute paths, zero selected env/key
files, and zero binary/game asset formats. The intentional `file:///etc/passwd`
string is an XXE-rejection unit test, not a local path or disclosure. Pattern
scanning cannot prove mathematical absence of every possible secret.

All 20 JSON/DMD, 68 SVG, and 5 MAP selected fixtures parsed and the MAP files
had Version 2 headers. Focused tests: **44 passed in 52.61 s**. `git diff
--check` passed, relative links passed, the Git index is unstaged, and
`agents.md` retained SHA-256
`5A01B931E71D5A6620207DFE2476504F58D4FD50A4DB573D4B8A109E8070FCB5`.

## Classification

- THIRD_PARTY_APPROVED: **NO** — public source notices are adequate for this
  selection, but the Windows binary compliance bundle remains incomplete.
- FIXTURE_PROVENANCE_APPROVED: **YES**.
- PUBLIC_DOCUMENTATION_APPROVED: **YES**.
- LICENSE_METADATA_APPROVED: **YES**.
- PUBLIC_SOURCE_SELECTION_APPROVED: **YES** — for a clean source snapshot only,
  without the private Git history or an executable attachment.

Final status: **PUBLICATION_BLOCKED**.

Remaining concrete blocker: assemble, verify, and package the complete
third-party compliance materials for the final Beta 0.2.5 Windows bundle,
including the actual bundled-component inventory and Qt/PySide6 LGPL
license/source/replacement information. Then rebuild and audit the final 0.2.5
bundle in a separate authorized packaging step. Until then, do not attach or
publish `DMD.exe`; successful source tests do not approve binary distribution.
