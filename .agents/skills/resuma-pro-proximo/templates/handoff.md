# Handoff — <título do trabalho> (<estado: em revisão | pendente | parado>)

Data: <AAAA-MM-DD>. **Escopo: só a frente "<título do trabalho>"** —
outras frentes têm handoff próprio ou estão estacionadas; apontadores
são contexto, não tarefa. A sessão que pega isso NÃO tem a conversa —
tudo que precisa está aqui ou nos artefatos linkados.

## Estado verificado

- O que está commitado (commits + branch) vs. não commitado
  (`git status` na data — arquivos novos/modificados/deletados).
- O que já foi verificado: testes, gates, sync --check — resultado
  observado, não intenção.
- Onde o trabalho está no tracker (coluna/board — snapshot; o tracker
  é a fonte de verdade, reconfira).

## Ler primeiro (fontes de verdade — não duplicar conteúdo daqui)

- Specs/PRDs/ADRs que governam o trabalho: <caminhos reais>.
- Tasks/contextos do pipeline: `.scratch/tasks-*.md`,
  `.scratch/context-*.md` quando existirem.
- Artefatos externos: cards/PRs/links.

## Decisões tomadas (com motivo)

- Decisão → por quê → onde está registrada (ADR, config, comentário).
- O que foi decidido na conversa e NÃO está em arquivo nenhum fica aqui
  — senão se perde.

## Correções do dono (não repetir)

- Feedback recebido nesta sessão que muda como o próximo agente deve
  trabalhar.

## Pendências

- Lista ordenada. Cada item que gera efeito externo (commit, push,
  card, PR, deploy) marcado com **exige OK explícito**.
- Decisões em aberto que bloqueiam — dizer o que falta perguntar/decidir.

## Como retomar

- Comandos de verificação pra confirmar o estado antes de continuar.
- Primeiro passo concreto da próxima sessão.
