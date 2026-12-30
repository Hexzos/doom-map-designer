# Investigación consolidada y límites

Este índice resume decisiones de diseño. Los enlaces apuntan a investigaciones existentes, no a herramientas que DMD deba ejecutar.

| Ámbito | Evidencia y uso | Límite |
|---|---|---|
| Circulación y generación | [Patrones](design.md). Separar relaciones entre destinos de la posición geométrica. Comparar una ruta directa con un circuito que reúna los mismos nodos. | El generador experimental materializa sólo configuraciones admitidas por la extrusión. |
| Módulos y acoplamiento | [Redes](../architecture/network-contract.md) y [prefabs](../architecture/prefab-contract.md). El anclaje define una transformación y una reserva. | Un grafo conectado no prueba espacio libre para un actor. |
| Conexión adaptativa | [Contrato de edición](../user-guide/edit-connection.md). Mantener los extremos externos, comprobar ambos tramos después del movimiento y restaurar desde fuentes verificables. | Sin reconstrucción arbitraria de redes o superficies manuales. |
| Perfiles y decoración | [Estudio 5](phase5/research-summary.md), [tuberías](phase5/pipe-generation.md), [distribución](phase5/placement.md) y [superficies](phase5/surface-analysis.md). Separar recorrido, perfil, soporte y obstáculos. | Hipótesis para evaluar en M21. |
| Rendimiento | [Mediciones previas](performance.md). Limitar comprobaciones al componente afectado y volver a validar al aceptar. | No extrapolar a otros equipos ni a la compilación actual. |

## Lecciones de diseño de niveles

Doom y Doom II sirven para estudiar retornos y atajos. Doom 64 invita a contrastar alturas y siluetas. En Doom 3, Resurrection of Evil y The Lost Mission interesa analizar la transición entre zonas funcionales y servicios. Son criterios de lectura. No se trasladan planos, recursos ni medidas propietarias. Los sectores de un mapa clásico no se convierten directamente en recintos convexos de id Tech 4. Una abertura, una reserva y un portal de visibilidad tienen responsabilidades distintas.

SnapMap inspira selección contextual, Preview y construcción desde el viewport. SnapMap+ motiva reutilización de perfiles parametrizados. SketchUp, TrenchBroom, CubeGrid, Forge, ProBuilder y Puzzle Maker son referencias complementarias para manipulación, aprendizaje y navegación. DMD mantiene el Grid, las unidades de Doom 3 y el flujo SVG. Ninguna equivalencia funcional completa con esos productos está demostrada.

## Identidad futura

Las [siete familias propuestas](phase5/architectural-styles.json) son un vocabulario. ARC01 industrial se evaluaría por retículas y repetición, ARC02 arqueológica por cámaras y soportes monumentales, ARC03 fortaleza por contrafuertes y ritmo. ARC04 civil distingue calle de galería presurizada. ARC05 infernal plantea contrastes de altura, ARC06 laboratorio y almacén propone recintos funcionales y ARC07 infraestructura enfatiza continuidad de servicios. Un estilo debe alterar distribución o perfil además del acabado. No son siete generadores disponibles.

Contrastar la [matriz de compatibilidad](phase5/compatibility-matrix.json) con las pruebas vigentes. Consultar [fuentes](phase5/sources.json), [análisis de perfiles](phase5/polygon-profile-analysis.json) y el [catálogo sintético y de referencia](../references/m18_1_2/catalog.json). Una observación visual nunca certifica geometría o permisos.
