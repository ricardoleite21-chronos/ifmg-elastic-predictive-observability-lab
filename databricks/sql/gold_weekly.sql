WITH ordered AS (
  SELECT *, DENSE_RANK() OVER (ORDER BY date DESC) AS day_rank FROM gold_daily
), periods AS (
  SELECT CASE WHEN day_rank<=7 THEN 'Atual 7d' ELSE 'Anterior 7d' END AS periodo,
         runs,successes,sla_misses,final_failures
  FROM ordered WHERE day_rank<=14
)
SELECT periodo,SUM(runs) AS execucoes,SUM(successes) AS sucessos,SUM(final_failures) AS falhas,
       SUM(sla_misses) AS violacoes,1.0*SUM(successes)/SUM(runs) AS taxa_sucesso
FROM periods GROUP BY periodo
