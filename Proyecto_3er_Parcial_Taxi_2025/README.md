# Viajes de taxi y clima de incidencias

**Jorge Zuñiga y Santiago Martinez**  
Universidad La Salle Bajío. Tópicos de Big Data, grupo 512, tercer parcial. Nueva York, enero a diciembre de 2025.

## Enlaces de entrega

- [Notebook principal en Databricks](https://dbc-28091010-1e6d.cloud.databricks.com/editor/notebooks/2588760366772683?o=7474648812161876)
- [Dashboard interactivo en Tableau Cloud](https://10ay.online.tableau.com/#/site/jazunigao-83632bc2c9/views/Taxi_Calle_2025/TaxiycondicionesdecalleNYC2025)
- [Presentación final en PDF](docs/Presentacion_proyecto.pdf) · [PowerPoint editable](docs/Presentacion_proyecto.pptx)

Databricks y Tableau Cloud requieren acceso al espacio de trabajo y al sitio, respectivamente. También puedes consultar en GitHub el [notebook ejecutado](notebooks/Proyecto_Taxi_Calle_2025.ipynb) y la [versión PDF del dashboard](tableau/Dashboard_Tableau.pdf).

## Pregunta

¿Qué variaciones mensuales muestran los viajes de taxi amarillo y las quejas por condiciones de calle en 2025?

El proyecto mide viajes por fecha de inicio y solicitudes 311 por fecha de creación. Compara ambas series con una base común, enero de 2025 = 100, y distribuye las quejas por borough. El término distrito se interpreta como borough de NYC. Los registros sin un borough válido permanecen en una categoría separada.

## Fuentes oficiales

- NYC TLC, Yellow Taxi Trip Records: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
- Diccionario de Yellow Taxi: https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf
- NYC 311 Service Requests: https://data.cityofnewyork.us/d/erm2-nwe9
- API 311: https://dev.socrata.com/foundry/data.cityofnewyork.us/erm2-nwe9

Se utilizan doce Parquet de taxis de 2025 y el detalle de solicitudes `Street Condition` creadas desde `2025-01-01` inclusive hasta `2026-01-01` exclusive. Los datos son públicos y sus portales pueden actualizar archivos o solicitudes. El manifiesto SHA-256 identifica los archivos utilizados en cada ejecución.

## Arquitectura

Fuentes HTTPS → volumen de Unity Catalog → tablas Delta Bronze → validación y tablas Silver → agregados PySpark y SQL en Gold → CSV → Tableau.

El catálogo es el catálogo activo del espacio de Databricks. El esquema exclusivo es `taxi_calle_2025_jz_sm` y el volumen es `archivos`. Las tablas usan prefijos de capa. Se integran los conteos por mes después de agregar cada fuente para evitar que una unión entre registros individuales multiplique los totales.

## Archivos

- `notebooks/Proyecto_Taxi_Calle_2025.ipynb`: notebook principal documentado.
- `notebooks/Proyecto_Taxi_Calle_2025.py`: copia en formato source de Databricks.
- [Presentación editable PowerPoint](docs/Presentacion_proyecto.pptx) y [copia para consulta PDF](docs/Presentacion_proyecto.pdf), ambas de diecinueve diapositivas. Incluyen la comparación por mes y la dispersión de viajes frente a quejas.
- [Comprobación de la entrega](docs/Comprobacion_entrega.md), con los datos y archivos que respaldan los resultados.
- [Controles complementarios con resultados](notebooks/Controles_Taxi_2025.ipynb) y [código fuente](notebooks/Controles_Taxi_2025.py). Muestran el inventario y el historial Delta, el perfil de nulos y la sensibilidad del máximo mensual.
- `scripts/descargar_fuentes.py`: descarga reproducible de originales y paquete de ingesta.
- `scripts/auditar_exportaciones.py`: comprueba la cobertura, los índices y las reconciliaciones entre los CSV exportados.
- `data/`: exportaciones agregadas de las tablas Gold.
- [Libro Tableau](tableau/Taxi_Calle_2025.twbx) y [vista estática en PDF](tableau/Dashboard_Tableau.pdf) para revisión sin cuenta.
- `docs/`: guía de exposición, criterios de calidad y enlaces de entrega.

## Reproducción en Databricks

1. Importar el notebook principal en el espacio de trabajo y usar cómputo Serverless con Unity Catalog.
2. Si las fuentes HTTPS son accesibles desde Databricks, ejecutar las celdas en orden. La ingesta directa descarga los doce Parquet y el detalle 311.
3. Si Free Edition restringe esos dominios, ejecutar en el equipo local:

```bash
python3 scripts/descargar_fuentes.py --dest ./ingesta_taxi_2025 --workers 4
```

4. Ejecutar la celda de configuración del notebook para crear el esquema y el volumen.
5. Cargar `ingesta_2025.zip` en la raíz de `/Volumes/<catalogo>/taxi_calle_2025_jz_sm/archivos/`. Si la carga de archivos grandes falla, subir la carpeta `ingesta_chunks` completa a esa raíz. El notebook concatena sus fragmentos y exige que cada original reconstruido coincida con el SHA-256 de la fuente. También acepta la carpeta `raw` cargada directamente, con sus subcarpetas y manifiesto.
6. Ejecutar el notebook completo. El código reconstruye o extrae y verifica los originales. La limpieza, transformación, integración, análisis y agregación ocurren en Databricks. El script local solo descarga y empaqueta el detalle original, sin generar resultados analíticos.
7. Descargar las exportaciones de `archivos/export/tableau/`. Abrir el [libro Tableau empaquetado](tableau/Taxi_Calle_2025.twbx), que contiene el CSV de la ejecución documentada. El enlace en Tableau Cloud requiere una cuenta con acceso al sitio.

No se requiere instalar PySpark ni Delta en Databricks. El descargador local requiere Python 3.9+ y `curl`.

Después de descargar las exportaciones en `data/`, verificar su consistencia con:

```bash
python3 scripts/auditar_exportaciones.py
```

## Reglas y controles

- Taxis: inicio válido en 2025. Las inconsistencias de duración, distancia, importe y pasajeros se marcan y se cuantifican. No se eliminan viajes válidos para el conteo solo por ser atípicos.
- Los posibles duplicados exactos de taxis se diagnostican con el contenido de sus campos. TLC no proporciona un identificador único de viaje, por lo que se conservan estas coincidencias sin afirmar que sean viajes repetidos.
- 311: identificador y fecha válidos, categoría exacta y deduplicación determinista por `unique_key`.
- Borough: mayúsculas y espacios normalizados. Los valores ajenos a los cinco boroughs se mantienen como `SIN DISTRITO`.
- Atípicos: umbrales exploratorios e IQR documentados. No se interpretan como reglas oficiales de TLC.
- Pruebas: doce meses con actividad, totales mensuales iguales a Silver, quejas por distrito iguales a quejas totales, identificadores 311 únicos e índices de enero iguales a 100.

## Visualizaciones

1. Viajes mensuales de taxi amarillo.
2. Quejas mensuales `Street Condition`.
3. Comparación de índices con enero de 2025 = 100.
4. Distribución de quejas por distrito durante el periodo elegido.

El filtro temporal aplica a las cuatro vistas. El filtro de distrito corresponde únicamente a la distribución de quejas. Los índices mantienen la base fija de enero aunque el usuario cambie el periodo visible. La línea horizontal marca 100. Las barras se ordenan por cantidad de quejas en el periodo seleccionado.

## Interpretación

Un índice de 115 representa 15% más registros que en enero para la misma serie. No compara directamente cantidades de quejas y viajes. Las quejas son solicitudes ciudadanas registradas y no una medición exhaustiva del estado vial. La distribución territorial muestra cantidades de reportes sin ajustar por población ni extensión de calles. La covariación de doce meses no demuestra causalidad.

## Resultados comprobados

La ejecución completa en Databricks del 30 de noviembre de 2026 a las 04:15:25 UTC terminó con las doce celdas de código correctas. El notebook conserva sus resultados.

| Indicador | Resultado |
|---|---:|
| Viajes con inicio válido en 2025 | 48,722,573 |
| Solicitudes Street Condition válidas y únicas | 70,330 |
| Máximo de viajes y de quejas | Mayo |
| Viajes de mayo | 4,591,844 |
| Quejas de mayo | 7,449 |
| Borough con más quejas | Queens: 25,981 (36.9%) |
| Reportes sin distrito válido | 132 |
| Correlación descriptiva de doce meses | 0.171 |

Entre septiembre y diciembre, el índice de viajes superó 120 y el de quejas quedó debajo de 100. Queens y Brooklyn concentraron 63.1% de los reportes. El filtro temporal se probó con enero y mayo en las cuatro hojas. En mayo, Tableau mostró los índices de viajes 132.130 y quejas 136.080, conservando enero como base. El filtro Queens mostró 3,112 quejas de mayo y afectó únicamente la distribución territorial. El libro se guardó con los doce meses y todos los distritos restaurados.

La prueba de sensibilidad identificó un máximo en octubre (2,781,260) al usar solo los viajes sin ninguna bandera. El indicador del dashboard incluye todos los viajes con inicio válido en 2025. En ese universo, el máximo es mayo (4,591,844).

Los Parquet contienen 48,722,602 filas antes del filtro temporal; 29 inicios corresponden a otros años y quedan separados. Los conteos mensuales usan la fecha real del viaje, que puede diferir del mes indicado por el nombre del archivo. El archivo 311 se conserva como JSONL de detalle; su hash identifica esa serialización para la ingesta. Todo el análisis y las reglas de calidad se aplican en Databricks.

## Exposición

El orden de demostración es presentación, notebook en Databricks y dashboard en Tableau. Ambos integrantes deben comprender todo el flujo y poder explicar las decisiones técnicas. La guía de exposición incluye preguntas de práctica.
