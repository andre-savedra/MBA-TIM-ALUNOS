# App accounts — identidade, perfis e autorização

## Perfis

| Perfil | Uso |
| --- | --- |
| `admin` | acesso irrestrito, administração de usuários, chaves e integrações |
| `analista_manutencao` | visão gerencial, abre/aprova/atribui/encerra/cancela ordens, gerencia inventário e telemetria |
| `manutencao` | executa ordens, assume para si e inicia/encerra as suas |
| `operador` | consulta ordens e abre solicitações |

A matriz fica em `apps/accounts/permissions.py` (`CAPABILITIES`) e é a **fonte única**: a API
usa `CapabilityPermission` e o frontend recebe a lista de capacidades em `/auth/me/`.

## Capacidades

| Capacidade | admin | analista | manutenção | operador |
| --- | --- | --- | --- | --- |
| `inventory.view` | ✓ | ✓ | ✓ | ✓ |
| `inventory.manage` | ✓ | ✓ | — | — |
| `orders.view` / `orders.create` | ✓ | ✓ | ✓ | ✓ |
| `orders.progress` | ✓ | ✓ | ✓ | — |
| `orders.assign` / `close` / `cancel` / `reopen` | ✓ | ✓ | — | — |
| `dashboard.view` / `export` | ✓ | ✓ | ✓ | ✓ |
| `telemetry.view` | ✓ | ✓ | ✓ | ✓ |
| `telemetry.manage` | ✓ | ✓ | — | — |
| `powerbi.view` | ✓ | ✓ | ✓ | — |
| `powerbi.manage` | ✓ | — | — | — |
| `admin.users` / `admin.apikeys` / `admin.mcp` | ✓ | — | — | — |

## Autenticação

- `POST /api/v1/auth/login/` → `access` (15 min, em memória) e cookie `cmms_refresh` (7 dias,
  `httpOnly`, `SameSite=Strict`).
- `POST /api/v1/auth/refresh/` → rotaciona o refresh e bloqueia o `jti` anterior.
- `POST /api/v1/auth/logout/` → grava o `jti` em `BlockedRefreshToken` e apaga o cookie.
- `GET/PATCH /api/v1/auth/me/` → perfil e capacidades; nome editável pelo próprio usuário.
- Usuário desativado não renova e não autentica; ordens abertas dele ficam sem responsável.

## Administração de usuários

`/api/v1/users/` (somente `admin`): CRUD, `set-password`, `activate` e desativação via
`DELETE`. E-mails são normalizados para minúsculas e únicos; senhas passam pelos validadores do
Django. A rota `/api/v1/users/assignable/` (analista/admin) lista apenas usuários de manutenção
ativos, para a atribuição de ordens.

## Testes

`apps/accounts/tests/`: `test_auth.py`, `test_users.py` e `test_permissions.py` cobrem login,
refresh, logout, desativação, administração e a matriz de permissões.
