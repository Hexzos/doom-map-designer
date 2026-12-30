# Del diseño al MAP

Design define regiones y relaciones de SemanticWorld, con cotas organizadas por Deck. SvgProductionImporter traduce vectores. SemanticSpatialResolver resuelve contactos antes de extruir. Hollow separa losas y paredes. Un Opening autorado sólo es un paso físico tras comprobar el corte. PhysicalWorld agrupa Brushes convexos con identificadores de propietario, planos y SurfaceState. PlaneSolidService verifica sólidos y PhysicalCSGService realiza operaciones de volumen.

GeneratorRegistry normaliza entradas. capture_context congela el contexto. SpatialQueries comprueba espacio, Grid y restricciones. GenerationProposalService y PreviewFrame producen una vista transitoria. Al aceptar se recaptura, PhysicalCommitService prepara cambios generativos y el comando del documento conserva Undo/Redo. Los comandos de construcción preparan operaciones sobre copias. Ningún Preview debe guardarse o exportarse.

DmdProjectStore conserva el proyecto .dmd. Doom3MapExporter serializa la geometría aceptada. Guardar siempre la fuente editable. El MAP no reconstruye el historial semántico. El futuro JSON de intercambio corresponde a M22.

[Redes](network-contract.md) · [Prefabs](prefab-contract.md)

## Límites de autoridad

- **Proyecto**. DMDProject mantiene fuentes, sesiones de importación, Decks, mundo semántico y mundo físico. No deducir propiedad por el nombre o una caja envolvente. Conservar los identificadores al clasificar y comprobar revisiones y enlaces antes de regenerar.
- **Planta**. El importador convierte al sistema interno. El panel de tipos trabaja sobre copia y revisa el lote completo antes de instalarlo. No abrir un paso sólo por proximidad. Una relación explícita todavía necesita una apertura física comprobable.
- **Geometría**. Las caras son planos y estados de superficie. Validar convexidad, espesor y volumen. Las pruebas rápidas de bounds no sustituyen al CSG. Una comprobación incompleta bloquea la operación que depende de ella. Una cara compartida sin volumen no equivale a solapamiento.
- **Propuestas**. Congelar parámetros, semilla y dependencias. Mantener Preview fuera de la selección física y el archivo. Invalidar cambios de Grid o documento. El editor espacial permite cambiar de cámara sin invalidar una propuesta geométricamente vigente.
- **Transacción**. Preparar en copia, recapturar y comprobar vigencia antes del comando. Un fallo antes del push conserva Redo. Undo restaura el estado previo sin repetir la generación. Respeta los contratos de [redes](network-contract.md) y [prefabs](prefab-contract.md).
- **Persistencia**. DmdProjectStore gestiona el documento. Un MAP exportado representa la escena física, no un respaldo semántico editable. Probar el ciclo guardar, abrir y exportar por separado. No incluir el contenido de Preview.
- **Interfaz**. La selección compartida separa objeto y componente. Los comandos se inician desde acciones, inspector o viewport. El catálogo y el editor activo comparten el panel derecho. Un nuevo manipulador debe proyectar sobre un eje local, manejar ejes ocultos y conservar entrada numérica.

Revisar tests/test_h1.py para el ciclo de clasificación, edición y Undo, tests/test_m20_4_h.py para el ajuste local y tests/test_doom3_exporter.py para el formato de salida.
