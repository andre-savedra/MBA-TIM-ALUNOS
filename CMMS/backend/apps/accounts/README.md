# Identidade e acesso

## Modelo

- `User` usa **e-mail como `USERNAME_FIELD`** (sem `username`).
- `role` é exatamente um de `admin`, `manutencao`, `operador`,
  `analista_manutencao`; vazio significa “sem perfil” e resulta em `403`.
- Senhas usam o hasher do Django + validadores (`MinimumLengthValidator` 8,
  similaridade, senhas comuns e numéricas).
- `BlockedRefreshToken` é a lista de bloqueio de `jti` (logout e rotação).
- `User.tokens_invalidated_at` invalida todos os refresh emitidos antes de uma
  desativação/redefinição de senha.

## Autenticação

| Fluxo | Endpoint | Observação |
| --- | --- | --- |
| Login | `POST /api/v1/auth/jwt/create/` | access 15 min, refresh 7 dias; refresh também em cookie `httpOnly`/`SameSite=Strict` |
| Refresh | `POST /api/v1/auth/jwt/refresh/` | rotaciona e bloqueia o refresh anterior |
| Logout | `POST /api/v1/auth/jwt/logout/` | grava `jti` bloqueado e limpa cookie |
| Usuário atual | `GET /api/v1/accounts/me/` | perfil + permissões efetivas |
| Alterar senha | `POST /api/v1/accounts/change-password/` | invalida sessões |

Credenciais inválidas → `401` sem revelar se o e-mail existe.

## Matriz de permissões

| Capacidade | admin | analista_manutencao | manutencao | operador |
| --- | :-: | :-: | :-: | :-: |
| `inventory.view` | ✓ | ✓ | ✓ | ✓ |
| `inventory.manage` | ✓ | ✓ | — | — |
| `orders.view` | ✓ | ✓ | ✓ | ✓ |
| `orders.create` | ✓ | ✓ | — | ✓ |
| `orders.transition` | ✓ | ✓ | ✓ | — |
| `orders.manage` (aprovar/editar) | ✓ | ✓ | — | — |
| `orders.assign` | ✓ | ✓ | — | — |
| `orders.close` | ✓ | ✓ | ✓ | — |
| `orders.reopen` | ✓ | ✓ | — | — |
| `orders.cancel` | ✓ | ✓ | — | — |
| `dashboard.view` | ✓ | ✓ | ✓ | ✓ |
| `telemetry.view` | ✓ | ✓ | ✓ | ✓ |
| `telemetry.manage` | ✓ | ✓ | — | — |
| `reports.view` | ✓ | ✓ | ✓ | ✓ |
| `admin.users` | ✓ | — | — | — |
| `admin.apikeys` | ✓ | — | — | — |
| `admin.integrations` | ✓ | — | — | — |

A matriz fica em `apps/accounts/permissions.py` e é consultada no backend em
cada requisição (nunca apenas no frontend).

## Administração de usuários

`/api/v1/accounts/users/` (somente admin; `IsAdmin`):

- listar/criar/editar (e-mail único, perfil obrigatório na criação);
- `POST {id}/deactivate/` — nega acesso imediatamente, invalida refresh e
  registra evento nas ordens abertas do usuário (“sem responsável ativo”);
- `DELETE {id}/` — mesma desativação lógica (histórico preservado);
- `POST {id}/reset-password/` — valida política e invalida sessões;
- `/api/v1/accounts/directory/` — lista enxuta de responsáveis elegíveis para
  `admin`/`analista_manutencao` (usada no seletor de atribuição).

Respostas nunca incluem senha, hash, token ou `tokens_invalidated_at`.

## Testes

`backend/tests/test_accounts.py` cobre login, credenciais inválidas, 401 sem
token, refresh/rotação, logout, desativação, redefinição de senha, 403 por
perfil, cadastro público bloqueado, ausência de dados sensíveis e diretório de
responsáveis.
