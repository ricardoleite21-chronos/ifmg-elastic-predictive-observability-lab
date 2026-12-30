WITH stages AS (
  SELECT date, chain_id, domain, MIN(criticality) AS criticality,
         MAX(CASE WHEN stage=1 THEN delivery_valid ELSE 0 END) AS b,
         MAX(CASE WHEN stage=2 THEN delivery_valid ELSE 0 END) AS s,
         MAX(CASE WHEN stage=3 THEN delivery_valid ELSE 0 END) AS g,
         MAX(CASE WHEN stage=4 THEN delivery_valid ELSE 0 END) AS d,
         MAX(sla_miss) AS any_miss,
         COUNT(*) AS stage_count
  FROM silver_runs GROUP BY date,chain_id,domain
)
SELECT date,chain_id,domain,criticality,
       b AS bronze_valid, b*s AS silver_valid, b*s*g AS gold_valid,
       b*s*g*d AS dashboard_valid,
       b*s*g*d*(1-any_miss) AS sla_valid,
       CASE WHEN b=0 THEN 'Bronze' WHEN s=0 THEN 'Silver' WHEN g=0 THEN 'Gold'
            WHEN d=0 THEN 'Dashboard Databricks' ELSE 'Nenhuma' END AS first_blocker,
       CASE WHEN (b=0 AND (s+g+d)>0) OR (s=0 AND (g+d)>0) OR (g=0 AND d=1)
            THEN 1 ELSE 0 END AS downstream_independent_success,
       stage_count
FROM stages
