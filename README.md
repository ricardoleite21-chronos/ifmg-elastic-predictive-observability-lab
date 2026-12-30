<div align="center">

![Confiabilidade e Inteligência Preditiva de Dados](assets/header.svg)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Databricks](https://img.shields.io/badge/Databricks-AI%2FBI%20%7C%20Medallion-FF3621?logo=databricks&logoColor=white)
![Elastic](https://img.shields.io/badge/Elastic-Kibana%20Canvas-005571?logo=elastic&logoColor=white)
![ML](https://img.shields.io/badge/Scikit--learn-Machine%20Learning-F7931E?logo=scikitlearn&logoColor=white)
![Dados](https://img.shields.io/badge/Dados-100%25%20sint%C3%A9ticos-008F83)
![IFMG](https://img.shields.io/badge/IFMG-40h-177245)
![Testes locais](https://img.shields.io/badge/Testes%20locais-169%2F169%20aprovados-008F83)
![Cobertura local](https://img.shields.io/badge/Cobertura%20local-100%25-008F83)

**Ricardo Oliveira Junqueira Leite** · Engenharia de Dados | DataOps | Observabilidade | Machine Learning

</div>

# Predictive Data Reliability & Intelligence Lab

Laboratório independente de confiabilidade de dados, com observabilidade preditiva de workflows, análise de impacto da camada Gold, funis nativos no Kibana Canvas, dashboards analíticos nativos do Databricks e ciclo simulado de alarmística e incidentes ServiceNow.

**Formação de referência:** Big Data Avançado e Mineração de Dados — Instituto Federal de Educação, Ciência e Tecnologia de Minas Gerais (IFMG), Campus Bambuí, 40 horas; realizado entre 07/09/2024 e 30/05/2025, certificado emitido em 30/05/2025. Portaria IFMG/Bambuí nº 318, de 19/12/2022. [Curso](https://mais.ifmg.edu.br/maisifmg/course/view.php?id=149) | [Certificado (cópia pública protegida)](certificates/IFMG_Big_Data_Copia_Publica.pdf)

O projeto é autoral e **não é produto do IFMG, da Databricks, da Elastic ou do ServiceNow**. Não contém dados corporativos, credenciais, nomes de fluxos reais ou conexões a ambientes de produção. A experiência de sustentação especializada inspirou o problema, não os indicadores.

**Versão 1.1:** funis trapezoidais centralizados, proporcionais à coorte inicial. Contagens, taxas, modelos e dashboard Databricks preservados. Consulte [histórico de versões](CHANGELOG.md).

## 1. Visão e diferenciais

O objetivo é apoiar Engenharia de Dados e sustentação especializada na investigação de problemas complexos, medição de dependências e SLAs, antecipação de riscos e elaboração de orientações para N1/N2. A decisão de intervenção permanece humana.

- Coorte de cadeias de entrega, com predecessores obrigatórios e perdas por estágio.
- Modelos de falha inicial e descumprimento de SLA, com seleção de modelo/limiar em validação temporal.
- Agrupamentos de comportamento, redução de dimensionalidade e evidências para investigação.
- Regras ES|QL de alarmística, correlação idempotente e ciclo ITSM offline.
- Workpad de nove páginas, dois funis trapezoidais independentes e dashboard nativo Databricks de três páginas.
- Reconciliação SQL independente da apuração feita em Python.

![Prévia dos dois funis](assets/previa-funis.png)

*Prévia estática gerada pelos dados sintéticos do projeto; não é captura do Canvas nativo. Cada faixa tem largura exata proporcional à coorte inicial, com base ligada ao estágio seguinte.*

## 2. Arquitetura

```mermaid
graph TD
    A["Gerador de telemetria sintética"] --> B["Python: preparação e mineração"]
    A --> C["Volume Unity Catalog"]
    C --> D["Bronze: telemetria bruta"]
    D --> E["Silver: qualidade e quarentena"]
    E --> F["Gold: indicadores e coortes"]
    F --> G["Databricks AI/BI Dashboards"]
    B --> C
    B --> H["Elasticsearch: snapshots e aliases"]
    H --> I["Kibana Canvas: funis e diagnóstico"]
    H --> J["Elastic Alerting: regras de alerta"]
    J -.-> K["ServiceNow simulado em SQLite"]
    H --> K
    B --> K
    K --> H
    K --> L["Runbooks N1/N2 e sustentação especializada"]
```
Há duas rotas do mesmo snapshot sintético: Python/Elastic e Databricks/Delta. A transferência para o Databricks é explícita, via arquivos para Volume. O pipeline local não depende de credencial Databricks. A simulação de ITSM fornece os registros históricos que o Canvas consulta; as regras nativas podem ser instaladas separadamente, mas **não enviam chamados a terceiros**.

## 3. Aderência à matriz curricular

| Módulo (10h cada) | Aplicação |
|---|---|
| Introdução | Python, NumPy, geração reprodutível e processo KDD |
| Preparação | Limpeza, quarentena, normalização, agregação, seleção do conjunto de atributos e PCA |
| Classificação | Decision Tree e KNN; divisão temporal, limiar por F1, matriz de confusão, precisão, recall, ROC-AUC, Brier |
| Agrupamento | K-Means, DBSCAN, hierárquico, silhueta e ruído |

Não se trata de certificação profissional de fornecedor. A cópia pública do certificado remove identificador de registro e assinatura; o original fica preservado com o titular.

## 4. Executar localmente (Windows, Linux ou macOS)

Pré-requisitos: Python 3.12, pip, preferencialmente 8 GB ou mais de RAM disponível para o ambiente Elastic Docker. Para a parte Elastic use Docker Desktop / Docker Engine e Compose v2. Não é necessário Databricks para rodar testes locais.

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.lab
```

O comando gera a base, os workpads, o dashboard, os arquivos de entrada do Volume, as regras, a prévia e executa a suíte de validação. A data padrão é 30/12/2026 (histórico de 90 dias). Para um cenário atualizado:

```bash
python -m src.lab --as-of 2027-01-10
```

A data é uma referência do cenário, não um relógio de produção. Ao testar regras com janela de 48h, use a data UTC atual.

### Elastic / Kibana

```bash
python -m src.bootstrap
docker compose up -d
docker compose ps
python -m src.elastic
```

Acesse <http://localhost:5601> com usuário `elastic` e a senha criada em `.env`. Navegue até **Canvas → Import workpad JSON file** e importe:

- [Confiabilidade preditiva — nove páginas](kibana/confiabilidade-preditiva.canvas.json)
- [Funil de entregas](kibana/funil-entregas.canvas.json)
- [Funil de alarmística](kibana/funil-alarmistica.canvas.json)

O Compose usa portas vinculadas ao loopback, autenticação local, segredos aleatórios e HTTP sem TLS somente para demonstração. **Nunca exponha esse Compose à rede ou à produção.** Os índices são versionados e cada alias aponta para o último snapshot completo; reindexação do mesmo snapshot usa IDs determinísticos.

Reproduza a integração de alarmes com o simulador ServiceNow. A origem padrão é o arquivo local; a opção Elastic consulta o cluster local, sem conexão externa:

```bash
python -m src.replay_itsm
python -m src.replay_itsm --source elastic
```

O segundo replay preserva os incidentes por identificador de correlação. O arquivo SQLite local nunca é publicado. Instalação opcional das regras, somente no cluster local:

```bash
python -m src.rules --apply-local
```

As sete regras são consultas sem ações externas. Para verificar consultas contra o Elasticsearch em execução:

```bash
python -m src.elastic --verify-only
```

### Databricks

Use um workspace de desenvolvimento/sandbox, Unity Catalog e permissões de criação de schema/tabelas/Volume. O schema é exclusivamente `ifmg_reliability_lab`. Execute `00_configurar.py`, suba os 14 arquivos de `databricks/input/` para o Volume `entrada`, e execute os notebooks 01 a 04 (ou monte o Lakeflow Job). O dashboard tem três páginas e usa consultas Gold. Se seu catálogo for diferente de `workspace`, gere o arquivo apontando para o catálogo correto:

```bash
python -m src.databricks_assets --catalogo workspace
```

Importe [confiabilidade-preditiva.lvdash.json](databricks/dashboards/confiabilidade-preditiva.lvdash.json), selecione um SQL Warehouse de sandbox e valide as 21 consultas. Os notebooks exigem que o widget `confirmar_sandbox` esteja em `SIM`.

[Guia de implantação e teste real](docs/IMPLANTACAO.md) · [Arquitetura e contratos](docs/ARQUITETURA.md) · [Runbooks](docs/RUNBOOKS.md) · [Relatório de validação](docs/VALIDACAO.md)

## 5. Organização

```text
src/                  geração, modelos, Canvas, dashboard e integração local
kibana/               workpads JSON, consultas SQL, regras ES|QL
databricks/           fontes sintéticas, notebooks, SQL e dashboard nativo
resources/            configuração Lakeflow Jobs (Bundle)
tests/                testes de dados, modelos, consultas e segurança
docs/                 implantação, decisões, validação e runbooks
assets/               cabeçalho e prévia estática
certificates/         certificado protegido
generated/            resumo versionado; resultados regenerados localmente
```

## 6. Status das validações

**169/169 testes locais aprovados (100%) e 100% de cobertura de instruções Python (690/690 em `src/`)**, medidos em Linux/Python 3.12.16 em 30/12/2026. A suíte original de 155 testes (86 consultas Canvas, 21 consultas de datasets Databricks executadas em SQLite e 48 testes funcionais/estruturais) foi ampliada com [14 testes](tests/test_adapter_contracts.py) de contratos de adaptadores, fluxos de erro, idempotência, CLI e composição visual. O [GitHub Actions](https://github.com/ricardoleite21-chronos/ifmg-elastic-predictive-observability-lab/actions) exige 100% de cobertura de instruções, mas o resultado remoto está pendente. Os adaptadores HTTP são simulados nos testes; cobertura de código não certifica compatibilidade dos motores reais.

Docker/Elastic/Kibana, execução Spark/Delta e importação/visualização efetiva dos dashboards não foram executados no ambiente de validação local, que não dispunha de Docker ou Spark. Consulte a lista de aceite no relatório. Nenhuma integração real ServiceNow foi realizada. Os resultados abaixo são de simulação, sem inferência de desempenho em produção.

## 7. Referências técnicas

- [Elastic Canvas](https://www.elastic.co/docs/explore-analyze/visualize/canvas) e [funções](https://www.elastic.co/docs/explore-analyze/visualize/canvas/canvas-function-reference)
- [Elastic: instalação local Docker](https://www.elastic.co/docs/deploy-manage/deploy/self-managed/install-kibana-with-docker)
- [Elastic: regras de consulta](https://www.elastic.co/docs/explore-analyze/alerting/alerts/rule-type-es-query) e [conector ServiceNow ITSM](https://www.elastic.co/docs/reference/kibana/connectors-kibana/servicenow-action-type)
- [Databricks: exportação e importação de dashboards](https://docs.databricks.com/aws/en/dashboards/automate/import-export)
- [Databricks: Lakeflow Jobs](https://docs.databricks.com/aws/en/jobs/)
- [Databricks: especificação oficial de widgets](https://github.com/databricks/databricks-agent-skills/blob/main/skills/databricks-aibi-dashboards/references/1-widget-specifications.md)

Código e dados sintéticos do laboratório: MIT. O certificado e marcas de terceiros não integram essa licença.
