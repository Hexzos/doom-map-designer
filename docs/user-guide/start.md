# Primera construcción

1. Empieza en Design con un documento nuevo. Traza un Room cerrado y un Corridor que toque su borde. Para probar importación usa una copia de examples/svg/connected-rooms.svg. Comprueba escala, Deck, cierre y contactos antes de continuar.
2. Revisa la altura y espesor en Extrude. Examina la propuesta de paredes y losas. Si hay zonas incompatibles corrige primero el contorno. Acepta la propuesta válida y encuadra la selección en 3D con F.
3. En Precision cambia de Object a Brush para editar una pieza, o Face para una cara. Usa Grid y revisa dimensiones. En Build selecciona dos habitaciones con paredes enfrentadas libres para Connect Rooms. Para elegir lados concretos selecciona las caras compatibles con Shift. Si falla, comprueba espacio, alineación y pasos previos.
4. En Attach module elige habitación y puerto. Para una escalera comprueba recorrido y desnivel. Usa el puerto superior o inferior para conexiones verticales. Un conducto vertical no garantiza ascenso jugable. Para conectar sin mover el destino usa Existing room.
5. En Networks & prefabs selecciona una habitación, revisa su componente y guarda con Save as prefab. Usa Place prefab y Open local prefab, elige Deck, orientación y un punto libre. Consulta las [restricciones](../architecture/prefab-contract.md).
6. Revisa Preview desde varios ángulos. Cancel descarta. Accept instala el cambio. Comprueba Undo y Redo en Edit. Guarda como .dmd, vuelve a abrir y comprueba el recuento de objetos antes de exportar MAP. Revisa el archivo en un editor y motor compatibles.

## Del dibujo al modelo

Box, Diamond y los polígonos crean referencias. En Design → Object Type revisa los nombres y asigna cada tipo. Una figura alargada puede ser una sala. Confirma Hollow si quieres un interior y revisa las alturas del Deck. [Ejercicios](../../examples/README.md).

En Build elige un elemento del catálogo derecho y señala una superficie válida. Usa Advanced para medidas precisas. Para añadir a un nivel ocupado, prueba Place Layout en una zona libre. Para unir dos módulos compatibles selecciona los grupos y usa Connect Rooms. Un hueco registrado no garantiza paso libre.

En Edit Geometry selecciona el grupo y después el nivel de componente admitido. Revisa la cara resaltada antes de desplazarla. Si el grupo está protegido vuelve a la fuente o usa [Edit Connection](edit-connection.md). Guarda antes de experimentar. La [generación](generative.md) es opcional.

## Diagnóstico y exportación

Si falla una unión, revisa [Connections](connections.md), el extremo, el tramo común y el Grid. Cambia la vista si un eje queda de punta. Si aparece un sólido macizo revisa la construcción antes de extruir. Para evitar caras sin material se puede asignar caulk a los valores ausentes. Ese material no da una superficie visible en juego.

Guarda el documento editable, acepta las propuestas necesarias y usa Export MAP. Revisa escala, planos, sellado y colisión en una instalación compatible. Un LIN indica que debes investigar el recorrido de fuga. Compilar no sustituye el recorrido humano.
