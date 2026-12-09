# Backend conventions — Trello "Pandora — Implementações"

Board gerenciado via MCP server `trello`. Sem board default: sempre
passar `boardId`. **IDs de board/listas/etiquetas/cards-base NÃO ficam
aqui** — este repo é público; estão no manifesto privado apontado por
`tracking.private_config` em `.agents/config.yml`
(`../pandora-docs/tracking/pandora-board.yml`). Leia os IDs de lá.

## Item

Um item é um **card** Trello, criado/atualizado via MCP `trello`. Card
novo de feature = descrição com link do PRD
(`https://github.com/Laboratorio-de-Analise-de-Dados/pandora-docs/blob/main/prd/<arquivo>.md`)
+ checklist "Acceptance Criteria" quando fizer sentido. Descrição mínima:
1ª linha `**Feature:** <nome> — par front/back: [<card irmão>](url)` +
ponteiro pro PRD (+ bloqueador se houver).

## Pipeline (colunas, esquerda → direita)

`Discovery → Backlog → Em andamento → Entregue → Testes → Em produção`.

- **Discovery**: item sai daqui quando tem definição suficiente (PRD ou
  escopo claro na descrição) → Backlog do repo correspondente.
- **Backlog é dividido por repo**: este repo usa **📥 Backlog — Back**
  (também compartilhado com juvia); o front usa 📥 Backlog — Front.
- **📦 Entregue** = mergeado na `main` / release publicada.
- **🧪 Testes** = verificação manual/E2E pendente antes de produção.
- **🚀 Em produção** = release deployada + verificada — conferir com
  `gh release list` + `gh run list --workflow release.yml` (pipeline na
  skill `release`, ADR-0022).
- **Arquivo morto** = histórico de quarters entregues — não é fila.
- Coluna 📖 Docs — legendas: cards-base de capa e legendas — **não são
  tasks**, não mover nem tratar como trabalho.

## Prioridade (eixo 1) = etiquetas de urgência

`Urgente / Muito Importante / Importante / Baixa` (mais `Planejamento`,
`Ideias`). Etiquetas de **categoria** (`estacionado`, `dívida técnica`,
`roadmap`) são legado — remover ao tocar o card e garantir a capa
correspondente. `update_card_details` com `labels` **substitui** o
array — sempre reenvie as etiquetas de urgência que o card já tem.

## Categoria (eixo 2) = capa do card

| Capa      | Categoria      | Significado                                  |
| --------- | -------------- | -------------------------------------------- |
| azul/sky  | roadmap        | Escopo planejado de produto                   |
| rosa      | dívida técnica | Refactor, limpeza, hardening                  |
| cinza     | arquivado      | Estacionado por decisão — retoma com gatilho  |
| laranja   | fazer agora    | Pendência do ciclo — substitui a antiga coluna |

O MCP não seta `cover.color` em card existente. Workaround provado:
`copy_card` de um **card-base** da coluna 📖 Docs (IDs no manifesto
privado) preserva a capa — copie e edite nome/descrição. Para corrigir
capa de card existente: copiar o card-base com o conteúdo do original,
ajustar etiquetas e arquivar o antigo (o link muda — avisar o usuário).

## Aceitação

Checklist **"Acceptance Criteria"** do card — os critérios do PRD são
espelhados lá e marcados conforme verificados. Em PRD/ADR, critério é
texto, nunca checkbox.

## Pares cross-repo

Feature full-stack = **um card por repo** (front no Backlog — Front,
back aqui), ligados pela linha `**Feature:**` na descrição — nunca card
misto "FE-xx + BE-yy".

## Reporte incremental

Assumir → 🔨 Em andamento; PR aberto → comentário com link + ✅ nos
critérios verificados; merge → 📦 Entregue + comentário (branch/PR);
release deployada + smoke ok → 🚀 Em produção. Bug/dívida achada no
caminho → card novo no Backlog — Back, capa rosa, referência ao PRD/PR.
