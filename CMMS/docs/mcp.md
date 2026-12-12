# Servidor MCP para assistentes de IA

O CMMS expõe um endpoint MCP em `POST /mcp` (JSON-RPC 2.0 sobre HTTP), servido
pelo mesmo ASGI do Django. O acesso é controlado pelo ADMIN e autenticado com a
chave de API de um **usuário de serviço dedicado**.

## 1. Criar o usuário de serviço

Em **Administração > Usuários**, crie um usuário com:

- perfil `analista_manutencao` (ou outro definido pelo ADMIN);
- **“Usuário de serviço dedicado (IA/integrações)”** marcado;
- nunca use a conta de uma pessoa.

## 2. Emitir a chave de API

Em **Administração > Chaves de API**, emita uma chave para esse usuário com os
escopos necessários (`inventory:read`, `orders:read`, `orders:write`...). O valor
completo aparece **uma única vez**.

## 3. Habilitar o MCP

Em **Administração > Servidor MCP**:

- selecione o usuário de serviço;
- habilite “Servidor MCP habilitado”;
- habilite “Ferramentas de escrita” se a IA puder criar/movimentar ordens.

Sem usuário de serviço, a habilitação é bloqueada (`400`). Desabilitar tem
efeito imediato, sem reinício.

## 4. Conectar um cliente

Endpoint: `https://<seu-dominio>/mcp` (local: `http://127.0.0.1:8000/mcp`).

Cabeçalho de autenticação: `X-API-Key: <chave>` (ou
`Authorization: Bearer <chave>`).

Exemplo de configuração de cliente MCP com transporte HTTP:

```json
{
  "mcpServers": {
    "cmms-senai": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {
        "X-API-Key": "<chave-do-usuario-de-servico>"
      }
    }
  }
}
```

Teste manual com `curl`:

```bash
curl -s http://127.0.0.1:8000/mcp \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <chave>" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'

curl -s http://127.0.0.1:8000/mcp \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <chave>" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

curl -s http://127.0.0.1:8000/mcp \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <chave>" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"list_orders","arguments":{"status":"aberta","limit":10}}}'
```

## Ferramentas

| Ferramenta | Tipo | Permissão exigida |
| --- | --- | --- |
| `list_assets` | leitura | `inventory.view` |
| `list_orders` | leitura | `orders.view` |
| `get_dashboard_summary` | leitura | `dashboard.view` |
| `create_request` | escrita | `orders.create` + escrita habilitada |
| `update_order_status` | escrita | `orders.transition` + escrita habilitada |

As ferramentas reutilizam os mesmos serviços da API REST (transições, prazos,
validação de ativo e histórico). Perfil sem permissão retorna `isError: true`
sem devolver dados.

## Rotação e revogação

1. Revogue a chave atual em **Chaves de API**.
2. Crie uma nova chave para o mesmo usuário de serviço.
3. Atualize os clientes MCP.
4. Se necessário, desative o usuário de serviço — todas as chamadas passam a ser
   recusadas.

A chave anterior deixa de funcionar imediatamente (consulta ao hash + status a
cada requisição).

## Auditoria

Cada `tools/call` grava `McpAuditLog` com ferramenta, parâmetros sanitizados,
usuário de serviço, resultado, duração e data/hora. Credenciais não são
registradas. Consulte em **Administração > Servidor MCP** ou por
`GET /api/v1/integrations/mcp/audit/?tool=...&result=...` (admin).

## Limitações

- Transporte HTTP JSON-RPC (sem SSE/WebSocket).
- Uma única identidade de serviço para todas as IAs.
- O endpoint não monta uma aplicação MCP separada; usa o ASGI do Django, o que
  simplifica o deploy em um único Web App.
