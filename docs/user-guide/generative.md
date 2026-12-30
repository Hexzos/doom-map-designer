# M20.4.E · Beta 0.2.5

En Build filtra por propósito. Parametric room permite cambiar las medidas, desplegar Advanced, mover la propuesta por los ejes de color o pulsar ↻ para girar 90° sobre Z. Frame Preview encuadra la propuesta. Las coordenadas corresponden a la esquina de anclaje. Los mismos controles de posición se ofrecen en Networks & prefabs → Place prefab. Para piezas acopladas el puerto o apoyo limita la edición. Una propuesta magenta durante arrastre aún debe validarse al soltar. Accept sólo está disponible si la validación termina correctamente. Escape cancela.

Para probar plantas, abre un documento vacío y elige Design → Generate Layout (Experimental). Usa Grid 16, Mixed, semilla 17 y base 320. Compara Perimeter path con Loop. Las mismas cuatro salas tienen tres o cuatro pasillos. En Linear compara Classic con Functional. Cambian proporciones y trazado. Randomize cambia sólo la semilla. Arrastra el plano para moverlo y usa Rotate Z sobre el centro de la primera sala. Frame plan recupera el encuadre. Advanced ajusta el ancho nominal, con reducción de 32 en ramas técnicas de Mixed y Functional.

Accept crea contornos nativos. Selecciona una forma, mueve un nodo y deshaz para conservar el contacto. Guarda y reabre .dmd. Revisa las entidades en Extrude y genera geometría explícitamente. Tras cambios manuales verifica otra vez los accesos. No se garantiza navegación humana. El lienzo manual y la importación siguen disponibles.

Para continuar desde la propuesta validada usa Accept and open extrusion. También puedes usar Accept y luego Extrude en el inspector derecho. Revisa el Deck y la altura, pulsa Preview Extrusion y después Generate Brushes. View Generated Brushes abre el resultado.


## M20.4.E.9

Use the overflow menu (…) on narrow viewports. Collapse and reopen the Inspector without losing a placement preview. Use Cancel to discard it. Manipulator handles adapt to the viewport.
