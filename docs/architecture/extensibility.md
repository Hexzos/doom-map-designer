# Extensibilidad de Doom Map Designer · Beta 0.3.0

Doom 3 es el destino nativo de referencia. Un perfil de autoría permite cambiar las recomendaciones de diseño. Para llevar un nivel a otro juego también hay que traducir sus datos y comprobar el resultado en el motor de destino.

## IMPLEMENTED · Qué se puede reutilizar hoy

La clasificación se aplica a responsabilidades concretas. A identifica lógica independiente del juego, B ajustes disponibles y C dependencias de Doom 3 o id Tech 4. En las rutas de código se omite el prefijo `src/dmd/`.

| Clase | Área | Alcance comprobado en el código |
|---|---|---|
| A | Planta y sólidos | `core/footprint.py` y `core/decomposition.py` operan sobre contornos y piezas convexas. PlaneSolidService valida sólidos y PhysicalCSGService opera con volúmenes. La convexidad por sí sola no garantiza que un motor acepte un Brush. |
| A | Flujo de edición | El [núcleo arquitectónico](core.md) separa fuentes, propuestas y geometría aceptada. La captura del contexto, la cancelación y el historial se pueden conservar al añadir herramientas. |
| B | Autoría | [doom3_authoring.json](../../profiles/doom3_authoring.json) recoge alturas de 128, 144, 160, 192 y 256 unidades y espesores de 8, 16 y 32. `core/authoring_profile.py` valida ajustes con `load_authoring_profile` y devuelve diagnósticos y valores de respaldo. El espesor es independiente del Grid. |
| B | Grid y entrada SVG | GridService en `gui/snapping/service.py` ofrece potencias de dos de 1 a 256, con 16 inicial. El perfil recomienda 16 y 8 para estructura. `importers/svg_topology_converter.py` admite un factor positivo de unidades por unidad SVG. Esto sólo escala la entrada. |
| C | Escala y jugador | `core/canonical_scale.py` fija 0,0254 m por unidad, altura de pie 74, agachado 38, ancho de colisión 32 y ojos entre 59 y 68 unidades. Son referencias del editor. El paso libre y la navegación requieren comprobación específica. |
| C | Coordenadas | `project/model.py` usa Z arriba, sistema diestro, SVG con Y descendente y una unidad por unidad Doom por defecto. `persistence/dmd_v1.py` conserva estos datos. Cambiar la etiqueta de destino no transforma planos ni UV. |
| C | Materiales | `vfs/profile.py` organiza directorios y archivos PK4 bajo el perfil Doom 3. `materials/registry.py` resuelve materiales. SurfaceState en `core/geometry.py` conserva la proyección 2×3 de brushDef3. |
| C | Entidades y salida | `project/technical_authoring.py` comprueba clases como info_player_start y light. `exporters/doom3_map_exporter.py` escribe MAP Version 2 y brushDef3. La salida sigue las convenciones de id Tech 4. |

Los perfiles [dimensional inicial](../../profiles/doom3_dimensions.json) y [v1.1](../../profiles/doom3_dimensions_v1_1.json) conservan evidencia y niveles de confianza. La revisión 1.1 añade orientaciones sobre corredores, puertas, Hollow y Grid. Su apartado de seguridad registra cero presets estables de apertura de puerta, escalones y holgura de juego. Ese dato describe el estudio. El editor no carga estas recomendaciones como un selector de motor.

## PROPOSED · Cómo evaluar una adaptación

**D · Puntos extensibles.** Para otro juego de la misma familia se podría ensayar un perfil de proporciones y presets de construcción. Por ejemplo, una altura de jugador diferente obligaría a revisar la altura libre de un corredor bajo un dintel, además de la altura nominal del Room. Comparar el volumen libre con el volumen de colisión en la escala de destino. Mantener el proyecto original durante la prueba.

**E · Cambios necesarios según el destino.** Para un motor con otros ejes o representación física habría que definir estas conversiones antes de ofrecer exportación.

1. Fijar unidades, escala, origen, orientación y Grid. Comprobar la ida y vuelta de una planta asimétrica con cotas diferentes y revisar normales y orden de vértices al invertir un eje.
2. Definir dimensiones del jugador, holguras y proporciones arquitectónicas. Validar espesores y aperturas después de cuantizar. Rechazar sólidos degenerados o casos que BrushSafetyService y las consultas espaciales no puedan evaluar.
3. Traducir materiales, proyección UV, clases y propiedades de entidades. Informar de recursos ausentes y pérdidas antes de escribir.
4. Proponer un exportador y validadores del destino cuando cambien la geometría admitida, las tolerancias o el formato. Verificar lectura, colisión, sellado y recorrido con herramientas propias del juego.

Las [contribuciones](../../CONTRIBUTING.md) pueden mantenerse fuera del núcleo. Cada propuesta debe identificar los contratos que conserva y las pruebas que demuestran su funcionamiento.

## NOT VERIFIED · Límites de compatibilidad

No se certifican otros juegos, motores ni una API de plugins. En Doom 3, comprobar el log de dmap, PROC, CM y posibles leaks cuando corresponda. La generación de MAP por sí sola no demuestra compilación ni recorrido humano. Un resultado de Doom 3 tampoco acredita otro destino.
