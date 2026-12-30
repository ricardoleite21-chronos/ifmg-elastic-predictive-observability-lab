# Runbooks de revisão técnica — laboratório

O N1 registra evento e verifica estado/horário/dependência conforme procedimento. N2 confirma contexto técnico, correlaciona as execuções e reúne evidências; situações persistentes/estruturais seguem à sustentação especializada e ao proprietário do produto. A decisão final de reparo é humana. Não se faz auto-repair.

| Sinal | Evidências mínimas | N1/N2 | Escalonamento especializado |
|---|---|---|---|
| Falha confirmada | ID de job/run/task, horário, estado terminal, erro original | Correlacionar incidentes, verificar dependências e última execução | Analisar causa, impacto Gold e correção estrutural |
| Timeout de fonte | Mensagem, duração, janela, origem lógica e dependência | Checar recorrência e disponibilidade sem alteração de configuração | Responsável por fonte/rede; validar janela e política de retry |
| Credencial ou permissão | Identidade de execução, recurso negado, tipo de erro | Não copiar token nem trocar identidade improvisadamente | Proprietário de acesso; IAM e rotação conforme procedimento |
| Pressão de compute | Driver/executor, duração, métricas de memória/CPU | Identificar repetição e capacidade, preservar logs | Engenharia responsável; avaliar perfil, skew e concorrência |
| Dependência indisponível | Predecessor, último terminal e atualização esperada | Não iniciar etapas dependentes sem confirmar upstream | Orquestração e dono da fonte; avaliar cadeia afetada |
| Qualidade reprovada | Contrato de dados, volume, chaves, duplicidade, frescor | Bloquear afirmação de entrega concluída | Analisar regra e origem da divergência; validar tabela Gold |
| Atraso / sem terminal | Janela prevista, duração corrente, data da última entrega | Verificar se está executando, se houve cancelamento ou fila, registrar desvio | Avaliar impacto por produto, dependências e SLA; não inferir FAILED sem terminal |
| Risco preditivo | Pontuação, limiar, data da fotografia e sinais prévios | Priorizar revisão, sem abrir reparo automático | Avaliar falso positivo, histórico, criticidade e intervenção |
| Dashboard indisponível | Validação da Gold, data de referência, erro da consulta/warehouse | Confirmar atualização da Gold e acesso ao dashboard Databricks | Analisar dataset, SQL Warehouse, governança e impacto |

## Critério de reprocessamento

1. Identificar a execução e o fluxo certo; verificar se está ativa, se há concorrência ou bloqueio.
2. Confirmar dependências e janela. Nunca reprocessar apenas porque há uma previsão de risco.
3. Distinguir falha transitória (p.ex. timeout de fonte) de erro estrutural, permissão ou qualidade.
4. Confirmar que a política, a idempotência e o escopo permitem a recuperação; revisar impacto.
5. Registrar evidências e solicitar autorização do responsável conforme processo.
6. Após intervenção, validar terminal SUCCESS **e** integridade/completude/frescor da entrega Gold; quando aplicável, confirmar disponibilidade para o dashboard e observar o SLA original.
7. Encerrar o incidente apenas com evidência documentada. Não apagar violação de SLA passada.

## ServiceNow simulado

O identificador de correlação deriva deterministicamente de run_id e tipo de sinal. O payload tem short_description, description, category, impact, urgency, assignment_group e campos customizados ilustrativos. Repetições aumentam contador e não criam novo número SIM-INC. A prova de recuperação é obrigatória. Não há endpoint ServiceNow nem credenciais. Em produção, integrar mediante contrato aprovado, política de dados e conector oficial; não utilizar o simulador como API real.

## Regras

As regras JSON pesquisam o alias de alarmes ativos em uma janela de 48 horas, com intervalo de 5 minutos. Não há ação externa anexada. A janela deve ser testada com cenário atual e privilégio apropriado. O funil do simulador é construído a partir dos eventos locais; não representa execução das regras do Kibana.

Replay: `python -m src.replay_itsm` utiliza o snapshot de arquivos; `--source elastic` consulta os aliases locais reais e persiste incidentes em SQLite. A repetição não reabre incidentes já resolvidos. Esta transferência é explícita, não um conector nativo ou operação ServiceNow real.
