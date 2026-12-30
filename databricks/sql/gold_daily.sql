SELECT date, COUNT(*) AS runs, SUM(success_flag) AS successes, SUM(initial_fail) AS initial_failures,
       SUM(failure_flag) AS final_failures, SUM(sla_miss) AS sla_misses, SUM(retry_recovered) AS recovered,
       SUM(CASE WHEN delivery_valid=1 AND sla_miss=0 THEN 1 ELSE 0 END) AS on_time,
       1.0*SUM(success_flag)/COUNT(*) AS success_rate,
       1.0*SUM(CASE WHEN delivery_valid=1 AND sla_miss=0 THEN 1 ELSE 0 END)/COUNT(*) AS sla_attainment
FROM silver_runs WHERE final_status IN ('SUCCESS','FAILED')
GROUP BY date
