# API de ordens e dashboards

Base: `http://127.0.0.1:8000/api/v1`. Autenticação JWT ou chave de API
(escopos `orders:read` / `orders:write` / `dashboard:read`).

```bash
BASE=http://127.0.0.1:8000/api/v1
TOKEN="<access token>"
AUTH="Authorization: Bearer $TOKEN"
```

## Criar solicitação

Qualquer perfil com `orders.create` (todos os quatro) pode abrir solicitação.

```bash
curl -s -X POST "$BASE/orders/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{
    "asset": "<uuid-do-ativo>",
    "description": "Vibração anormal no mancal",
    "priority": "alta"
  }'
```

Resposta `201` com número sequencial, situação `solicitada` e o evento de
criação no histórico. `asset` inexistente/arquivado responde `400`.

`analista_manutencao` e `admin` podem abrir direto com `"status":"aberta"` e
`"due_date":"2026-12-01"`.

## Listar com filtros

```bash
curl -s "$BASE/orders/?plant_unit=<uuid>&department=<uuid>&line=<uuid>&asset=<uuid>&status=aberta&priority=alta&assignee=<uuid>&due_from=2026-01-01&due_to=2026-12-31&page=1&page_size=20&ordering=due_date" -H "$AUTH"
```

- `ordering`: `due_date`, `-due_date`, `priority`, `-priority`, `opened_at`,
  `-opened_at`, `number`, `-number`, `created_at`.
- `status` e `priority` aceitam vírgula (`status=aberta,em_execucao`).
- `asset` inclui a subárvore do ativo.
- `assignee=unassigned` filtra ordens sem responsável.

Resposta:

```json
{
  "count": 12,
  "next": "…",
  "previous": null,
  "results": [
    {
      "number": 12,
      "asset_detail": {"name": "Torno CNC 01", "line_name": "Linha CNC"},
      "status": "aberta",
      "due_state": "vencendo",
      "assignee_display": "Marcos Mecânico"
    }
  ],
  "summary": {
    "total": 12,
    "open_total": 9,
    "overdue": 2,
    "due_soon": 3,
    "on_time": 4,
    "closed": 3,
    "closed_late": 1,
    "due_soon_days": 5,
    "requests": 0
  },
  "sections": {
    "atrasada": [],
    "vencendo": [],
    "no_prazo": []
  }
}
```

`sections` traz até 5 ordens por seção para o dashboard; `summary` mantém as
contagens consistentes com `count` (mesmos filtros).

## Detalhe e histórico

```bash
curl -s "$BASE/orders/<uuid>/" -H "$AUTH"
```

O detalhe inclui `events` (linha do tempo imutável com autor, data e transição),
apontamento (`executed_service`, `hours_worked`, `materials`) e
`closed_late`.

## Transições

```bash
# Aprovar solicitação (prazo obrigatório se ainda não houver)
curl -s -X POST "$BASE/orders/<uuid>/approve/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"due_date":"2026-12-10","priority":"alta"}'

# Iniciar execução (responsável ou analista/admin)
curl -s -X POST "$BASE/orders/<uuid>/start/" -H "$AUTH" -d '{}' -H "Content-Type: application/json"

# Encerrar (serviço executado obrigatório)
curl -s -X POST "$BASE/orders/<uuid>/close/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"executed_service":"Rolamento substituído","hours_worked":2.5,"materials":"Rolamento 6205"}'

# Cancelar (justificativa obrigatória)
curl -s -X POST "$BASE/orders/<uuid>/cancel/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"cancel_reason":"Equipamento desativado"}'

# Reabrir (novo prazo obrigatório)
curl -s -X POST "$BASE/orders/<uuid>/reopen/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"due_date":"2026-12-20"}'

# Atribuir responsável
curl -s -X POST "$BASE/orders/<uuid>/assign/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{"assignee":"<uuid-do-usuario>"}'
```

Regras: somente `admin`/`analista_manutencao` atribuem a terceiros; perfil
`manutencao` só assume para si. `operador` não movimenta ordens. Transições
inválidas ou campos obrigatórios ausentes retornam `400`; falta de permissão
retorna `403`.

## Exportar CSV

```bash
curl -s "$BASE/orders/export/?status=aberta&plant_unit=<uuid>" \
  -H "$AUTH" -o ordens.csv
```

- Exporta **todas** as ordens dos filtros, não apenas a página.
- UTF-8 com BOM, separador `;` (abre corretamente no Excel pt-BR) e cabeçalho:
  `numero;ativo;unidade_fabril;linha;situacao;prioridade;responsavel;prazo;data_abertura`.
- Sem resultados: `404` com `{"detail":"Não há dados para exportar com os filtros informados."}`.
- Acima de `CSV_EXPORT_MAX_ROWS` (padrão 50.000): `400` pedindo refinar filtros.
