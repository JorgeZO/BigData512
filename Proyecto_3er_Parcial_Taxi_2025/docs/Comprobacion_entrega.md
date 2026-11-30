# Comprobación de la entrega

Proyecto de Transporte · Tópicos de Big Data · Grupo 512 · Universidad La Salle Bajío.

La consigna asigna el título **Viajes de taxi y clima de incidencias**, el periodo enero a diciembre de 2025 y dos fuentes oficiales: TLC Yellow Taxi Trip Records y NYC 311, categoría `Street Condition`. Las cuatro visualizaciones asignadas son viajes mensuales, quejas mensuales, comparación de índices y distribución de quejas por distrito. El distrito corresponde al borough de la solicitud. La pregunta asignada trata de viajes y quejas por condiciones de calle.

## Evidencia disponible

| Comprobación | Dónde revisarla |
| --- | --- |
| Notebook principal, 12 celdas de código ejecutadas con salidas | [Notebook IPython](../notebooks/Proyecto_Taxi_Calle_2025.ipynb) |
| Controles complementarios, tres celdas ejecutadas con salidas en Databricks | [Notebook de controles](../notebooks/Controles_Taxi_2025.ipynb) |
| Inventario de 11 tablas y versión 0 de `gold_mensual` en el historial Delta | [Inventario e historial](../notebooks/Controles_Taxi_2025.ipynb) |
| Nulos revisados en 21 columnas de taxi y 10 de 311. Se confirmaron 29 inicios de taxi fuera de 2025 | [Perfil de Bronze](../notebooks/Controles_Taxi_2025.ipynb) |
| Sensibilidad del máximo. Todos los viajes válidos: mayo, 4,591,844. Subconjunto sin banderas: octubre, 2,781,260 | [Prueba de sensibilidad](../notebooks/Controles_Taxi_2025.ipynb) |
| Cobertura de 12 meses, 48,722,573 viajes y 70,330 quejas | [Resumen mensual](../data/resumen_mensual.csv), [auditor de exportaciones](../scripts/auditar_exportaciones.py) |
| Cuatro categorías, 120 filas agregadas y CSV idéntico dentro del TWBX | [CSV del dashboard](../data/dashboard_tableau.csv), [libro Tableau](../tableau/Taxi_Calle_2025.twbx) |
| Máximos de mayo, 4,591,844 viajes y 7,449 quejas | [Resumen mensual](../data/resumen_mensual.csv) |
| Índice de viajes por encima de 120 e índice de quejas por debajo de 100 entre septiembre y diciembre | [Resumen mensual](../data/resumen_mensual.csv) |
| Queens y Brooklyn suman 44,357 reportes, 63.1% del total | [Resumen por distrito](../data/quejas_distrito_anual.csv) |

La versión publicada abre con el año completo y sin marcas seleccionadas. La hoja de índices tiene una referencia constante en 100. Las barras presentan los distritos de mayor a menor por suma de quejas. El TWBX descargado de Tableau Cloud contiene la configuración y el CSV Gold. El [PDF del dashboard](../tableau/Dashboard_Tableau.pdf) permite revisar la vista publicada sin iniciar sesión.

El notebook concentró la variación entre meses en una ventana ordenada de 12 filas agregadas. El aviso de Spark sobre una sola partición se refiere a esa ventana. El cálculo de los índices emplea enero de 2025 como denominador fijo.

`Auditoria_final.pdf` y `verificacion_entrega.json` corresponden a la versión inicial y se conservan como registro histórico. Esta página documenta la revisión del 30 de noviembre. La calificación y el dominio individual corresponden al docente.
