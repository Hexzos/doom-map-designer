# Third-Party Notices

DMD's own code is licensed under MIT; see [LICENSE](LICENSE).
Copyright (c) 2026 Hexzos. This notice concerns external components and does not
relicense them or grant rights to redistribute any game data. Dependency versions
below describe the audited development snapshot; review the actual installed
distributions and bundled notices before distributing binaries.

## Source repository dependencies

Doom Map Designer's production source is a native implementation. Its only
declared Python runtime dependency is PySide6 (Qt for Python), provided under
its own `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`/commercial licensing
options. See the [Qt for Python project](https://doc.qt.io/qtforpython-6/) and
[Qt open-source obligations](https://www.qt.io/development/open-source-lgpl-obligations).
The repository does not vendor PySide6 or Qt source.

Test development uses pytest under the MIT License. Its test-environment
dependencies are resolved by the installer and are not DMD runtime
dependencies. Packaging may collect transitive runtime components; consult the
installed distributions and the final binary inventory for their exact terms.

## Windows binary distribution

The audited local Windows build environment uses the PyPI Community Edition of PySide6 6.11.2,
PySide6 Essentials/Addons and Shiboken6. Their metadata offers
LGPL-3.0-only/GPL/commercial licensing. The standalone bundle dynamically ships
Qt DLLs. The existing local bundle is not approved for public redistribution by
this notice alone. Before public binary distribution, complete and verify the
applicable Qt/PySide6 compliance package: prominent attribution, applicable
license texts, corresponding-library-source access or offer, installation and
replacement/relinking information, and notices for components actually bundled.
The final package must be audited rather than inferred from the development
environment. DMD's MIT License does not replace these terms.

Nuitka 4.1.1 is a build-time tool under AGPLv3 with the Nuitka Runtime Library
Exception for created binaries; it is not a DMD runtime dependency. See
[Nuitka licensing](https://nuitka.net/doc/download.html). pytest 9.1.1 is an
MIT-licensed development/test dependency and is not intended to be packaged in
the GUI bundle.

Shapely is not a production or packaged dependency. Prototype Brush
Coprocessor code supplied during M14.15 was used as implementation research;
its defaults and code were not copied into the production pipeline.

DarkRadiant, TrenchBroom, TrenchBroomBFG, NetRadiant Custom and HellForge are
reference/inspiration projects only. The repository audit found no source file
copied or adapted from those projects in DMD production code. References to
their documentation or to the GPL Doom 3 source are research citations, not
incorporated source.

Doom 3 and its game data are not distributed by this repository. Material
names in synthetic fixtures are string references only. DMD's MIT License does
not apply to Doom, Doom 3, idTech4, DoomEdit, or third-party game assets.

Doom, Doom 3, idTech4, Qt and referenced editor/tool names identify their
respective owners' products. DMD is independent; references do not imply
affiliation, endorsement or rights to those products/assets.
