# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # Viajes de taxi y clima de incidencias
# MAGIC ## Variación mensual de viajes y quejas por condiciones de calle en Nueva York, 2025
# MAGIC 
# MAGIC **Integrantes:** Jorge Zuñiga y Santiago Martinez  
# MAGIC **Materia:** Tópicos de Big Data. Proyecto del tercer parcial.  
# MAGIC **Periodo:** 1 de enero de 2025 a 31 de diciembre de 2025.
# MAGIC 
# MAGIC ### Problema y objetivos
# MAGIC ¿Qué variaciones mensuales muestran los viajes de taxi amarillo y las quejas por condiciones de calle en 2025?
# MAGIC 
# MAGIC El seguimiento mensual ayuda a reconocer cambios en la movilidad y en los reportes ciudadanos, y orienta preguntas para la planeación del transporte y el mantenimiento vial de Nueva York.
# MAGIC 
# MAGIC 1. Medir viajes mensuales a partir de la fecha de inicio del viaje.
# MAGIC 2. Contar solicitudes 311 mensuales de tipo `Street Condition` por fecha de creación.
# MAGIC 3. Comparar ambas series mediante índices con base enero de 2025 = 100.
# MAGIC 4. Describir la distribución de quejas por distrito, interpretado como `borough`.
# MAGIC 
# MAGIC El título conserva la consigna. Las fuentes miden viajes y reportes ciudadanos, no variables meteorológicas. Las quejas reflejan solicitudes registradas y no todas las fallas reales de las calles. La comparación temporal es descriptiva y no demuestra causalidad.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Fuentes y arquitectura
# MAGIC | Fuente oficial | Formato y cobertura | Variables utilizadas |
# MAGIC |---|---|---|
# MAGIC | [TLC Yellow Taxi Trip Records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) | 12 archivos Parquet de 2025 | inicio y fin del viaje, distancia, importe, zonas y demás campos disponibles |
# MAGIC | [NYC 311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) | API Socrata, registros creados en 2025 de `Street Condition` | identificador, creación, cierre, tipo, descriptor, borough, community board y estado |
# MAGIC 
# MAGIC [Diccionario TLC](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf). [Campos y API 311](https://dev.socrata.com/foundry/data.cityofnewyork.us/erm2-nwe9).
# MAGIC 
# MAGIC **Flujo:** fuentes HTTPS → volumen de Unity Catalog con archivos originales → tablas Delta Bronze → validación y tablas Delta Silver → agregaciones PySpark y SQL en tablas Delta Gold → CSV agregados → Tableau.
# MAGIC 
# MAGIC El catálogo contiene un esquema exclusivo del proyecto. Los prefijos `bronze_`, `silver_` y `gold_` distinguen las etapas. La integración ocurre por mes, después de agregar cada fuente. Unir viajes individuales con quejas individuales por mes multiplicaría filas e inflaría los conteos.

# COMMAND ----------

# Configuración del proyecto y detección de originales cargados.
import os, re, json, time, hashlib, shutil, calendar, zipfile
from pathlib import Path
from datetime import datetime, timezone
import requests
from pyspark.sql import functions as F, types as T
from pyspark.sql.window import Window
spark.conf.set("spark.sql.session.timeZone", "America/New_York")
CATALOG = spark.sql("SELECT current_catalog() AS catalogo").first()["catalogo"]
SCHEMA, VOLUME = "taxi_calle_2025_jz_sm", "archivos"
assert re.fullmatch(r"[A-Za-z0-9_-]+", CATALOG), CATALOG
NS = f"`{CATALOG}`.`{SCHEMA}`"
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {NS}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {NS}.`{VOLUME}`")
BASE = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"
RAW_TAXI, RAW_311 = f"{BASE}/raw/taxi", f"{BASE}/raw/311"
EXPORT = f"{BASE}/export/tableau"
for folder in [RAW_TAXI, RAW_311, EXPORT, f"{BASE}/auditoria"]:
    os.makedirs(folder, exist_ok=True)
START, END, MONTHS = "2025-01-01", "2026-01-01", list(range(1,13))
RUN_AT = datetime.now(timezone.utc).isoformat()
print(json.dumps({"catalogo":CATALOG,"esquema":SCHEMA,"volumen":BASE,"ejecucion_utc":RUN_AT},indent=2))
stage_zip = f"{BASE}/ingesta_2025.zip"
if os.path.exists(stage_zip) and zipfile.is_zipfile(stage_zip):
    with zipfile.ZipFile(stage_zip) as archive:
        for member in archive.infolist():
            relative = Path(member.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Ruta inválida dentro del paquete")
        archive.extractall(f"{BASE}/raw")
manifest_path = f"{BASE}/raw/manifest.json"
if os.path.exists(manifest_path):
    with open(manifest_path,encoding="utf-8") as file:
        staged_manifest = json.load(file)
    print("Se usará la carpeta raw cargada al volumen.")
else:
    staged_manifest = []


# COMMAND ----------

# MAGIC %md
# MAGIC ### Transferencia y verificación de los originales
# MAGIC 
# MAGIC Databricks Free restringió el acceso al dominio de descarga y el cargador web falló con archivos grandes. El script local descarga los archivos oficiales, registra sus hashes SHA-256 y los divide en fragmentos de hasta 4 MiB para transferirlos al volumen.
# MAGIC 
# MAGIC La siguiente celda concatena los fragmentos en el orden registrado y exige que cada archivo reconstruido coincida exactamente con su tamaño y SHA-256 original. Este paso conserva los bytes de las fuentes y no realiza limpieza ni agregación analítica. Las tablas Bronze, Silver y Gold, la limpieza, la integración y los análisis con PySpark y SQL se ejecutan posteriormente en Databricks.
# MAGIC 
# MAGIC Si faltan fragmentos o un hash no coincide, la ejecución se detiene antes de procesar los datos.

# COMMAND ----------

# Ingesta por fragmentos: conserva los bytes y verifica SHA-256.
CHUNKS = f"{BASE}/ingesta_chunks"
index_path = f"{CHUNKS}/index.json"
if os.path.exists(index_path):
    with open(index_path, encoding="utf-8") as file:
        chunk_package = json.load(file)
        chunk_index = chunk_package["archivos"]
    missing = [part for item in chunk_index for part in item["chunks"] if not os.path.exists(f"{CHUNKS}/{part}")]
    assert not missing, f"Faltan {len(missing)} fragmentos: {missing}"
    staged_manifest = []
    for item in chunk_index:
        relative = Path(item["archivo"])
        assert not relative.is_absolute() and ".." not in relative.parts
        target = f"{BASE}/raw/{relative}"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        digest = hashlib.sha256()
        with open(target + ".reconstruyendo", "wb") as output:
            for part in item["chunks"]:
                relative_part = Path(part)
                assert not relative_part.is_absolute() and ".." not in relative_part.parts
                with open(f"{CHUNKS}/{part}", "rb") as source:
                    while True:
                        block = source.read(8 * 1024 * 1024)
                        if not block:
                            break
                        digest.update(block)
                        output.write(block)
        assert digest.hexdigest() == item["sha256"], f"SHA-256 distinto: {relative}"
        assert os.path.getsize(target + ".reconstruyendo") == item["bytes"]
        os.replace(target + ".reconstruyendo", target)
        staged_manifest.append({k:v for k,v in item.items() if k != "chunks"})
        print("Original reconstruido y verificado:", relative)
    with open(f"{BASE}/raw/manifest.json", "w", encoding="utf-8") as file:
        json.dump(staged_manifest, file, ensure_ascii=False, indent=2)
    if "snapshot_311" in chunk_package:
        with open(f"{RAW_311}/snapshot.json", "w", encoding="utf-8") as file:
            json.dump(chunk_package["snapshot_311"], file, ensure_ascii=False, indent=2)
else:
    print("Sin fragmentos: se usarán los originales presentes o la ingesta HTTPS.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Ingesta mediante código y trazabilidad
# MAGIC 
# MAGIC Se ingieren los 12 Parquet completos de TLC. Cada descarga utiliza un archivo temporal y se sustituye al completarse. Los archivos presentes se verifican contra el manifiesto SHA-256 de la descarga original.
# MAGIC 
# MAGIC Para 311 se obtiene el **detalle de cada reporte**, sin agregaciones previas, limitado a solicitudes creadas en 2025 de tipo `Street Condition`. La ingesta HTTPS directa pagina por `unique_key` con orden explícito y comprueba el conteo de la API antes y después. Los campos seleccionados excluyen direcciones exactas.
# MAGIC 
# MAGIC **Ejecución en Free Edition:** el dominio de descarga de TLC estaba restringido, por lo que `descargar_fuentes.py` descargó los originales desde el equipo local y registró una instantánea 311 con fecha, filtro y conteo. Este notebook reutiliza esa instantánea y verifica sus archivos; para actualizarla se debe ejecutar nuevamente el descargador.
# MAGIC 
# MAGIC La transferencia acepta `ingesta_2025.zip`, la carpeta `raw` o la carpeta `ingesta_chunks`. La reconstrucción por fragmentos exige igualdad de tamaño y SHA-256 para cada original. La limpieza, transformación, integración, análisis y agregación Bronze, Silver y Gold se ejecutan en Databricks con PySpark y SQL.

# COMMAND ----------

http = requests.Session()
http.headers.update({"User-Agent": "Proyecto-academico-Taxi-311-2025/1.0"})
def get_ok(url, **kwargs):
    last = None
    for attempt in range(5):
        try:
            response = http.get(url, timeout=(30, 240), **kwargs)
            if response.status_code == 429 or response.status_code >= 500:
                response.close()
                time.sleep(min(2 ** (attempt + 1), 30))
                continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last = exc
            if attempt == 4:
                raise
            time.sleep(min(2 ** (attempt + 1), 30))
    raise RuntimeError(f"No se pudo descargar {url}: {last}")

def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

manifest = []
staged_taxi = {Path(item["archivo"]).name:item for item in staged_manifest if item["fuente"]=="TLC"}
for month in MONTHS:
    name = f"yellow_tripdata_2025-{month:02d}.parquet"
    url = f"https://d37ci6vzurychx.cloudfront.net/trip-data/{name}"
    target = f"{RAW_TAXI}/{name}"
    if not os.path.exists(target) or os.path.getsize(target) == 0:
        tmp = target + ".part"
        with get_ok(url, stream=True) as response, open(tmp, "wb") as file:
            for chunk in response.iter_content(8 * 1024 * 1024):
                if chunk:
                    file.write(chunk)
        os.replace(tmp, target)
    assert os.path.getsize(target) > 0, name
    with open(target, "rb") as file:
        assert file.read(4) == b"PAR1", f"Archivo no Parquet: {name}"
    checksum = sha256_file(target)
    if name in staged_taxi:
        assert checksum == staged_taxi[name]["sha256"], f"El archivo {name} difiere del original descargado."
    manifest.append({"fuente":"TLC", "url":url, "archivo":target,
                     "bytes":os.path.getsize(target), "sha256":checksum})
    print("TLC listo:", name, os.path.getsize(target))
assert len(manifest) == 12, "Se requieren los doce meses de 2025."

# COMMAND ----------

FIELDS_311 = "unique_key,created_date,closed_date,complaint_type,descriptor,borough,community_board,status,latitude,longitude"

# Si se cargó el paquete oficial, se ingiere su detalle 311 sin requerir salida HTTPS.
snapshot_path = f"{RAW_311}/snapshot.json"
if os.path.exists(snapshot_path) and list(Path(RAW_311).glob("page_*.jsonl")):
    with open(snapshot_path, encoding="utf-8") as file:
        snapshot = json.load(file)
    expected = int(snapshot["registros"])
    downloaded = 0
    staged_checks = {Path(item["archivo"]).name:item for item in staged_manifest if item["fuente"]=="311"}
    for path in sorted(Path(RAW_311).glob("page_*.jsonl")):
        with open(path, encoding="utf-8") as file:
            downloaded += sum(1 for line in file if line.strip())
        check = staged_checks.get(path.name)
        if check:
            assert sha256_file(path)==check["sha256"], "El detalle 311 no coincide con el manifiesto."
        manifest.append({"fuente":"311","url":"https://data.cityofnewyork.us/resource/erm2-nwe9.json",
                         "archivo":str(path),"bytes":path.stat().st_size,"sha256":sha256_file(path)})
    assert downloaded == expected and downloaded > 0
    print("Detalle 311 cargado desde paquete verificado:", downloaded)
    with open(f"{BASE}/auditoria/manifiesto_ingesta.json", "w", encoding="utf-8") as file:
        json.dump({"ejecucion_utc":RUN_AT,"registros_311":downloaded,"snapshot":snapshot,"archivos":manifest}, file, ensure_ascii=False, indent=2)
else:
    API_311 = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
    WHERE_311 = "created_date >= '2025-01-01T00:00:00' AND created_date < '2026-01-01T00:00:00' AND complaint_type = 'Street Condition'"
    FIELDS_311 = "unique_key,created_date,closed_date,complaint_type,descriptor,borough,community_board,status,latitude,longitude"
    def api_json(params):
        with get_ok(API_311, params=params) as response:
            result = response.json()
        if not isinstance(result, list):
            raise RuntimeError(f"Respuesta inesperada de Socrata: {str(result)[:300]}")
        return result
    
    expected = int(api_json({"$select":"count(*) AS total", "$where":WHERE_311})[0]["total"])
    assert expected > 0, "La API no devolvió quejas. Revisar fuente y filtros."
    # Se renuevan solamente archivos de página de la ingesta previa de este proyecto.
    for old in Path(RAW_311).glob("page_*.jsonl"):
        old.unlink()
    last_key, downloaded, page_number = "", 0, 0
    while True:
        where_page = WHERE_311 + (f" AND unique_key > '{last_key}'" if last_key else "")
        rows = api_json({"$select":FIELDS_311,"$where":where_page,"$order":"unique_key ASC","$limit":50000})
        if not rows:
            break
        page_number += 1
        target = f"{RAW_311}/page_{page_number:04d}.jsonl"
        with open(target + ".part", "w", encoding="utf-8") as file:
            for row in rows:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.replace(target + ".part", target)
        last_key = str(rows[-1]["unique_key"])
        assert re.fullmatch(r"[0-9]+", last_key), "Identificador de API inesperado."
        downloaded += len(rows)
        print(f"311: {downloaded:,} de {expected:,} registros")
    current_total = int(api_json({"$select":"count(*) AS total", "$where":WHERE_311})[0]["total"])
    assert downloaded == expected == current_total, "La fuente cambió o la descarga está incompleta. Volver a ejecutar esta celda."
    for path in sorted(Path(RAW_311).glob("page_*.jsonl")):
        manifest.append({"fuente":"311", "url":API_311, "archivo":str(path), "bytes":path.stat().st_size,
                         "sha256":sha256_file(path), "filtro":WHERE_311})
    with open(f"{BASE}/auditoria/manifiesto_ingesta.json", "w", encoding="utf-8") as file:
        json.dump({"ejecucion_utc":RUN_AT,"registros_311":downloaded,"archivos":manifest}, file, ensure_ascii=False, indent=2)
    print("Ingesta 311 completa:", downloaded)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Almacenamiento Bronze y armonización de tipos
# MAGIC Los Parquet mensuales pueden cambiar tipos numéricos. Se lee cada archivo por separado y se convierte a un esquema común antes de unir, evitando errores de lectura entre enteros y decimales. Se conservan los campos de negocio presentes y el archivo de origen. Los registros 311 se leen con un esquema explícito.
# MAGIC 
# MAGIC Bronze mantiene los datos descargados sin aplicar exclusiones analíticas. Las tablas Delta admiten consultas SQL, sustitución reproducible y trazabilidad con `DESCRIBE HISTORY`.

# COMMAND ----------

TAXI_TYPES = {
 "VendorID":"int", "tpep_pickup_datetime":"timestamp", "tpep_dropoff_datetime":"timestamp",
 "passenger_count":"double", "trip_distance":"double", "RatecodeID":"double", "store_and_fwd_flag":"string",
 "PULocationID":"int", "DOLocationID":"int", "payment_type":"int", "fare_amount":"double", "extra":"double",
 "mta_tax":"double", "tip_amount":"double", "tolls_amount":"double", "improvement_surcharge":"double",
 "total_amount":"double", "congestion_surcharge":"double", "Airport_fee":"double", "cbd_congestion_fee":"double"
}
taxi_parts = []
for month in MONTHS:
    path = f"{RAW_TAXI}/yellow_tripdata_2025-{month:02d}.parquet"
    part = spark.read.parquet(path)
    by_lower = {name.lower():name for name in part.columns}
    expressions = []
    for name, datatype in TAXI_TYPES.items():
        actual = by_lower.get(name.lower())
        expressions.append((F.expr(f"try_cast(`{actual}` AS {datatype})") if actual else F.lit(None).cast(datatype)).alias(name))
    taxi_parts.append(part.select(*expressions).withColumn("_source_file", F.lit(path)))
taxi_bronze = taxi_parts[0]
for part in taxi_parts[1:]:
    taxi_bronze = taxi_bronze.unionByName(part)

def save_delta(frame, name):
    frame.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{NS}.`{name}`")

save_delta(taxi_bronze, "bronze_taxi")
fields_311 = FIELDS_311.split(",")
schema_311 = T.StructType([T.StructField(name, T.StringType(), True) for name in fields_311])
raw_311 = spark.read.schema(schema_311).json(f"{RAW_311}/page_*.jsonl")
save_delta(raw_311, "bronze_311")
taxi_bronze = spark.table(f"{NS}.bronze_taxi")
requests_bronze = spark.table(f"{NS}.bronze_311")
assert requests_bronze.count() == downloaded, "Pérdida de registros al leer 311."
display(taxi_bronze.groupBy("_source_file").count().orderBy("_source_file"))
taxi_bronze.printSchema()
requests_bronze.printSchema()

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Exploración y diagnóstico de calidad
# MAGIC Se revisan dimensiones, tipos, límites temporales, nulos, duplicados e inconsistencias. TLC no ofrece un identificador único de viaje: coincidencias exactas en todos los campos disponibles son **posibles duplicados**, no una prueba de que el viaje esté repetido. Se cuantifican y se mantienen para no subestimar la actividad sin evidencia. En 311, `unique_key` sí identifica una solicitud y permite deduplicar.

# COMMAND ----------

display(taxi_bronze.agg(
    F.count("*").alias("filas"), F.min("tpep_pickup_datetime").alias("primer_inicio"),
    F.max("tpep_pickup_datetime").alias("ultimo_inicio"),
    *[F.sum(F.col(c).isNull().cast("long")).alias(f"nulos_{c}") for c in ["tpep_pickup_datetime","tpep_dropoff_datetime","trip_distance","passenger_count","total_amount"]]
))
display(requests_bronze.agg(
    F.count("*").alias("filas"), F.countDistinct("unique_key").alias("identificadores_distintos"),
    *[F.sum(F.col(c).isNull().cast("long")).alias(f"nulos_{c}") for c in ["unique_key","created_date","borough","descriptor"]]
))
display(requests_bronze.groupBy("borough").count().orderBy(F.desc("count")))
# Coincidencias sobre todos los campos de negocio disponibles, sin incluir archivo de origen.
business_cols = list(TAXI_TYPES)
possible_duplicates = (taxi_bronze.select(F.sha2(F.to_json(F.struct(*[F.col(c) for c in business_cols])),256).alias("hash_fila"))
    .groupBy("hash_fila").count().where(F.col("count") > 1))
display(possible_duplicates.agg(
    F.count("*").alias("grupos_coincidentes"),
    F.coalesce(F.sum(F.col("count")-1),F.lit(0)).alias("filas_adicionales_coincidentes")
))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Reglas de limpieza y valores atípicos
# MAGIC | Regla | Decisión y justificación |
# MAGIC |---|---|
# MAGIC | Inicio del taxi o creación 311 | Fecha válida dentro de `[2025-01-01, 2026-01-01)` para medir actividad de 2025. |
# MAGIC | Taxi sin fin, fin anterior al inicio o duración mayor de 24 h | Conservar en Silver con bandera de inconsistencia. El conteo mensual depende de un inicio válido, no de la duración. |
# MAGIC | Distancia ≤ 0 o > 200 millas, importe negativo o > 1,000 USD, pasajeros fuera de 1–6 | Marcar para revisión. Son umbrales exploratorios, no normas oficiales. No excluir de los conteos de demanda. |
# MAGIC | Atípicos por IQR | Calcular Q1 y Q3 sobre valores positivos de distancia y duración. Marcar fuera de Q1−1.5×IQR a Q3+1.5×IQR. No eliminarlos automáticamente. |
# MAGIC | Coincidencias exactas TLC | Reportar y conservar por falta de identificador de viaje. |
# MAGIC | `unique_key` 311 nulo o vacío | Separar en tabla de rechazados. |
# MAGIC | `unique_key` 311 repetido | Conservar una versión de manera determinista y reportar la diferencia de conteos. |
# MAGIC | `borough` 311 | Normalizar mayúsculas y espacios. Conservar cinco boroughs y clasificar otros valores como `SIN DISTRITO`. |
# MAGIC | Cierre anterior a creación | Marcar inconsistencia. No excluir una queja válida por un error en su cierre. |
# MAGIC 
# MAGIC No se imputan quejas ni viajes individuales. La cuadrícula de 12 meses permite representar ceros solo después de comprobar la cobertura de las fuentes.

# COMMAND ----------

taxi_flagged = (taxi_bronze
    .withColumn("_fecha_valida", F.col("tpep_pickup_datetime").isNotNull() & (F.col("tpep_pickup_datetime") >= F.lit(START).cast("timestamp")) & (F.col("tpep_pickup_datetime") < F.lit(END).cast("timestamp")))
    .withColumn("duracion_min", (F.unix_timestamp("tpep_dropoff_datetime")-F.unix_timestamp("tpep_pickup_datetime"))/60.0)
    .withColumn("flag_duracion", F.col("duracion_min").isNull() | (F.col("duracion_min") <= 0) | (F.col("duracion_min") > 1440))
    .withColumn("flag_distancia", F.col("trip_distance").isNull() | (F.col("trip_distance") <= 0) | (F.col("trip_distance") > 200))
    .withColumn("flag_importe", F.col("total_amount").isNull() | (F.col("total_amount") < 0) | (F.col("total_amount") > 1000))
    .withColumn("flag_pasajeros", F.col("passenger_count").isNull() | (~F.col("passenger_count").between(1,6)))
    .withColumn("mes", F.trunc(F.to_date("tpep_pickup_datetime"), "month")))
save_delta(taxi_flagged.where("NOT _fecha_valida"), "rechazados_taxi")
taxi_silver = taxi_flagged.where("_fecha_valida")
# IQR distribuido con aproximación documentada de 1%.
iqr_limits = {}
for column in ["trip_distance", "duracion_min"]:
    q1, q3 = taxi_silver.where(F.col(column)>0).approxQuantile(column, [0.25,0.75],0.01)
    lower, upper = q1-1.5*(q3-q1), q3+1.5*(q3-q1)
    iqr_limits[column] = {"q1":q1,"q3":q3,"limite_inferior":lower,"limite_superior":upper}
    taxi_silver = taxi_silver.withColumn(f"flag_iqr_{column}", F.col(column).isNotNull() & ((F.col(column)<lower)|(F.col(column)>upper)))
save_delta(taxi_silver, "silver_taxi")
print("Límites IQR:", json.dumps(iqr_limits, ensure_ascii=False))

BOROUGHS = ["BRONX","BROOKLYN","MANHATTAN","QUEENS","STATEN ISLAND"]
request_typed = (requests_bronze
    .withColumn("unique_key", F.trim("unique_key"))
    .withColumn("fecha_creacion", F.expr("try_cast(created_date AS timestamp)"))
    .withColumn("fecha_cierre", F.expr("try_cast(closed_date AS timestamp)"))
    .withColumn("borough_normalizado", F.upper(F.trim("borough")))
    .withColumn("distrito", F.when(F.col("borough_normalizado").isin(BOROUGHS),F.col("borough_normalizado")).otherwise(F.lit("SIN DISTRITO")))
    .withColumn("_fila_valida", F.col("unique_key").isNotNull() & (F.length("unique_key")>0) & F.col("fecha_creacion").isNotNull() & (F.col("fecha_creacion")>=F.lit(START).cast("timestamp")) & (F.col("fecha_creacion")<F.lit(END).cast("timestamp")) & (F.col("complaint_type")=="Street Condition"))
    .withColumn("mes", F.trunc(F.to_date("fecha_creacion"), "month"))
    .withColumn("flag_cierre", F.col("fecha_cierre").isNotNull() & (F.col("fecha_cierre")<F.col("fecha_creacion"))))
save_delta(request_typed.where(~F.coalesce(F.col("_fila_valida"),F.lit(False))), "rechazados_311")
# Desempate reproducible con fecha de cierre y hash del registro completo.
request_valid = request_typed.where("_fila_valida").withColumn("_hash",F.sha2(F.to_json(F.struct(*[F.col(c) for c in fields_311])),256))
w = Window.partitionBy("unique_key").orderBy(F.col("fecha_cierre").desc_nulls_last(), F.col("_hash").asc())
request_silver = request_valid.withColumn("_rn",F.row_number().over(w)).where("_rn=1").drop("_rn","_hash")
save_delta(request_silver, "silver_311")
taxi_silver = spark.table(f"{NS}.silver_taxi")
request_silver = spark.table(f"{NS}.silver_311")
display(taxi_silver.agg(*[F.sum(F.col(c).cast("long")).alias(c) for c in ["flag_duracion","flag_distancia","flag_importe","flag_pasajeros","flag_iqr_trip_distance","flag_iqr_duracion_min"]]))
display(request_silver.agg(F.count("*").alias("quejas_validas"),F.sum(F.col("flag_cierre").cast("long")).alias("cierres_inconsistentes")))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Procesamiento e integración con PySpark
# MAGIC Cada fuente se agrega primero a nivel mensual. Después se integran con un calendario de los 12 meses. Se calculan variaciones contra el mes anterior e indicadores por día para distinguir meses de distinta duración.
# MAGIC 
# MAGIC La ventana ordenada que calcula la variación mensual opera sobre los 12 meses ya agregados. El aviso de Spark sobre una sola partición se refiere a esas 12 filas.
# MAGIC
# MAGIC El distrito corresponde al `borough` informado por la solicitud 311. `SIN DISTRITO` conserva registros que no se pueden asignar a los cinco boroughs y permite reconciliar el total.

# COMMAND ----------

months = spark.sql("SELECT explode(sequence(DATE '2025-01-01', DATE '2025-12-01', INTERVAL 1 MONTH)) AS mes")
monthly_taxi = taxi_silver.groupBy("mes").agg(F.count("*").alias("viajes"))
monthly_requests = request_silver.groupBy("mes").agg(F.count("*").alias("quejas"))
monthly = (months.join(monthly_taxi,"mes","left").join(monthly_requests,"mes","left")
    .fillna({"viajes":0,"quejas":0})
    .withColumn("dias_mes",F.dayofmonth(F.last_day("mes")))
    .withColumn("viajes_dia",F.col("viajes")/F.col("dias_mes"))
    .withColumn("quejas_dia",F.col("quejas")/F.col("dias_mes")))
wm = Window.orderBy("mes")
for metric in ["viajes","quejas"]:
    previous = F.lag(metric).over(wm)
    monthly = monthly.withColumn(f"variacion_{metric}_pct",F.when(previous>0,(F.col(metric)/previous-1)*100))
save_delta(monthly, "gold_mensual_base")
# Cuadrícula completa: 12 meses por 6 categorías. Si una categoría no recibe reportes, su conteo es cero.
districts = spark.createDataFrame([(b,) for b in BOROUGHS+["SIN DISTRITO"]], "distrito string")
district_monthly = (months.crossJoin(districts)
    .join(request_silver.groupBy("mes","distrito").agg(F.count("*").alias("quejas")),["mes","distrito"],"left")
    .fillna({"quejas":0}))
save_delta(district_monthly, "gold_distrito_mensual")
display(monthly.orderBy("mes"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Análisis SQL e índices comparables
# MAGIC **Índice = (conteo del mes / conteo de enero de 2025) × 100.** Un valor de 115 significa 15% más registros que en enero para esa misma serie. No compara directamente el número de quejas con el número de viajes.
# MAGIC 
# MAGIC La base de enero permanece fija aunque en Tableau se filtre otro intervalo de meses. El siguiente SQL calcula los índices y la participación anual de cada distrito. Las variaciones de enero se dejan nulas porque este proyecto no incorpora diciembre de 2024.

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE {NS}.gold_mensual USING DELTA AS
WITH base AS (
 SELECT viajes AS viajes_enero, quejas AS quejas_enero
 FROM {NS}.gold_mensual_base WHERE mes = DATE '2025-01-01'
)
SELECT m.*,
       100.0 * m.viajes / NULLIF(b.viajes_enero,0) AS indice_viajes,
       100.0 * m.quejas / NULLIF(b.quejas_enero,0) AS indice_quejas
FROM {NS}.gold_mensual_base m CROSS JOIN base b
""")
spark.sql(f"""
CREATE OR REPLACE TABLE {NS}.gold_distrito_anual USING DELTA AS
SELECT distrito, SUM(quejas) AS quejas,
       100.0 * SUM(quejas) / SUM(SUM(quejas)) OVER () AS participacion_pct
FROM {NS}.gold_distrito_mensual GROUP BY distrito
""")
display(spark.sql(f"SELECT * FROM {NS}.gold_mensual ORDER BY mes"))
display(spark.sql(f"SELECT * FROM {NS}.gold_distrito_anual ORDER BY quejas DESC"))
display(spark.sql(f"""
 SELECT 'viajes' AS serie, mes, viajes AS total FROM {NS}.gold_mensual
 WHERE viajes=(SELECT MAX(viajes) FROM {NS}.gold_mensual)
 UNION ALL
 SELECT 'quejas' AS serie, mes, quejas AS total FROM {NS}.gold_mensual
 WHERE quejas=(SELECT MAX(quejas) FROM {NS}.gold_mensual)
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Pruebas de integridad y cobertura
# MAGIC Estas comprobaciones evitan entregar series incompletas, conteos multiplicados o índices con una base incorrecta. Se exige que los doce archivos TLC estén presentes, que cada mes tenga actividad, que los totales mensuales reconcilien con Silver y que el total por distrito coincida con las quejas mensuales. Una prueba fallida detiene la exportación.

# COMMAND ----------

monthly = spark.table(f"{NS}.gold_mensual")
district_monthly = spark.table(f"{NS}.gold_distrito_mensual")
assert monthly.count() == 12 and monthly.select("mes").distinct().count() == 12
assert monthly.where((F.col("viajes")<=0)|(F.col("quejas")<=0)).count() == 0, "Falta cobertura mensual."
totals = monthly.agg(F.sum("viajes").alias("viajes"),F.sum("quejas").alias("quejas")).first()
assert totals["viajes"] == taxi_silver.count()
assert totals["quejas"] == request_silver.count()
assert district_monthly.count() == 72
assert district_monthly.agg(F.sum("quejas")).first()[0] == totals["quejas"]
assert request_silver.count() == request_silver.select("unique_key").distinct().count()
jan = monthly.where("mes = DATE '2025-01-01'").first()
assert abs(float(jan["indice_viajes"])-100)<1e-8 and abs(float(jan["indice_quejas"])-100)<1e-8
assert monthly.where("indice_viajes IS NULL OR indice_quejas IS NULL").count() == 0
print("OK: cobertura anual, unicidad, reconciliaciones e índices.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 9. Preparación y exportación para Tableau
# MAGIC Se exportan únicamente agregados calculados en Databricks. El archivo `dashboard_tableau.csv` usa formato largo y alimenta las cuatro hojas con una sola conexión. Cada hoja filtra su valor de `visualizacion`, para evitar sumar métricas de distinta naturaleza. `valor` representa viajes, quejas o índice, según `unidad`.
# MAGIC 
# MAGIC - Viajes mensuales: filtro `viajes_mensuales`, línea por mes.
# MAGIC - Quejas mensuales: filtro `quejas_mensuales`, línea por mes.
# MAGIC - Comparación de índices: filtro `indices`, línea por mes y color por serie.
# MAGIC - Distribución de quejas: filtro `quejas_distrito`, barras por distrito y suma del periodo seleccionado.
# MAGIC 
# MAGIC El filtro de mes aplica a las cuatro hojas. El filtro de distrito aplica solo a la cuarta hoja: la serie de taxis y los índices se refieren al total de la ciudad. Los títulos y unidades deben dejar esto visible.

# COMMAND ----------

def view_rows(frame, visualization, series, value_column, unit, district_column=None):
    return frame.select("mes",F.lit(visualization).alias("visualizacion"),F.lit(series).alias("serie"),
        (F.col(district_column) if district_column else F.lit("TODA LA CIUDAD")).alias("distrito"),
        F.col(value_column).cast("double").alias("valor"),F.lit(unit).alias("unidad"))
dashboard = view_rows(monthly,"viajes_mensuales","Viajes de taxi","viajes","viajes")
for frame in [
 view_rows(monthly,"quejas_mensuales","Quejas Street Condition","quejas","quejas"),
 view_rows(monthly,"indices","Viajes de taxi","indice_viajes","enero 2025 = 100"),
 view_rows(monthly,"indices","Quejas Street Condition","indice_quejas","enero 2025 = 100"),
 view_rows(district_monthly,"quejas_distrito","Quejas Street Condition","quejas","quejas","distrito")]:
    dashboard = dashboard.unionByName(frame)
save_delta(dashboard,"gold_dashboard_tableau")
assert dashboard.count() == 120
# Solo se llevan al driver las tablas agregadas: 12 a 120 filas, nunca los viajes individuales.
exports = {"dashboard_tableau.csv":dashboard.orderBy("visualizacion","mes","serie","distrito"),
           "resumen_mensual.csv":monthly.orderBy("mes"),
           "quejas_distrito_mensual.csv":district_monthly.orderBy("mes","distrito"),
           "quejas_distrito_anual.csv":spark.table(f"{NS}.gold_distrito_anual").orderBy(F.desc("quejas"))}
for name, frame in exports.items():
    frame.toPandas().to_csv(f"{EXPORT}/{name}",index=False,encoding="utf-8",date_format="%Y-%m-%d")
    print("Exportado:",f"{EXPORT}/{name}")
print("Descargar los CSV desde Catalog > esquema del proyecto > Volumes > archivos > export > tableau.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 10. Resultados y conclusiones a partir de la ejecución
# MAGIC La siguiente celda redacta hallazgos con resultados reales de las tablas Gold. Los máximos empatados se conservan. La correlación de los doce meses es exploratoria: el tamaño de muestra es pequeño, las series tienen estacionalidad y no se controla por población, clima, obras o intensidad de uso vial.

# COMMAND ----------

monthly_pd = monthly.orderBy("mes").toPandas()
district_pd = spark.table(f"{NS}.gold_distrito_anual").orderBy(F.desc("quejas")).toPandas()
SPANISH_MONTHS = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"]
def names_of_max(column):
    top = monthly_pd.loc[monthly_pd[column]==monthly_pd[column].max(),"mes"]
    return ", ".join(SPANISH_MONTHS[value.month-1] for value in top)
known = district_pd.loc[district_pd["distrito"]!="SIN DISTRITO"]
max_district = int(known["quejas"].max())
leaders = known.loc[known["quejas"]==max_district,"distrito"].tolist()
correlation = float(monthly_pd["viajes"].corr(monthly_pd["quejas"]))
findings = {
 "integrantes":["Jorge Zuñiga","Santiago Martinez"], "periodo":"2025-01-01 a 2025-12-31",
 "ejecucion_utc":RUN_AT,"viajes_anuales":int(totals["viajes"]),"quejas_anuales":int(totals["quejas"]),
 "meses_mayor_viajes":names_of_max("viajes"),"meses_mayor_quejas":names_of_max("quejas"),
 "distritos_mayor_quejas":leaders,"quejas_distrito_lider":max_district,
 "correlacion_mensual_descriptiva":correlation,"n_meses":12,"limites_iqr":iqr_limits,
 "nota":"Comparación descriptiva. Las quejas no miden directamente todas las fallas de las calles. No se infiere causalidad."
}
with open(f"{EXPORT}/hallazgos.json","w",encoding="utf-8") as file:
    json.dump(findings,file,ensure_ascii=False,indent=2,allow_nan=False)
text = f"""## Hallazgos de 2025
- Se contabilizaron **{int(totals['viajes']):,} viajes** con inicio válido en 2025 y **{int(totals['quejas']):,} solicitudes Street Condition** válidas y únicas.
- El mayor volumen de taxis ocurrió en **{names_of_max('viajes')}**.
- El mayor número de quejas ocurrió en **{names_of_max('quejas')}**.
- Entre los cinco boroughs, **{', '.join(leaders)}** tuvo el mayor conteo de quejas, con **{max_district:,}**.
- La correlación entre los doce conteos mensuales fue **{correlation:.3f}**. Describe covariación mensual y no permite atribuir cambios de viajes a las quejas.

### Conclusión
Las cuatro vistas permiten reconocer picos y diferencias de trayectoria respecto a enero. La comparación por distrito muestra cantidades de reportes, sin ajustar por población, extensión vial o propensión a reportar. Los indicadores diarios ayudan a interpretar meses de distinta duración. Para explicar mecanismos se requerirían variables adicionales y un diseño de análisis específico.
"""
with open(f"{EXPORT}/conclusiones.md","w",encoding="utf-8") as file:
    file.write(text)
displayHTML("<div style='white-space:pre-wrap;font:16px sans-serif'>" + __import__('html').escape(text) + "</div>")
print(json.dumps(findings,ensure_ascii=False,indent=2))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 11. Evidencia de ejecución y reproducción
# MAGIC 1. Ejecutar todas las celdas en orden en Databricks con Unity Catalog y acceso HTTPS a las fuentes.
# MAGIC 2. Conservar este notebook con resultados, los manifiestos y las tablas Delta.
# MAGIC 3. Abrir el dashboard en Tableau con el CSV exportado en esta misma ejecución.
# MAGIC 4. Contrastar los totales del dashboard con `gold_mensual`.
# MAGIC 5. Guardar el notebook ejecutado, el libro Tableau y la presentación en la carpeta exclusiva del proyecto en GitHub. No subir los Parquet completos.
# MAGIC 
# MAGIC Todos los integrantes deben poder explicar la ingesta, las reglas de limpieza, la integración mensual y la base de los índices.
