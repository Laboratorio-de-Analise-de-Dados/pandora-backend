# Convenções locais — pandora-backend

Delta repo-específico sobre o checklist genérico do skill. Nunca
sobrescrito pelo sync.

## Security gates — julgamento que o AST não cobre

O `python manage.py check --tag architecture` (ADR-0033) falha em
violação nova; a dívida legada fica congelada em
`core/architecture_baseline.txt`. Regerar baseline
(`manage.py generate_architecture_baseline`) só para congelar dívida já
revisada — nunca para esconder violação nova. Erro do check traz hint
pra `manage.py architecture_report` (HTML com arquivo:linha + trecho).

O que fica de julgamento humano/agente (não coberto por gate):

- Queryset escopada **semântica** — o AST pega `.objects.get` cru;
  `filter`/`get_object_or_404` com queryset errado ainda passa.
- `can_edit_experiment`/`can_move_experiment` para escrita.
- Validação de payload em **serializer**, nunca inline na view
  (ADR-0009); `inline_serializer` do spectacular é só doc.
- Invariante no banco (`UniqueConstraint`/`CheckConstraint` em
  `Meta.constraints`); `IntegrityError` na borda vira 400.
- Erro de domínio → `serializers.ValidationError`/`Response` 4xx;
  exceção não tratada nunca é resposta (o 500 em HTML que o usuário vê
  é sempre dívida).
- Endpoint novo documentado com `@extend_schema`.

## Banco de dados — expand-contract

- Toda migration funciona com a **versão anterior do código** — é o que
  torna o rollback automático do release seguro.
- Nunca dropar coluna/tabela na mesma release que para de usá-la:
  release N expande, release N+1 contrai.
- `makemigrations` via compose: `docker compose exec web python
  manage.py makemigrations`. Dockerfile roda `--check` — model mudou
  sem migration = build quebra.
- Timestamps sempre UTC (`USE_TZ`/`TIME_ZONE` fixos); resposta em
  ISO-8601 `Z`.
- Dado de paciente/amostra nunca em teste commitado — fixture sintética.

## Rodando testes

`python manage.py test <app>.tests.<classe>` precisa do Postgres
(ArrayField) — com compose no ar: `DATABASE_HOST=localhost`.

## Fechamento — .scratch/ marca o dia, Trello só os marcos

- **Log de sessão** (experimento BE-52): ao fim da tarefa, registre uma
  linha em `docs/agent-metrics/sessions.md` com o `TEMPLATE.md` — tipo,
  apps tocados, CTX ao fim, gates falhados.
- Marque as tasks feitas no `.scratch/tasks-<slug>.md` (caderno de
  execução — MCP não precisa ser chamado a cada task).
- Marcos Trello (ver `task-tracking`/`backend.local.md`): assumir → 🔨;
  PR aberto → comentário + ✅ nos critérios; merge → 📦; release
  deployada → 🚀. Dívida achada → card no Backlog — Back, capa rosa.
