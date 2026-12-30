# Guía de mantenimiento

Leer README, ROADMAP y docs/architecture/core.md. Ejecutar desde la raíz con src y raíz en la ruta de importación. Mantener UTF-8, unidades Doom, identificadores estables y diagnósticos accionables. Priorizar SVG, herramientas contextuales en viewport y controles numéricos para precisión.

Antes de cambiar código localizar la autoridad existente. No duplicar selección, Grid, CSG, historial o escena. No reintroducir AutoSnap o guías automáticas. Separar fuente, propuesta inmutable y estado físico. Verificar vigencia justo antes de Accept. Toda mutación física pasa por la ruta de comando del documento. Preservar propietarios, puertos, relaciones, caras y UV. Bloquear geometría no evaluable. Mantener el núcleo independiente de Qt.

Pruebas focalizadas primero. Usar tmp_path y copias desechables con fixtures de sólo lectura. Conservar evidencias aprobadas y comparar SHA-256 antes y después. No escribir en snapshots históricos. Verificar GUI con eventos Qt. Distinguir smoke de recorrido humano. Sólo generar MAP de validación si cambia geometría, topología, extrusión, Hollow, exportación o existe necesidad de motor. Verificar log, PROC, CM y leaks cuando proceda.

Sin benchmarks rutinarios. Reservar mediciones para regresiones justificadas o M23. Usar scripts/build_windows.py y carpeta completa de distribución en salida nueva. No publicar binarios ni datos del juego. No iniciar hitos posteriores sin autorización.

M20.4.E. Conservar separados Navigation, Composition y Draft. Certificar nuevos perfiles mediante la extrusión existente y pruebas de accesos. Nunca instalar Brushes durante Accept SVG. Usar tests/test_m20_4_e.py en escritorio nativo. Mantener anclajes libres y puertos restringidos diferenciados.

En la beta, Project sirve para navegar y el inspector reúne catálogo, acciones y parámetros. Mantener una única ruta de selección y un comando por aceptación. La clasificación sólo altera el contorno mediante una operación geométrica explícita. Proteger los materiales personalizados. No añadir al repositorio paquetes de juego, proyectos privados ni resultados de compilación.
