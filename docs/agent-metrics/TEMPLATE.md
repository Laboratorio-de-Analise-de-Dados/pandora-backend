# Template — entrada de log de sessão

Copie para `sessions.md` ao fim de cada tarefa (uma linha na tabela +
bloco de detalhe se algo relevante aconteceu). Retroativo pode marcar
`n/d` onde o dado não existir — não invente.

## Linha da tabela

| Data | Tarefa (card/PR) | Tipo | Apps tocados | CTX fim | Gates falhados | Review convenção | Redescoberta |
|---|---|---|---|---|---|---|---|
| AAAA-MM-DD | BE-XX slug (#PR) | feature/fix/refactor/docs/security | lista de diretórios | ~NN% ou 🟢🟡🔴 | AST:N gates:N CI:N | N | baixa/média/alta |

Indicador 1 também cobre o **tamanho das regras always-on** — anotado no
`README.md` (mudou só quando a raiz muda; não vai na linha da sessão).

## Campos

- **Tipo** — classe da tarefa (usado pra parear baseline × depois).
- **Apps tocados** — diretórios com arquivos alterados (`git diff
  --name-only main...HEAD | cut -d/ -f1 | sort -u`).
- **CTX fim** — % de contexto ao fim da sessão (ou zona 🟢 ≤20 / 🟡 ≤40 /
  🔴 >40).
- **Gates falhados** — quantas violações o `check --tag architecture`
  apontou durante a tarefa; warnings do `gates.sh`; steps de CI que
  quebraram no PR.
- **Review convenção** — ciclos de review pedindo ajuste em convenção
  já documentada (não conta discussão de design).
- **Redescoberta** — volume de exploração antes do primeiro edit, por
  revisão de transcript: baixa (foi direto), média, alta (grepou/leu
  muito pra achar onde mexer).

## Bloco de detalhe (opcional — só quando algo relevante)

```markdown
### AAAA-MM-DD — BE-XX
- Observação: o que faltou de doc, qual regra o agente quase violou,
  atrito com tracker/par front-back, etc.
```
