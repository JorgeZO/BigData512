# Databricks notebook source

# MAGIC %md
# MAGIC # Viajes de taxi y clima de incidencias — controles complementarios
# MAGIC Jorge Zuñiga y Santiago Martinez. Universidad La Salle Bajío, grupo 512.
# MAGIC
# MAGIC Ejecutar después del notebook principal. Estas consultas leen las tablas Delta del proyecto. Muestran el catálogo, el perfil de nulos y una prueba de sensibilidad.

# COMMAND ----------

from functools import reduce
from operator import or_
from pyspark.sql import functions as F

spark.conf.set("spark.sql.session.timeZone", "America/New_York")
catalogo = spark.catalog.currentCatalog().replace("`", "``")
esquema = f"`{catalogo}`.`taxi_calle_2025_jz_sm`"

display(spark.sql(f"SHOW TABLES IN {esquema}").orderBy("tableName"))
historial = spark.sql(f"DESCRIBE HISTORY {esquema}.gold_mensual")
display(historial.select("version", "timestamp", "operation").orderBy(F.desc("version")).limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Perfil de Bronze y comprobación de fechas
# MAGIC Se cuenta un nulo cuando el valor es NULL. Los esquemas se guardan en Bronze sin imputación. El resumen numérico incluye percentiles aproximados, desviación y extremos.

# COMMAND ----------

for nombre in ("bronze_taxi", "bronze_311"):
    tabla = spark.table(f"{esquema}.{nombre}")
    perfil = tabla.agg(
        F.count("*").alias("filas"),
        *[F.count_if(F.col(c).isNull()).alias(c) for c in tabla.columns],
    )
    valores = perfil.first().asDict()
    filas = valores.pop("filas")
    print(f"{nombre}: {filas:,} filas y {len(tabla.columns)} columnas")
    perfil_largo = [(c, valores[c], round(100 * valores[c] / filas, 4)) for c in tabla.columns]
    display(spark.createDataFrame(perfil_largo, "columna string, nulos long, pct_nulos double"))

taxis = spark.table(f"{esquema}.bronze_taxi")
display(taxis.select("trip_distance", "total_amount", "passenger_count").summary())
rechazados = spark.table(f"{esquema}.rechazados_taxi")
display(rechazados.agg(
    F.count("*").alias("filas_rechazadas"),
    F.min("tpep_pickup_datetime").alias("primer_inicio"),
    F.max("tpep_pickup_datetime").alias("ultimo_inicio"),
))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Sensibilidad del máximo mensual
# MAGIC Se compara el total oficial de viajes con inicio en 2025 frente al subconjunto sin ninguna de las seis banderas. El subconjunto sirve para estudiar sensibilidad y puede dejar fuera viajes válidos con campos secundarios incompletos.

# COMMAND ----------

silver = spark.table(f"{esquema}.silver_taxi")
banderas = [F.coalesce(F.col(c), F.lit(True)) for c in silver.columns if c.startswith("flag_")]
assert len(banderas) == 6
alguna_bandera = reduce(or_, banderas)
comparacion = silver.groupBy("mes").agg(
    F.count("*").alias("viajes_validos"),
    F.count_if(~alguna_bandera).alias("viajes_sin_banderas"),
).withColumn("pct_sin_banderas", F.round(100 * F.col("viajes_sin_banderas") / F.col("viajes_validos"), 2))
display(comparacion.orderBy("mes"))
for campo in ("viajes_validos", "viajes_sin_banderas"):
    maximo = comparacion.orderBy(F.desc(campo), "mes").first()
    print(f"Máximo en {campo}: {maximo['mes']:%Y-%m} con {maximo[campo]:,}")
