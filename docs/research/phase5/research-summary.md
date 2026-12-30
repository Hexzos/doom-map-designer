# Investigación procedural 5 · READY FOR USER REVIEW

Estudio documental de superficies y decoración. Ningún generador nuevo, dependencia o benchmark. Los estados de código se basan en lectura del árbol M20. Las propuestas siguientes necesitan pruebas. No hay observación visual nueva ni medición de jugabilidad.

DOCUMENTED. PolyWire separa radio y juntas. Sweep y Curve to Mesh separan recorrido y sección. Group filtra por normal. CGAL distingue adyacencia, orientación y pertenencia en mallas cerradas. Instance on Points permite repetir geometría. CityEngine y Müller estudian subdivisión y reglas jerárquicas. Merrell aporta compatibilidad local. Fuentes al pie y alcance de consulta en sources.json.

INFERRED. Para id Tech 4 cada pieza debe seguir siendo convexa y editable. Una malla de barrido o una instancia de render no certifican un Brush. Un patrón de fachada no demuestra transitabilidad. Reutilizar el flujo modular actual antes de crear nuevos servicios. El antecedente local de decoración post M19.3 prioriza una fila de pilares y después una distribución en Grid.

PROPOSED. M21.1 fijar identidad y semilla. Adelantar a M21.5 sólo el análisis mínimo de soporte para perfiles. Completar clasificación y resolución en M21.6. M21.7 probar tubo macizo recto y conjunto lineal, después codos y bifurcaciones. M21.8 estudiar estilos y regeneración selectiva. Aprobar previamente política de presupuesto, protección exterior y tipos de junta. NOT VERIFIED para rendimiento, navegación, UV de caras oblicuas y dmap de formas propuestas.

[Superficies](surface-analysis.md) · [Perfiles](polygon-profile-analysis.json) · [Tuberías](pipe-generation.md) · [Distribución](placement.md) · [Estilos](architectural-styles.json) · [Compatibilidad](compatibility-matrix.json)

## Fuentes

- [SideFX PolyWire · radio y junta](https://www.sidefx.com/docs/houdini/nodes/sop/polywire.html)
- [SideFX Group · selección por normal](https://www.sidefx.com/docs/houdini/nodes/sop/groupcreate.html)
- [CGAL PMP · normales y orientación](https://doc.cgal.org/latest/Polygon_mesh_processing/index.html)
- [CGAL Surface Mesh · adyacencia](https://doc.cgal.org/latest/Surface_mesh/index.html)
- [CGAL Side of triangle mesh · dominio cerrado](https://doc.cgal.org/latest/Polygon_mesh_processing/classCGAL_1_1Side__of__triangle__mesh.html)
- [Blender Curve to Mesh · sección](https://docs.blender.org/manual/en/3.0/modeling/geometry_nodes/curve/curve_to_mesh.html)
- [Blender Instance on Points · repetición](https://docs.blender.org/manual/en/5.0/modeling/geometry_nodes/instances/instance_on_points.html)
- [SideFX Sweep · trayectoria y perfil](https://www.sidefx.com/docs/houdini/nodes/sop/sweep.html)
- [CityEngine split · subdivisión](https://doc.arcgis.com/en/cityengine/latest/cga/cga-split.htm)
- [Müller et al. · gramática de fachadas](https://course.khoury.northeastern.edu/cs5150f13/readings/muller_buildings.pdf)
- [Merrell · vecindades compatibles](https://graphics.stanford.edu/~pmerrell/model_synthesis.pdf)
