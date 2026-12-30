# Relatório de validação — versão 1.1

**155/155 testes locais aprovados (100%).** Data de cenário: 2026-12-30. O ZIP foi descompactado em uma pasta limpa e o ponto de entrada `python -m src.lab` executado até o fim, com os 155 testes aprovados novamente. A aprovação é dos testes executados, não de uma cobertura de código de 100% nem certificação de produto.

## 1. Pontos de validação

| Categoria | Executados | Aprovados | Resultado |
|---|---:|---:|---:|
| Dados, modelos, segurança, ITSM, contratos e reconciliação | 48 | 48 | 100% |
| Consultas SQL dos elementos Canvas (SQLite) | 86 | 86 | 100% |
| Datasets do dashboard Databricks (SQLite, adaptação de cast de data) | 21 | 21 | 100% |
| **Total executado localmente** | **155** | **155** | **100%** |

Inclui ordem de dependências observadas, janela temporal, ausência de leakage de atributos finais, imputação ajustada no treino, seleção de limiar, métricas e matriz, clustering, exclusões, deduplicação, integridade do payload, proteção de ambientes, limites de layout e qualificação do catálogo. Os três conjuntos Gold (cadeias, diário e funil) foram recalculados em SQL e comparados linha a linha com o resultado Python.

### Revisão visual v1.1

Quatro testes adicionais confirmaram igualdade das contagens e taxas da v1.0, proporção exata dos segmentos (topo/base), SVG sem recursos externos e associação de cada segmento ao elemento nativo Canvas. O resumo JSON, os arquivos de funil do Databricks e seu dashboard são idênticos à v1.0. Foram acrescentadas 11 consultas ao Canvas para separar a conversão numérica da geometria.

## 2. Base e indicadores de simulação

- 96 pipelines; 90 dias; 8.653 linhas brutas; 8.640 execuções curadas.
- 8.401 execuções com terminal observado; 119 cancelamentos, 44 exclusões de concorrência e 76 sem terminal.
- Sucesso técnico: **77,98%**. SLA por execução: **73,56%**.
- 2.262 falhas iniciais; 1.850 falhas finais; 551 tentativas de recuperação, 412 recuperadas (74,77%).
- 96 previsões, 21 acima de pelo menos um limiar (21,88%).

### Funil de entrega
| Etapa | Quantidade | Perda | Acumulada | Etapa |
|---|---:|---:|---:|---:|
| 01 Cadeias programadas | 2.160 | 0 | 100,00% | 100,00% |
| 02 Bronze validada | 1.693 | 467 | 78,38% | 78,38% |
| 03 Silver validada | 1.326 | 367 | 61,39% | 78,32% |
| 04 Gold validada | 999 | 327 | 46,25% | 75,34% |
| 05 Dashboard disponível | 785 | 214 | 36,34% | 78,58% |
| 06 Dentro do SLA | 658 | 127 | 30,46% | 83,82% |

### Funil de alarmística
| Etapa | Quantidade | Perda | Acumulada | Etapa |
|---|---:|---:|---:|---:|
| 01 Eventos avaliados | 3.304 | 0 | 100,00% | 100,00% |
| 02 Alertas válidos | 3.141 | 163 | 95,07% | 95,07% |
| 03 Incidentes correlacionados | 3.114 | 27 | 94,25% | 99,14% |
| 04 Diagnósticos com evidência | 3.087 | 27 | 93,43% | 99,13% |
| 05 Recuperações validadas | 674 | 2.413 | 20,40% | 21,83% |

**27 repetições suprimidas**, 3.114 incidentes únicos; 674 resoluções com prova sintética. Nenhum chamado real foi aberto. Replay integral por arquivo: 3.114 incidentes criados na primeira carga, 674 resoluções; na segunda, 0 novos incidentes e 3.114 repetições. A leitura pela API Elastic está implementada e requer execução em cluster local.

## 3. Desempenho dos modelos selecionados (teste temporal reservado)

| Alvo | Modelo | Acurácia | Precisão | Recall | F1 | ROC-AUC | Brier |
|---|---|---:|---:|---:|---:|---:|---:|
| Falha inicial | Decision Tree | 72,61% | 46,46% | 59,45% | 52,15% | 72,47% | 0.155 |
| SLA | KNN | 79,00% | 57,68% | 58,27% | 57,97% | 76,43% | 0.135 |

Limiar escolhido no período de validação, não no teste. As probabilidades não foram calibradas nem testadas em eventos reais.

| Alvo | Treino até | Validação | Teste | N treino/val/teste |
|---|---|---|---|---|
| initial_fail | 2026-11-27 | 2026-11-28 a 2026-12-12 | 2026-12-13 a 2026-12-29 | 5417/1403/1581 |
| sla_miss | 2026-11-27 | 2026-11-28 a 2026-12-12 | 2026-12-13 a 2026-12-29 | 5417/1403/1581 |

### Agrupamento
| Algoritmo | Grupos | Ruído | Silhueta |
|---|---:|---:|---:|
| K-Means | 4 | 0 | 0.215 |
| DBSCAN | 2 | 79 | 0.480 |
| Hierarchical | 4 | 0 | 0.210 |

Variância explicada no PCA de dois componentes: 75,36%. Silhueta exclui ruído do DBSCAN e não mede acurácia.

## 4. Validações pendentes de ambiente nativo

| Recurso | Situação |
|---|---|
| Docker Compose e mapeamentos reais | Não executado; Docker indisponível |
| 86 consultas SQL no Elasticsearch | Validadas logicamente em SQLite; nativo pendente |
| Renderização/importação dos workpads | JSON e geometria validados; Kibana nativo pendente |
| 7 regras de alarmística | Definições e sinais validados; execução real pendente |
| Lakeflow / Spark / Delta e 21 datasets | Notebooks compilados, SQL reconciliado; execução no workspace pendente |
| Dashboard AI/BI nativo | Estrutura e bindings verificados; renderização/importação pendentes |
| ServiceNow | Simulador SQLite validado; integração real fora do escopo |
| GitHub Actions | Workflow configurado; execução remota pendente |

**A aprovação final de integração exige o guia de implantação.** Nenhum percentual foi atribuído a verificações não executadas. Os indicadores de simulação não são resultados da YDUQS.
