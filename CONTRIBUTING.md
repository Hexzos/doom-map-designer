# Colaboración

Usar el entorno de README y una rama temática corta desde la base acordada. Conservar nombres de pruebas porque hay imports entre módulos. Proponer por revisión el problema, solución mínima, compatibilidad, evidencia y limitaciones antes de integrar. Python con tipos donde aclaren contratos, funciones pequeñas y diagnósticos explícitos. Sin claves, rutas personales o recursos de terceros sin licencia y procedencia.

Desde una copia temporal con escritorio ejecutar python -m pytest tests -q. Para cambios pequeños seleccionar pruebas por archivo y -k. Geometría y persistencia en tests/test_m14*, generación en test_m17*, arquitectura en test_m18*, edición en test_m19*, conexiones y GUI en test_m20*, redes y prefabs en test_m20_3_1.py. Usar --basetemp con un directorio nuevo. Las referencias privadas de M19.2 son opcionales. No descargar ni distribuir datos comerciales. Mantener separados errores ambientales y regresiones. No relajar aserciones ni afirmar resultados globales a partir de una selección.

## Adaptaciones y herramientas

Se aceptan propuestas de perfiles de juego, adaptadores de motor, exportadores de mapas, validadores geométricos, presets arquitectónicos y herramientas de construcción. Pueden desarrollarse por separado. Consultar la [guía de extensibilidad](docs/architecture/extensibility.md) antes de proponer cambios al núcleo.

Indicar el destino y su versión, qué parte se reutiliza y cómo reproducir el resultado con datos redistribuibles. Preservar la geometría válida, el Preview transitorio, la revalidación en Accept, Undo/Redo y la persistencia de proyectos existentes. Documentar conversiones con pérdida y operaciones rechazadas. Aportar pruebas focalizadas y separar lo probado en el editor de lo verificado en el motor.
