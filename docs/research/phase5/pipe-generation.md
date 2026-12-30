# Tuberías editables · propuesta

Contrato. Diámetro nominal y efectivo, longitud, lados o perfil, cantidad, separación, offset desde soporte, orientación, superficie y lado, terminal inicial y final, soportes, abrazaderas, material y semilla. Mostrar en Preview distancia entre ejes y luz libre por separado. Para dos radios distintos exigir distancia al menos igual a su suma más margen. Verificar salientes de accesorios y soportes por separado.

Primero trayecto recto, haces paralelos y verticales sobre muro o techo. Luego L, U, Z, perímetro y ruta personalizada. Transportar sección con orientación inicial estable y mínimo giro entre tramos. Rechazar retorno inmediato, tramos más cortos que el consumo de juntas o perfil que se invierte. Comprobar Grid después de toda transformación. No forzar un círculo regular al Grid.

Cada tramo recto macizo es un prisma. En codos 45° o 90° cortar tramos vecinos con planos complementarios de inglete derivados de las tangentes y validar contacto sin volumen. En codo facetado repartir el giro y probar continuidad de aristas y UV. Para T o cruz reservar un núcleo convexo, terminar los brazos en sus caras y sustraer solapes con CSG si hay cobertura demostrable. Bloquear juntas degeneradas o fragmentación excesiva.

Extremo plano, tapa, brida y acople ocupan intervalos distintos. Reducciones y expansiones por secciones homólogas convexas o piezas descompuestas. Abrazaderas y soportes requieren superficie y luz, evitando penetración del tubo. Conservar normales, ritmo de material y correspondencia de tramos para regeneración. Resolver con Brushes, sin modelos externos. Un tubo hueco multiplicaría piezas y validaciones. Reservarlo para paso arquitectónico real. No simular fluidos.
