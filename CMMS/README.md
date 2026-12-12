# CMMS-SENAI

Sistema de gestão da manutenção (CMMS) para a fábrica: inventário hierárquico,
ordens de manutenção com ciclo de vida auditável, dashboards com filtros e
export CSV, telemetria IIoT em JSON bruto, relatórios Power BI, chaves de API e
servidor MCP para assistentes de IA.

Inclui um detector de anomalias treinável na própria aplicação, que roda em
background no CMMS ou como app edge (Windows/Mac) e abre ordens automaticamente.

Aplicação web responsiva, executada localmente com SQLite e publicada num único
**Azure App Service** (SQLite em disco persistente), com pipeline no **Azure DevOps**.

![Dashboard em 1440 px](docs/screenshots/dashboard-1440.png)

## Stack

| Camada | Tecnologia |
| --- | --- |
| Backend | Python 3.13, Django 5.2, Django REST Framework, djoser, SimpleJWT, `uv` |
| Frontend | Vue 3 + TypeScript + Vite, Pinia, Vue Router, PrimeVue, Chart.js, `powerbi-client` |
| Banco | SQLite (local e Azure); PostgreSQL opcional via `DATABASE_URL` |
| IIoT | MQTT (`paho-mqtt`), payload não normalizado em JSON |
| Integrações | Power BI (service principal) e servidor MCP (JSON-RPC sobre HTTP) |
| Testes | pytest + pytest-django + factory_boy / Vitest + Vue Test Utils |
| Deploy | Azure Web App (Linux), Azure DevOps Pipeline, WhiteNoise + Uvicorn |

## Estrutura

```
CMMS/
├── backend/
│   ├── config/                 # settings, urls, asgi, health, SPA fallback
│   ├── apps/
│   │   ├── accounts/           # usuário, perfis, JWT, bloqueio de refresh
│   │   ├── api_keys/           # chaves de API com hash e escopo
│   │   ├── inventory/          # unidades, departamentos, linhas, ativos
│   │   ├── maintenance/        # ordens, histórico, dashboard, CSV
│   │   ├── telemetry/          # fontes IIoT, ingestão MQTT, séries
│   │   └── integrations/       # Power BI, configuração MCP, auditoria
│   ├── tests/                  # 133 testes pytest
│   └── pyproject.toml / uv.lock
├── frontend/
│   ├── src/{api,components,layouts,router,stores,views}
│   ├── server.mjs              # servidor estático opcional (não usado no deploy)
│   └── tests/                  # 65 testes Vitest
├── edge/                       # app edge do detector (Go, sem dependências)
├── infra/
│   ├── provisionar.py          # cria o App Service e faz o 1º deploy (Mac/Windows)
│   ├── deploy.py               # publica uma nova versão
│   └── azure_comum.py          # funções compartilhadas
├── docs/                       # API, telemetria, Power BI, MCP, screenshots
├── openspec/                   # SDD (proposal, specs, design, tasks)
├── scripts/                    # startup, verificação de segredos, screenshots
├── azure-pipelines.yml
└── .env.example
```

## Execução local

Pré-requisitos: **Python 3.13**, **[uv](https://docs.astral.sh/uv/)**, **Node.js 20+** e npm.

### 1. Configuração

```bash
cp .env.example .env
# ajuste SECRET_KEY se quiser; o padrão de desenvolvimento funciona com DEBUG=true
```

### 2. Backend

```bash
cd backend
uv sync --dev
uv run python manage.py migrate
uv run python manage.py seed_demo     # dados de demonstração (somente dev)
uv run python manage.py runserver 127.0.0.1:8000
```

API em `http://127.0.0.1:8000/api/v1/` e health check público em
`http://127.0.0.1:8000/api/v1/health`.

### 3. Frontend

Em outro terminal:

```bash
cd frontend
npm ci
npm run dev
```

Acesse `http://localhost:5173`. O Vite encaminha `/api` e `/mcp` para o backend.

Para servir o frontend **pelo próprio Django** (modo produção local):

```bash
cd frontend
npm run build
cd ../backend
uv run python manage.py runserver 127.0.0.1:8000
```

Acesse `http://127.0.0.1:8000`. O fallback do Vue Router devolve `index.html`
para rotas da SPA e o WhiteNoise entrega os assets em `/static/`. O Django admin
nativo fica em `http://127.0.0.1:8000/django-admin/` para não conflitar com as
rotas administrativas da SPA.

### Usuários de demonstração

Criados por `seed_demo` (troque em qualquer ambiente real):

| E-mail | Senha | Perfil |
| --- | --- | --- |
| `admin@cmms.local` | `Admin@12345` | admin |
| `analista@cmms.local` | `Analista@12345` | analista_manutencao |
| `manutencao@cmms.local` | `Manutencao@12345` | manutencao |
| `operador@cmms.local` | `Operador@12345` | operador |
| `ia-servico@cmms.local` | `Servico@12345` | analista (usuário de serviço) |

## Perfis e permissões

- **admin**: acesso irrestrito, usuários, chaves de API, Power BI e MCP.
- **analista_manutencao**: dashboards gerenciais, inventário, abre/aprova/
  atribui/encerra/reabre/cancela ordens, telemetria.
- **manutencao**: vê ordens, inicia/encerra as suas, assume ordens sem
  responsável; não atribui a terceiros.
- **operador**: vê ordens e abre solicitações; não movimenta nem atribui.

Matriz completa em
[`backend/apps/accounts/README.md`](backend/apps/accounts/README.md). A
autorização é sempre aplicada no backend (o frontend apenas esconde controles).

## Monitoramento MQTT

1. Como ADMIN, abra **Administração > Broker MQTT**, informe a URL WebSocket
   (ex.: `ws://host:80/mqtt`), usuário, senha e salve. A senha é armazenada
   criptografada e o backend conecta/reconecta sozinho.
2. No **Inventário**, selecione um ativo e clique no ícone de Wi-Fi para definir
   o tópico MQTT e as variáveis esperadas.
3. Abra **Monitoramento** para ver o status do broker, os ativos, os últimos
   sinais, o gráfico multivariável e o JSON original.

A conexão e a gravação continuam com o navegador fechado. Use uma única
instância do worker MQTT em produção. Detalhes em
[docs/telemetry.md](docs/telemetry.md).

## Funcionalidades

- **Inventário** com unidade → departamento → linha → ativo e até 5 níveis de
  subativos, `path` materializado, bloqueio de ciclos, exclusão protegida,
  arquivamento e painel de ordens agregadas com origem.
- **Ordens** com número sequencial, prioridade, prazo, responsável, apontamento,
  histórico append-only e transições explícitas.
- **Dashboards** com filtros hierárquicos, autocomplete de ativo/linha,
  paginação, ordenação, seções “atrasadas / vencendo em até 5 dias / no prazo”,
  indicadores e export CSV completo.
- **Dados de produção** com fontes IIoT, status de comunicação, JSON original,
  polling em tempo real, histórico por data e gráficos com lacunas preservadas.
- **Monitoramento MQTT** com broker configurável pela interface, conexão
  WebSocket persistente no backend, tópico por ativo, sinais em tempo real e
  persistência automática das mensagens.
- **Broker MQTT administrável** com senha criptografada, teste de conexão,
  status do worker, tópicos assinados e reconexão automática.
- **Chaves de API** com hash, escopos, expiração, revogação imediata e auditoria.
- **Power BI** incorporado com token gerado no backend (sem segredos no browser).
- **Servidor MCP** habilitável pelo ADMIN, com usuário de serviço, ferramentas de
  leitura/escrita e auditoria.

## Configuração por ambiente

Todas as variáveis estão em [`.env.example`](.env.example). Nenhum segredo é
versionado.

| Variável | Obrigatória | Descrição |
| --- | :-: | --- |
| `SECRET_KEY` | produção | assinatura do Django |
| `DEBUG` | — | `true` local; `false` produção |
| `ALLOWED_HOSTS` | produção | hosts permitidos (CSV) |
| `DATABASE_URL` | produção | `sqlite:////home/data/cmms.sqlite3` (Azure) ou `postgresql://…`; vazio local = SQLite |
| `CORS_ALLOWED_ORIGINS` | dev | origem do Vite |
| `CORS_ALLOW_ALL_ORIGINS` | — | `true` libera qualquer origem (usado na Azure) |
| `CSRF_TRUSTED_ORIGINS` | produção | domínio do Web App |
| `DASHBOARD_DUE_SOON_DAYS` | — | limiar de “vencendo” (padrão 5) |
| `CSV_EXPORT_MAX_ROWS` | — | teto do export (padrão 50.000) |
| `MQTT_WORKER_ENABLED` | deploy | inicia o worker MQTT no processo web (padrão `true`) |
| `MQTT_CREDENTIALS_KEY` | produção | chave estável para criptografar a senha MQTT no banco |
| `MQTT_*` | legado | configuração do comando `ingest_mqtt` e fallback de tópicos |
| `POWERBI_*` | relatórios | service principal e API |
| `TELEMETRY_INACTIVITY_MINUTES` | — | limiar padrão de inatividade |

Em produção, a ausência de `SECRET_KEY`, `ALLOWED_HOSTS` ou `DATABASE_URL`
falha a inicialização com mensagem explícita. O health check não expõe detalhes
internos da conexão.

## Testes e qualidade

```bash
# Backend (124 testes)
cd backend
uv run pytest
uv run ruff check .
uv run ruff format --check .

# Frontend (65 testes)
cd frontend
npm run test
npm run lint
npm run typecheck

# Segredos versionados
python scripts/verify_no_secrets.py .
```

A pipeline executa lint e testes do backend e do frontend, gera o pacote único e
publica apenas em `main`. Falha em qualquer teste
bloqueia a publicação.

## Documentação

- [API de inventário](docs/api/inventory.md)
- [API de ordens e dashboards](docs/api/maintenance.md)
- [API de telemetria](docs/api/telemetry.md)
- [Telemetria e broker MQTT](docs/telemetry.md)
- [Power BI](docs/powerbi.md)
- [MCP](docs/mcp.md)
- [Identidade e permissões](backend/apps/accounts/README.md)
- [Regras do inventário](backend/apps/inventory/README.md)
- [Regras das ordens](backend/apps/maintenance/README.md)

## Responsividade verificada

Capturas reais do app (servido pelo Django, autenticado como admin) em três
larguras. A verificação automatizada também falha se a página inteira tiver
overflow horizontal; as tabelas rolam apenas dentro do próprio contêiner.

| 375 px | 768 px | 1440 px |
| --- | --- | --- |
| ![Dashboard 375](docs/screenshots/dashboard-375.png) | ![Dashboard 768](docs/screenshots/dashboard-768.png) | ![Dashboard 1440](docs/screenshots/dashboard-1440.png) |
| [Inventário 375](docs/screenshots/inventory-375.png) | [Inventário 768](docs/screenshots/inventory-768.png) | [Inventário 1440](docs/screenshots/inventory-1440.png) |
| [Monitoramento 375](docs/screenshots/monitoring-375.png) | [Monitoramento 768](docs/screenshots/monitoring-768.png) | [Monitoramento 1440](docs/screenshots/monitoring-1440.png) |

Tela administrativa do broker: [Broker MQTT 1440](docs/screenshots/admin-mqtt-1440.png) · [375](docs/screenshots/admin-mqtt-375.png).

Para regerar (Chrome instalado):

```bash
cd backend && uv run python manage.py runserver 127.0.0.1:8000
# em outro terminal, com o build feito:
cd frontend && npm run build && node scripts/screenshots.mjs
```

## Deploy no Azure

Um único **Web App Linux** serve a API, o MCP e o frontend compilado na mesma
origem: não há CORS a configurar. O banco é **SQLite em `/home/data`**, disco
persistente do App Service. Configuração permissiva (`ALLOWED_HOSTS=*`, CORS
liberado), adequada ao uso educacional.

Com o Azure CLI logado (`az login`), na pasta `CMMS`:

```bash
python3 infra/provisionar.py      # macOS/Linux
py infra\provisionar.py           # Windows
```

O script tenta regiões e planos em sequência (`B1`, depois `F1` grátis) até um
funcionar, com tempo limite em cada chamada, e no fim imprime a URL, o login do
administrador e o nome do Web App. Para publicar alterações depois:
`python3 infra/deploy.py`. Detalhes e a pipeline: [infra/README.md](infra/README.md).

- Power BI com credenciais somente no backend.
- MCP com usuário dedicado, toggle do ADMIN e auditoria sem credenciais.

## Limitações e verificações externas

O que depende de infraestrutura externa não foi executado neste ambiente:

- geração real de embed token do Power BI (exige tenant/service principal);
- execução da pipeline e deploy em homologação no Azure DevOps/Azure;
- ingestão real de dados da planta: a conexão WebSocket e a autenticação foram
  validadas contra o broker informado e a assinatura de tópicos foi confirmada,
  mas a publicação de teste não foi roteada pelo broker no tópico utilizado
  (provável ACL); a persistência em banco está coberta por testes e pelo fluxo
  de ingestão;
- smoke test de homologação e rollback por redeploy.

O seed de demonstração é bloqueado quando `DEBUG=false` (a menos de `--force`) e
as credenciais de exemplo devem ser removidas de qualquer ambiente real.
