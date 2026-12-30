# Databricks notebook source
# MAGIC %md
# MAGIC ## Silver: quarentena e tratamento
# MAGIC Dados sintéticos. Execute exclusivamente em sandbox.

# COMMAND ----------
import re
dbutils.widgets.text("catalogo", "workspace")
dbutils.widgets.text("schema", "ifmg_reliability_lab")
dbutils.widgets.text("confirmar_sandbox", "NAO")
catalogo=dbutils.widgets.get("catalogo")
schema=dbutils.widgets.get("schema")
assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",catalogo)
assert schema=="ifmg_reliability_lab", "Use somente o schema exclusivo do laboratório"
assert dbutils.widgets.get("confirmar_sandbox")=="SIM", "Confirme sandbox antes de escrever"
ns=f"`{catalogo}`.`{schema}`"
volume=f"/Volumes/{catalogo}/{schema}/entrada"

# COMMAND ----------
from pyspark.sql import functions as F
raw=spark.table(f"{ns}.bronze_runs")
quarentena=raw.filter(F.col("run_id").isNull())
quarentena.write.format("delta").mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{ns}.silver_quarentena")
validos=raw.filter(F.col("run_id").isNotNull())
# Duplicatas divergentes não são resolvidas arbitrariamente.
assert validos.dropDuplicates().groupBy("run_id").count().filter("count>1").count()==0
silver=validos.dropDuplicates(["run_id"])
silver=silver.withColumn("queue_min",F.when(F.col("queue_min")>=0,F.col("queue_min")).otherwise(F.lit(None).cast("double")))
silver=silver.withColumn("cpu_pressure_pct",F.when(F.col("cpu_pressure_pct").between(0,100),F.col("cpu_pressure_pct")).otherwise(F.lit(None).cast("double")))
assert silver.count()==silver.select("run_id").distinct().count()
silver.write.format("delta").mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{ns}.silver_runs")
print("Silver:",silver.count(),"Quarentena:",quarentena.count())
