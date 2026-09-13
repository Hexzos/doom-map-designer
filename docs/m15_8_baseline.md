# M15.8.0 Baseline Audit

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

Baseline captured before M15.8.1 source changes:

- Complete suite: 1400 passed, 0 failed, 0 skipped, 86.57 s, exit 0.
- Integrated Doom 3 baseline: 17 world brushes, 86 planes, 4 entities,
  one areaportal, one area, 19 flooded leafs; leaks/degenerate/fatal zero;
  `.proc` and `.cm` generated.
- Windows package: version 0.2.0.0; packaged smoke PASS.

## Runtime inventory and findings

| Intent | Runtime location before M15.8.1 | Finding |
|---|---|---|
| SVG view/style | viewport header | correct location |
| 2.5D view/selection | Tools | duplicated workspace responsibility |
| Brush view | Tools | mixed operation and viewport state |
| 3D view | Tools | mixed operation and viewport state |
| Project | independent QDockWidget | authoritative tree/SelectionService |
| Tools | independent QDockWidget | contextual operations |
| Inspector/Problems/Output/History/Import Review | shared lower QDockWidget tabs | shared models, persistent dock state |
| Materials | independent right QDockWidget | outside lower-panel ecosystem |

Qt `QMainWindow.saveState/restoreState` already provided the authoritative
layout persistence path. No second format was needed. View selectors were
wired directly to each viewport, and duplicate placement in Tools exposed
implementation structure rather than user intent. Materials already used a
single authoritative browser model and could safely join the bottom dock area
without duplication.

Disabled-action audit found that Preview-dependent Generate communicated state
visually but its reason was not always available as a tooltip. Placeholder MAP,
OBJ and Project Settings actions also lacked explicit reasons.

## M15.8.1 decision

Proceed with the existing Qt infrastructure: compact per-workspace viewport
bars, contextual overlays, standard QDockWidget floating/redocking and existing
layout persistence. Geometry, selection, project and undo architecture remain
unchanged.
