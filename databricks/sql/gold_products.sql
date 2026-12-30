SELECT domain AS produto, COUNT(*) AS cadeias,
       SUM(gold_valid) AS gold_validadas, SUM(dashboard_valid) AS dashboards,
       SUM(sla_valid) AS no_prazo, 1.0*SUM(sla_valid)/COUNT(*) AS taxa_sla
FROM gold_chains GROUP BY domain
