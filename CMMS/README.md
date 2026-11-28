# CMMS-SENAI

Sistema de gestão da manutenção (CMMS) para a fábrica: inventário hierárquico, ordens de
manutenção com prazo e histórico, dashboards com exportação, telemetria IIoT em tempo real,
relatórios do Power BI e acesso controlado por IA via MCP.

Aplicação web responsiva, executada localmente com SQLite e preparada para publicar no
Azure Web App com PostgreSQL.

## Stack

| Camada | Tecnologia |
| --- | --- |
| Backend | Python 3.13, Django 5.2, Django REST Framework, djoser, SimpleJWT, `uv` |
| Frontend | Vue 3, TypeScript, Vite, Pinia, Vue Router, PrimeVue, Chart.js |
| Banco | SQLite (local) e PostgreSQL (deploy) |
| Integrações | MQTT via TCP/WebSocket (configurado no ADMIN), Power BI (service principal), servidor MCP |
| Testes | pytest + pytest-django + factory_boy; Vitest + Vue Test Utils |

## Funcionalidades

- **Inventário** hierárquico (unidade → departamento → linha → ativo, até 5 níveis), com foto do
  ativo e ordens agregadas por nó.
- **Ordens de manutenção** com ciclo de vida, atribuição, prazos, histórico e encerramento.
- **Dashboard** com filtros, autocomplete, seções de prazo, indicadores e export CSV.
- **Tela do ativo** com foto, dados e gráfico MQTT do período (variável selecionável) e export
  JSON dos dados filtrados.
- **Produção (IIoT)** com conexão MQTT via WebSocket/TCP configurada no ADMIN, tempo real,
  histórico e gráficos.
- **Administração**: usuários, chaves de API, Power BI, conexão MQTT e servidor MCP.

## Estrutura

```
CMMS/
  backend/                  # projeto Django
    apps/accounts           # usuários, perfis, autenticação JWT
    apps/api_keys           # chaves de API para terceiros
    apps/inventory          # unidades, departamentos, linhas e ativos (5 níveis)
    apps/maintenance        # ordens, histórico, dashboard e CSV
    apps/telemetry          # fontes IIoT, ingestão MQTT e séries
    apps/integrations       # Power BI, configuração e auditoria do MCP
    config/                 # settings, urls, asgi/wsgi
  frontend/                 # SPA Vue 3 + TypeScript
    src/api                 # clientes HTTP
    src/components          # tabelas, filtros, árvore, autocomplete
    src/views               # telas
    tests                   # testes Vitest
  docs/                     # documentação técnica
  openspec/                 # planejamento (specs, design, tasks)
  scripts/                  # verificação de segredos, startup e captura de telas
  azure-pipelines.yml
```

## Pré-requisitos

- Python 3.13 e [uv](https://docs.astral.sh/uv/)
- Node.js 20 ou superior (testado com Node 26) e npm
- Nenhum serviço externo é necessário para rodar localmente: o SQLite é criado no primeiro `migrate`.

## Como rodar localmente

### Backend

```bash
cd backend
cp .env.example .env          # ajuste se necessário
uv sync                       # instala as dependências e cria .venv
uv run python manage.py migrate
uv run python manage.py seed_demo   # dados de demonstração (opcional)
uv run python manage.py runserver
```

A API responde em `http://127.0.0.1:8000/api/v1/` e a saúde em `/api/v1/health`.

### Frontend

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 com proxy para /api e /mcp
```

Para servir o build pelo próprio Django (modo produção local):

```bash
cd frontend && npm run build
cd ../backend && uv run python manage.py collectstatic --noinput
uv run python manage.py runserver
```

O Django serve o `frontend/dist` na raiz e mantém a API em `/api/v1/`.

### Credenciais de demonstração

O comando `seed_demo` cria (senha `SenhaForte#2024`, configurável por `DEMO_PASSWORD`):

| Perfil | E-mail |
| --- | --- |
| Administrador | `admin@senai.br` |
| Analista de manutenção | `analista@senai.br` |
| Manutenção | `manutencao@senai.br` |
| Operador | `operador@senai.br` |

O seed também cria a hierarquia Unidade Fabril 1 → Usinagem → Linha de Montagem/Embalagem,
ativos aninhados em três níveis, cinco ordens em situações e prazos diferentes e uma fonte
de telemetria com 24 mensagens.

## Testes

```bash
# Backend (167 testes)
cd backend && uv run pytest

# Frontend (36 testes)
cd frontend && npm run test

# Lint e tipos
cd backend && uv run ruff check .
cd frontend && npm run lint && npm run typecheck
```

## Variáveis de ambiente

Todas as configurações sensíveis vêm do ambiente (ou de `backend/.env`, não versionado).
A lista completa e comentada está em [`backend/.env.example`](backend/.env.example).

| Variável | Uso | Padrão |
| --- | --- | --- |
| `DEBUG` | modo de desenvolvimento | `True` |
| `SECRET_KEY` | assinatura de tokens e sessões | obrigatória em produção |
| `ALLOWED_HOSTS` | hosts aceitos | `localhost,127.0.0.1` |
| `DATABASE_URL` | URL do PostgreSQL | vazio → SQLite |
| `CORS_ALLOWED_ORIGINS` | origens permitidas no dev | `http://localhost:5173` |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | validade dos tokens | `15` / `7` |
| `REFRESH_COOKIE_SECURE` | cookie de refresh apenas HTTPS | `False` em dev |
| `DASHBOARD_DUE_SOON_DAYS` | janela de "vencendo" | `5` |
| `INVENTORY_MAX_ASSET_DEPTH` | níveis de ativos | `5` |
| `MQTT_EMBEDDED_SUPERVISOR` | supervisor MQTT dentro do processo | `True` |
| `POWERBI_*` | service principal do Power BI | vazio (seção indisponível) |
| `MCP_DEFAULT_ENABLED` | MCP habilitado ao instalar | `False` |

O **broker MQTT não usa variáveis de ambiente**: host, credenciais, filtro de tópicos e QoS são
configurados em Administração → MQTT / IIoT e aplicados pelo supervisor do backend em segundos.

Em produção use um cofre (Azure Key Vault) e a variável `SECRET_KEY` obrigatória: a aplicação
recusa iniciar sem ela quando `DEBUG=False`.

## Segurança

- Senhas apenas como hash do Django; nenhuma API devolve senha, hash ou token de terceiros.
- Token de acesso em memória no navegador; refresh em cookie `httpOnly`, `SameSite=Strict`,
  com rotação e bloqueio do `jti` no logout.
- Chaves de API armazenadas como SHA-256, exibidas uma única vez, com escopo, expiração e
  revogação imediata.
- Autorização validada no backend por perfil (`admin`, `manutencao`, `operador`,
  `analista_manutencao`), independentemente do que a interface mostra.
- `scripts/check-secrets.ps1` falha se encontrar credenciais versionadas.

## Integrações

- **IIoT / MQTT**: `docs/telemetry.md` — conexão WebSocket/TCP configurada em Administração,
  supervisor que mantém a conexão viva, gráfico por período na tela do ativo e export JSON.
- **Power BI**: `docs/powerbi.md`
- **Servidor MCP**: `docs/mcp.md`
- **APIs REST**: `docs/api/inventory.md`, `docs/api/maintenance.md`, `docs/api/telemetry.md`

## Responsividade

A interface foi verificada em 375 px, 768 px e 1440 px. As capturas estão em
`docs/screenshots/`:

- `login-*.png` e `dashboard-*.png` — geradas por `cd frontend && node scripts/screenshots.mjs`
- `ativo-*.png` — tela do ativo com foto e gráfico MQTT, gerada por
  `node scripts/screenshot-asset.mjs <asset-id>`

Ambos usam o Microsoft Edge instalado e exigem o backend em execução em `http://127.0.0.1:8000`.

## Deploy e operação

A pipeline `azure-pipelines.yml` executa, nesta ordem: lint, testes do backend (incluindo uma
execução contra PostgreSQL), testes do frontend, build do frontend e deploy no Azure Web App.
Segredos vêm de um variable group ligado ao Key Vault; o `SECRET_KEY` e a `DATABASE_URL` nunca
ficam no repositório.

No startup do Web App (`scripts/startup.sh`):

1. `python manage.py migrate`
2. `python manage.py collectstatic --noinput`
3. `gunicorn config.wsgi` para a API/SPA — o **supervisor MQTT** roda embutido no processo e
   aplica a configuração salva pelo ADMIN.

> Com **um** worker/instância, o supervisor embutido é suficiente. Com escala horizontal,
> defina `MQTT_EMBEDDED_SUPERVISOR=False` e rode `python manage.py ingest_mqtt` em um processo
> dedicado (`scripts/ingest.sh`), para que apenas um consumidor mantenha a conexão e não haja
> mensagens duplicadas.

### Rollback

O deploy anterior fica disponível como artefato da pipeline; o rollback é um redeploy desse
artefato (ou troca de slot quando habilitado). As migrações seguem a regra **aditiva**: a
release N não remove colunas nem tabelas usadas pela release N-1, permitindo voltar uma versão
sem restaurar banco.

## Planejamento

Os requisitos, decisões e o checklist de implementação estão em `openspec/changes/build-cmms-senai/`.

Situação do checklist: **84 de 90 tarefas concluídas e verificadas localmente**. As 6 restantes
dependem de recursos que não existem neste ambiente e devem ser executadas na primeira
publicação:

| Tarefa | Pendência |
| --- | --- |
| 15.4 | Gerar embed token do Power BI em homologação (exige tenant/service principal) |
| 18.1 | Executar a pipeline completa em um pull request no Azure DevOps |
| 18.2 | Subir o deploy de homologação com variáveis do Key Vault |
| 18.3 | Conferir o log de inicialização do Web App (`scripts/startup.sh`) |
| 18.4 | Verificação ponta a ponta em homologação |
| 18.5 | Validar o rollback em um deploy real |

Tudo o que é verificável localmente foi executado: 134 testes de backend, 29 de frontend,
lint, tipos, build de produção, E2E via API (login por perfil, inventário, ordens, CSV,
telemetria, MCP sobre ASGI) e capturas de tela em três larguras.
