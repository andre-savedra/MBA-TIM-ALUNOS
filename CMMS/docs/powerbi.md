# Integração com Power BI

## Modelo de segurança

O navegador **nunca** recebe `client_secret` nem token de aplicativo. O backend:

1. valida o perfil do usuário e a permissão do relatório;
2. obtém um token de aplicativo via client credentials (service principal);
3. chama `GenerateToken` na API do Power BI;
4. devolve somente `embed_url`, `embed_token` e `expiration`.

Tokens ficam em cache em memória abaixo da expiração.

## Configuração no Azure AD / Power BI

1. Registre um aplicativo no Microsoft Entra ID e crie um segredo de cliente.
2. No Power BI, habilite **“Allow service principals to use Power BI APIs”** nas
   configurações do locatário (admin do Power BI).
3. Adicione o service principal como **membro** (ou admin) do workspace que
   contém os relatórios.
4. Conceda as permissões de API necessárias para leitura de relatórios e geração
   de embed token (ex.: `Report.Read.All`; ajuste conforme RLS/datasets).
5. Copie `tenant_id`, `client_id`, `workspace_id` e `report_id`.

Variáveis (nunca versionadas):

```dotenv
POWERBI_TENANT_ID=<tenant-id>
POWERBI_CLIENT_ID=<client-id>
POWERBI_CLIENT_SECRET=<segredo-do-app>
POWERBI_WORKSPACE_ID=<workspace-id-padrao>
POWERBI_API_BASE=https://api.powerbi.com/v1.0/myorg
POWERBI_AUTHORITY=https://login.microsoftonline.com
```

## Cadastro dos relatórios

No CMMS, **Administração > Relatórios Power BI**:

- `name`: nome exibido;
- `workspace_id`: workspace do relatório;
- `report_id`: id do relatório no Power BI;
- `authorized_roles`: perfis que podem visualizar;
- `is_active`: permite esconder sem excluir.

A API nega listagem/incorporação para perfis não autorizados (`403`).

## Fluxo de incorporação

```
POST /api/v1/powerbi/reports/{id}/embed-token
Authorization: Bearer <access token>
```

`200`:

```json
{
  "embed_url": "https://app.powerbi.com/reportEmbed?reportId=…&groupId=…",
  "embed_token": "…",
  "expiration": "2026-11-28T12:30:00+00:00"
}
```

- `401` sem autenticação;
- `403` perfil sem permissão;
- `503` credenciais não configuradas (mensagem amigável, sem detalhes técnicos);
- `502` Power BI indisponível/recusou o token (frontend oferece link direto);
- `409` relatório inativo.

O frontend usa `powerbi-client` e permite tela cheia em dispositivos móveis.

## Verificação em homologação

A geração real de token depende de um tenant e de um service principal com
licença/permissões. Em ambiente sem essas credenciais a seção exibe
indisponibilidade e o restante do CMMS continua funcionando. Para validar em
homologação, configure as variáveis acima e abra um relatório autorizado; a
resposta esperada é `200` com os três campos e o relatório renderizado.

> Esta verificação externa não foi executada no ambiente de desenvolvimento
> local; os testes automatizados cobrem sucesso, 401, 403, 404, 502 e 503 com
> respostas simuladas da API do Power BI.
