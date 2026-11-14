# Proposal

## Why

A fábrica não possui hoje nenhum sistema para registrar, acompanhar e analisar a manutenção dos seus ativos: solicitações circulam por planilhas e mensagens, não há histórico confiável por equipamento e a gestão não consegue enxergar atrasos nem priorizar a fila de trabalho. O `CMMS-SENAI` nasce como aplicação web única (backend + frontend no mesmo repositório) para centralizar esse processo, com rastreabilidade por ativo e visão gerencial em tempo quase real. O repositório está vazio: este change é a construção inicial completa descrita no `AGENTS.md`.

## What Changes

- Cria a estrutura do repositório com backend Django (gerenciado por `uv`, `djoser`) e frontend Vue + TypeScript, shell responsivo e navegação por menus funcionais.
- Configuração por ambiente com `SQLite` local e `PostgreSQL` em produção, sem segredos versionados; deploy preparado para Azure Web App com pipeline no Azure DevOps.
- Autenticação JWT (djoser) e autorização por perfil: `admin`, `manutencao`, `operador`, `analista_manutencao`.
- Inventário hierárquico: unidades fabris, departamentos, linhas de produção e ativos com até 5 níveis de subativos aninhados, com drill-down para as ordens de manutenção de cada item.
- Ordens de manutenção com ciclo de vida completo (solicitação → aprovação/abertura → execução → encerramento), atribuição de responsável, prazo e histórico.
- Dashboards de manutenção com listagem paginada, filtros por unidade fabril/departamento/linha, busca de ativo e linha por autocomplete, seções de ordens em aberto, destaque para prazos a vencer em até 5 dias e export CSV do resultado filtrado.
- Seção de dados de produção: cadastro de ativos conectados via IIoT, ingestão de mensagens de broker MQTT, armazenamento do payload não normalizado em JSON, consulta em tempo real, histórico com filtro de datas e gráficos por variável.
- Chaves de API para sistemas terceiros gerenciadas na tela de ADMIN, com escopo e revogação.
- Tela de ADMIN para habilitar a exposição de um servidor MCP no backend, com usuário dedicado para acesso de IAs.
- Integração com Power BI para incorporar relatórios gerenciais na aplicação.
- Testes unitários no backend e no frontend cobrindo autenticação, permissões por perfil, inventário, ordens, filtros/CSV e ingestão IIoT.

## Capabilities

### New Capabilities

- `platform-foundation`: estrutura do repositório, configuração por ambiente (SQLite local/PostgreSQL em produção), shell responsivo, navegação por menus, tratamento de erros e infraestrutura de testes automatizados.
- `identity-and-access`: autenticação JWT via djoser, cadastro/gestão de usuários e os quatro perfis com suas regras de autorização.
- `api-key-management`: emissão, escopo, rotação e revogação de chaves de API para sistemas terceiros na tela de ADMIN.
- `inventory-management`: unidades fabris, departamentos, linhas de produção e ativos com até 5 níveis de aninhamento, com visualização das ordens vinculadas.
- `maintenance-orders`: solicitações e ordens de manutenção, seu ciclo de vida, atribuição de responsável, prazos e histórico.
- `maintenance-dashboards`: listagem paginada e filtrável das ordens, autocomplete de ativo e linha, seções de ordens em aberto, alerta de prazo de 5 dias e export CSV.
- `production-data`: ativos conectados via IIoT, ingestão MQTT, armazenamento do payload bruto em JSON, consulta em tempo real e histórica com gráficos.
- `powerbi-integration`: incorporação de relatórios do Power BI na aplicação.
- `ai-mcp-access`: habilitação controlada pelo ADMIN de um servidor MCP exposto pelo backend, com usuário dedicado e ferramentas de leitura/escrita do CMMS.

### Modified Capabilities

Nenhuma — projeto novo, sem specs existentes.

## Impact

- **Código**: repositório inteiro, dividido em `backend/` e `frontend/`, mais `openspec/`, configuração de ambiente e pipeline de CI.
- **APIs**: nova API REST versionada (`/api/v1/`) com autenticação JWT, autenticação por chave de API para integrações e endpoint MCP separado.
- **Dependências**: Django, djoser, `uv`, DRF, `paho-mqtt`, SDK MCP do Python; Vue 3, TypeScript, Vite, Pinia, Vue Router, biblioteca de gráficos e de UI; PostgreSQL em produção e SQLite local.
- **Infraestrutura**: Azure Web App (dois serviços ou um serviço com build estático do frontend), Azure DevOps Pipeline, variáveis de ambiente e segredos no Azure.
- **Sistemas externos**: broker MQTT da planta, Power BI Service, clientes MCP (IAs) e sistemas terceiros consumindo a API por chave.
