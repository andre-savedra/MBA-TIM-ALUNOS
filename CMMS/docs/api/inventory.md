# API de inventário

Base: `http://127.0.0.1:8000/api/v1`. Todas as rotas exigem autenticação.

```bash
BASE=http://127.0.0.1:8000/api/v1
TOKEN="<access token obtido em POST /auth/jwt/create/>"
AUTH="Authorization: Bearer $TOKEN"
```

Perfis: leitura liberada para todos os perfis autenticados; escrita exige
`inventory.manage` (`admin` e `analista_manutencao`). Chaves de API usam os
escopos `inventory:read` e `inventory:write`.

## Recursos e paginação

| Recurso | Rota |
| --- | --- |
| Unidades fabris | `/inventory/plant-units/` |
| Departamentos | `/inventory/departments/` |
| Linhas de produção | `/inventory/lines/` |
| Ativos | `/inventory/assets/` |

As listagens devolvem `{count, next, previous, results}` e aceitam `page` e
`page_size` (máximo 200). `include_archived=true` inclui nós arquivados.

```bash
curl -s "$BASE/inventory/plant-units/?page=1&page_size=20" -H "$AUTH"
```

## Criar a hierarquia

```bash
# 1. Unidade fabril
curl -s -X POST "$BASE/inventory/plant-units/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"name":"Unidade SENAI","code":"UF-SENAI","address":"Av. da Indústria, 1000"}'

# 2. Departamento (substitua pelo id retornado acima)
curl -s -X POST "$BASE/inventory/departments/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"name":"Usinagem","code":"USINAGEM","plant_unit":"<uuid-da-unidade>"}'

# 3. Linha de produção
curl -s -X POST "$BASE/inventory/lines/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"name":"Linha CNC","code":"LIN-CNC","department":"<uuid-do-departamento>"}'

# 4. Ativo raiz
curl -s -X POST "$BASE/inventory/assets/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"name":"Torno CNC 01","code":"PAT-1001","line":"<uuid-da-linha>","asset_type":"equipamento","operational_status":"operando"}'

# 5. Subativo (até 5 níveis)
curl -s -X POST "$BASE/inventory/assets/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"name":"Motor principal","code":"PAT-1001-MOTOR","parent":"<uuid-do-ativo-pai>","asset_type":"componente"}'
```

Erros de negócio retornam `400` com mensagem em português: código duplicado,
limite de cinco níveis, ciclo na hierarquia, departamento em unidade
inexistente, ativo pai arquivado.

## Mover um ativo

```bash
curl -s -X PATCH "$BASE/inventory/assets/<uuid-do-ativo>/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"parent":"<uuid-do-novo-pai>"}'
```

Para mover para a raiz de outra linha, envie `parent: null` e `line`:

```bash
curl -s -X PATCH "$BASE/inventory/assets/<uuid-do-ativo>/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"parent":null,"line":"<uuid-da-nova-linha>"}'
```

## Árvore, autocomplete e ordens por nó

```bash
# Árvore completa (unidades -> departamentos -> linhas -> ativos)
curl -s "$BASE/inventory/tree/" -H "$AUTH"

# Autocomplete (mínimo de 3 caracteres)
curl -s "$BASE/inventory/assets/autocomplete/?q=Torno" -H "$AUTH"
curl -s "$BASE/inventory/lines/autocomplete/?q=Lin" -H "$AUTH"

# Detalhe de um nó com ordens agregadas e origem
curl -s "$BASE/inventory/nodes/plant_unit/<uuid-da-unidade>/" -H "$AUTH"
curl -s "$BASE/inventory/nodes/asset/<uuid-do-ativo>/" -H "$AUTH"
```

Resposta do nó:

```json
{
  "kind": "plant_unit",
  "id": "…",
  "name": "Unidade SENAI",
  "orders": [
    {
      "number": 12,
      "status": "aberta",
      "due_state": "vencendo",
      "origin": "Unidade SENAI / Usinagem / Linha CNC / Torno CNC 01 / Motor principal"
    }
  ],
  "orders_count": 1,
  "empty": false,
  "empty_message": ""
}
```

Autocomplete abaixo de 3 caracteres responde `400`; sem correspondências
responde `200 []`.

## Arquivar e excluir

```bash
# Arquivar (preserva histórico e remove das listas operacionais)
curl -s -X POST "$BASE/inventory/assets/<uuid-do-ativo>/archive/" -H "$AUTH"

# Excluir: bloqueado se houver filhos, ativos ou ordens
curl -s -X DELETE "$BASE/inventory/lines/<uuid-da-linha>/" -H "$AUTH"
```

A exclusão bloqueada responde `400` informando os vínculos. Prefira arquivar.
