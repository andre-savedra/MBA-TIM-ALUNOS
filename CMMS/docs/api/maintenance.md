# API de ordens de manutenção

Base: `/api/v1/orders/`. Autenticação por JWT (`Authorization: Bearer`) ou chave de API com
escopo `orders:read`/`orders:write`.

## Endpoints

| Método | Rota | Descrição |
| --- | --- | --- |
| GET | `/orders/` | Lista paginada + `summary` |
| POST | `/orders/` | Cria solicitação (todos os perfis) |
| GET | `/orders/{id}/` | Detalhe com histórico |
| POST | `/orders/{id}/approve/` | Abre a ordem (analista/admin) |
| POST | `/orders/{id}/start/` | Inicia execução (responsável ou analista) |
| POST | `/orders/{id}/close/` | Encerra com serviço executado |
| POST | `/orders/{id}/cancel/` | Cancela com motivo |
| POST | `/orders/{id}/reopen/` | Reabre ordem encerrada |
| POST | `/orders/{id}/assign/` | Define responsável (analista/admin) |
| POST | `/orders/{id}/claim/` | Manutenção assume a ordem para si |
| GET | `/orders/{id}/events/` | Histórico da ordem |
| GET | `/orders/export/` | CSV com os filtros aplicados |

## Filtros da listagem e do CSV

`plant_unit`, `department`, `line`, `asset`, `status` (lista separada por vírgula),
`priority` (lista), `assignee` (`me`, `none` ou id), `due_from`, `due_to`,
`closed_from`, `closed_to`, `search` (assunto/descrição/`OM-00001`), `ordering`
(`due_date`, `-due_date`, `priority`, `opened_at`, `id`), `page`, `page_size`.

A resposta acrescenta `summary`:

```json
{
  "count": 12,
  "next": "...",
  "previous": null,
  "results": [
    {
      "id": 1,
      "number": "OM-00001",
      "title": "Vazamento de óleo",
      "asset_name": "Compressor principal",
      "deadline_state": "atrasada",
      "status": "em_execucao",
      "priority": "alta"
    }
  ],
  "summary": {"total": 12, "open": 7, "overdue": 2, "due_soon": 1, "closed": 5, "closed_period": 5}
}
```

`deadline_state` é calculado na consulta: `atrasada` (prazo anterior a hoje), `vencendo`
(hoje até hoje + `DASHBOARD_DUE_SOON_DAYS`), `no_prazo`, `sem_prazo` ou `fechada`.

## Transições permitidas

| De | Para |
| --- | --- |
| `solicitada` | `aberta`, `cancelada` |
| `aberta` | `em_execucao`, `encerrada`, `cancelada` |
| `em_execucao` | `encerrada`, `cancelada` |
| `encerrada` | `aberta` (reabertura) |
| `cancelada` | — |

Qualquer outra transição retorna `400` com as transições válidas na mensagem.

## Exemplos

Criar solicitação:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/orders/ \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{"asset": "'$ASSET_ID'", "title": "Ruído no motor", "description": "Ruído acima de 1200 rpm", "priority": "alta"}'
```

Aprovar com prazo:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/orders/1/approve/ \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{"due_date": "2026-12-15", "priority": "alta"}'
```

Encerrar:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/orders/1/close/ \
  -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" \
  -d '{"executed_service": "Rolamento substituído", "hours_worked": 2.5, "materials": "Rolamento 6205"}'
```

Exportar CSV:

```bash
curl -o ordens.csv "http://127.0.0.1:8000/api/v1/orders/export/?status=aberta&plant_unit=$UNIT_ID" \
  -H "Authorization: Bearer $ACCESS"
```

O CSV usa UTF-8 com BOM e traz as colunas: Número, Ativo, Código do ativo, Unidade fabril,
Departamento, Linha, Situação, Prioridade, Responsável, Prazo, Abertura, Encerramento,
Fora do prazo. Sem resultados a API responde `404` com `{"detail": "Nenhuma ordem encontrada..."}`.

## Histórico e regras

- O histórico (`events`) é append-only: não há endpoint de edição ou remoção.
- `manutencao` só assume ordens para si (`claim`); atribuir a terceiros retorna `403`.
- Encerrar exige `executed_service`; cancelar exige `reason`.
- Encerrar depois do prazo marca `closed_late = true`.
