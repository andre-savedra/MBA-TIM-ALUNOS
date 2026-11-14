# Design

## Context

O repositório tem hoje apenas `AGENTS.md` e a configuração do OpenSpec; não há código, banco nem pipeline. O `AGENTS.md` fixa a stack (backend Django gerenciado com `uv` e `djoser`, frontend Vue com TypeScript, SQLite local e PostgreSQL em produção, deploy em Azure Web App via pipeline do Azure DevOps) e pede explicitamente ausência de overengineering com boas práticas. Os requisitos de comportamento estão nas specs deste change (`openspec/changes/build-cmms-senai/specs/`); este documento trata apenas de como implementá-los.

Restrições de design que vêm do ambiente:

- Execução local em Windows, sem Docker obrigatório.
- Deploy em Azure Web App, que roda um processo principal por instância.
- Banco diferente em desenvolvimento (SQLite) e produção (PostgreSQL): as soluções não podem depender de recursos exclusivos de um dos dois.
- Um único repositório, com frontend e backend divididos em pastas.

## Goals / Non-Goals

**Goals:**

- Entregar a primeira versão funcional do CMMS-SENAI com as nove capabilities das specs, implantável na Azure.
- Manter o modelo de dados e as regras de negócio em uma camada única, reutilizada pela API REST, pelo export CSV e pelo servidor MCP.
- Permitir que o mesmo código rode em SQLite e PostgreSQL sem ramificações de lógica de negócio.
- Ter uma pipeline que bloqueia merge quando testes de backend ou frontend falham.

**Non-Goals:**

- Multi-tenant ou escopo de dados por unidade fabril: todos os usuários autenticados veem todas as unidades; a restrição é por perfil.
- Processamento assíncrono com fila (Celery/Redis), WebSocket ou cache distribuído.
- Aplicativo móvel nativo, notificações push e e-mail transacional.
- Integração com ERP, compras, estoque de peças ou apontamento de mão de obra além do registro de horas na ordem.
- Treinamento de modelos ou análise preditiva sobre a telemetria.

## Decisions

### 1. Monorepo com SPA servida pelo próprio backend

Estrutura:

```
CMMS/
  backend/                 # projeto Django, gerenciado por uv
    config/                # settings, urls, asgi/wsgi
    apps/
      accounts/            # usuário, perfis, autenticação JWT
      api_keys/            # chaves de API
      inventory/           # unidades, departamentos, linhas, ativos
      maintenance/         # ordens, histórico, dashboard, export CSV
      telemetry/           # ativos conectados, ingestão MQTT, consultas
      integrations/        # Power BI e configuração do MCP
    tests/                 # testes pytest por app
    pyproject.toml
  frontend/                # Vue 3 + TypeScript + Vite
    src/{api,components,composables,layouts,router,stores,views}
    tests/
  azure-pipelines.yml
  README.md
  openspec/
```

Em produção o backend serve o build estático do frontend com `WhiteNoise` e um fallback que devolve `index.html` para rotas do Vue Router; em desenvolvimento o Vite roda com proxy para `/api` e `/mcp`. Isso evita CORS em produção, reduz o deploy a um único Web App e mantém os comandos de build independentes.

*Alternativas consideradas:* dois Web Apps (API + SPA estática) — mais peças de infraestrutura, CORS obrigatório e dois deploys; Nginx como servidor do frontend — mais um componente para operar.

### 2. Modelo de usuário customizado com campo `role`

`accounts.User` estende `AbstractUser` desde a primeira migração, com `email` como `USERNAME_FIELD`, um campo `role` com as quatro opções e `is_active`. As permissões são expressas por classes DRF que leem o `role` e por uma matriz declarativa `ROLE_PERMISSIONS` no módulo `apps/accounts/permissions.py`, consultada tanto pelas views quanto pela camada de serviço.

*Alternativa considerada:* usar `Group`/`Permission` do Django. É mais flexível, mas para quatro perfis fixos exige administrar grupos em código e cria duas fontes de verdade; o campo explícito é mais direto e testável.

### 3. Autenticação: SimpleJWT via djoser, com refresh em cookie httpOnly

`djoser` cuida de criação de usuário, confirmação e redefinição de senha; `djangorestframework-simplejwt` fornece os tokens. O token de acesso (15 min) fica apenas em memória no frontend; o token de renovação (7 dias) vai em cookie `httpOnly`, `Secure` e `SameSite=Strict`, com endpoint de refresh que rotaciona e invalida o anterior. O logout grava o `jti` do refresh em uma lista de bloqueio no banco (`accounts.BlockedRefreshToken`), garantindo o requisito de logout efetivo. Um cliente de sistema terceiro continua podendo usar o fluxo de token no corpo da resposta.

*Alternativas consideradas:* guardar ambos os tokens em `localStorage` — simples, mas exposto a XSS; sessões em cookie com CSRF do Django — mistura dois modelos de autenticação e complica o consumo por terceiros.

### 4. Chaves de API com hash e escopo

`api_keys.ApiKey` guarda `prefix` (8 caracteres em claro, para identificação), `key_hash` (SHA-256 do valor completo), `scopes` (lista JSON), `service_user` (FK para `User`), `expires_at`, `revoked_at`, `last_used_at`. A autenticação é uma classe DRF `ApiKeyAuthentication` que lê o cabeçalho `X-API-Key`, compara o hash em tempo constante e popula `request.user` com o usuário de serviço, marcando `request.auth_is_api_key`. Permissões por escopo são verificadas por uma classe `HasApiScope` declarada por view.

*Alternativa considerada:* `django-rest-framework-api-key` ou OAuth2 client credentials. A biblioteca adicionaria dependência com menos controle sobre escopo; OAuth2 é desproporcional para o escopo do projeto.

### 5. Inventário: lista de adjacência com caminho materializado

`PlantUnit` → `Department` → `ProductionLine` → `Asset`. `Asset` tem auto-relacionamento `parent`, `depth` (1–5) e `path` (ex.: `/unit-uuid/line-uuid/asset-uuid/`), recalculado na gravação para o próprio nó e seus descendentes. Consultas de subárvore usam `path__startswith`, o que funciona igual em SQLite e PostgreSQL e dispensa recursão em SQL. As validações de profundidade e de ciclo vivem em `inventory/services.py` e são chamadas pelo `save()` do modelo e pela API.

*Alternativas consideradas:* `django-mptt`/`django-treebeard` — resolvem bem, mas adicionam dependência e migrações próprias para um limite fixo de cinco níveis; CTE recursiva — performática, porém exigiria SQL específico por banco para um ganho pequeno nessa escala.

### 6. Ordens: um modelo, transições explícitas e histórico append-only

`maintenance.MaintenanceOrder` concentra solicitação e ordem, distinguidas pelo campo `status` (`solicitada`, `aberta`, `em_execucao`, `encerrada`, `cancelada`). Um dicionário `ALLOWED_TRANSITIONS` em `maintenance/services.py` define as transições válidas; toda mudança passa por `order_service.transition(order, new_status, user, **data)`, que valida a transição, aplica regras (ex.: encerramento exige descrição do serviço, cancelamento exige justificativa) e grava um `OrderEvent` (append-only, sem update/delete expostos). Views REST, export e ferramentas MCP chamam o mesmo serviço, garantindo comportamento idêntico.

*Alternativas consideradas:* `django-fsm` — reduz código, mas esconde as regras em decorators e dificulta mensagens de erro em português; sinais do Django — difíceis de testar e de seguir.

### 7. Prazos calculados na consulta

`due_date` é uma data (não timestamp) e a classificação (`atrasada`, `vencendo`, `no_prazo`) é anotada no queryset com `Case/When` comparando com `today`, em vez de ser persistida. Assim o dashboard nunca mostra estado defasado e o export CSV usa a mesma anotação. O limiar de cinco dias é uma constante de configuração (`DASHBOARD_DUE_SOON_DAYS`, padrão 5).

### 8. Dashboard: endpoints orientados a filtros

`GET /api/v1/orders` aceita `page`, `page_size`, `ordering`, `plant_unit`, `department`, `line`, `asset`, `status`, `assignee`, `due_from`, `due_to` e devolve `{count, results, summary}`; `summary` traz os totais por seção para os cartões, calculados na mesma consulta com `Count(filter=...)`. A busca de ativo e de linha usa `GET /api/v1/inventory/assets/autocomplete?q=` e `.../lines/autocomplete?q=`, com `icontains` e mínimo de três caracteres aplicado no backend. `GET /api/v1/orders/export` recebe os mesmos parâmetros e responde em `text/csv` com streaming (`StreamingHttpResponse`), UTF-8 com BOM para abrir corretamente no Excel.

*Alternativa considerada:* exportar a partir do frontend, montando o CSV no navegador — só exportaria a página carregada e duplicaria a lógica de filtros.

### 9. IIoT: modelo bruto, ingestão desacoplada e leitura por polling

`telemetry.TelemetrySource` descreve a conexão de um ativo (tópico MQTT, variáveis esperadas, limite de inatividade). `telemetry.TelemetryMessage` guarda `source`, `topic`, `received_at`, `payload` (`JSONField`), `raw_payload`, `status` (`accepted`/`rejected`) e `error`, com índice em `(source, received_at)`. Nada é normalizado na escrita: as variáveis dos gráficos são extraídas do JSON na leitura por um helper `flatten_payload(payload)`.

A ingestão roda em um management command (`python manage.py ingest_mqtt`) usando `paho-mqtt`, iniciado pelo script de startup do Web App junto com o servidor ASGI; reconexão com backoff exponencial e gravação em lote de até N mensagens. O comando é idempotente e pode ser executado localmente.

Em tempo real, o frontend consulta `GET /api/v1/telemetry/sources/{id}/latest?since=<timestamp>` a cada poucos segundos (padrão 5 s, pausável), em vez de manter WebSocket.

*Alternativas consideradas:* Django Channels + Redis — entrega push real, mas adiciona Redis e um padrão de deploy que o Web App não oferece de forma simples; normalizar variáveis em tabelas por sensor — contraria o requisito de guardar o dado não normalizado e exigiria migração para cada novo payload.

### 10. Power BI: service principal e token gerado no backend

`integrations.PowerBiReport` guarda nome, `workspace_id`, `report_id` e perfis autorizados. `POST /api/v1/powerbi/reports/{id}/embed-token` valida a permissão do usuário, obtém um token de aplicativo (client credentials, `client_id`/`client_secret`/`tenant_id` em variáveis de ambiente), chama a API de geração de embed token e devolve apenas `{embed_url, embed_token, expiration}`. O cache do token fica em memória do processo com TTL abaixo da expiração. O frontend usa `powerbi-client` para renderizar.

*Alternativas consideradas:* link "publicar na web" — exporia dados sem autenticação; RLS por usuário — exigiria mapeamento de identidade no Power BI e está fora do escopo inicial.

### 11. MCP: aplicação ASGI montada no backend, com toggle do ADMIN

`integrations.McpSettings` (registro único) guarda `enabled`, `write_enabled` e `service_user`. O servidor MCP é construído com o SDK oficial do Python (`mcp`) e montado como sub-aplicação ASGI em `/mcp`, usando o mesmo `django.setup()` e a mesma camada de serviço das views. As ferramentas expostas (`list_assets`, `list_orders`, `get_dashboard_summary`, `create_request`, `update_order_status`) checam `enabled`/`write_enabled` e delegam às permissões do usuário de serviço. A autenticação usa a chave de API do usuário de serviço; cada chamada gera um `McpAuditLog`.

*Alternativa considerada:* processo separado chamando a API REST do CMMS — isola falhas, mas duplica deploy e autenticação; se a montagem ASGI se mostrar problemática no Azure, o mesmo pacote `mcp_server` pode subir como segundo entry point sem alterar as ferramentas.

### 12. Frontend: Vue 3 + Composition API, Pinia, Vue Router e Axios

Organização por domínio: `views/` (uma tela por rota), `components/` (tabela, filtros, autocomplete, gráficos com `apexcharts` ou `chart.js`), `stores/` (auth, filtros, notificações), `api/` (cliente Axios com interceptor que renova o token uma vez e repete a requisição). A UI usa `PrimeVue` ou `Vuetify` para acelerar tabelas, diálogos e formulários; a escolha é feita no início da implementação e registrada no README. Componentes testados com Vitest + Vue Test Utils, com o módulo `api/` mockado.

### 13. Testes

Backend: `pytest` + `pytest-django`, um banco de teste por execução, `factory_boy` para dados; testes de permissão por perfil para cada viewset, e testes de serviço para transições e cálculo de prazo. Frontend: Vitest para componentes e stores, com MSW ou mock de módulo para a API. A pipeline roda lint (`ruff`, `eslint` + `vue-tsc`) antes dos testes.

### 14. Pipeline e configuração de ambiente

`azure-pipelines.yml` com stages: `lint` → `test-backend` (uv sync, pytest) → `test-frontend` (npm ci, vitest, vue-tsc) → `build-frontend` (Vite, artefato `dist/`) → `deploy` (AzureWebApp task). Variáveis sensíveis vêm de variable group ligado ao Key Vault; o app consome `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL`, `MQTT_*`, `POWERBI_*` e `CORS_ALLOWED_ORIGINS`. `collectstatic` e `migrate` rodam no startup do Web App, e o `ALLOWED_HOSTS`/CSRF confiam no domínio do Web App.

### 15. Modelo de dados resumido

| App | Modelos |
| --- | --- |
| accounts | `User`, `BlockedRefreshToken` |
| api_keys | `ApiKey` |
| inventory | `PlantUnit`, `Department`, `ProductionLine`, `Asset` |
| maintenance | `MaintenanceOrder`, `OrderEvent`, `OrderAttachment` (opcional) |
| telemetry | `TelemetrySource`, `TelemetryMessage` |
| integrations | `PowerBiReport`, `McpSettings`, `McpAuditLog` |

## Risks / Trade-offs

- [Servir a SPA pelo Django em um único Web App] → O processo da SPA e o da API compartilham CPU e o deploy reinicia ambos. Mitigação: build leve, `WhiteNoise` + cache de longo prazo nos assets e migração para dois Web Apps se o tráfego crescer.
- [Ingestão MQTT no mesmo processo do Web App] → Em escala horizontal, cada instância consumiria as mesmas mensagens, gerando duplicidade. Mitigação: uma instância dedicada (`WEBSITE_INSTANCE_COUNT=1` documentado) ou mover para um WebJob; a ingestão tolera reprocessamento sem efeito colateral, e a idempotência fica registrada como dívida.
- [SQLite diferente de PostgreSQL] → Comportamentos de ordenação, `JSONField` e concorrência diferem. Mitigação: testes de integração da pipeline rodando também contra PostgreSQL em serviço de CI; evitar SQL específico e usar anotações do ORM.
- [`path` materializado no inventário] → Movimentações de subárvores exigem atualizar descendentes e podem ser custosas. Mitigação: atualização em transação única, com limite de cinco níveis, o que mantém o volume pequeno.
- [Cookie de refresh `httpOnly` com `SameSite=Strict`] → Fluxos de link direto e iframes (Power BI) podem não enviar o cookie. Mitigação: o token de acesso em memória é renovado no carregamento do app via endpoint dedicado; o embed do Power BI usa token próprio.
- [Montagem do servidor MCP no ASGI do Django] → Compatibilidade entre versões do SDK e do servidor ASGI pode exigir ajustes. Mitigação: contrato `mcp_server` isolado, com fallback para processo separado sem mudar ferramentas.
- [Power BI depende de licença e tenant do cliente] → Sem permissão de service principal, a seção fica indisponível. Mitigação: configuração opcional com mensagem de indisponibilidade e link direto; o restante da aplicação não depende disso.
- [Escala da telemetria] → Payloads frequentes por ativo podem crescer rápido. Mitigação: índice por `(source, received_at)`, paginação obrigatória e política de retenção configurável documentada como tarefa operacional.
- [Sem fila assíncrona] → Geração de embed token e export CSV grandes rodam na requisição. Mitigação: streaming no CSV, cache do token do Power BI e limite de linhas por export com aviso.

## Migration Plan

1. Criar a estrutura do repositório, o app Django mínimo e o app Vue, com health check, `.env.example` e testes que passam vazios.
2. Aplicar migrações iniciais com o modelo de usuário customizado; rodar em SQLite local e validar `migrate` em um PostgreSQL de teste.
3. Implementar as capabilities na ordem das dependências: plataforma → identidade → inventário → ordens → dashboards → chaves de API → telemetria → Power BI → MCP.
4. Publicar o primeiro deploy em ambiente de homologação no Azure Web App com banco PostgreSQL, executar `migrate` e smoke tests (login, criação de ordem, dashboard, export).
5. Configurar pipeline com deploy automático em `main` e manual em branches; segredos no Key Vault.
6. Rollback: redeploy do artefato anterior pelo pipeline (deploy slots quando disponíveis); migrações devem ser compatíveis com a versão anterior (aditivas), evitando remoção de coluna na mesma release.

## Open Questions

- Qual broker MQTT e qual convenção de tópicos a planta usa (autenticação, TLS, QoS)? A ingestão já aceita configuração por variável de ambiente, então isso pode ser definido na implantação.
- O tenant do Power BI cederá um service principal com permissão de geração de embed token, ou será necessário usar credenciais de usuário mestre?
- O export CSV precisa de limite máximo de linhas definido pela gestão?
