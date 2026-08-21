# M8.1.2 — Community Authoring Review

## Conclusión

La revisión apoya `16 primary`, `8 complex` y una transición adaptativa
`16 → 8` como **política DMD de autoría**, no como regla del motor Doom 3.
Grid 4 y menores son herramientas válidas para tareas puntuales, pero no hay
evidencia para recomendarlos como blockout general.

## Respuestas

1. **Blockout:** 16 es un inicio modular razonable; 8 también pertenece al
   dominio estructural. No existe un grid comunitario universal.
2. **Rooms:** se observan 16, 8 y hasta 4 según técnica/tutorial. DMD debe guiar,
   no imponer.
3. **Corridors:** el workflow Doom 3 más claro usa 16 para un corredor curvo.
4. **16 → 8:** al resolver marcos, curvas, encuentros, espesores o topología que
   16 no conserva limpiamente.
5. **4 o menos:** detalle fino, edición puntual y correcciones. Debe activar
   advertencias de geometría fina/microgeometría.
6. **Hollow:** preferir shell convexa controlada o Make Room. No reproducir el
   solape de esquinas del Hollow legado.
7. **Alturas distintas:** floors y ceilings se editan localmente en Z; no hay un
   módulo vertical global.
8. **Room height:** 128 es un ejemplo repetido, no una norma. Las familias DMD
   provienen de medición original.
9. **Corridor height:** no se encontró estándar comunitario explícito.
10. **Leaks/slivers:** gaps, endpoints desalineados, microbrushes/caras
    degeneradas, material no sellante y origins fuera de la shell.
11. **Brushes + patches:** brush para estructura/sellado; patch para curva
    visible, con bordes y subdivisiones compatibles.

## Implicación para M8.1

- Mantener `128 / 144 / 160 / 192 / 256 / Custom` como guía basada en el juego
  original; no etiquetarla como consenso comunitario o requisito de gameplay.
- `16 primary` debe aceptar override local.
- Bajar automáticamente/recomendar 8 solo cuando 16 no conserva la geometría.
- Nunca redondear silenciosamente dimensiones Custom.
- Preservar M7.7: proxy estructural de brushes más patch visual.
- Validar en DoomEdit/dmap gaps, convexidad, sealing material y seams de patch.

## Límite

Esta revisión no implementa el modelo de perfiles, selección de presets, mapa
demostrativo ni cambios de runtime. Es evidencia para 8.1A–D/F/G.
