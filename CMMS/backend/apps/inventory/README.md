# Inventário

## Hierarquia

```
PlantUnit -> Department -> ProductionLine -> Asset -> (subativos até 5 níveis)
```

- Códigos: único por unidade (`PlantUnit.code`), por unidade para departamentos,
  por departamento para linhas e por unidade fabril para o patrimônio do ativo.
- `Department` exige `PlantUnit` existente; `ProductionLine` exige
  `Department`; `Asset` exige `line` quando é raiz.
- Subativo herda `plant_unit`, `department` e `line` do pai.
- `Asset.parent` usa `PROTECT`; `path` materializado
  (`/{unit}/{line}/{asset}/…`) permite consultar a subárvore com
  `path__startswith` em SQLite e PostgreSQL.

## Regras de profundidade e movimentação

- `depth` vai de 1 a 5. Criar o sexto nível lança `ValidationError`.
- `save()` recalcula `path`/`depth` e, ao mover, atualiza a subárvore em uma
  transação (path, profundidade, unidade/departamento/linha).
- Ciclos são rejeitados quando o novo pai está dentro da subárvore do ativo.
- Mover uma subárvore que ultrapassaria cinco níveis é rejeitado e nada é
  alterado (rollback da transação).
- A API devolve `400` com mensagem em português; o frontend exibe o erro.

## Exclusão e arquivamento

- Excluir nó com descendentes ou ordens é bloqueado (`400`), informando os
  vínculos.
- Arquivar (`POST .../archive/`) marca o nó e seus descendentes como
  `is_archived`, remove das listas operacionais/autocomplete e preserva o
  histórico (detalhe continua acessível).
- `include_archived=true` inclui arquivados nas listagens.

## Ordens por nó

`node_orders(kind, node)`:

- unidade/departamento/linha: agrega ordens de todos os ativos descendentes;
- ativo: inclui o próprio ativo e seus subativos (`path__startswith`);
- cada ordem expõe `origin` com o caminho hierárquico completo.

A tela usa `GET /api/v1/inventory/nodes/{kind}/{id}/`, que devolve `orders: []`,
`empty: true` e `empty_message` para nós sem ordens.

## Busca

`/api/v1/inventory/assets/autocomplete` e `/lines/autocomplete`:

- mínimo de 3 caracteres (abaixo disso, `400`);
- busca por nome/código (`icontains`), ordenada por prefixo e nome;
- exclui arquivados;
- devolve `label`/`hierarchy` com o caminho completo.

## Permissões

Leitura: `inventory.view` (todos). Escrita: `inventory.manage` (admin e
analista). Chaves de API: `inventory:read`/`inventory:write`.

## Testes

`backend/tests/test_inventory.py` cobre unicidade, vínculo inválido, quinto/sexto
nível, ciclo, excesso de profundidade, recálculo de path, exclusão protegida,
arquivamento, agregação com origem, estado vazio, autocomplete e permissões.
