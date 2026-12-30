# Databricks notebook source
# MAGIC %md
# MAGIC ## Bronze: ingestão da telemetria bruta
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
raw=spark.read.option("multiLine","false").json(f"{volume}/raw.jsonl")
assert {"run_id","date","stage","system","final_status","delivery_valid"}.issubset(raw.columns)
assert raw.count()>0
raw.write.format("delta").mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{ns}.bronze_runs")
print("Bronze:",raw.count())
