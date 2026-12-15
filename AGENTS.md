# AGENTS.md — pandora-backend

Guia operacional para agentes de IA. Leia antes de codar.

## Comandos

```bash
# setup local (uma vez)
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # preencher SECRET_KEY e DATABASE_*

# desenvolvimento (Docker recomendado — sobe API + Postgres)
docker network create pandora_net   # apenas na primeira vez
docker compose up --build           # API em http://localhost:8085 (WEB_PORT)

# Juvia (opcional, repo irmão — compose próprio, mesma pandora_net):
cd ../juvia-project && docker compose up --build   # http://localhost:8001

# local sem Docker (só se o compose NÃO estiver no ar — nunca junto dele):
# dois backends dividem o mesmo banco mas filesystems diferentes, e os
# paths de arquivo gravados no banco viram inconsistentes entre eles
python manage.py migrate
python manage.py runserver

# verificação — rodar antes de concluir qualquer tarefa
python manage.py test               # precisa do Postgres (ArrayField);
                                    # com compose: DATABASE_HOST=localhost
black <arquivos tocados>            # formatter oficial
python manage.py check              # sanity + gates AST (tag `architecture`,
                                    # ADR-0033 — falha em violação nova)
python manage.py architecture_report  # relatório HTML das violações
bash scripts/gates.sh               # warnings: coverage do diff, xenon, segredos
```

- **Sem Celery/Redis** — removidos. Processamento pesado é síncrono, na
  request (ex-tasks viraram funções em `*/tasks.py` e `management/commands/`).
  Não reintroduzir broker sem ADR novo.
- **CI/CD (ADR-0022)**: `ci.yml` roda testes em push/PR para `main`;
  `release.yml` dispara ao **publicar uma Release** na UI do GitHub
  (a tag `v*` é criada no publish; tag avulsa não deploya) — migrate
  one-off → health check → rollback automático de código;
  `rollback.yml` restaura uma tag por `workflow_dispatch`. Deploy ainda
  passa pelo portão do environment `production`.
- **Produção não é ambiente de teste** — toda verificação de feature
  (testes, QA, review) acontece antes da release; em produção roda só o
  smoke check do próprio deploy (subiu, health, versão certa no ar).
  Mudança em `release.yml`/`rollback.yml` é código não testado até ser
  exercitada — valide com dispatch numa tag já publicada antes de
  confiar nela num deploy real.
- **Migrations retrocompatíveis (expand-contract)**: toda migration deve
  funcionar com a versão anterior do código — nunca dropar coluna/tabela
  na mesma release que para de usá-la. É o que torna o rollback automático
  seguro.
- **Trunk-based**: não existe `develop` — `main` é a default e única linha
  de integração. Branch curta `feat/*`/`fix/*` → PR → `main`.
- **Dependabot**: os alertas ficam na aba Security do repo (aparecem no
  output do push). Ao subir PR, confira se há alerta novo de dependência —
  bumps de segurança vão em `fix/security-*` própria, não dentro de feature.
- O compose aplica `migrate` na subida; `makemigrations` é manual:
  `docker compose exec web python manage.py makemigrations` (o dev não
  precisa de Django na máquina). O Dockerfile roda
  `makemigrations --check` — build falha se model mudou sem migration.

## Arquitetura — mapa de módulos

Cada app tem seu `AGENTS.md` com modelo de domínio, convenções
específicas e dívidas do módulo — carregado sob demanda quando você toca
arquivos daquele diretório:

| Diretório | Escopo | Detalhe |
|---|---|---|
| `accounts/` | Auth JWT, usuários, organizações, RBAC (Membership/Role), convites, SSO | [accounts/AGENTS.md](accounts/AGENTS.md) |
| `fcs_parser/` | Upload chunked, parsing FCS, FileData/Parquet/ZIP, subsamples, storage | [fcs_parser/AGENTS.md](fcs_parser/AGENTS.md) |
| `analytics/` | Gates, estatísticas, density/heatmap, propagação, rotas `/internal/` | [analytics/AGENTS.md](analytics/AGENTS.md) |
| `utils/` | Pacote compartilhado (density, internal_auth, validators, mixins) | [utils/AGENTS.md](utils/AGENTS.md) |
| `core/` | Checks de arquitetura AST + baseline + relatório + diff-checks zero-new (ADR-0033/0036) | [core/AGENTS.md](core/AGENTS.md) |
| `pandora/` | Projeto Django (settings, urls raiz, wsgi/asgi) | — |

- Lógica de negócio → `services/` do app (nunca na view).
- **Validação de payload em serializer**, não inline na view (ADR-0009).
  `inline_serializer` do drf-spectacular é só documentação — não valida.
- Permissão explícita + queryset **escopada** (ADR-0014) — as funções de
  escopo do repo vivem em `fcs_parser/permissions.py`.
- Dívidas conhecidas de cada módulo moram no AGENTS.md dele (não usar
  como precedente); a lista completa em `pandora-docs/prd/README.md` →
  "Dívidas registradas".

## Convenções — respeitar o framework

- View magra: `permission_classes` + `get_queryset` **escopado** + serializer.
  Buscar por id sem escopo vira IDOR — use
  `get_object_or_404(experiments_visible_to(self.request.user), id=...)`,
  nunca `Model.objects.get(id=...)` cru (vaza objeto alheio e devolve 500
  em vez de 404).
- Invariantes moram no banco (`UniqueConstraint` condicional em
  `Meta.constraints`), não só em código de view; `IntegrityError` na borda
  vira 400.
- Erros de domínio → `serializers.ValidationError` ou `Response` 4xx com
  `detail`; exceção não tratada nunca é resposta de API.
- Código usado por 2+ apps → `utils/` da raiz; código de um app → dentro
  dele (`services/`, `permissions.py`, `tasks.py`).
- `path()` de id usa `<int:...>` e `name=` quando a rota é referenciada.
- **Timestamps sempre UTC**: `USE_TZ=True` + `TIME_ZONE="UTC"` são fixos —
  banco grava UTC e a API emite ISO-8601 `Z`; a conversão para o fuso do
  usuário é responsabilidade do front. Não mude `TIME_ZONE` nem emita
  datetime naive/formatado em resposta.
- **Cada informação mora num lugar só — taxonomia 4-vias** — código =
  *how* (nomes carregam a semântica: se um humano precisa de comentário
  pra entender o que uma função/argumento faz ou quando dispara, o nome
  está errado — corrija o nome); docstring = contrato (*what*: args,
  retorno, tipos, quirks de lib externa — nunca *why* nem *how*);
  PRD = *why* de produto; ADR = *why* de arquitetura. O remédio é
  semântica, não fragmentação: não quebre um loop claro em helpers pra
  fugir de nomear; extraia só quando o bloco é complexo de verdade.
- **Comentário solto não existe** — se é só pra explicar ou justificar,
  ou o nome basta ou a informação pertence a outra camada da taxonomia.
  Comentário que carrega uma decisão técnica vai pro ADR antes de ser
  apagado, nunca descartado sem registro.

## Regras duras

- **"Pronto" sem teste não existe** — tarefa só se declara concluída depois
  de rodar a verificação; "não testei" vale como "não está pronto". Mexeu
  em permissão, migration, gate/estatística ou contrato de API → o teste
  de regressão faz parte da entrega, não é opcional. Bug que chegou a
  produção vira teste novo + correção, nunca só o patch.
- **Test-first vale pra criação e refactor** — refactor começa fixando o
  comportamento atual num teste de caracterização, antes de tocar o
  código: é ele que prova que o contrato foi preservado. Código tocado
  pelo diff é medido como novo pelos gates de arquitetura (ADR-0033) — a
  baseline congela só o que o diff não tocou.
- **A API nunca deleta** — soft delete (`active=false`) sempre (ADR-0001/0005).
- Nunca commitar `.env`, `uploads/`, `staticfiles/`, `db.sqlite3` ou
  credenciais (o `.gitignore` já cobre).
- `SECRET_KEY`, senhas de banco e SMTP vêm de env/secrets — nunca hardcoded.
- Commits no padrão `feat(escopo):` / `fix(escopo):` (conventional).
- Um MR por PRD; base `main`.
- **Nunca trabalhe direto na `main`** — ao receber um pedido de mudança,
  primeiro `git checkout main && git pull` e crie uma branch
  (`feat/*`, `fix/*`, `refactor/*`, `docs/*`). Commit só na branch.
- **Commits e pushes são do humano** — o agente escreve/edita e
  apresenta; quem commita é o Paulo — o commit é a assinatura de que o
  conteúdo foi revisado.
- **Aprovação nunca é implícita** — "vou revisar" é pendência aberta;
  efeitos externos (cards Trello, PRs, comentários) só com OK explícito.

## Sessões paralelas

Vários agentes podem trabalhar neste repo ao mesmo tempo. **Antes de
codar, leia `docs/TRACKER.md`** — ele lista o que está em andamento, quem
é o responsável e qual área de arquivos cada frente toca. Se a sua
feature conflita com uma linha ativa, pegue outra ou alinhe antes. Ao
assumir trabalho novo, registre sua linha no tracker no mesmo commit;
ao concluir, atualize.

Status de pipeline **não** vive no tracker nem em PRD — fica no Trello,
board "Pandora — Implementações" (skill `task-tracking`): coluna =
andamento, etiqueta = prioridade, checklist do card = aceitação. Ao
assumir feature com card, mova-o para 🔨 Em andamento; ao mergear na
main, 📦 Entregue; 🚀 Em produção só depois de release deployada.

## Documentação

- **PRDs vivem no repo privado `pandora-docs`** (repo irmão:
  `../pandora-docs/prd/BE-XX-*.md`) — este repo é público; o **que** a
  entrega faz fica lá (um PRD por MR).
- `docs/adr/XXXX-*.md` — o **por quê** das decisões de domínio. Antes de
  tocar em modelo de dados, escopo de propagação ou storage, leia os ADRs
  relevantes — especialmente 0005 (nunca deleta), 0006 (identidade
  amostra/subsample) e 0009 (validação em serializers).
- **ADRs sensíveis** (segurança, infra, auth, storage de dado de paciente)
  ficam em `../pandora-docs/adr/backend/` — ex.: 0004 (ZIP fonte de
  verdade), 0014 (queryset escopada), 0022 (pipeline de release). ADR novo
  sensível → lá; ADR de domínio → `docs/adr/` aqui.
- ADR aceito **nunca** é editado: decisão nova = ADR novo com
  `Substitui ADR-XXXX`.
- Endpoints novos: documentar com `@extend_schema` (drf-spectacular).

## Relação com o front

A UI vive em `pandora-front` (React + Vite). PRDs de front são `FE-XX` com
numeração própria; referencie ADRs cruzados por nome
(`pandora-backend/docs/adr/0006`), nunca duplique o texto.
