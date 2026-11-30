# Guía de exposición y defensa

## Secuencia sugerida

**Jorge: problema y fuentes, aproximadamente 2 minutos.**

El proyecto estudia la evolución mensual de viajes de taxi amarillo y reportes ciudadanos por condiciones de calle durante 2025. Usamos fuentes oficiales de NYC TLC y NYC 311. Los viajes se asignan por inicio del viaje y las solicitudes por creación del reporte. El interés es describir sus trayectorias y localizar los boroughs con más solicitudes.

**Santiago: arquitectura y metodología, aproximadamente 3 minutos.**

Los originales se almacenan en un volumen de Unity Catalog. Las tablas Bronze preservan el detalle, Silver aplica reglas de validez y normalización, y Gold contiene resultados agregados. Free Edition restringió el acceso al dominio de descarga, por lo que el script local descarga y empaqueta archivos oficiales. El procesamiento analítico completo ocurre en Databricks con PySpark y SQL.

**Ambos: resultados de las cuatro vistas, aproximadamente 4 minutos.**

Para cada gráfica mencionar qué mide, unidad, máximo y mínimo del periodo y un hallazgo sustentado en los datos. En los índices explicar que la base es enero = 100 y se mantiene fija al filtrar. En los distritos aclarar que se comparan conteos de solicitudes, sin ajustar por población o tamaño vial. Utilizar los resultados ejecutados en `hallazgos.json` y `resumen_mensual.csv`.

**Demostración del notebook.**

Mostrar las fuentes y sus enlaces, el manifiesto, las tablas Delta, la exploración de nulos y duplicados, las reglas y banderas de calidad, la integración mensual, una consulta SQL de índices, las pruebas de reconciliación y la ruta de exportación para Tableau. Las celdas de resultados deben permanecer visibles.

**Demostración del dashboard.**

Mostrar las cuatro hojas integradas. Cambiar el periodo y comprobar que cambian las vistas. Restaurar todo 2025. Aplicar un filtro de distrito en la distribución y explicar su alcance. Mostrar las unidades y la leyenda de los índices.

## Cifras para la demostración

- Año completo: 48,722,573 viajes y 70,330 quejas.
- Mayo es el máximo mensual: 4,591,844 viajes y 7,449 quejas.
- Índices de mayo: viajes 132.130 y quejas 136.080. Equivalen a 32.13% y 36.08% más que en enero para cada serie.
- Queens suma 25,981 reportes anuales, 36.9% del total. En mayo registra 3,112.
- Los 132 reportes sin borough válido se mantienen como SIN DISTRITO.
- De 48,722,602 filas TLC originales, 29 tienen un inicio fuera de 2025 y se separan. Los meses se calculan por fecha de inicio, no por nombre del Parquet.
- TLC presenta una coincidencia exacta adicional: se conserva por no existir un identificador de viaje que demuestre duplicación.
- En 311 hay 70,330 identificadores distintos y seis cierres anteriores a su creación. Los cierres inconsistentes se marcan y las solicitudes válidas se conservan.
- Las quejas diarias de junio (241.4) superan ligeramente las de mayo (240.3), aunque mayo tiene más reportes totales. Esto ilustra el efecto de los días de cada mes.
- Entre septiembre y diciembre, el índice de viajes superó 120 y el de quejas quedó debajo de 100.
- Queens y Brooklyn reúnen 44,357 reportes, 63.1% del total.
- La correlación de doce meses es 0.171; se presenta como descripción, sin inferir causalidad.

## Preguntas de defensa

**¿Por qué PySpark y SQL?**  
PySpark lee, normaliza y transforma datos de manera distribuida. SQL expresa consultas analíticas, agregaciones y ventanas sobre tablas Delta del mismo entorno.

**¿Por qué Delta?**  
Permite almacenar tablas persistentes en el catálogo, consultarlas con Spark y SQL y registrar versiones y operaciones del proceso.

**¿Qué significa Bronze, Silver y Gold aquí?**  
Bronze conserva el detalle ingerido. Silver guarda datos con reglas de validez, normalización y banderas de calidad. Gold guarda agregados para las visualizaciones.

**¿Por qué no unir directamente cada viaje con cada queja del mes?**  
Esa unión produce todas las combinaciones de viajes y quejas dentro del mes. Inflaría ambos conteos. Agregamos cada fuente primero y unimos resultados mensuales.

**¿Cómo calculan el índice?**  
Conteo del mes dividido entre el conteo de enero de la misma serie, multiplicado por 100. Un valor de 115 equivale a 15% más registros que en enero.

**¿Qué hacen con los nulos y atípicos?**  
Fechas inválidas para 2025 se separan. Las variables secundarias de taxis se marcan con banderas cuando tienen problemas o valores atípicos. No descartamos viajes con inicio válido únicamente por una distancia o tarifa extrema, porque la pregunta mide número de viajes. Los boroughs desconocidos se mantienen aparte.

**¿Cambia el máximo si excluyen los viajes con banderas?**

Sí. Mayo lidera entre todos los viajes con inicio válido (4,591,844). Octubre lidera entre los viajes sin ninguna de las seis banderas (2,781,260). Este subconjunto excluye, entre otros registros, viajes con campos secundarios incompletos. El tablero mide la actividad de todos los viajes con inicio válido. El notebook complementario conserva ambas series y sus porcentajes.

**¿Eliminan duplicados?**  
En 311 se deduplica el identificador único de solicitud. TLC no incluye un identificador de viaje. Por ello se cuantifican coincidencias exactas de campos y se conservan sin asumir que sean duplicados reales.

**¿Los distritos con más quejas tienen necesariamente las peores calles?**  
La gráfica solo muestra reportes registrados. Población, extensión vial y propensión a reportar pueden cambiar el conteo. No alcanza para clasificar el estado real de las calles.

**¿Las quejas causan cambios en los viajes?**  
El análisis es descriptivo. Doce observaciones mensuales y su correlación no establecen causalidad. Harían falta más variables y un diseño específico para evaluar esa hipótesis.

**¿Por qué comparar también por día?**  
Los meses tienen distinta duración. Los indicadores diarios del resumen ayudan a interpretar parte de las diferencias en los totales mensuales.

**¿Qué pasa si cambian las fuentes?**  
El manifiesto registra fecha, URL, tamaño y SHA-256 de los archivos. Una nueva descarga puede producir resultados distintos si la fuente actualiza datos. Se debe usar la misma ejecución para notebook, Tableau y presentación.
