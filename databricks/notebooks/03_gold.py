# Databricks notebook source
# MAGIC %md
# MAGIC ## Gold: confiabilidade e funis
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
import re
queries={'gold_chains': "WITH stages AS (\n  SELECT date, chain_id, domain, MIN(criticality) AS criticality,\n         MAX(CASE WHEN stage=1 THEN delivery_valid ELSE 0 END) AS b,\n         MAX(CASE WHEN stage=2 THEN delivery_valid ELSE 0 END) AS s,\n         MAX(CASE WHEN stage=3 THEN delivery_valid ELSE 0 END) AS g,\n         MAX(CASE WHEN stage=4 THEN delivery_valid ELSE 0 END) AS d,\n         MAX(sla_miss) AS any_miss,\n         COUNT(*) AS stage_count\n  FROM silver_runs GROUP BY date,chain_id,domain\n)\nSELECT date,chain_id,domain,criticality,\n       b AS bronze_valid, b*s AS silver_valid, b*s*g AS gold_valid,\n       b*s*g*d AS dashboard_valid,\n       b*s*g*d*(1-any_miss) AS sla_valid,\n       CASE WHEN b=0 THEN 'Bronze' WHEN s=0 THEN 'Silver' WHEN g=0 THEN 'Gold'\n            WHEN d=0 THEN 'Dashboard Databricks' ELSE 'Nenhuma' END AS first_blocker,\n       CASE WHEN (b=0 AND (s+g+d)>0) OR (s=0 AND (g+d)>0) OR (g=0 AND d=1)\n            THEN 1 ELSE 0 END AS downstream_independent_success,\n       stage_count\nFROM stages", 'gold_daily': "SELECT date, COUNT(*) AS runs, SUM(success_flag) AS successes, SUM(initial_fail) AS initial_failures,\n       SUM(failure_flag) AS final_failures, SUM(sla_miss) AS sla_misses, SUM(retry_recovered) AS recovered,\n       SUM(CASE WHEN delivery_valid=1 AND sla_miss=0 THEN 1 ELSE 0 END) AS on_time,\n       1.0*SUM(success_flag)/COUNT(*) AS success_rate,\n       1.0*SUM(CASE WHEN delivery_valid=1 AND sla_miss=0 THEN 1 ELSE 0 END)/COUNT(*) AS sla_attainment\nFROM silver_runs WHERE final_status IN ('SUCCESS','FAILED')\nGROUP BY date", 'gold_funnel': "WITH cohorts AS (\n  SELECT 'Todos os produtos' AS scope, COUNT(*) AS n, SUM(bronze_valid) AS b, SUM(silver_valid) AS s,\n         SUM(gold_valid) AS g, SUM(dashboard_valid) AS d, SUM(sla_valid) AS sla FROM gold_chains\n  UNION ALL\n  SELECT domain AS scope, COUNT(*) AS n, SUM(bronze_valid) AS b, SUM(silver_valid) AS s,\n         SUM(gold_valid) AS g, SUM(dashboard_valid) AS d, SUM(sla_valid) AS sla FROM gold_chains GROUP BY domain\n), stages AS (\n  SELECT scope,n,1 AS stage_order,'01 Cadeias programadas' AS stage_label,n AS chains FROM cohorts\n  UNION ALL SELECT scope,n,2,'02 Bronze validada',b FROM cohorts\n  UNION ALL SELECT scope,n,3,'03 Silver validada',s FROM cohorts\n  UNION ALL SELECT scope,n,4,'04 Gold validada',g FROM cohorts\n  UNION ALL SELECT scope,n,5,'05 Dashboard disponível',d FROM cohorts\n  UNION ALL SELECT scope,n,6,'06 Dentro do SLA',sla FROM cohorts\n), previous AS (\n  SELECT *, LAG(chains,1) OVER (PARTITION BY scope ORDER BY stage_order) AS prev FROM stages\n)\nSELECT scope,stage_order,stage_label,chains,COALESCE(prev,chains)-chains AS loss,\n       ROUND(100.0*chains/n,2) AS conversion_pct,\n       CASE WHEN COALESCE(prev,chains)=0 THEN 0 ELSE ROUND(100.0*chains/COALESCE(prev,chains),2) END AS step_pct\nFROM previous", 'gold_products': 'SELECT domain AS produto, COUNT(*) AS cadeias,\n       SUM(gold_valid) AS gold_validadas, SUM(dashboard_valid) AS dashboards,\n       SUM(sla_valid) AS no_prazo, 1.0*SUM(sla_valid)/COUNT(*) AS taxa_sla\nFROM gold_chains GROUP BY domain', 'gold_weekly': "WITH ordered AS (\n  SELECT *, DENSE_RANK() OVER (ORDER BY date DESC) AS day_rank FROM gold_daily\n), periods AS (\n  SELECT CASE WHEN day_rank<=7 THEN 'Atual 7d' ELSE 'Anterior 7d' END AS periodo,\n         runs,successes,sla_misses,final_failures\n  FROM ordered WHERE day_rank<=14\n)\nSELECT periodo,SUM(runs) AS execucoes,SUM(successes) AS sucessos,SUM(final_failures) AS falhas,\n       SUM(sla_misses) AS violacoes,1.0*SUM(successes)/SUM(runs) AS taxa_sucesso\nFROM periods GROUP BY periodo"}
# Qualificação exclusiva de fontes do laboratório.
for name,query in queries.items():
    query=re.sub(r"(?i)\b(FROM|JOIN)\s+(silver_runs|gold_chains|gold_daily)\b",lambda m: m.group(1)+" "+ns+".`"+m.group(2)+"`",query)
    df=spark.sql(query)
    if name=="gold_chains":
        assert df.filter("stage_count <> 4").count()==0
    df.write.format("delta").mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{ns}.`{name}`")
# Artefatos de ML, alarmística e ITSM são calculados pelo laboratório Python e transferidos via Volume.
# Não há consulta a sistemas corporativos, endpoints ou cluster Elastic.
for filename in ["forecast","metrics","confusion","thresholds","profiles","cluster-metrics","quality","alarms","tickets","events","alert-funnel","catalog"]:
    df=spark.read.json(f"{volume}/{filename}.jsonl")
    df.write.format("delta").mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{ns}.`gold_{filename.replace('-','_')}`")
print("Gold materializada")
