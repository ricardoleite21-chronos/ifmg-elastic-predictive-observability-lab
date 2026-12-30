# Databricks notebook source
# MAGIC %md
# MAGIC ## Publicação: validação de entrega e reconciliação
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
f=spark.table(f"{ns}.gold_funnel").filter("scope='Todos os produtos'").orderBy("stage_order").collect()
assert len(f)==6 and all(f[i].chains>=f[i+1].chains for i in range(5))
assert sum(r.loss for r in f)==f[0].chains-f[-1].chains
silver=spark.table(f"{ns}.silver_runs");raw=spark.table(f"{ns}.bronze_runs")
assert silver.count()==silver.select("run_id").distinct().count()
assert raw.count()>=silver.count()
assert spark.table(f"{ns}.gold_chains").filter("stage_count<>4").count()==0
assert spark.table(f"{ns}.gold_tickets").count()==spark.table(f"{ns}.gold_alarms").count()
# A reconciliação dos dois funis também compara com os snapshots Python carregados no volume.
expected=spark.read.json(f"{volume}/funnel.jsonl").select("scope","stage_order","chains")
actual=spark.table(f"{ns}.gold_funnel").select("scope","stage_order","chains")
assert expected.exceptAll(actual).count()==0 and actual.exceptAll(expected).count()==0
display(spark.table(f"{ns}.gold_funnel").filter("scope='Todos os produtos'").orderBy("stage_order"))
print("Validação concluída: configure/atualize o dashboard somente após esta tarefa.")
