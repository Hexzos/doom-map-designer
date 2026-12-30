# Pausas y coste de edición

## Adaptive geometry processing in Beta 0.3.0

DMD samples available logical CPUs and free physical memory before preparing a batch. It estimates work from the number of planes in uncached solids. These examples show limits from the [resource policy](../../src/dmd/core/geometry_budget.py) and its [tests](../../tests/test_geometry_budget.py).

| Available logical CPUs | Free RAM | Maximum processes, including the main process | Cache entries |
|---:|---:|---:|---:|
| 2 | 2 GiB | 2 | 4,096 |
| 8 | 1 GiB | 2 | 2,048 |
| 8 | 8 GiB | 7 | 16,384 |
| 64 | 64 GiB | 16 | 32,768 |

These are calculated limits. Actual use depends on the workload. The cache limit counts entries rather than bytes. Qt stays in the main process, which waits for geometry results. The timings below include other editing optimizations and do not isolate multicore speedup.

## Mediciones históricas

Antecedentes históricos medidos por separado, sin mediciones M20.4. Medianas en ms con un calentamiento y tres muestras.

Post M19, dos salas y 988 obstáculos. Connect Preview 622,82 → 64,76. Picking 8,68 → 8,21. Frame con lectura sincronizada 443,96 → 211,87. Accept 1849 → 296,94. Undo 1277,48 → 214,74. Redo 1322,31 → 220,68. Se acotaron snapshots, se compartieron valores inmutables y se reutilizaron proyecciones. LRU de PlaneSolidService por planos y tolerancia de 512 a 32768 entradas según memoria, sin garantía de bytes totales.

M20.2, 1000 Brushes, Attach horizontal y vertical respectivamente. Preview 189,74 y 285,45. Accept 916,97 y 978,09. Undo 571,24 y 607,07. Redo 620,90 y 588,01. Picking 22,97 y 22,92. Excluye presentación GPU y temporizador. Sin equivalencia directa con Connect ni FPS. No aislar coste de CSG a partir de la transacción completa.

M23 debe separar pausas síncronas de dibujo, validación y copias, evaluar multiprocesamiento frente al coste de transferencia y medir memoria disponible real sin duplicar memoria compartida de iGPU. No sacrificar seguridad de geometría o UV por latencia.

El perfil post M19 documentó análisis de sólidos en Windows con hasta 16 procesos totales según afinidad, planos y memoria. Reserva heurística de 768 MiB y 256 MiB por auxiliar. La espera sigue siendo síncrona y puede volver al proceso local. No se paraleliza Qt.
