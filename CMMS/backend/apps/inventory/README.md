# App inventory — hierarquia fabril

## Estrutura

```
PlantUnit (unidade fabril)
└── Department (departamento)
    └── ProductionLine (linha de produção)
        └── Asset (ativo, até 5 níveis)
            └── Asset (subativo) …
```

- `PlantUnit.code` é único.
- `Department.code` é único **dentro da unidade**.
- `ProductionLine.code` é único **dentro do departamento**.
- `Asset.code` (patrimônio) é único **por unidade fabril**, mesmo estando em linhas diferentes.

## Ativos aninhados

`Asset` guarda `parent`, `depth` e `path` (caminho materializado com UUIDs, terminando em `/`).
O `path` é recalculado ao salvar o nó e de seus descendentes, o que permite consultar subárvores
com `path__startswith` — sem recursão em SQL e igual em SQLite e PostgreSQL.

Regras de `apps/inventory/services.py`:

| Regra | Comportamento |
| --- | --- |
| Profundidade máxima | `INVENTORY_MAX_ASSET_DEPTH` (5); o sexto nível é rejeitado |
| Ciclo | mover ativo para dentro de um descendente é rejeitado |
| Limite na movimentação | a subárvore inteira precisa caber em 5 níveis |
| Linha do pai | o ativo pai deve pertencer à mesma linha |
| Exclusão | bloqueada se houver filhos ou ordens vinculadas |
| Arquivamento | bloqueado com subativos ou ordens abertas |

## Agregação de ordens

`orders_for_node(tipo, nó)` aplica:

- `plant_unit` → `asset__line__department__plant_unit`
- `department` → `asset__line__department`
- `line` → `asset__line`
- `asset` → própria ordem **ou** `asset__path__startswith(nó.path)` (inclui descendentes)

## API

Endpoints em `/api/v1/inventory/`; documentação detalhada em `docs/api/inventory.md`.
Leitura exige `inventory.view`; escrita exige `inventory.manage` (admin ou analista).

## Testes

`apps/inventory/tests/test_inventory.py` cobre unicidade de códigos, limites de profundidade,
ciclos, exclusão protegida, arquivamento, autocomplete, árvore e agregação de ordens.
