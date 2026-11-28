# Servidor MCP (acesso por IA)

O backend pode expor um servidor MCP (Model Context Protocol) para que assistentes de IA
consultem e operem o CMMS com uma identidade própria, controlada pelo ADMIN.

## Habilitar

1. Crie um usuário de serviço (Administração → Usuários) com o perfil desejado — por exemplo
   `analista_manutencao`.
2. Em Administração → Chaves de API, emita uma chave para esse usuário com os escopos
   necessários (`inventory:read`, `orders:read`, `orders:write`).
3. Em Administração → Servidor MCP, selecione o usuário de serviço e ative o servidor.
   A escrita (`create_request`, `update_order_status`) só funciona com "Permitir escrita" ligado.
4. Guarde o valor da chave: ele é exibido uma única vez.

Enquanto desabilitado, toda chamada a `/mcp` é recusada com `503`; chamadas sem credencial
válida recebem `401`; credencial de outro usuário recebe `403`.

## Endpoint

`http://127.0.0.1:8000/mcp` (streamable HTTP), autenticado por `X-API-Key`.

O servidor MCP é montado no ASGI do Django (`config.asgi`). Para usá-lo localmente rode com
um servidor ASGI:

```bash
cd backend
uv run uvicorn config.asgi:application --port 8000
```

## Ferramentas

| Ferramenta | Capacidade exigida | Escrita |
| --- | --- | --- |
| `list_assets(query, limit)` | `inventory.view` | não |
| `list_orders(status, plant_unit, limit)` | `orders.view` | não |
| `get_dashboard_summary(plant_unit)` | `dashboard.view` | não |
| `create_request(asset_code, title, description, priority)` | `orders.create` | sim |
| `update_order_status(order_number, new_status, executed_service, reason)` | `orders.progress` | sim |

As ferramentas de escrita reutilizam a **mesma camada de serviço** da interface: transições
inválidas, campos obrigatórios e permissões são idênticos aos da API REST.

## Configuração do cliente

```json
{
  "mcpServers": {
    "cmms-senai": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "X-API-Key": "ck_xxxxxxxx.<segredo>" }
    }
  }
}
```

## Auditoria e rotação

Cada chamada gera um registro em `mcp_audit_log` (ferramenta, parâmetros, usuário de serviço,
sucesso, detalhe, data/hora). Credenciais nunca são registradas. Consulte em
`GET /api/v1/mcp/audit/?tool=list_assets&success=true` (somente ADMIN).

Para rotacionar a credencial: revogue a chave antiga e emita uma nova para o mesmo usuário de
serviço. A chave antiga deixa de funcionar imediatamente.

## Desligar

Basta desativar o servidor na tela de administração — novas chamadas passam a ser recusadas
sem reiniciar o serviço.
