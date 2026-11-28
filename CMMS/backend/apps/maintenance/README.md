# App maintenance — ordens de manutenção

## Modelo

`MaintenanceOrder` concentra solicitação e ordem: o campo `status` define a fase e `number` é
derivado do `id` (`OM-00001`).

`OrderEvent` é o histórico **append-only**: `save()` em registro existente e `delete()` levantam
`ValidationError`. Cada transição, atribuição e criação gera um evento com autor, mensagem e
data/hora.

## Máquina de estados (`services.ALLOWED_TRANSITIONS`)

```
solicitada ──▶ aberta ──▶ em_execucao ──▶ encerrada
     │            │            │              │
     └────────────┴────────────┴──▶ cancelada │
                                  ◀────────────┘ (reabertura)
```

| Transição | Regra |
| --- | --- |
| `solicitada → aberta` | analista/admin; define prazo (padrão hoje + 7) e prioridade |
| `aberta → em_execucao` | responsável ou analista; grava `started_at` |
| `→ encerrada` | responsável ou analista; exige `executed_service`; marca `closed_late` |
| `→ cancelada` | analista/admin; exige `reason` |
| `encerrada → aberta` | analista/admin; redefine prazo e limpa `closed_at` |

Qualquer transição fora da tabela retorna `400` com as opções válidas.

## Atribuição de responsável

- `analista`/`admin` podem atribuir a qualquer usuário de manutenção ativo.
- `manutencao` só pode assumir **para si** (`claim`) e apenas se não houver responsável.
- Desativar um usuário libera as ordens abertas dele (`assignee = null`) e registra evento.

## Prazos

`due_date` é data (dia), e a classificação é calculada na consulta (`annotate_deadline_state`):

| Situação | Condição |
| --- | --- |
| `atrasada` | prazo < hoje |
| `vencendo` | hoje ≤ prazo ≤ hoje + `DASHBOARD_DUE_SOON_DAYS` (5) |
| `no_prazo` | prazo > hoje + 5 |
| `sem_prazo` | sem prazo |
| `fechada` | encerrada/cancelada |

Encerrar com prazo vencido grava `closed_late = true` (indicador de cumprimento).

## Dashboard e exportação

`GET /api/v1/orders/` pagina, ordena e devolve `summary` (total, abertas, atrasadas, vencendo,
encerradas). `GET /api/v1/orders/export/` usa **os mesmos filtros** e responde CSV em streaming
com BOM UTF-8; sem resultados retorna `404`.

Filtros disponíveis: unidade, departamento, linha, ativo, situação, prioridade, responsável
(`me`/`none`/id), período de prazo, período de encerramento e busca livre.

## Testes

`apps/maintenance/tests/test_orders.py` cobre criação, transições válidas e inválidas,
atribuição, prazos de borda (4, 5 e 6 dias), histórico imutável, filtros, resumo, ordenação e
exportação CSV.
