# API de inventário

Base: `/api/v1/inventory/`. Todas as rotas exigem autenticação.

- **JWT**: cabeçalho `Authorization: Bearer <access>`.
- **Chave de API**: cabeçalho `X-API-Key: <valor>` com escopo `inventory:read` (leitura) ou
  `inventory:write` (escrita).

## Recursos

| Método | Rota | Descrição |
| --- | --- | --- |
| GET/POST | `/plant-units/` | Unidades fabris |
| GET/PATCH/DELETE | `/plant-units/{id}/` | Detalhe da unidade |
| GET/POST | `/departments/` | Departamentos (`?plant_unit=`) |
| GET/POST | `/lines/` | Linhas de produção (`?department=`, `?plant_unit=`) |
| GET | `/lines/autocomplete/?q=` | Sugestões de linha (mínimo 3 caracteres) |
| GET/POST | `/assets/` | Ativos (`?line=`, `?plant_unit=`, `?parent=`, `?is_archived=`) |
| GET/PATCH/DELETE | `/assets/{id}/` | Detalhe do ativo |
| GET | `/assets/autocomplete/?q=` | Sugestões de ativo (mínimo 3 caracteres) |
| POST | `/assets/{id}/move/` | Move o ativo (e a subárvore) |
| POST | `/assets/{id}/archive/` | Arquiva o ativo |
| POST | `/assets/{id}/unarchive/` | Reativa o ativo |
| POST/DELETE | `/assets/{id}/photo/` | Envia/substitui ou remove a foto (multipart, campo `photo`, até 5 MB) |
| GET | `/tree/` | Árvore completa (`?plant_unit=`) |
| GET | `/tree/{tipo}/{id}/orders/` | Ordens do nó (agrega descendentes) |

`tipo` em `/tree/{tipo}/{id}/orders/`: `plant_unit`, `department`, `line` ou `asset`.

## Exemplos

Criar unidade fabril:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/inventory/plant-units/ \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{"name": "Unidade Fabril 1", "code": "UF1"}'
```

Criar ativo aninhado (o `parent` é opcional; profundidade máxima 5):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/inventory/assets/ \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{"line": "'$LINE_ID'", "parent": "'$PARENT_ID'", "name": "Motor", "code": "AT-1001", "status": "operando"}'
```

Buscar ativos para autocomplete:

```bash
curl "http://127.0.0.1:8000/api/v1/inventory/assets/autocomplete/?q=Comp" \
  -H "Authorization: Bearer $ACCESS"
```

Resposta (lista):

```json
[
  {
    "id": "5d0c...",
    "code": "AT-1000",
    "name": "Compressor principal",
    "label": "AT-1000 - Compressor principal",
    "path_names": "Unidade Fabril 1 / Usinagem / Linha de Montagem / Compressor principal",
    "line": "7c3a...",
    "depth": 1
  }
]
```

## Foto do ativo

```
POST /api/v1/inventory/assets/{id}/photo/     (multipart, campo "photo")
DELETE /api/v1/inventory/assets/{id}/photo/
```

Aceita `image/*` de até 5 MB e devolve o ativo com `has_photo` e `photo_url` (URL absoluta do
arquivo em `/media/`). Em produção, configure `MEDIA_ROOT` em um volume persistente ou troque o
storage por Azure Blob.

## Regras e erros

- Código de unidade fabril é único; código de departamento é único na unidade; código de linha
  é único no departamento; código de patrimônio é único **por unidade fabril**.
- Sexto nível de aninhamento, ciclos e movimentações que ultrapassem cinco níveis retornam
  `400` com mensagem explicativa.
- Excluir nó com filhos ou com ordens vinculadas retorna `400`; use `archive/`.
- Criar, editar, mover, arquivar e enviar foto exigem capacidade `inventory.manage`
  (admin ou analista); os demais perfis recebem `403`.
