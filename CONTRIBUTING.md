# Contributing to Doom Map Designer

[English](#english) · [Español](#español)

## English

### Start with a small change

Set up the editor using the [README](README.md) and create a short-lived branch from the agreed base, usually `main`. In your pull request, describe the problem, steps to reproduce it, the smallest useful fix, compatibility and known limitations. For interface changes, include the starting selection, viewport actions and a screenshot or short recording when useful.

Keep functions small, use types where they clarify a contract and make diagnostics actionable. Preserve test names because some modules import them. Follow the [engineering guide](AGENTS.md). Exclude credentials, personal paths and unlicensed assets. Document the origin and license of any third-party contribution. Do not download or redistribute commercial game data for tests.

### Verify the change

On Windows, run `.\dmd.cmd test` for the initial checks. Use a disposable checkout with a desktop session and follow the [test guide](docs/development/testing.md) for the full suite. For a small change, select the affected files and use `-k` to narrow the cases. Give `--basetemp` a fresh directory. Private M19.2 references are optional.

| Area | Tests under `tests/` |
|---|---|
| Geometry and persistence | `test_m14*` |
| Generation and architecture | `test_m17*`, `test_m18*` |
| Local editing | `test_m19*` |
| Connections and interface | `test_m20*` |
| Networks and prefabs | `test_m20_3_1.py` |

Report the commands, outcomes and untested cases. Separate environment issues from regressions and editor checks from engine verification. Keep assertions intact and report focused results as such.

### Propose an extension

Game profiles, engine adapters, exporters, geometry validators, architectural presets and construction tools can live outside the core. Read the [extensibility guide](docs/architecture/extensibility.md) before proposing core changes.

Identify the target and version, the existing services you reuse and a reproducible example with redistributable data. Preserve valid geometry, transient Preview, revalidation at Accept, Undo/Redo and existing project persistence. Document lossy conversions and rejected operations. Include focused tests.

---

## Español

Usar el entorno del [README](README.md) y una rama temática corta desde la base acordada. Conservar nombres de pruebas porque hay imports entre módulos. Proponer por revisión el problema, solución mínima, compatibilidad, evidencia y limitaciones antes de integrar. Para cambios visuales, indicar la selección inicial y las acciones en el visor. Adjuntar una captura cuando ayude. Python con tipos donde aclaren contratos, funciones pequeñas y diagnósticos explícitos. Sin claves, rutas personales o recursos de terceros sin licencia y procedencia.

En Windows, ejecutar `.\dmd.cmd test` para las comprobaciones iniciales. Para la suite completa, seguir la [guía de pruebas](docs/development/testing.md) desde una copia temporal con escritorio. Para cambios pequeños seleccionar pruebas por archivo y `-k`. Geometría y persistencia en `tests/test_m14*`, generación en `test_m17*`, arquitectura en `test_m18*`, edición en `test_m19*`, conexiones y GUI en `test_m20*`, redes y prefabs en `test_m20_3_1.py`. Usar `--basetemp` con un directorio nuevo. Las referencias privadas de M19.2 son opcionales. No descargar ni distribuir datos comerciales. Mantener separados errores ambientales y regresiones. No relajar aserciones ni afirmar resultados globales a partir de una selección.

## Adaptaciones y herramientas

Se aceptan propuestas de perfiles de juego, adaptadores de motor, exportadores de mapas, validadores geométricos, presets arquitectónicos y herramientas de construcción. Pueden desarrollarse por separado. Consultar la [guía de extensibilidad](docs/architecture/extensibility.md) antes de proponer cambios al núcleo.

Indicar el destino y su versión, qué parte se reutiliza y cómo reproducir el resultado con datos redistribuibles. Preservar la geometría válida, el Preview transitorio, la revalidación en Accept, Undo/Redo y la persistencia de proyectos existentes. Documentar conversiones con pérdida y operaciones rechazadas. Aportar pruebas focalizadas y separar lo probado en el editor de lo verificado en el motor.
