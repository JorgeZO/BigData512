# U5.2 · NYC Taxi Analytics

**Jorge Adalberto Zuñiga Oliva · Matrícula 82005 · Grupo 512**

Práctica integradora del primer trimestre de 2025, desarrollada con PySpark, Spark SQL,
Delta Lake y Unity Catalog. Se ejecutó completa en Databricks: **11 celdas correctas, cero errores**.

- [Notebook con resultados](notebooks/U5_2_NYC_Taxi_Analytics_Practica_Integradora.ipynb).
- [Abrir en Databricks](https://dbc-28091010-1e6d.cloud.databricks.com/editor/notebooks/1197138885865908?o=7474648812161876).
- [Resultado HTML](evidencia/U5_2_NYC_Taxi_Analytics_Practica_Integradora.html).
- [Dashboard interactivo en Tableau Cloud](https://10ay.online.tableau.com/#/site/jazunigao-83632bc2c9/views/U5_2_NYC_Taxi_JorgeZO/U5_2NYCTaxiAnalyticsJorgeZO).
- [Libro Tableau portátil](tableau/U5_2_NYC_Taxi_JorgeZO.twbx) · [Dashboard PDF](tableau/Dashboard_U5_2.pdf).
- [Conclusiones](evidencia/conclusiones.md) · [Registro de ejecución](evidencia/ejecucion_databricks.json).

## Resultados y alcance

| Comprobación | Resultado |
|---|---:|
| Registros en los tres Parquet completos | 11,198,026 |
| Viajes válidos para movilidad | 10,876,240 |
| Excluidos por las reglas conjuntas de movilidad | 321,786 |
| Viajes válidos con tarifa positiva | 10,385,969 |
| Fechas del trimestre | 90 |
| Combinaciones de día de la semana y hora | 168 |
| Zonas faltantes en origen o destino después de integrar | 0 |

Se exige inicio en `[2025-01-01, 2025-04-01)`, duración y distancia positivas. Tarifas
negativas y pasajeros nulos se conservan en movilidad; el análisis de tarifas positivas
usa una rama separada. Se reportan coincidencias exactas y valores extremos sin eliminarlos
automáticamente. La unión con el catálogo de zonas conserva el número de viajes.

El máximo diario fue el **1 de marzo**, con **162,280 viajes**. Sábado tiene el mayor
promedio diario; sábado a las 19:00 presenta el mayor promedio por combinación día-hora.
Midtown Center encabeza el ranking de zonas. Los límites de estas interpretaciones se explican
en el notebook y las conclusiones.

## Las cuatro vistas

1. Evolución diaria: 90 conteos de viajes válidos.
2. Demanda semanal: promedio diario, dividido por las ocurrencias de cada día.
3. Mapa de calor: 168 promedios de viajes por día y hora, con leyenda numérica.
4. Top 10 de zonas de origen: ranking fijo del trimestre, con rango visible en la etiqueta.

Hay 12 martes y 13 ocurrencias de cada otro día; esos denominadores se obtienen del calendario.
Las cuatro hojas están en el mismo libro, con una única conexión CSV de 275 filas agregadas.
Cada hoja filtra su valor de `vista`, para no mezclar unidades. El CSV conserva los valores
exactos de los agregados; los prefijos de día y rango sirven para ordenar etiquetas.

El libro se publicó y abrió en la cuenta **Tableau Cloud** de Jorge. Se descargó nuevamente
del servidor y se comprobó que su CSV coincide byte a byte con la entrega. Las cuatro vistas
se ajustan completas, incluidas las 24 horas y las 10 zonas. El enlace Cloud requiere acceso
al sitio. El TWBX y el PDF permiten conservar y revisar el trabajo fuera de esa cuenta.
La consigna de clase menciona Tableau Public; esta publicación utiliza el sitio Cloud existente.

## Fuentes y reproducción

Los tres archivos mensuales son las fuentes oficiales de NYC TLC; sus tamaños y SHA-256 están
en [fuentes.json](fuentes.json). El catálogo oficial se conserva en `data/raw/taxi_zone_lookup.csv`.
Los Parquet completos permanecen fuera de GitHub.

En Databricks, importar el notebook y ejecutar todas las celdas. Se usa el esquema exclusivo
`workspace.u5_2_jorgezo` y el volumen `archivos`. Si están disponibles los originales ya cargados
para el proyecto final, se leen sin modificarlos y se exige que coincidan con sus huellas.
En otro workspace se intenta HTTPS; si el entorno restringe TLC, cargar los originales al
volumen de esta práctica y conservar las mismas huellas.

Las escrituras `overwrite` se limitan a las tablas de esta práctica. Las vistas temporales
facilitan consultas de la sesión; las tablas Delta persisten datos y versiones.

- [Datos agregados](data/processed/): demanda diaria, semanal, horaria y por zona; diagnóstico de calidad y pagos.
- [Auditoría independiente](evidencia/auditoria_independiente.json): los conteos se contrastaron sobre los mismos Parquet completos con DuckDB y coinciden con Spark.
- [Enlaces y comprobación](evidencia/enlaces_y_verificacion.json).
- `tableau/construir_libro.py`: reconstruye el libro desde los agregados; requiere pandas y el libro nativo del proyecto final incluido en el repositorio. El TWBX entregado es la versión descargada del servidor.

[NYC TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) ·
[Diccionario Yellow Taxi](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) ·
[Consigna de referencia](https://github.com/No-ly/Big-Data-5to/blob/main/U3_1_modelos_ml/notebooks/U5_2_NYC_Taxi_Analytics_Practica_Integradora.ipynb).
