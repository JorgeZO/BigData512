# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # U5.2 · NYC Taxi Analytics: demanda del primer trimestre de 2025
# MAGIC
# MAGIC **Jorge Adalberto Zuñiga Oliva · Matrícula 82005 · Grupo 512**
# MAGIC
# MAGIC Tópicos de Big Data. Desarrollo de la práctica integradora con PySpark, Spark SQL,
# MAGIC Delta Lake, Unity Catalog y Tableau. Se procesan los tres Parquet completos de enero,
# MAGIC febrero y marzo de 2025; no se usa una muestra.
# MAGIC
# MAGIC **Pregunta:** ¿cómo cambia la demanda de taxis amarillos por fecha, día de la semana,
# MAGIC hora y zona de origen? El flujo conserva originales, diagnostica calidad, distingue viajes
# MAGIC válidos para movilidad de viajes con tarifa positiva y exporta únicamente agregados.
# MAGIC
# MAGIC La consigna se consulta como referencia; este notebook desarrolla sus propios procedimientos,
# MAGIC validaciones, resultados y respuestas. Todas las escrituras pertenecen al esquema exclusivo
# MAGIC `workspace.u5_2_jorgezo`; las tablas del proyecto final se utilizan solo como ubicación de originales.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Entorno, almacenamiento y alcance
# MAGIC Ejecutar en Databricks con Unity Catalog y cómputo serverless. Los timestamps de TLC
# MAGIC representan la hora de Nueva York. El periodo se filtra con límite superior exclusivo:
# MAGIC `2025-01-01 <= inicio < 2025-04-01`.
# MAGIC
# MAGIC La carpeta de originales ya cargada al proyecto permite reutilizar los mismos bytes verificados
# MAGIC sin repetir la transferencia. Si no está disponible, se intenta descargar de TLC al volumen
# MAGIC de esta práctica. Databricks Free puede limitar esa salida HTTPS; en ese caso se deben cargar
# MAGIC los tres originales y conservar su manifiesto. La versión entregada deja evidencia del origen usado.

# COMMAND ----------

import os, json, hashlib, time, io, base64, gzip
from pathlib import Path
from datetime import datetime, timezone
import requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from IPython.display import display, Markdown
from pyspark.sql import functions as F, types as T
spark.conf.set("spark.sql.session.timeZone", "America/New_York")
CATALOG, SCHEMA, VOLUME = "workspace", "u5_2_jorgezo", "archivos"
NS = f"`{CATALOG}`.`{SCHEMA}`"
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {NS}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {NS}.`{VOLUME}`")
BASE = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"
RAW, EXPORT = f"{BASE}/raw", f"{BASE}/export"
ORIGINALES_PREVIOS = "/Volumes/workspace/taxi_calle_2025_jz_sm/archivos/raw/taxi"
for p in [RAW, EXPORT]: os.makedirs(p,exist_ok=True)
RUN_AT = datetime.now(timezone.utc).isoformat()
def guardar_delta(frame, nombre):
    assert nombre.startswith(("stage_","clean_","demanda_","auditoria_"))
    frame.write.format("delta").mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{NS}.`{nombre}`")
def tabla(nombre):return spark.table(f"{NS}.`{nombre}`")
def sha256_archivo(path):
    digest=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(8*1024*1024),b""):digest.update(block)
    return digest.hexdigest()
print(json.dumps({"estudiante":"Jorge Adalberto Zuñiga Oliva","ejecutado_utc":RUN_AT,
 "spark":spark.version,"esquema":f"{CATALOG}.{SCHEMA}","periodo":"2025-01-01 a 2025-03-31"},ensure_ascii=False,indent=2))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Ingesta y verificación de fuentes
# MAGIC Se exige tamaño y SHA-256 de cada Parquet antes de procesarlo. La copia del catálogo de zonas
# MAGIC es la descarga oficial conservada con esta entrega; se incluye comprimida en la celda para que
# MAGIC la ejecución sea independiente de restricciones de red. Se verifica su huella antes de leerla.
# MAGIC No hay código ejecutable en ese contenido: son únicamente los bytes CSV de TLC.

# COMMAND ----------

FUENTES = [{'fuente': 'TLC', 'url': 'https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet', 'archivo': 'taxi/yellow_tripdata_2025-01.parquet', 'bytes': 59158238, 'sha256': '9af277e4c0d3f9deb30644da822981e1e7df6af58313170fd3aa8a474485488a'}, {'fuente': 'TLC', 'url': 'https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-02.parquet', 'archivo': 'taxi/yellow_tripdata_2025-02.parquet', 'bytes': 60343086, 'sha256': '037cba555a73663f3a51a2c27816e40e3feb364769942bdf122b9da31e377bd3'}, {'fuente': 'TLC', 'url': 'https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-03.parquet', 'archivo': 'taxi/yellow_tripdata_2025-03.parquet', 'bytes': 69964745, 'sha256': '20c4b77cce457b7cfdae77c5069ca7dc91c167f876a41467f4502ab69487a186'}, {'fuente': 'TLC zonas', 'url': 'https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv', 'archivo': 'taxi_zone_lookup.csv', 'bytes': 12331, 'sha256': '1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed'}]
ZONAS_GZIP_BASE64 = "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"
archivos, manifiesto = [], []
for spec in FUENTES[:3]:
    nombre=Path(spec["archivo"]).name
    previo=f"{ORIGINALES_PREVIOS}/{nombre}"
    destino=previo if os.path.exists(previo) else f"{RAW}/{nombre}"
    if not os.path.exists(destino):
        with requests.get(spec["url"],stream=True,timeout=120) as respuesta:
            respuesta.raise_for_status()
            with open(destino+".part","wb") as f:
                for block in respuesta.iter_content(4*1024*1024):
                    if block:f.write(block)
        os.replace(destino+".part",destino)
    assert os.path.getsize(destino)==spec["bytes"], f"Tamaño incorrecto: {nombre}"
    assert sha256_archivo(destino)==spec["sha256"], f"SHA-256 incorrecto: {nombre}"
    archivos.append(destino)
    manifiesto.append({**spec,"ruta_ejecucion":destino})
    print("Original verificado:",nombre,spec["bytes"],"bytes")
zonas_bytes=gzip.decompress(base64.b64decode(ZONAS_GZIP_BASE64))
assert hashlib.sha256(zonas_bytes).hexdigest()==FUENTES[3]["sha256"]
ruta_zonas=f"{RAW}/taxi_zone_lookup.csv"
with open(ruta_zonas,"wb") as f:f.write(zonas_bytes)
manifiesto.append({**FUENTES[3],"ruta_ejecucion":ruta_zonas})
with open(f"{EXPORT}/fuentes_ingesta.json","w",encoding="utf-8") as f:
    json.dump(manifiesto,f,ensure_ascii=False,indent=2)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Lectura, armonización y capa stage
# MAGIC Se lee cada mes por separado y se armonizan tipos explícitos antes de unir. Esto evita
# MAGIC que diferencias entre enteros y decimales en archivos Parquet produzcan una lectura incompatible.
# MAGIC La capa stage conserva los campos de negocio y el archivo de procedencia. Los registros no
# MAGIC se eliminan por distancia, tarifa, pasajeros ni fecha en esta capa.

# COMMAND ----------

TIPOS={"VendorID":"int","tpep_pickup_datetime":"timestamp","tpep_dropoff_datetime":"timestamp",
 "passenger_count":"double","trip_distance":"double","RatecodeID":"double","store_and_fwd_flag":"string",
 "PULocationID":"int","DOLocationID":"int","payment_type":"int","fare_amount":"double","extra":"double",
 "mta_tax":"double","tip_amount":"double","tolls_amount":"double","improvement_surcharge":"double",
 "total_amount":"double","congestion_surcharge":"double","Airport_fee":"double","cbd_congestion_fee":"double"}
partes=[]
conteos_archivo=[]
for path in archivos:
    frame=spark.read.parquet(path)
    disponibles={name.lower():name for name in frame.columns}
    assert all(c.lower() in disponibles for c in ["tpep_pickup_datetime","tpep_dropoff_datetime","trip_distance","PULocationID","DOLocationID"])
    selecciones=[(F.expr(f"try_cast(`{disponibles[c.lower()]}` AS {t})") if c.lower() in disponibles else F.lit(None).cast(t)).alias(c) for c,t in TIPOS.items()]
    partes.append(frame.select(*selecciones).withColumn("_archivo_origen",F.lit(Path(path).name)))
    conteos_archivo.append({"archivo":Path(path).name,"filas":frame.count(),"columnas":len(frame.columns)})
viajes=partes[0].unionByName(partes[1]).unionByName(partes[2])
guardar_delta(viajes,"stage_viajes")
viajes=tabla("stage_viajes")
originales=viajes.count()
assert originales==sum(r["filas"] for r in conteos_archivo)
display(pd.DataFrame(conteos_archivo))
print("Viajes originales:",originales)
viajes.printSchema()
display(viajes.limit(5))
zonas=spark.read.option("header",True).schema("LocationID INT, Borough STRING, Zone STRING, service_zone STRING").csv(ruta_zonas)
assert zonas.count()==zonas.select("LocationID").distinct().count()
assert zonas.where("LocationID IS NULL").count()==0
guardar_delta(zonas,"stage_zonas")
zonas=tabla("stage_zonas")
print("Zonas distintas:",zonas.count())

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Diagnóstico de calidad antes de excluir
# MAGIC Se cuentan nulos, distancias/tarifas no positivas, duración, meses fuera del trimestre y
# MAGIC coincidencias exactas de los campos de negocio. TLC no incluye identificador único de viaje:
# MAGIC dos filas iguales son posibles duplicados; se reportan y se conservan por falta de evidencia.
# MAGIC Se examinan tarifas negativas y pasajeros nulos por forma de pago sin inventar su causa.
# MAGIC
# MAGIC P50/P95/P99 y umbrales de distancia/duración son descriptivos. No son reglas oficiales y no
# MAGIC justifican eliminar automáticamente viajes extremos. Las categorías de problemas se superponen.

# COMMAND ----------

duracion=(F.unix_timestamp("tpep_dropoff_datetime")-F.unix_timestamp("tpep_pickup_datetime"))/60.0
evaluados=viajes.withColumn("duracion_minutos",duracion)
columnas_nulos=["tpep_pickup_datetime","tpep_dropoff_datetime","PULocationID","DOLocationID","trip_distance","fare_amount","passenger_count"]
calidad=evaluados.agg(F.count("*").alias("originales"),
 *[F.sum(F.col(c).isNull().cast("long")).alias("nulos_"+c) for c in columnas_nulos],
 F.sum((F.col("trip_distance")<=0).cast("long")).alias("distancia_no_positiva"),
 F.sum((F.col("duracion_minutos")<=0).cast("long")).alias("duracion_no_positiva"),
 F.sum((F.col("fare_amount")<0).cast("long")).alias("tarifa_negativa"),
 F.sum((F.col("trip_distance")>100).cast("long")).alias("distancia_mayor_100"),
 F.sum((F.col("duracion_minutos")>240).cast("long")).alias("duracion_mayor_240"))
display(calidad)
display(evaluados.groupBy(F.date_format("tpep_pickup_datetime","yyyy-MM").alias("mes_inicio")).count().orderBy("mes_inicio"))
pagos=evaluados.groupBy("payment_type").agg(F.count("*").alias("filas"),
 F.sum((F.col("fare_amount")<0).cast("long")).alias("tarifas_negativas"),
 F.sum(F.col("passenger_count").isNull().cast("long")).alias("pasajeros_nulos"))
display(pagos.orderBy("payment_type"))
duplicados=(viajes.groupBy(*TIPOS).count().where(F.col("count")>1)
 .agg(F.coalesce(F.sum(F.col("count")-1),F.lit(0)).alias("filas_coincidentes_adicionales")))
display(duplicados)
percentiles=evaluados.select(*[F.percentile_approx(c,[.5,.95,.99],10000).alias(c) for c in ["trip_distance","fare_amount","duracion_minutos"]])
display(percentiles)
calidad_pd=calidad.toPandas()
calidad_pd["filas_coincidentes_adicionales"]=duplicados.first()[0]
calidad_pd.to_csv(f"{EXPORT}/diagnostico_calidad.csv",index=False)
pagos.toPandas().to_csv(f"{EXPORT}/diagnostico_pagos.csv",index=False)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Reglas de movilidad y rama de tarifas
# MAGIC | Campo | Decisión |
# MAGIC |---|---|
# MAGIC | Inicio | Dentro de enero–marzo de 2025, límites inclusivo/exclusivo. |
# MAGIC | Duración | Fin menos inicio, estrictamente mayor a cero y no nula. |
# MAGIC | Distancia | Estrictamente mayor a cero y no nula. |
# MAGIC | Tarifa | Se conserva para movilidad; la rama de tarifas usa únicamente `fare_amount > 0`. |
# MAGIC | Pasajeros | No se imputa; un nulo no invalida por sí mismo el viaje de movilidad. |
# MAGIC | Zonas | Se unen con left join y se cuantifican faltantes; no se multiplican filas. |
# MAGIC | Extremos/coincidencias | Se diagnostican y se conservan. |
# MAGIC
# MAGIC No se suman los conteos de fallos como si fueran grupos disjuntos. Se reconcilia el número
# MAGIC original contra aceptados y rechazados por la condición completa.

# COMMAND ----------

valido=((F.col("tpep_pickup_datetime")>=F.lit("2025-01-01").cast("timestamp")) &
 (F.col("tpep_pickup_datetime")<F.lit("2025-04-01").cast("timestamp")) &
 (F.col("duracion_minutos")>0) & (F.col("trip_distance")>0))
movilidad=(evaluados.where(valido).withColumn("fecha_viaje",F.to_date("tpep_pickup_datetime"))
 .withColumn("mes",F.month("tpep_pickup_datetime")).withColumn("dia_semana",F.dayofweek("tpep_pickup_datetime"))
 .withColumn("hora",F.hour("tpep_pickup_datetime")))
validos=movilidad.count()
rechazados=evaluados.where(~F.coalesce(valido,F.lit(False))).count()
assert originales==validos+rechazados
tarifas=movilidad.where(F.col("fare_amount")>0)
validos_tarifas=tarifas.count()
assert 0<validos_tarifas<=validos<=originales
print(json.dumps({"originales":originales,"validos_movilidad":validos,"rechazados_movilidad":rechazados,
 "validos_tarifas_positivas":validos_tarifas},indent=2))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Integración geográfica y Delta Lake
# MAGIC La clave única de zonas permite dos uniones, una para origen y otra para destino. Se exige
# MAGIC que el conteo posterior coincida con el anterior y se cuentan zonas sin correspondencia.
# MAGIC `Unknown` es una categoría del catálogo y no se interpreta como ubicación precisa.
# MAGIC
# MAGIC La tabla Delta persiste datos y registra versiones. Una vista temporal dura la sesión y
# MAGIC permite consultar un plan o DataFrame, pero no equivale a esta tabla persistente.

# COMMAND ----------

integrados=(movilidad.alias("v")
 .join(zonas.alias("o"),F.col("v.PULocationID")==F.col("o.LocationID"),"left")
 .join(zonas.alias("d"),F.col("v.DOLocationID")==F.col("d.LocationID"),"left")
 .select("v.*",F.col("o.Zone").alias("zona_origen"),F.col("o.Borough").alias("borough_origen"),
         F.col("d.Zone").alias("zona_destino"),F.col("d.Borough").alias("borough_destino")))
guardar_delta(integrados,"clean_viajes_integrados")
integrados=tabla("clean_viajes_integrados")
assert integrados.count()==validos
faltantes=integrados.agg(F.sum(F.col("zona_origen").isNull().cast("long")).alias("origen"),
 F.sum(F.col("zona_destino").isNull().cast("long")).alias("destino")).first().asDict()
display(pd.DataFrame([faltantes]))
assert faltantes=={"origen":0,"destino":0}, "Revisar catálogo antes de exportar."
display(integrados.select("PULocationID","zona_origen","borough_origen","DOLocationID","zona_destino").limit(10))
display(spark.sql(f"DESCRIBE HISTORY {NS}.clean_viajes_integrados").select("version","timestamp","operation"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Demanda diaria y cobertura del trimestre
# MAGIC Se crea un calendario de los 90 días y se une al conteo para hacer explícitos posibles ceros.
# MAGIC No se descarga el detalle al driver: solo se convierten en pandas las tablas agregadas.
# MAGIC Las sumas por fecha, hora y zona deben reconciliar con la tabla clean.

# COMMAND ----------

integrados.createOrReplaceTempView("u5_2_viajes_jorgezo")
diaria=spark.sql("""
 WITH calendario AS (SELECT explode(sequence(DATE '2025-01-01',DATE '2025-03-31',INTERVAL 1 DAY)) AS fecha_viaje),
 conteo AS (SELECT fecha_viaje,COUNT(*) AS total_viajes FROM u5_2_viajes_jorgezo GROUP BY fecha_viaje)
 SELECT c.fecha_viaje,YEAR(c.fecha_viaje) AS anio,MONTH(c.fecha_viaje) AS mes,
 DAYOFWEEK(c.fecha_viaje) AS dia_semana,COALESCE(v.total_viajes,0) AS total_viajes
 FROM calendario c LEFT JOIN conteo v USING(fecha_viaje)
 """)
guardar_delta(diaria,"demanda_diaria")
diaria=tabla("demanda_diaria")
assert diaria.count()==90 and diaria.select("fecha_viaje").distinct().count()==90
assert diaria.agg(F.sum("total_viajes")).first()[0]==validos
display(diaria.groupBy("mes").agg(F.count("*").alias("dias"),F.sum("total_viajes").alias("viajes"),
 F.avg("total_viajes").alias("promedio_diario")).orderBy("mes"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Semana y hora: normalizar por ocurrencias
# MAGIC En el trimestre hay 12 martes y 13 ocurrencias de cada uno de los demás días. El código
# MAGIC deriva esos denominadores desde el calendario, en vez de fijarlos a mano. El promedio
# MAGIC compara una hora de un día típico: sumar viajes sin dividir favorecería días más frecuentes.
# MAGIC La cuadrícula completa tiene 7×24 = 168 combinaciones y conserva ceros si falta actividad.

# COMMAND ----------

nombres=F.create_map(*[F.lit(v) for par in [(1,"Domingo"),(2,"Lunes"),(3,"Martes"),(4,"Miércoles"),(5,"Jueves"),(6,"Viernes"),(7,"Sábado")] for v in par])
semanal=(diaria.groupBy("dia_semana").agg(F.count("*").alias("numero_dias"),F.sum("total_viajes").alias("total_viajes"),
 F.avg("total_viajes").alias("promedio_diario")).withColumn("nombre_dia",nombres[F.col("dia_semana")]))
guardar_delta(semanal,"demanda_semanal")
horas=spark.range(24).select(F.col("id").cast("int").alias("hora"))
cuadricula=semanal.select("dia_semana","numero_dias","nombre_dia").crossJoin(horas)
horaria=(cuadricula.join(integrados.groupBy("dia_semana","hora").agg(F.count("*").alias("total_viajes")),["dia_semana","hora"],"left")
 .fillna({"total_viajes":0}).withColumn("promedio_por_dia",F.col("total_viajes")/F.col("numero_dias")))
guardar_delta(horaria,"demanda_horaria")
assert horaria.count()==168 and horaria.agg(F.sum("total_viajes")).first()[0]==validos
assert dict((r.dia_semana,r.numero_dias) for r in semanal.collect())=={1:13,2:13,3:12,4:13,5:13,6:13,7:13}
display(semanal.orderBy("dia_semana"))
display(horaria.orderBy(F.desc("promedio_por_dia")).limit(15))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 9. Zonas de origen y ranking
# MAGIC El ranking usa el total de viajes válidos del trimestre, agrupando por identificador, zona y
# MAGIC borough. Se incluyen categorías genéricas del catálogo, visibles en el nombre. En empates se
# MAGIC ordena por identificador para que la exportación sea estable; no se atribuye causalidad al ranking.

# COMMAND ----------

por_zona=(integrados.groupBy(F.col("PULocationID").alias("id_zona"),F.col("zona_origen").alias("zona"),
 F.col("borough_origen").alias("distrito")).agg(F.count("*").alias("total_viajes")))
guardar_delta(por_zona,"demanda_por_zona")
assert por_zona.agg(F.sum("total_viajes")).first()[0]==validos
display(por_zona.orderBy(F.desc("total_viajes"),"id_zona").limit(10))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 10. Exportar agregados y evidencia
# MAGIC Los CSV alimentan las cuatro vistas de Tableau. Se exportan todos los agregados por zona,
# MAGIC no solo el top 10, para permitir revisar el ranking. El paquete impreso al final transporta
# MAGIC únicamente CSV pequeños y comprobaciones, sin viajes individuales, para guardar esta misma
# MAGIC ejecución en GitHub. Su compresión no cambia los datos.

# COMMAND ----------

diaria_pd=diaria.orderBy("fecha_viaje").toPandas()
semanal_pd=semanal.orderBy("dia_semana").toPandas()
horaria_pd=horaria.orderBy("dia_semana","hora").toPandas()
zonas_pd=por_zona.orderBy(F.desc("total_viajes"),"id_zona").toPandas()
exportaciones={"demanda_diaria.csv":diaria_pd,"demanda_semanal.csv":semanal_pd,
 "demanda_horaria.csv":horaria_pd,"demanda_por_zona.csv":zonas_pd,
 "diagnostico_calidad.csv":calidad_pd,"diagnostico_pagos.csv":pagos.toPandas()}
archivos_exportados={}
for name,frame in exportaciones.items():
    frame.to_csv(f"{EXPORT}/{name}",index=False)
    archivos_exportados[name]=frame.to_csv(index=False)
evidencia={"estudiante":"Jorge Adalberto Zuñiga Oliva","ejecutado_utc":RUN_AT,"spark":spark.version,
 "entorno":"Databricks Free Edition, Unity Catalog y tablas Delta", "esquema":f"{CATALOG}.{SCHEMA}",
 "originales":originales,"validos_movilidad":validos,"rechazados_movilidad":rechazados,
 "validos_tarifas_positivas":validos_tarifas,"dias":90,"combinaciones_dia_hora":168,
 "faltantes_geografia":faltantes,"conteos_archivo":conteos_archivo,
 "comprobaciones":{"hashes_originales":True,"unicidad_zonas":True,"reconciliacion_limpieza":True,
 "join_sin_multiplicar":True,"reconciliacion_diaria":True,"reconciliacion_horaria":True,"reconciliacion_zonas":True,
 "calendario_90_dias":True,"denominadores_semanales":True}}
archivos_exportados["ejecucion_databricks.json"]=json.dumps(evidencia,ensure_ascii=False,indent=2)
archivos_exportados["fuentes_ingesta.json"]=json.dumps(manifiesto,ensure_ascii=False,indent=2)
for name in ["ejecucion_databricks.json"]:
    with open(f"{EXPORT}/{name}","w",encoding="utf-8") as f:f.write(archivos_exportados[name])
print(json.dumps(evidencia,ensure_ascii=False,indent=2))
paquete=base64.b64encode(gzip.compress(json.dumps(archivos_exportados,ensure_ascii=False).encode(),mtime=0)).decode()
print("U5_2_EXPORT_BEGIN"+paquete+"U5_2_EXPORT_END")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 11. Cuatro vistas y hallazgos de esta ejecución
# MAGIC Estas gráficas permiten comprobar el contenido de los CSV antes de construir las mismas vistas
# MAGIC en Tableau: evolución diaria; promedio por día de la semana; promedio por combinación día-hora;
# MAGIC y top 10 de zonas. Los ejes y colores indican unidades explícitas.

# COMMAND ----------

fig,axes=plt.subplots(2,2,figsize=(15,10),layout="constrained")
axes[0,0].plot(pd.to_datetime(diaria_pd.fecha_viaje),diaria_pd.total_viajes,color="#146c94")
axes[0,0].set(title="Viajes válidos por fecha",ylabel="Viajes/día",xlabel="Fecha de inicio")
axes[0,0].tick_params(axis="x",rotation=25)
axes[0,1].bar(semanal_pd.nombre_dia,semanal_pd.promedio_diario,color="#146c94")
axes[0,1].set(title="Demanda media por día de la semana",ylabel="Promedio de viajes/día")
axes[0,1].tick_params(axis="x",rotation=30)
heat=horaria_pd.pivot(index="dia_semana",columns="hora",values="promedio_por_dia").sort_index()
img=axes[1,0].imshow(heat,aspect="auto",cmap="YlOrRd")
axes[1,0].set(xticks=range(0,24,2),yticks=range(7),yticklabels=semanal_pd.nombre_dia.tolist(),
 title="Demanda media por día y hora",xlabel="Hora de Nueva York")
fig.colorbar(img,ax=axes[1,0],label="Viajes/día en esa hora")
top=zonas_pd.head(10).iloc[::-1]
axes[1,1].barh(top.zona,top.total_viajes,color="#dc7827")
axes[1,1].set(title="Top 10 zonas de origen",xlabel="Viajes válidos del trimestre")
fig.suptitle("NYC Taxi Analytics · enero–marzo 2025 · Jorge Adalberto Zuñiga Oliva",fontsize=16)
fig.savefig(f"{EXPORT}/dashboard_previa.png",dpi=150,bbox_inches="tight")
display(fig);plt.close(fig)
pico=diaria_pd.loc[diaria_pd.total_viajes.idxmax()]
mejor_dia=semanal_pd.loc[semanal_pd.promedio_diario.idxmax()]
mejor_hora=horaria_pd.loc[horaria_pd.promedio_por_dia.idxmax()]
conclusion=f"""### Tres hallazgos y límites
1. El máximo diario fue **{pico.fecha_viaje}**, con **{int(pico.total_viajes):,} viajes** válidos.
2. **{mejor_dia.nombre_dia}** tuvo el mayor promedio diario: **{mejor_dia.promedio_diario:,.1f} viajes/día**, normalizado por sus ocurrencias.
3. La combinación con mayor promedio fue **{mejor_hora.nombre_dia}, {int(mejor_hora.hora):02d}:00**, con **{mejor_hora.promedio_por_dia:,.1f} viajes/día en esa hora**. La primera zona del ranking es **{zonas_pd.iloc[0].zona}**.

**Limitaciones:** el trimestre y los taxis amarillos no representan todos los meses ni todos
los modos de transporte de Nueva York. Las reglas de distancia y duración excluyen registros
que no sirven para medir esta movilidad; no prueban que cada viaje excluido sea falso.
Los conteos no miden demanda insatisfecha, población expuesta ni causas de las diferencias.
"""
display(Markdown(conclusion))
with open(f"{EXPORT}/conclusiones.md","w",encoding="utf-8") as f:f.write(conclusion)
print("U5_2_CONCLUSIONES_BEGIN"+base64.b64encode(conclusion.encode()).decode()+"U5_2_CONCLUSIONES_END")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 12. Respuestas y entrega
# MAGIC - **¿Por qué Databricks?** La consigna procesa millones de filas con PySpark y persiste tablas Delta
# MAGIC   en Unity Catalog. La ingesta se verifica antes del análisis y solo se exportan agregados.
# MAGIC - **¿Por qué no borrar toda tarifa negativa?** No es una regla para medir viajes de movilidad.
# MAGIC   Se investiga por pago y se utiliza una rama de tarifas positivas cuando el indicador lo requiere.
# MAGIC - **¿Por qué no borrar P99?** Un percentil identifica una cola, no demuestra un error.
# MAGIC   Un viaje largo puede ser real; los extremos se muestran antes de decidir otro tratamiento.
# MAGIC - **¿Qué ocurre con pasajeros nulos?** Se conservan como nulos; no se supone cero ni se elimina
# MAGIC   un viaje válido para un indicador que no depende del número de pasajeros.
# MAGIC - **¿Para qué sirve el left join?** Conserva viajes para medir faltantes. La unicidad del catálogo
# MAGIC   y la reconciliación de conteos evitan multiplicar registros.
# MAGIC - **Vista temporal vs Delta:** la vista facilita consultas de la sesión; Delta persiste archivos,
# MAGIC   esquema y log de transacciones. `DESCRIBE HISTORY` comprueba una escritura real.
# MAGIC - **¿Por qué promedio semanal?** Se divide por las ocurrencias de cada día del calendario. Los
# MAGIC   12 martes y los 13 de los demás días no son comparables mediante sumas sin normalizar.
# MAGIC
# MAGIC La entrega incluye notebook ejecutado, diagnóstico y validaciones, CSV agregados, libro Tableau
# MAGIC con cuatro hojas y un dashboard, y conclusiones. Las hojas con fuentes distintas necesitan
# MAGIC relaciones o acciones explícitas para compartir filtros; no se supone que funcionen automáticamente.
# MAGIC
# MAGIC Fuentes: [TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page),
# MAGIC [diccionario de taxis amarillos](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf),
# MAGIC [catálogo de zonas](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv),
# MAGIC [consigna de clase](https://github.com/No-ly/Big-Data-5to/blob/main/U3_1_modelos_ml/notebooks/U5_2_NYC_Taxi_Analytics_Practica_Integradora.ipynb).
