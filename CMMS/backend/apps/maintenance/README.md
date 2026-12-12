# Ordens de manutenção

## Modelo

`MaintenanceOrder` concentra solicitação e ordem, distinguidas por `status`:
`solicitada`, `aberta`, `em_execucao`, `encerrada`, `cancelada`.

Campos principais: número sequencial, ativo, descrição, prioridade, prazo,
responsável, apontamento (`executed_service`, `hours_worked`, `materials`),
justificativa de cancelamento, datas (`opened_at`, `started_at`, `closed_at`) e
`closed_late`.

`OrderEvent` é **append-only**: `update()`/`delete()` (instância e queryset)
lançam `ValidationError`; a API só cria eventos.

## Transições permitidas

| De | Para | Capacidade | Regras |
| --- | --- | --- | --- |
| solicitada | aberta | `orders.manage` | prazo definido; registra `opened_at` |
| solicitada | cancelada | `orders.cancel` | justificativa obrigatória |
| aberta | em_execucao | `orders.transition` | manutenção só na própria ordem; auto-atribui se sem responsável |
| aberta | cancelada | `orders.cancel` | justificativa |
| em_execucao | encerrada | `orders.close` | serviço executado obrigatório; horas ≥ 0; calcula `closed_late` |
| em_execucao | cancelada | `orders.cancel` | justificativa |
| encerrada | aberta | `orders.reopen` | novo prazo obrigatório; limpa encerramento |

Qualquer outra transição retorna `400`; perfil sem capacidade retorna `403`.

## Atribuição

- `admin`/`analista_manutencao`: atribuem a usuários de manutenção ativos
  (perfis `manutencao`, `analista_manutencao`, `admin`) ou removem responsável.
- `manutencao`: **só assume para si** (`assignee` = ele mesmo) e apenas se a
  ordem não tiver outro responsável; atribuir a terceiro retorna `403`.
- `operador`: não atribui.
- Desativar um usuário mantém as ordens abertas com o histórico e o rótulo
  “Sem responsável ativo” (`assignee_active=false`), permitindo reatribuição.

## Prazos

- `due_date` é data (não timestamp).
- `due_state` é calculado na consulta (nunca persistido):
  - `atrasada`: prazo anterior a hoje;
  - `vencendo`: prazo entre hoje e hoje + `DASHBOARD_DUE_SOON_DAYS` (padrão 5);
  - `no_prazo`: demais.
- Encerramento após o prazo grava `closed_late=True` para indicadores.
- Bordas 4/5/6 dias cobertas por testes.

## Dashboard e export

- `GET /orders` filtra por unidade/departamento/linha/ativo (subárvore),
  situação, prioridade, responsável e período; ordena por prazo, prioridade,
  abertura ou número.
- `summary` conta abertas, atrasadas, vencendo, no prazo, encerradas e
  encerradas fora do prazo; `sections` traz até 5 ordens por seção.
- `GET /orders/export` usa exatamente os filtros, streaming UTF-8 com BOM,
  separador `;`, todas as linhas (não só a página) e `404` sem resultados.

## Testes

`backend/tests/test_maintenance.py` cobre numeração, criação por perfil, ativo
inválido/arquivado, transições válidas/inválidas, prazos, atribuição, início,
encerramento, reabertura, cancelamento, imutabilidade do histórico, desativação
do responsável, filtros, paginação, summary, export e permissões.
