# AGENTS.md — accounts

Auth JWT, usuários, organizações, RBAC (Membership/Role), convites e
identidades sociais.

## Modelo de domínio

- `Organization` — o tenant real (lab/customer). **Nunca derive org de
  domínio de e-mail** — a origem do vínculo é o convite (ADR-0026).
- `User` (`AbstractUser`) — `auth_provider` (local/google/microsoft);
  `merged_into` aponta a conta canônica que absorveu esta num merge
  (BE-30); `is_super_admin` = `is_superuser or is_staff`.
- `Membership` — N:N `User ↔ Organization` com `Role` e `status`
  (active/pending/inactive); `unique_together(user, organization)`. **O
  escopo de leitura/escrita de todo o repo parte daqui** — os querysets
  escopados em `fcs_parser/permissions.py` filtram por membership ativa.
- `Role` — `super_admin` / `org_admin` / `member` (+ M2M com
  `auth.Permission`).
- `Invite` — `token` único + `expires_at`; o aceite é **autenticado**,
  nunca via link anônimo (ADR-0010). E-mail divergente do logado é
  aceitável — o vínculo cai no usuário autenticado (BE-41).
- `SocialAccount` — vínculo user ↔ identidade do IdP; a âncora é
  `(provider, provider_user_id)` — `email` é informativo e pode mudar no
  provider (ADR-0025). Unlink = `active=False`, nunca delete.
- `AuthEvent` — log **append-only** de auditoria (LGPD): só INSERT,
  `summary` pronto pra exibição; nunca editar nem deletar linha.

## Fluxos

- **JWT (SimpleJWT)** — `CustomTokenObtainPairView`/`Serializer` emitem o
  par access/refresh; lifetimes e rotação de refresh em
  `pandora/settings.SIMPLE_JWT` (env `JWT_*`).
- **SSO** — `GoogleAuthInitView`/`MicrosoftAuthInitView` + `Callback`
  para login, variantes `LinkInit` para vincular a uma conta logada;
  `ConfirmSocialLinkView` resolve o conflito "e-mail já cadastrado" com
  confirmação explícita. Providers ativos são anunciados por
  `AuthProvidersConfigView` — Google fica atrás de flag até a ativação
  (ver PRD BE-29).
- **Merge de contas** — `ConfirmMergeView` → `services/merge.py` migra
  memberships, FKs e SocialAccounts; a conta absorvida fica inativa.
- **Convites** — create/resend/accept/decline +
  `MyPendingInvitesView`; envio em `services/send_mail.py`.

## Convenções

- Orquestração fora da view → `services/` (`oauth.py` troca de código e
  validação de `id_token`, `merge.py`, `send_mail.py`).
- Checagens de papel/membership do app → `permissions/has_permission.py`.
- Registro, troca e reset de senha também moram aqui (`RegisterView`,
  `PasswordUpdateView`, `PasswordReset*`).

## ADRs relevantes

- `pandora-docs/adr/backend/0010` — convites sem link, aceite autenticado
- `pandora-docs/adr/backend/0025` — identidade multi-provider (SocialAccount)
- `pandora-docs/adr/backend/0026` — organização não deriva de domínio de e-mail

## Dívidas do módulo

- `CustomTokenObtainPairView` sem `permission_classes` explícito —
  congelado no baseline de arquitetura (ARCH001, ADR-0033); o endpoint
  é público por natureza, mas a permissão deve ser declarada quando tocar.
