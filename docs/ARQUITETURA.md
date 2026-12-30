# Arquitetura, decisões e dicionário

## Limites e fluxo

A aplicação simula 24 cadeias fictícias em seis domínios educacionais/genéricos, cada qual com quatro estágios (Bronze, Silver, Gold e disponibilização para dashboard Databricks). A disponibilização é um evento sintético, **não um refresh real de dashboard**. Separadamente, os notebooks montam a arquitetura Medallion da telemetria, por meio de Delta. Não se misturam as duas granularidades.

1. Geração: data de cenário, seed fixa, 90 dias completos e previsão para o dia de cenário.
2. Preparação: duplicatas exatas removidas, chave ausente em quarentena; valores fora de faixa tornam-se nulos.
3. ML: estimativas pré-execução, classificação e clustering independente.
4. Indexação: JSONL, mapeamento explícito, índice físico por hash e alias estável `ifmg-reliability-<dataset>`; atualização de aliases só após a carga integral.
5. Visualização: Canvas consulta aliases com Elasticsearch SQL, dashboard Databricks consulta tabelas Gold.
6. Gestão: regras ES|QL sobre alertas ativos; simulação ITSM mantém correlação e histórico de repetição.
7. Integração: não há conexão automática entre cloud Databricks e Elasticsearch local; transfira explicitamente os arquivos do snapshot. Um conector real exige rede, autenticação, RBAC, contrato de eventos e aprovação da organização.

## Indicadores e denominadores

| Indicador | Definição |
|---|---|
| Sucesso técnico | SUCCESS / (SUCCESS + FAILED), sem cancelamentos, bloqueios de concorrência ou sem terminal |
| SLA por execução | Entrega validada no prazo / execuções com terminal conhecido |
| SLA ponta a ponta | Cadeias com 4 etapas válidas e todos os SLAs cumpridos / cadeias programadas |
| Disponibilidade do dashboard | Cadeias com predecessores válidos e etapa 4 aprovada / cadeias programadas |
| Falha inicial | Falha na tentativa inicial, ainda que a recuperação termine com sucesso |
| Falha final | Último estado lógico FAILED |
| Recuperação | Execução final SUCCESS e validação da entrega; recuperação não apaga atraso anterior |
| Conversão acumulada | quantidade na etapa / quantidade programada |
| Conversão da etapa | quantidade na etapa / quantidade anterior |
| Perda da etapa | quantidade anterior − quantidade atual |
| Alertas válidos | Eventos avaliados menos cancelamentos/concorrência descartados |
| Deduplicação | Mesmo run_id + tipo de sinal mantém um incidente; não funde sinais diferentes indiscriminadamente |
| Alerta sem terminal | Sinal sintético após janela esperada; não contabilizado como FAILED |
| Diagnóstico | Evidência histórica simulada presente, não comprovação de causa raiz |
| Recuperação ITSM | Evidência sintética de SUCCESS e qualidade aprovada; não apenas desaparecimento do alerta |

A taxa por evento não mede disponibilidade real de serviço ou tempo de uptime. A simulação é enriquecida deliberadamente com falhas para testar fluxos; suas taxas não devem virar metas de produção.

## Contratos dos data products

| Dataset | Grão / função |
|---|---|
| raw | Linhas brutas de status e features; contém defeitos deliberados |
| runs | Um run_id lógico por cadeia, etapa e dia |
| chains | Cadeia/dia, flags cumulativas, primeiro bloqueio, região de impacto |
| daily / periods | Agregações diárias e atual/anterior 7 dias |
| funnel | Escopo/produto/etapa, quantidade e conversões |
| funnel-visual | Projeção visual dos dois funis: proporções exatas e segmentos SVG em data URI, sem alterar os datasets de negócio |
| forecast | Uma previsão por pipeline na data do cenário, sem rótulos futuros |
| metrics / confusion / thresholds | Modelo/alvo; métricas de teste, matriz e limites escolhidos em validação |
| profiles / cluster-metrics | Perfil por pipeline; cluster, PCA, ruído e silhueta |
| incidents | Execuções com falha inicial; família de erro e elegibilidade de revisão |
| quality | Regras e contagens observadas |
| alarms | Alerta único correlacionado; estado, severidade, sinal, pipeline, execução e evidência |
| events | Cada evento avaliado, inclusive repetição e descarte |
| tickets | Incidente simulado, número SIM-INC, payload, estado e evidência de resolução |
| alert-funnel | Quantidade e conversão por estágio da alarmística |
| catalog | Metadados fictícios de pipeline, estágio, dependência e criticidade |

`scheduled_at` e `observation_at` são UTC. `observation_at` representa a fotografia simulada 15 min antes do horário previsto. `event_at` é a avaliação terminal ou a verificação de ausência, e `completed_at` é nula para sem-terminal. O campo `date` é ISO (AAAA-MM-DD). `queue_min` é **estimativa de fila prévia**, não tempo observado após conclusão. `dependency_failures` é sinal observado se o terminal do predecessor já estava disponível na fotografia; caso contrário é estimativa fictícia. `prior_failure_rate` e `prior_p95_min` usam até 14 execuções anteriores. Previsões não usam duração final, tipo de erro ou status final como atributos.

## Modelagem

- Treino ~65% dos dias, validação ~17%, teste ~18%; a exclusão de registros sem estado observável é explícita.
- Decision Tree + KNN, imputação ajustada somente no treino; normalização KNN por StandardScaler. Limiares candidatos de 0,10 a 0,80, selecionados por F1 na validação, sem ajuste no teste. Acurácia e recall não equivalem a probabilidade calibrada.
- K-Means, DBSCAN e hierárquico sobre perfis históricos agregados; PCA para visualização de dois componentes. Silhueta DBSCAN exclui ruído; não é acurácia nem diagnóstico de anomalia.
- As duas tarefas de classificação são distintas e têm alvos binários. SLA ausente ou cancelado não é rotulado como violação para treino; a coorte de ponta a ponta continua contabilizando entrega não realizada.
- Ações sugeridas apenas por evidências e revisão humana, nunca executadas automaticamente.

## Decisões de segurança

Somente HTTP local por associação do Compose ao loopback, senha randômica armazenada em arquivo local excluído do Git, sem chamadas externas. O cliente recusa hosts remotos e o carregador exige nome de cluster exclusivo. O namespace Databricks é fixo e exige aprovação explícita via widget; não utilizar catálogo de produção. A réplica SQLite não chama API ServiceNow; custom fields de payload são **ilustrativos** e exigiriam mapeamento e validação para integração real.

A integração demonstrável é o adaptador de replay local de alertas: recebe registros JSONL ou consulta Elasticsearch SQL local, valida o identificador de correlação e persiste dados em SQLite. O descarte de alertas recuperados sem evidência é testado independentemente.

## Geometria v1.1

O segmento de cada etapa tem topo centralizado com largura proporcional a quantidade inicial; sua base tem a largura do topo da próxima etapa. O último segmento tem base igual ao topo, para não inventar perda adicional. O pipeline gera SVG vetorial codificado em base64; um elemento image do Canvas lê o campo svg na consulta Elasticsearch SQL. Os indicadores permanecem consultas separadas ao mesmo snapshot. O SVG não contém recursos externos, scripts ou dados reais. Ao renovar os dados, execute a geração e reindexação; a figura se atualiza com o snapshot, não com um filtro de sessão.
