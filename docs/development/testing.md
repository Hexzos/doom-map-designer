# Aislamiento de pruebas

Ejecutar en una copia nueva, con PYTHONNOUSERSITE=1 y sólo src y la raíz de esa copia en PYTHONPATH. Comprobar dmd.__file__. Evitar .pth editables que apunten a otras copias. El escritorio nativo es necesario para proyección, picking y framebuffer. Varias pruebas antiguas solicitan offscreen durante la colección. Una QApplication ya creada comparte plataforma para todo el proceso.

En Windows, para verificar interacción nativa desde PowerShell en sesión de escritorio separar procesos por archivo.

```powershell
$env:QT_QPA_PLATFORM="windows"
.venv/Scripts/python.exe -m pytest tests/test_m20_1.py
.venv/Scripts/python.exe -m pytest tests/test_m20_2.py
.venv/Scripts/python.exe -m pytest tests/test_m20_3_1.py
```

Mantener el resultado completo, listar reintentos por ID y separar casos omitidos por recursos externos. No sumar reintentos al número de casos únicos. Una prueba que sólo funciona aislada merece revisar el estado global antes de atribuir la causa al producto.

## Ejecución completa en copia desechable

Desde la raíz de la copia con las dependencias de desarrollo instaladas, usar una carpeta temporal nueva por ejecución.

```powershell
$env:PYTHONNOUSERSITE="1"
$env:PYTHONPATH="$PWD/src;$PWD"
$env:QT_QPA_PLATFORM="offscreen"
$run = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $run
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --junitxml="$run/tests.xml" --basetemp="$run/tmp"
```

Repetir por separado los fallos gráficos con windows en escritorio. Para la revisión H.1 ejecutar también tests/test_h1.py y tests/test_m20_4_h.py en esa modalidad. Conservar cada XML y contar una sola vez cada identificador. La suite mantiene discrepancias históricas de menús, scroll y renderizado de texturas en movimiento.

## Beta 0.3.0 · incidencias heredadas de Beta 0.2.5

La validación consolidada anterior al cambio de versión registró 2624 pruebas aprobadas, 25 fallidas y 5 omitidas. **Prioridad de revisión** para el fallo de textura durante el movimiento de cámara libre en [la prueba de estabilidad de píxeles](../../tests/test_m15_10_surface_path_spawn_regressions.py), función `test_textured_pixels_stay_on_world_face_across_free_camera_motion`. También falló en la referencia. Falta aislar la causa antes de atribuirla al renderizado o a la comprobación.
