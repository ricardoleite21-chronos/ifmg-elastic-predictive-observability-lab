WITH cohorts AS (
  SELECT 'Todos os produtos' AS scope, COUNT(*) AS n, SUM(bronze_valid) AS b, SUM(silver_valid) AS s,
         SUM(gold_valid) AS g, SUM(dashboard_valid) AS d, SUM(sla_valid) AS sla FROM gold_chains
  UNION ALL
  SELECT domain AS scope, COUNT(*) AS n, SUM(bronze_valid) AS b, SUM(silver_valid) AS s,
         SUM(gold_valid) AS g, SUM(dashboard_valid) AS d, SUM(sla_valid) AS sla FROM gold_chains GROUP BY domain
), stages AS (
  SELECT scope,n,1 AS stage_order,'01 Cadeias programadas' AS stage_label,n AS chains FROM cohorts
  UNION ALL SELECT scope,n,2,'02 Bronze validada',b FROM cohorts
  UNION ALL SELECT scope,n,3,'03 Silver validada',s FROM cohorts
  UNION ALL SELECT scope,n,4,'04 Gold validada',g FROM cohorts
  UNION ALL SELECT scope,n,5,'05 Dashboard disponível',d FROM cohorts
  UNION ALL SELECT scope,n,6,'06 Dentro do SLA',sla FROM cohorts
), previous AS (
  SELECT *, LAG(chains,1) OVER (PARTITION BY scope ORDER BY stage_order) AS prev FROM stages
)
SELECT scope,stage_order,stage_label,chains,COALESCE(prev,chains)-chains AS loss,
       ROUND(100.0*chains/n,2) AS conversion_pct,
       CASE WHEN COALESCE(prev,chains)=0 THEN 0 ELSE ROUND(100.0*chains/COALESCE(prev,chains),2) END AS step_pct
FROM previous
