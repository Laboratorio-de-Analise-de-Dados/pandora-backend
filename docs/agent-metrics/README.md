# docs/agent-metrics — experimento AGENTS.md modulares (BE-52)

Medição do refactor "AGENTS.md por app": o ganho esperado é contexto de
módulo **mais rico** sob demanda (cada diretório carrega o seu), em vez
de uma raiz always-on que precisa ficar genérica para caber em toda
sessão.

O veredito deste experimento decide se juvia/front/nginx replicam a
modularização.

## Como funciona

- **Amostra ~5+5**: as 5 tarefas recentes em `sessions.md` são o
  baseline (retroativo, aproximado onde o dado não existia); as próximas
  ~5 tarefas pós-refactor formam o grupo de comparação — classes de
  tarefa parecidas.
- **Coleta manual**: ao fim de cada tarefa, o agente registra uma linha
  em `sessions.md` usando o `TEMPLATE.md` (o gancho está na seção de
  fechamento da skill `implementar`).
- **Os gates do BE-51 são o instrumento de aderência**: violação nova de
  regra que migrou pra doc de módulo é sinal de regressão (a regra saiu
  da frente do agente e ele passou a violá-la).

## Indicadores (antes × depois)

| Indicador | Fonte |
|---|---|
| Contexto usado ao fim da tarefa | % reportado pelo agente no log |
| Tamanho das regras always-on | `wc -l AGENTS.md` — baseline 164 linhas (main pré-BE-52) → 167 pós-refactor (+3: mapa de módulos); detalhe de domínio saiu, o volume sempre-on não cresceu |
| Violações de gate/CI por PR | output do `check --tag architecture`, `gates.sh`, CI |
| Ciclos de review sobre convenção | comentários de review pedindo ajuste em regra já documentada |
| Redescoberta | exploração (grep/leitura) antes do primeiro edit, por transcript |

## O que conta como sucesso

- Qualidade: módulos carregam doc rica que hoje não existe (modelo de
  domínio + ponteiros de ADR por diretório) — a raiz já era enxuta, a
  economia bruta de contexto não é o KPI principal.
- Regressão a observar: violação nova de regra documentada só no módulo
  (o agente não abriu o diretório dela antes de codar).

## Arquivos

- `TEMPLATE.md` — template da entrada de log por sessão
- `sessions.md` — log: baseline das 5 tarefas recentes + entradas novas
