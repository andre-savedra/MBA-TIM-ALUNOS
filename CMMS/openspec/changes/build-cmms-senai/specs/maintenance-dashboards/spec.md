# Spec Delta

## Purpose

Dá visão operacional e gerencial da fila de manutenção, permitindo que qualquer combinação de unidade fabril, departamento, linha e ativo seja filtrada, analisada e extraída.

## ADDED Requirements

### Requirement: Listagem de ordens com filtros hierárquicos
O sistema SHALL listar ordens de manutenção de forma paginada e SHALL permitir filtrar simultaneamente por unidade fabril, departamento, linha de produção, ativo, situação, responsável e período de prazo.

#### Scenario: Filtrar por unidade fabril
- **WHEN** o usuário seleciona uma unidade fabril no filtro
- **THEN** a listagem exibe apenas ordens de ativos daquela unidade, com o total atualizado

#### Scenario: Combinar filtros
- **WHEN** o usuário seleciona unidade, departamento e situação simultaneamente
- **THEN** a listagem aplica todas as condições em conjunto e indica os filtros ativos

#### Scenario: Limpar filtros
- **WHEN** o usuário limpa os filtros
- **THEN** a listagem volta ao conjunto completo permitido ao seu perfil

#### Scenario: Departamento inexistente na unidade escolhida
- **WHEN** o usuário escolhe uma unidade fabril e o departamento selecionado não pertence a ela
- **THEN** o sistema descarta a seleção incoerente e mantém resultados consistentes

### Requirement: Pesquisa de ativo e linha por autocomplete
O sistema SHALL oferecer seletores de ativo e de linha de produção com sugestões automáticas conforme o usuário digita, exibindo o caminho hierárquico e permitindo escolher um item com teclado ou toque.

#### Scenario: Sugestões de ativo
- **WHEN** o usuário digita parte do nome ou do código de um ativo no filtro
- **THEN** aparecem as sugestões correspondentes com unidade, linha e caminho do ativo

#### Scenario: Seleção por teclado
- **WHEN** o usuário navega nas sugestões com as setas e confirma com Enter
- **THEN** o filtro passa a usar o ativo selecionado e a listagem é atualizada

#### Scenario: Digitação abaixo do mínimo
- **WHEN** o usuário digita menos de três caracteres no seletor
- **THEN** nenhuma requisição de busca é disparada e a interface orienta a continuar digitando

### Requirement: Paginação e ordenação da listagem
O sistema SHALL paginar a listagem de ordens e SHALL permitir escolher ordenação por prazo, prioridade, data de abertura ou número da ordem.

#### Scenario: Navegar entre páginas
- **WHEN** o usuário avança para a segunda página de resultados
- **THEN** a listagem mostra os próximos itens mantendo os filtros aplicados

#### Scenario: Ordenar por prazo
- **WHEN** o usuário ordena por prazo crescente
- **THEN** as ordens com prazo mais próximo aparecem primeiro

#### Scenario: Página além do total
- **WHEN** um filtro reduz o resultado e a página atual deixa de existir
- **THEN** a listagem volta para a última página válida, sem erro

### Requirement: Seções de ordens em aberto com destaque de prazo
O sistema SHALL organizar os resultados em seções de ordens em aberto — separando atrasadas, vencendo em até cinco dias e dentro do prazo — e MUST exibir contagem por seção.

#### Scenario: Dashboard com três seções
- **WHEN** o usuário abre o dashboard de manutenção
- **THEN** ele vê as seções "atrasadas", "vencendo em até 5 dias" e "dentro do prazo", cada uma com sua lista e contagem

#### Scenario: Seção vazia
- **WHEN** não há ordens atrasadas
- **THEN** a seção aparece com estado vazio e contagem zero, sem quebrar o layout

#### Scenario: Atualização após mudança de situação
- **WHEN** uma ordem é encerrada em outra tela
- **THEN** ao recarregar o dashboard essa ordem sai das seções de abertas e as contagens são atualizadas

### Requirement: Indicadores resumidos de manutenção
O sistema SHALL exibir indicadores resumidos do conjunto filtrado, incluindo total de ordens abertas, atrasadas, vencendo em até cinco dias e encerradas no período selecionado.

#### Scenario: Indicadores seguem os filtros
- **WHEN** o usuário aplica o filtro de uma linha de produção
- **THEN** os indicadores passam a refletir apenas as ordens daquela linha

#### Scenario: Período sem encerramentos
- **WHEN** não há ordens encerradas no período selecionado
- **THEN** o indicador correspondente exibe zero, sem valor vazio ou erro

### Requirement: Exportação CSV das ordens filtradas
O sistema SHALL permitir exportar em CSV o resultado da listagem de ordens usando exatamente os filtros aplicados, respeitando as permissões do usuário.

#### Scenario: Exportar resultado filtrado
- **WHEN** o usuário clica em exportar com filtros ativos
- **THEN** o arquivo CSV contém todas as ordens que atendem aos filtros, não apenas a página visível

#### Scenario: Conteúdo do arquivo
- **WHEN** o arquivo CSV é aberto
- **THEN** ele contém cabeçalho com número, ativo, unidade fabril, linha, situação, prioridade, responsável, prazo e data de abertura, em UTF-8

#### Scenario: Exportação sem resultados
- **WHEN** o usuário exporta com filtros que não retornam ordens
- **THEN** o sistema informa que não há dados e não gera arquivo vazio

#### Scenario: Abertura do arquivo em planilha
- **WHEN** o arquivo CSV exportado é aberto em uma planilha
- **THEN** os acentos são exibidos corretamente e as colunas ficam separadas, sem caracteres corrompidos
