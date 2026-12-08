# ADR-0033 — Regras de verificação do agente viram gates executáveis

- **Status:** Aceito
- **Data:** 2026-12-08
- **Contexto do código:** `.devin/skills/implementar/SKILL.md`,
  `AGENTS.md`, `.github/workflows/ci.yml`, `core/` (novo app),
  `scripts/gates.sh`

## Contexto

Os quality gates do backend são um checklist em prosa na skill
`implementar` — security gates e regras de banco que o agente deve
lembrar de aplicar antes de concluir uma tarefa. Prosa de verificação
tem dois custos: ocupa contexto o tempo todo (degrada conforme a
sessão cresce) e produz declaração em vez de evidência — não há output
com arquivo:linha do que foi conferido. A base legada já viola regras
que um gate mediria (ex.: `.delete()` em `analytics/views.py:263` e
`:894`), então gate novo não pode nascer falhando na dívida.

## Decisão

Regra que só **verifica resultado** vira script; regra que muda
**como** se escreve continua prosa. Concretamente:

- Checks AST (view sem `permission_classes`, `Model.objects.get` cru
  em view, `.delete()` fora de services/admin) viram Django system
  checks num app novo `core`, registrados com tag `architecture` —
  rodam dentro do `manage.py check` que já existe no CI/local.
- Os checks medem a base toda com **baseline congelado**: violações
  existentes são listadas num arquivo-baseline versionado e o check
  falha só em violação nova. Nascen **fail** — são regras duras
  existentes.
- Coverage de diff (≥80%), complexidade (xenon ≤ B) e scan de
  segredos rodam em `scripts/gates.sh` + step próprio no CI e nascem
  **warning**; promoção a fail é manual, após observar ruído.
- Mensagem de erro do gate carrega a regra violada + o ADR de origem
  — o contexto da regra passa a ser lazy-loaded pelo output, não por
  prosa always-on.
- A mesma tese norteia o irmão BE-52: conhecimento que só é
  relevante num módulo vira `AGENTS.md` lazy-loaded por app em vez de
  prosa global.

## Alternativas consideradas

### A) Tudo dentro do `manage.py check`

Coverage e complexidade exigem rodar a suíte de testes/ferramenta
externa — não cabem em system check. Ficariam de fora ou exigiriam
gambiarras.

### B) Tudo em script separado (`manage.py gate` / `gates.sh`)

Perde o "sobe de graça": os checks AST deixariam de rodar no
`manage.py check` que CI e Dockerfile já executam, e dependeriam do
agente lembrar de um comando novo — mesmo problema da prosa.

### C) Checks AST medindo só o diff

System check não conhece o diff da branch. Exigiria tirar o AST do
`manage.py check` e inflar o script com lógica de diff de AST. O
baseline congelado resolve o problema real (dívida legada) com menos
máquina.

### D) Manter tudo em prosa

Status quo — é o custo de contexto e a ausência de evidência que
motivam a mudança.

## Consequências

- Verificação vira evidência fresca com arquivo:linha, e as regras
  duras passam a bloquear de fato (hoje dependem de memória).
- A skill `implementar` e o `AGENTS.md` encolhem para julgamento +
  apontar o comando — menos prosa always-on.
- Baseline é dívida rastreada: cada linha é uma violação a pagar;
  regenerá-la escondendo violação nova é anti-padrão a vigiar em
  review.
- Warnings de coverage/complexidade/segredos geram ruído até a
  promoção a fail — monitorar se estão sendo ignorados.
- Novas dependências de tooling (coverage, diff-cover, radon, xenon)
  entram no requirements — cadência de bump passa a cobri-las.
