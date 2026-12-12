# CMMS-SENAI

Sistema de gestão da manutenção (CMMS) para a fábrica: inventário hierárquico,
ordens de manutenção com ciclo de vida auditável, dashboards com filtros e
export CSV, telemetria IIoT em JSON bruto, relatórios Power BI, chaves de API e
servidor MCP para assistentes de IA.

Aplicação web responsiva, executada localmente com SQLite e preparada para
publicação no **Azure Web App** com **PostgreSQL** e pipeline no **Azure DevOps**.

![Dashboard em 1440 px](docs/screenshots/dashboard-1440.png)

## Stack

| Camada | Tecnologia |
| --- | --- |
| Backend | Python 3.13, Django 5.2, Django REST Framework, djoser, SimpleJWT, `uv` |
| Frontend | Vue 3 + TypeScript + Vite, Pinia, Vue Router, PrimeVue, Chart.js, `powerbi-client` |
| Banco | SQLite (local) / PostgreSQL (deploy) |
| IIoT | MQTT (`paho-mqtt`), payload não normalizado em JSON |
| Integrações | Power BI (service principal) e servidor MCP (JSON-RPC sobre HTTP) |
| Machine Learning | Detector `rms-z-v1` em Python puro + app edge em Go (paridade testada) |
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
│   ├── tests/                  # 124 testes pytest
│   └── pyproject.toml / uv.lock
├── frontend/
│   ├── src/{api,components,layouts,router,stores,views}
│   ├── server.mjs              # servidor estático + proxy /api e /mcp (Azure)
│   └── tests/                  # 59 testes Vitest
├── infra/
│   ├── main.bicep              # App Service + PostgreSQL (SKUs mínimos)
│   ├── deploy.sh               # deploy completo macOS/Linux
│   └── deploy.ps1              # deploy completo Windows
├── docs/                       # API, telemetria, ML, Power BI, MCP, screenshots
├── edge/                       # app edge em Go (paridade com o motor do backend)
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

## Detector de anomalias (Machine Learning)

Em **Dados de produção**, selecione o ativo e clique em **Machine Learning** (ou
acesse `/ml?asset=<id>`) para treinar um detector `rms-z-v1` em 4 passos: origem dos
dados (histórico ou JSON importado), variáveis e marcação de falhas passadas no
gráfico, treino (limiar, falsos alarmes e ordens históricas) e implantação.

- **Background no CMMS**: cada mensagem MQTT aceita é avaliada; ao confirmar N
  leituras anômalas seguidas (padrão 3), uma ordem de prioridade alta é aberta e
  novos episódios são anotados na ordem aberta.
- **Edge**: baixe um `.zip` com executável Windows/macOS, configure o broker local
  (`127.0.0.1:1883`, TCP) e acompanhe o painel em `http://127.0.0.1:8765`; o app usa
  uma chave de API com escopo `ml:edge` e envia heartbeat e episódios ao CMMS.
- Gráficos e treino entendem variáveis **dentro de listas** do JSON
  (`data[].data.velX`), agrupadas por nível e com busca.

Detalhes do método, da API e do pacote edge em [docs/ml.md](docs/ml.md) e
[docs/api/ml.md](docs/api/ml.md).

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
- **Detector de anomalias (ML)** treinado no CMMS, com marcação de falhas,
  execução em background ou app edge (Windows/macOS) e abertura automática de
  ordem de prioridade alta (com anotação em vez de duplicação).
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
| `DATABASE_URL` | produção | PostgreSQL; vazio local = SQLite |
| `CORS_ALLOWED_ORIGINS` | dev | origem do Vite |
| `CSRF_TRUSTED_ORIGINS` | produção | domínio do Web App |
| `DASHBOARD_DUE_SOON_DAYS` | — | limiar de “vencendo” (padrão 5) |
| `CSV_EXPORT_MAX_ROWS` | — | teto do export (padrão 50.000) |
| `MQTT_WORKER_ENABLED` | deploy | inicia o worker MQTT no processo web (padrão `true`) |
| `MQTT_CREDENTIALS_KEY` | produção | chave estável para criptografar a senha MQTT no banco |
| `MQTT_*` | legado | configuração do comando `ingest_mqtt` e fallback de tópicos |
| `POWERBI_*` | relatórios | service principal e API |
| `TELEMETRY_INACTIVITY_MINUTES` | — | limiar padrão de inatividade |
| `ML_EDGE_DIST_DIR` | edge | diretório dos binários do app edge (padrão `edge/dist`) |
| `CMMS_PUBLIC_BASE_URL` | edge | URL pública no `config.json` do pacote (vazio = host da requisição) |

Em produção, a ausência de `SECRET_KEY`, `ALLOWED_HOSTS` ou `DATABASE_URL`
falha a inicialização com mensagem explícita. O health check não expõe detalhes
internos da conexão.

## Testes e qualidade

```bash
# Backend (156 testes)
cd backend
uv run pytest
uv run ruff check .
uv run ruff format --check .

# Frontend (67 testes)
cd frontend
npm run test
npm run lint
npm run typecheck

# App edge (paridade com o motor do backend)
cd edge && go test ./...

# Segredos versionados
python scripts/verify_no_secrets.py .
```

A pipeline executa lint, testes do backend **contra PostgreSQL**, testes e build
do frontend, build do artefato e deploy apenas em `main`. Falha em qualquer teste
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
| [Machine Learning 375](docs/screenshots/ml-training-375.png) | [Machine Learning 768](docs/screenshots/ml-training-768.png) | [Machine Learning 1440](docs/screenshots/ml-training-1440.png) |

Detalhes do fluxo de ML: [variáveis e marcações](docs/screenshots/ml-variables-1440.png) ·
[treino com limiar e score](docs/screenshots/ml-trained-1440.png) ·
[implantação background/edge](docs/screenshots/ml-deploy-1440.png).

Telas administrativas: [Broker MQTT 1440](docs/screenshots/admin-mqtt-1440.png).

Para regerar (Chrome ou Edge instalado):

```bash
cd backend && uv run python manage.py runserver 127.0.0.1:8000
# em outro terminal, com o build feito:
cd frontend && npm run build && BASE_URL=http://127.0.0.1:8000 node scripts/screenshots.mjs
```

## Deploy no Azure

O deploy simplificado usa **dois Azure Web Apps Linux** (backend e frontend) em
um **App Service Plan F1 gratuito compartilhado** e um **PostgreSQL Flexible
Server B1ms**. As senhas ficam nas **App Settings** dos Web Apps, sem Key Vault.
O F1 é o padrão para funcionar em assinaturas sem cota B1; para Always On (worker
MQTT contínuo) use `APP_SKU=B1` depois de liberar a cota.

### Primeiro deploy — um comando

macOS/Linux:

```bash
chmod +x infra/deploy.sh
./infra/deploy.sh
```

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\deploy.ps1
```

Cada script cria o Resource Group, executa o [Bicep](infra/main.bicep), gera os
segredos localmente, builda frontend/backend e faz o primeiro
`az webapp deploy` dos dois serviços. Ele também imprime as variáveis que devem
ser cadastradas na pipeline.

O pacote do app edge é servido pelo backend a partir de `edge/dist`. Rode
`edge/build.ps1` (Windows) ou `edge/build.sh` (macOS/Linux) antes do deploy para
embutir os binários no artefato do backend — a pipeline já compila e copia
automaticamente na etapa *Build*.

O F1 tem 60 minutos de CPU/dia e **não suporta Always On**: o worker MQTT pode
dormir quando o app fica ocioso. O script tenta automaticamente outras regiões
(`eastus2`, `centralus`, `westus2`, `eastus`) quando a região inicial está sem
cota. Se todas estiverem com cota 0, solicite cota B1/F1 no portal
(`Quotas > App Service`) e rode:

```bash
APP_SKU=B1 ./infra/deploy.sh
```

O frontend é servido com `frontend/server.mjs`, que faz proxy de `/api` e
`/mcp` para o backend. Isso mantém o cookie de refresh same-origin e evita CORS
entre os dois domínios `azurewebsites.net`.

### Pipeline do Azure DevOps

Importe [`azure-pipelines.yml`](azure-pipelines.yml) e cadastre as variáveis
`azureSubscription`, `resourceGroupName`, `backendAppName` e
`frontendAppName` (impressas pelo script). A pipeline roda lint, testes com
PostgreSQL, build dos dois artefatos e deploy em `main`; **não trafega
segredos**, pois as App Settings já foram criadas no Bicep.

Detalhes, comandos Bicep manuais, deploy manual via **Kudu SCM**, SKUs e
diagnóstico: [infra/README.md](infra/README.md#deploy-manual-via-kudu-scm).

### Broker MQTT e ingestão em produção

Configure o broker em **Administração > Broker MQTT**: URL WebSocket, usuário,
senha e tópicos. A conexão é mantida pelo backend, grava as mensagens no banco e
independe do navegador. A senha é criptografada e nunca volta pela API.

Rode em **uma única instância/worker** (`WEBSITE_INSTANCE_COUNT=1`,
`UVICORN_WORKERS=1` ou WebJob dedicado). Com escala horizontal cada instância
receberia as mesmas mensagens e duplicaria a telemetria. Para um processo
dedicado, use `python manage.py mqtt_worker` e desligue o worker do processo web
com `MQTT_WORKER_ENABLED=false`. Detalhes em
[docs/telemetry.md](docs/telemetry.md).

### Migrações e rollback

- **Migrações aditivas**: não remova/renomeie colunas na mesma release. Faça
  expandir → migrar dados → contrair em releases futuras.
- **Rollback**: redeploy do artefato anterior pelo pipeline (ou troca de slot,
  quando disponível). Como as migrações são compatíveis com a versão anterior,
  o código antigo continua funcionando após o rollback.
- O deploy de homologação deve ser validado com o smoke test local descrito
  abaixo antes da promoção.

## Smoke test / verificação ponta a ponta

Com backend e frontend no ar e `seed_demo` executado:

```bash
cd backend
BASE_URL=http://127.0.0.1:8000 \
ADMIN_EMAIL=admin@cmms.local \
ADMIN_PASSWORD=Admin@12345 \
uv run python ../scripts/smoke_test.py
```

O script percorre login, criação de unidade/departamento/linha/ativo, abertura e
encerramento de ordem, dashboard filtrado, export CSV, cadastro de fonte de
telemetria, criação de usuário de serviço + chave de API, habilitação do MCP e
chamada `list_assets`. Power BI real depende de credenciais do tenant.

## Segurança

- Nenhum segredo no repositório; verificação automatizada no CI.
- Senhas apenas com hash; respostas nunca devolvem senha/token de terceiros.
- JWT de acesso em memória; refresh em cookie `httpOnly`/`Secure`/`SameSite=Strict`
  com rotação e lista de bloqueio de `jti`.
- Chaves de API armazenadas como SHA-256, valor exibido uma única vez,
  comparação em tempo constante e revogação imediata.
- Permissões validadas no servidor em toda requisição.
- Power BI com credenciais somente no backend.
- MCP com usuário dedicado, toggle do ADMIN e auditoria sem credenciais.

## Limitações e verificações externas

O que depende de infraestrutura externa não foi executado neste ambiente:

- `migrate` contra um PostgreSQL real (o pipeline executa; localmente só SQLite).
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
