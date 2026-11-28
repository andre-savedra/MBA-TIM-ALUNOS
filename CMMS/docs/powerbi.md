# Integração com Power BI

Os relatórios gerenciais são incorporados à aplicação com **embed token** gerado no backend.
Nenhum segredo do Power BI chega ao navegador.

## Variáveis de ambiente

| Variável | Descrição |
| --- | --- |
| `POWERBI_TENANT_ID` | tenant do Azure AD |
| `POWERBI_CLIENT_ID` | app registration (service principal) |
| `POWERBI_CLIENT_SECRET` | segredo do app registration |
| `POWERBI_API_URL` | padrão `https://api.powerbi.com/v1.0/myorg` |
| `POWERBI_AUTHORITY_URL` | padrão `https://login.microsoftonline.com` |

Sem as três primeiras, a seção de relatórios fica indisponível e a API responde `503` com
mensagem amigável — o restante do CMMS continua funcionando.

## Preparar o tenant

1. Crie um app registration no Azure AD e um segredo de cliente.
2. No Power BI, habilite o acesso da entidade de serviço nas configurações do tenant
   (*Developer settings → Allow service principals to use Power BI APIs*).
3. Adicione a entidade de serviço como **membro ou administrador** do workspace dos relatórios.
4. Conceda as permissões de API do Power BI necessárias (`.default` do
   `https://analysis.windows.net/powerbi/api`).
5. Cadastre o relatório no CMMS (tela Administração → Power BI) informando `workspace_id`
   e `report_id`, ambos obtidos na URL do relatório no Power BI Service.

## Como funciona

1. `POST /api/v1/powerbi/reports/{id}/embed-token/` valida o perfil do usuário.
2. O backend obtém um token de aplicativo (client credentials) e chama
   `GenerateToken` no workspace/relatório — ambos com cache em memória abaixo da expiração.
3. A resposta contém apenas `embed_url`, `embed_token`, `expiration`, `report_id` e
   `workspace_id`.
4. O frontend incorpora o relatório com `powerbi-client`.

## Permissões

`PowerBiReport.allowed_roles` lista os perfis autorizados. Lista vazia significa **todos os
perfis com capacidade `powerbi.view`** (admin, analista e manutenção). O operador não acessa a
seção de relatórios.

## Falhas previstas

| Situação | Comportamento |
| --- | --- |
| Credenciais ausentes | `503` com orientação para configurar |
| Relatório indisponível no Power BI | `502`; a tela mostra aviso e link direto |
| Perfil sem acesso | `403`, nenhum token é gerado |
| Token expirado | o frontend solicita novo token ao reabrir o relatório |
