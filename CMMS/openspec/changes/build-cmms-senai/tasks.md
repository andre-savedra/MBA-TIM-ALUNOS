# Tasks

## 1. Fundação do repositório e ambientes

- [x] 1.1 Criar a estrutura `backend/` (projeto Django `config`, apps `accounts`, `api_keys`, `inventory`, `maintenance`, `telemetry`, `integrations`) e `frontend/` (Vue 3 + TypeScript + Vite), verificando que os dois projetos instalam dependências e sobem sem erro
- [x] 1.2 Configurar o backend com `uv` (`pyproject.toml`, `uv.lock`) e settings por ambiente lendo `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL` e `CORS_ALLOWED_ORIGINS`, verificando que `uv run python manage.py check` passa em local apontando para SQLite
- [ ] 1.3 Implementar a seleção de banco por ambiente (SQLite local, PostgreSQL via `DATABASE_URL`) e verificar que `migrate` roda em um PostgreSQL de teste
- [x] 1.4 Implementar o endpoint público `/api/v1/health` que reporta API e banco, com teste cobrindo resposta 200 com banco disponível e 503 com banco fora
- [x] 1.5 Configurar `django-cors-headers`, `WhiteNoise` e o fallback de `index.html` para rotas do Vue Router, verificando que o build de `frontend/` é servido pelo backend em modo produção local
- [x] 1.6 Configurar lint e formatação (`ruff` no backend, `eslint` + `vue-tsc` no frontend) e verificar que os comandos de lint passam no código inicial
- [x] 1.7 Configurar as suítes de teste (`pytest` + `pytest-django` com `factory_boy`; Vitest + Vue Test Utils) e verificar que um teste trivial passa em cada camada
- [x] 1.8 Criar `.env.example` cobrindo todas as variáveis usadas, um script de verificação que falha se houver segredo versionado, e o `README.md` com os passos de execução local; verificar seguindo o README em uma pasta limpa

## 2. Backend: identidade, perfis e administração de usuários

- [x] 2.1 Criar o modelo `accounts.User` com `email` como `USERNAME_FIELD`, campo `role` (admin, manutencao, operador, analista_manutencao) e migração inicial, verificando o teste de criação de usuário com e-mail duplicado
- [x] 2.2 Configurar `djoser` + `simplejwt` para login, refresh, logout com bloqueio de `jti` em `BlockedRefreshToken` e política mínima de senha, verificando testes de login válido, credenciais inválidas, refresh e logout
- [x] 2.3 Implementar a matriz `ROLE_PERMISSIONS` e as classes de permissão DRF, com testes cobrindo 401 sem token, 403 por perfil e ausência de dados sensíveis na resposta
- [x] 2.4 Implementar a administração de usuários (listar, criar, editar, desativar, redefinir senha) restrita a `admin`, verificando teste de desativação que invalida o refresh existente
- [x] 2.5 Escrever os testes de permissão por perfil para cada endpoint de contas e documentar o mapa de permissões em `backend/apps/accounts/README.md`

## 3. Frontend: shell responsivo, login e navegação

- [x] 3.1 Implementar o cliente Axios com interceptor de refresh automático (uma tentativa) e armazenamento do access token em memória, verificando teste que simula 401 e renovação
- [x] 3.2 Implementar a tela de login, o store de autenticação (Pinia) e a guarda de rotas, verificando teste de redirecionamento de usuário não autenticado
- [x] 3.3 Implementar o layout com menu lateral funcional (Inventário, Dashboards, Dados de Produção, Relatórios, Administração), versão recolhível em telas pequenas e itens filtrados por perfil, verificando teste de menu oculto para não-admin
- [x] 3.4 Adicionar a biblioteca de componentes de UI escolhida e padronizar tabela, formulário, diálogo e notificações, verificando que os componentes base têm teste de renderização
- [x] 3.5 Verificar a responsividade em 375 px, 768 px e 1440 px, registrando o resultado no `README.md` com captura de tela de cada largura

## 4. Backend: chaves de API

- [x] 4.1 Criar `api_keys.ApiKey` (prefixo, hash, escopos, usuário de serviço, expiração, revogação, último uso) com migração e teste de que o valor em claro não é persistido
- [x] 4.2 Implementar `ApiKeyAuthentication` com comparação em tempo constante, atualização de `last_used_at` e rejeição de chave inválida, expirada e revogada, cobertos por testes
- [x] 4.3 Implementar os endpoints de emissão (valor exibido uma única vez), listagem sem valor, alteração de escopo e revogação, restritos a `admin`, com testes de escopo inválido e revogação imediata
- [x] 4.4 Implementar a classe de permissão por escopo (`HasApiScope`) e aplicá-la nas rotas de integração, verificando teste de 403 por escopo insuficiente
- [x] 4.5 Implementar o registro de auditoria de criação/revogação e garantir que o valor da chave não aparece em logs, verificando com teste de captura de log

## 5. Frontend: administração de chaves de API

- [x] 5.1 Implementar a tela de chaves de API (listar, criar com escopos e expiração, revogar) com exibição única do valor e aviso para guardá-lo, verificando teste do fluxo de criação
- [x] 5.2 Exibir prefixo, escopos, usuário de serviço, expiração e último uso na listagem e tratar revogação com confirmação, verificando teste de que o valor completo nunca é exibido

## 6. Backend: inventário e hierarquia de ativos

- [x] 6.1 Criar os modelos `PlantUnit`, `Department` e `ProductionLine` com validação de vínculo e unicidade de código por nível, verificando testes de código duplicado e departamento em unidade inexistente
- [x] 6.2 Criar `Asset` com `parent`, `depth`, `path` materializado, código de patrimônio único por unidade fabril e situação operacional, verificando testes de quinto nível permitido e sexto nível rejeitado
- [x] 6.3 Implementar o recálculo de `path` em transação ao mover um ativo, rejeitando ciclos e movimentações que ultrapassem cinco níveis, verificando testes dos dois casos
- [x] 6.4 Implementar a exclusão protegida e o arquivamento de nós, verificando testes de bloqueio com descendentes ou ordens e de ativo arquivado fora das listas operacionais
- [x] 6.5 Implementar a agregação de ordens por nó (diretas no ativo, agregadas nos pais) na camada de serviço, verificando teste de unidade fabril que retorna ordens de ativos descendentes com a origem de cada ordem
- [x] 6.6 Escrever os testes de serviço do inventário cobrindo unicidade, profundidade, ciclo e agregação, e documentar as regras em `backend/apps/inventory/README.md`

## 7. Backend: API de inventário

- [x] 7.1 Implementar os endpoints CRUD de unidades fabris, departamentos, linhas e ativos com paginação, mantendo o padrão de resposta do projeto, verificando testes de contrato de cada recurso
- [x] 7.2 Implementar `/inventory/assets/autocomplete` e `/inventory/lines/autocomplete` com mínimo de três caracteres, caminho hierárquico na resposta e exclusão de arquivados, verificando testes de busca, lista vazia e termo curto
- [x] 7.3 Implementar o endpoint de detalhe de nó com ordens agregadas e estado vazio explícito, verificando teste de nó sem ordens retornando lista vazia sem erro
- [x] 7.4 Aplicar autorização por perfil nas escritas e documentar a API de inventário em `docs/api/inventory.md`, verificando que os exemplos documentados executam como escritos

## 8. Frontend: inventário

- [x] 8.1 Implementar a árvore de inventário expansível com busca por nome ou código, verificando teste de expansão de nó e de busca
- [x] 8.2 Implementar o formulário de cadastro e edição de unidades, departamentos, linhas e ativos, com mensagens de erro do backend, verificando teste de código duplicado exibindo erro
- [x] 8.3 Implementar o painel lateral com as ordens do nó selecionado, incluindo a indicação de origem nas ordens agregadas, verificando teste de unidade fabril listando ordens de descendentes
- [x] 8.4 Implementar as ações de arquivar e mover ativo com bloqueio de movimento inválido, verificando teste de movimentação que excede cinco níveis

## 9. Backend: ordens e ciclo de vida

- [x] 9.1 Criar `MaintenanceOrder` (número sequencial, ativo, descrição, prioridade, prazo, situação, responsável, apontamentos) e `OrderEvent` append-only com migração, verificando teste de criação com número único
- [x] 9.2 Implementar `maintenance/services.py` com `ALLOWED_TRANSITIONS` e `transition()`, cobrindo aprovação, início, encerramento, cancelamento e reabertura com as validações da spec, verificando testes de transição válida e inválida
- [x] 9.3 Implementar a atribuição de responsável com regra de que `manutencao` só assume para si, verificando testes de 403 ao atribuir a terceiro e de sucesso ao assumir
- [x] 9.4 Implementar a anotação de prazo (`atrasada`, `vencendo`, `no_prazo`) com limiar configurável e a marcação de encerramento fora do prazo, verificando testes de borda de 4, 5 e 6 dias
- [x] 9.5 Implementar a reatribuição de ordens abertas quando o responsável é desativado, verificando teste que deixa a ordem como "sem responsável ativo"
- [x] 9.6 Cobrir o histórico append-only com testes que impedem edição e remoção de `OrderEvent` e documentar as regras em `backend/apps/maintenance/README.md`

## 10. Backend: API de ordens e dashboard

- [x] 10.1 Implementar `GET /orders` com filtros de unidade, departamento, linha, ativo, situação, responsável e período de prazo, apoiado no caminho hierárquico, verificando testes de filtro individual e combinado
- [x] 10.2 Implementar paginação, ordenação por prazo/prioridade/abertura/número e o bloco `summary` com contagens por seção, verificando testes de consistência entre `count` e `summary`
- [x] 10.3 Implementar `GET /orders/export` com os mesmos filtros e resposta em streaming UTF-8 com BOM, verificando testes de colunas, total exportado maior que a página e CSV sem resultados
- [x] 10.4 Implementar as ações de detalhe, criação, início, encerramento e cancelamento reutilizando os serviços, verificando testes de 403 por perfil e de encerramento sem descrição
- [x] 10.5 Implementar a criação de solicitação para `operador` com validação de ativo existente e não arquivado, verificando testes de sucesso e de ativo inválido
- [x] 10.6 Documentar os endpoints de ordens e dashboard em `docs/api/maintenance.md` e verificar que os exemplos documentados executam

## 11. Frontend: ordens e dashboards

- [x] 11.1 Implementar a tela de listagem de ordens com paginação, ordenação e os filtros hierárquicos sincronizados na URL, verificando teste de filtro aplicado e persistido ao recarregar
- [x] 11.2 Implementar os seletores de ativo e linha com autocomplete (debounce, mínimo de três caracteres, navegação por teclado), verificando testes de sugestões, seleção por Enter e ausência de requisição abaixo do mínimo
- [x] 11.3 Implementar as seções "atrasadas", "vencendo em até 5 dias" e "dentro do prazo" com contagem e estado vazio, verificando testes de renderização por seção
- [x] 11.4 Implementar os cartões de indicadores que acompanham os filtros, verificando teste de indicador zerado no período sem encerramentos
- [x] 11.5 Implementar a ação de exportar CSV com os filtros ativos e tratamento de ausência de dados, verificando teste de chamada ao endpoint com os parâmetros corretos
- [x] 11.6 Implementar as telas de detalhe, criação de solicitação e encerramento de ordem com os campos obrigatórios da spec, verificando testes de validação e de envio

## 12. Backend: telemetria e ingestão MQTT

- [x] 12.1 Criar `TelemetrySource` (ativo, tópico, variáveis esperadas, limite de inatividade) e `TelemetryMessage` (payload JSON, payload bruto, tópico, data de recebimento, status, erro) com índice por fonte e data, verificando teste de preservação de campos extras
- [x] 12.2 Implementar a ingestão com `paho-mqtt` como management command `ingest_mqtt`, com assinatura de tópicos, gravação em lote e backoff exponencial na reconexão, verificando teste de mensagem aceita e de reconexão com broker simulado
- [x] 12.3 Implementar o tratamento de payload inválido e de tópico sem ativo, gravando a ocorrência como rejeitada ou não vinculada, verificando que a ingestão continua após o erro
- [x] 12.4 Implementar o helper `flatten_payload` que extrai variáveis do JSON sem normalizar a escrita, verificando testes com payload aninhado e com tipos mistos
- [x] 12.5 Implementar a sinalização de "sem comunicação recente" com base no limite configurado, verificando teste de fonte inativa
- [ ] 12.6 Documentar em `docs/telemetry.md` a configuração do broker, o contrato de tópicos e o comando de ingestão, verificando que o comando documentado executa localmente contra um broker de teste

## 13. Backend: API de telemetria

- [x] 13.1 Implementar `GET /telemetry/sources` distinguindo conectados e sem conexão, verificando testes de listas e de fonte inativa
- [x] 13.2 Implementar `GET /telemetry/sources/{id}/latest` com parâmetro `since` para polling, verificando testes de retorno de últimas mensagens e de ausência de dados recentes
- [x] 13.3 Implementar `GET /telemetry/sources/{id}/messages` com filtro de datas, validação de intervalo, paginação e total, verificando testes de intervalo válido, inválido e sem dados
- [x] 13.4 Implementar `GET /telemetry/sources/{id}/series` devolvendo a série temporal de uma variável numérica com lacunas preservadas, verificando testes de variável numérica, ausente em parte dos registros e textual
- [x] 13.5 Documentar a API de telemetria em `docs/api/telemetry.md` e verificar que os exemplos executam contra dados de teste

## 14. Frontend: dados de produção

- [x] 14.1 Implementar a tela de ativos conectados com situação de comunicação e busca, verificando teste de listagem e de destaque de fonte sem comunicação
- [x] 14.2 Implementar o painel de tempo real com atualização periódica, pausa e horário do último dado, verificando testes de atualização, pausa e ausência de dados
- [x] 14.3 Implementar a consulta de histórico com filtro de datas, paginação e visualização do JSON original formatado, verificando testes de intervalo e de JSON exibido
- [x] 14.4 Implementar o gráfico de variáveis com seletor e tratamento de lacunas, verificando teste de série com lacuna e de variável não numérica

## 15. Backend: integração com Power BI

- [x] 15.1 Criar `PowerBiReport` (nome, workspace, relatório, perfis autorizados) e a tela/configuração administrativa correspondente na API, verificando testes de cadastro e de campo obrigatório
- [x] 15.2 Implementar o cliente de autenticação por service principal e a geração de embed token com cache em memória abaixo da expiração, verificando teste de token gerado e de credenciais ausentes
- [x] 15.3 Implementar `POST /powerbi/reports/{id}/embed-token` com verificação de perfil e resposta contendo apenas `embed_url`, `embed_token` e `expiration`, verificando testes de 401, 403 e de ausência de segredos na resposta
- [ ] 15.4 Documentar a configuração das variáveis `POWERBI_*` e as permissões necessárias no tenant em `docs/powerbi.md`, verificando que a configuração descrita permite gerar token em ambiente de homologação

## 16. Frontend: relatórios Power BI

- [x] 16.1 Implementar a tela de listagem de relatórios autorizados e a incorporação com `powerbi-client`, verificando teste de renderização do contêiner e de mensagem de erro
- [x] 16.2 Implementar a tela de administração de relatórios (cadastro, edição e permissões por perfil), verificando teste de restrição que remove o relatório do menu de perfis não autorizados
- [x] 16.3 Implementar o tratamento de indisponibilidade com link direto e o modo tela cheia em dispositivos móveis, verificando teste de erro 403 e de relatório indisponível

## 17. Backend: servidor MCP

- [x] 17.1 Criar `McpSettings` (habilitado, escrita habilitada, usuário de serviço) e a API administrativa de configuração, verificando testes de bloqueio ao habilitar sem usuário de serviço e de toggle imediato
- [x] 17.2 Implementar o pacote `mcp_server` com o SDK oficial do Python e a montagem ASGI em `/mcp`, autenticando pela chave de API do usuário de serviço, verificando teste de 401 sem credencial e de recusa com MCP desabilitado
- [x] 17.3 Implementar as ferramentas de consulta (`list_assets`, `list_orders`, `get_dashboard_summary`) delegando às permissões do usuário de serviço, verificando testes de consulta permitida e de negação por perfil
- [x] 17.4 Implementar as ferramentas de escrita (`create_request`, `update_order_status`) condicionadas ao toggle de escrita e às mesmas validações da interface, verificando testes de escrita ativa, escrita desabilitada e dados inválidos
- [x] 17.5 Implementar `McpAuditLog` e a consulta administrativa com filtro por ferramenta e resultado, verificando teste de que credenciais não são registradas
- [x] 17.6 Documentar a conexão de um cliente MCP e a rotação da credencial do usuário de serviço em `docs/mcp.md`, verificando que o passo a passo conecta um cliente de teste em ambiente local

## 18. Integração, pipeline e deploy

- [ ] 18.1 Criar `azure-pipelines.yml` com stages de lint, testes de backend (incluindo execução contra PostgreSQL), testes de frontend, build e deploy, verificando a execução completa em um pull request
- [ ] 18.2 Configurar a variável de grupo com segredos no Azure DevOps/Key Vault e documentar cada variável necessária em `README.md`, verificando que um deploy de homologação sobe com configuração apenas por variáveis
- [ ] 18.3 Configurar o startup do Web App (`migrate`, `collectstatic`, ASGI e comando de ingestão) e documentar a limitação de uma instância na ingestão, verificando o log de inicialização sem erro
- [ ] 18.4 Executar a verificação de integração ponta a ponta em homologação: login com cada perfil, cadastro de unidade/linha/ativo, abertura e encerramento de ordem, dashboard com filtros, export CSV, ingestão de uma mensagem MQTT de teste, relatório Power BI e chamada MCP de consulta
- [ ] 18.5 Registrar no `README.md` o procedimento de rollback por redeploy do artefato anterior e a regra de migrações aditivas, verificando o procedimento em um deploy de homologação

## Workflow follow-up

- Revisar os artifacts com o time antes de iniciar a implementação.
- Arquivar o change (`openspec-archive-change`) somente após todas as tarefas verificadas e o deploy de homologação aprovado.
- Confirmar com a planta o broker MQTT e a convenção de tópicos antes do deploy em produção.
- Confirmar com o responsável de BI o service principal do Power BI e o limite máximo de linhas do export CSV.

## Notas de verificação

Verificado localmente em 2026-11-28:

- backend: 108 testes pytest, `manage.py check`, `ruff check`, `ruff format --check`;
- frontend: 52 testes Vitest, `vue-tsc`, ESLint e build Vite;
- verificação de segredos (`scripts/verify_no_secrets.py`) sem achados;
- SPA e assets servidos pelo Django/WhiteNoise em modo produção local, com
  fallback do Vue Router e health check 503 sem detalhes internos quando o banco
  está indisponível;
- smoke test ponta a ponta local (`scripts/smoke_test.py`): login, inventário,
  ordem, dashboard, CSV, telemetria (ingestão de amostra), usuário de serviço,
  chave de API e chamadas MCP;
- capturas de responsividade em 375, 768 e 1440 px em `docs/screenshots/`, com
  verificação automatizada de ausência de overflow horizontal da página.

Pendências que dependem de infraestrutura externa e por isso permanecem sem
marcação: 1.3 (migrate em PostgreSQL real — o pipeline executa), 12.6 (broker
MQTT real da planta — o comando `--self-test` e os testes de ingestão cobrem a
lógica), 15.4 (tenant/service principal do Power BI) e 18.1–18.5 (execução da
pipeline, deploy e validação em homologação no Azure DevOps/Azure).
