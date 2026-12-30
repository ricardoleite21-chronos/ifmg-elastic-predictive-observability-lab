# Databricks notebook source
# MAGIC %md
# MAGIC ## Configuração do laboratório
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
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {ns}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {ns}.`entrada`")
print("Faça upload dos arquivos databricks/input/ no volume:",volume)
