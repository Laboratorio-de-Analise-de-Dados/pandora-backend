# AGENTS.md — utils

Pacote compartilhado na raiz — **não é um app Django** (system checks
precisam de app para se registrar; por isso os checks de arquitetura
vivem em `core/`, ADR-0033).

## O que mora aqui

- `density.py` — density/heatmap 2D sobre os eventos do Parquet;
  cache quente `FileBasedCache` em disco (ADR-0004) com **versionamento
  por `file_data`** (`density:ver:<id>`): `invalidate_density` bumpa a
  versão e invalida file + gate heatmaps de uma vez.
- `internal_auth.py` — `InternalServiceView`: auth serviço-a-serviço
  das rotas `/internal/*` (BE-27). Bearer `JUVIA_INTERNAL_TOKEN`
  compartilhado via env, `compare_digest`, **fail-closed** — sem env
  configurada recusa 503, header inválido → 401 sem detalhe que vaze o
  mecanismo. O perímetro real é a rede interna; isto é defesa em
  profundidade.
- `mixins.py` — `SerializerByMethodMixin` (`serializer_map` por método
  HTTP) para ListCreate/RetrieveUpdateDestroy com serializers
  distintos.
- `validators.py` — `experiment_file_extension`: valida `.zip`/`.fcs`
  pelo nome no init do upload — a única validação possível antes dos
  chunks chegarem.

## Quando código novo vem pra cá

- Só quando **2+ apps** consomem. Código de um app fica dentro dele
  (`services/`, `permissions.py`, `tasks.py` do app).
- Sem modelos, sem views, sem lógica de domínio — utils é biblioteca,
  não módulo de negócio.
