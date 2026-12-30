# Guia de implantação e aceite

## 1. Pré-requisitos e execução offline

Python 3.12, bibliotecas fixadas no requirements.txt. Instale em virtualenv. Execute `python -m src.lab` na raiz para gerar arquivos e validar automaticamente. O histórico sintético canônico é 01/10 a 29/12/2026, com previsão para 30/12/2026. O argumento `--as-of AAAA-MM-DD` altera a data do cenário. Para cenário alternativo os ativos são regenerados, mas a suíte canônica deve ser executada novamente sem argumentos.

## 2. Elastic local: checklist

1. Execute `python -m src.bootstrap` (não sobrescreve .env existente). Abra .env localmente para consultar a senha elastic.
2. Execute `docker compose config --quiet` e `docker compose up -d`. As imagens são pinadas à versão 9.6.0 por padrão; use a mesma versão para ambos. Requer recursos Docker e VM com vm.max_map_count compatível.
3. Aguarde Elasticsearch e Kibana disponíveis; `docker compose ps`. Em caso de falha, `docker compose logs elasticsearch kibana setup`.
4. Execute `python -m src.elastic`. Na atualização da v1.0 para v1.1, é necessário regenerar a base para criar o dataset `funnel-visual` e reindexar antes de importar os workpads novos. Valida SHA-256 de cada dataset, indexa usando mapeamentos explícitos, verifica contagens, atualiza aliases e executa 86 consultas nativas Elasticsearch SQL. Qualquer erro interrompe o comando. Nenhum endpoint externo é permitido.
5. Faça login em http://localhost:5601. No Canvas abra Import workpad JSON file e importe os três arquivos Canvas JSON (não use Saved Objects NDJSON). Confira 9, 1 e 1 páginas.
6. Abra a página de cada funil; compare quantidade, conversão acumulada e perda com `generated/summary.json`. Recarregue a página e navegue por todas as nove páginas.
7. Opcionalmente, execute `python -m src.rules --apply-local`, que cria sete regras identificáveis no Kibana, sem conectores externos, com IDs determinísticos, preservando regras já existentes. Confirme no UI em Stack Management → Rules. O cenário precisa de alert_at dentro de 48h (regenere com data UTC atual para teste de disparo).
8. `python -m src.elastic --verify-only` repete as 86 consultas contra Elasticsearch. Confirme métricas sem avisos/erros.
9. Rode `python -m src.replay_itsm --source elastic` e repita; verifique 0 novos incidentes no segundo replay, com total estável. Para uma validação isolada use `--db generated/itsm-exemplo.sqlite`. A origem arquivo permite testar o mesmo adaptador sem Elastic.
10. Ao finalizar, `docker compose down` para serviços. Dados persistem. Não apague volumes sem necessidade. Não use este ambiente para produção.

Notas: se o Canvas não estiver disponível na distribuição, procure a navegação Stack/Canvas; este projeto usa Elastic Stack autogerenciado, não pressupõe Canvas no Serverless. A funcionalidade de conectores pode depender de licença/configuração. Regras nativas não enviam para ServiceNow; não inclua credenciais reais. Caso altere a versão, remova somente o estado de laboratório após backup e confirme importação novamente.

## 3. Databricks Free Edition ou sandbox

1. Escolha um catálogo de sandbox já existente (ex.: `workspace`, ou seu catálogo pessoal). Verifique permissões para criar schema, Volume e tabelas.
2. Importe os cinco arquivos Python em `databricks/notebooks/` como notebooks (fonte Databricks). Selecione Serverless quando disponível.
3. Abra 00_configurar, configure widgets catalogo, schema=ifmg_reliability_lab e confirmar_sandbox=SIM; execute. O notebook cria o schema e o Volume entrada. Não utilize namespace compartilhado de produção.
4. No Catalog Explorer abra o Volume e faça upload de todos os 14 arquivos JSONL de `databricks/input/` diretamente para entrada. Mantenha os nomes.
5. Execute sequencialmente 01_bronze, 02_silver, 03_gold e 04_validar com os mesmos widgets. A última tarefa verifica integridade e paridade dos funis. Em caso de falha, pare antes de publicar.
6. Para automatizar, crie Lakeflow Job com quatro tarefas notebook, dependências Bronze → Silver → Gold → validar, max concurrent=1, mesmos parâmetros de job. A alternativa DAB (`databricks.yml` e `resources/lakeflow_job.yml`) precisa de CLI autenticada somente no sandbox; primeiro execute `databricks bundle validate -t dev --var="catalogo=SEU_CATALOGO,confirmar_sandbox=SIM"` e revise o destino. Deploy é decisão do operador. O volume deve ser preparado previamente.
7. Se o catálogo for diferente, execute localmente `python -m src.databricks_assets --catalogo SEU_CATALOGO`, depois importe `databricks/dashboards/confiabilidade-preditiva.lvdash.json` em Dashboards → Import dashboard from file. Selecione SQL Warehouse de sandbox.
8. Confirme três páginas e 21 datasets. Valide KPIs com SQL: `SELECT * FROM <catalog>.ifmg_reliability_lab.gold_funnel WHERE scope='Todos os produtos' ORDER BY stage_order`. Compare com resumo Python.
9. Só publique para um público autorizado e após teste real. O arquivo não pressupõe compartilhamento nem IDs de warehouses.

Os notebooks materializam dados sintéticos via Volume, não coletam telemetria real. Para eventual extensão a System Tables, uma interface de eventos precisaria normalizar job/run/task, estados, períodos, correlação e regras de deduplicação. Este repositório deliberadamente não acessa system tables ou redes de uma empresa.

## 4. Aceite obrigatório em ambiente real (não executado na validação local)

| Verificação | Critério |
|---|---|
| Compose | Serviços ficam disponíveis, autenticados e restritos a localhost |
| Bulk/aliases | Contagens coincidem com JSONL; repetição preserva quantidade |
| SQL nativo | As 86 consultas executam no Elasticsearch, sem incompatibilidade |
| Canvas | 9 páginas e ambos funis trapezoidais abrem e exibem dados, sem elemento inválido |
| Regras | 7 regras aparecem; disparo com dados atuais; nenhuma ação externa |
| Databricks | 4 tarefas executam e validador não indica divergências |
| Dashboard | 3 páginas, 21 datasets executam; taxas reconciliadas |
| ITSM | Somente simulador local; eventual conector real fora do escopo |

## 5. Troubleshooting

- Canvas vazio: confirme aliases, permissões e índice correto; consulte `GET _cat/aliases/ifmg-reliability-*` no Dev Tools. Execute o smoke test de SQL.
- SQL inválido: verifique versão Elastic e expressão em `kibana/consultas.json`; não altere a métrica sem reconciliar o numerador e denominador.
- Regra não dispara: janela de 48h não inclui cenário histórico. Gere snapshot atual e reindexe. Não aumente arbitrariamente a janela em produção.
- Schema Databricks não existe: execute 00_configurar no catálogo permitido. Não crie automaticamente catálogos sem consentimento.
- Volume vazio: confirme os arquivos JSONL e nomes, sem pasta intermediária.
- Dashboard não resolve tabela: gere o arquivo para o catálogo correto, finalize as quatro tarefas e valide o SQL Warehouse.
- Qualquer falha de qualidade ou reconciliação: interrompa a publicação; não esconda erros alterando denominadores.
