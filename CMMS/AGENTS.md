
# DESENVOLVIMENTO DE UM CMMS

## Instruções gerais:
- Você vai atuar no desenvolvimento de um software de gestão da manutenção (CMMS) chamado CMMS-SENAI
- Este software será uma aplicação web para ser executada localmente e posteriormente publicada na Azure usando o serviço Web App e pipeline integrada com o Azure Devops Repository, usando banco de dados PostgreSQL em deploy mas localmente usaremos o SQLite
- A aplicação deve ser responsiva
- Divida a aplicação em frontend e backend mas organize-os no mesmo repositório
- Não faça overengineering, mas atenda as boas práticas de desenvolvimento de software
- A aplicação deve ser segura e não exponha dados sensíveis ou secretos diretamente no código, use varíaveis de ambiente
- Use no backend Python Django com uv, djoser e Vue JS no frontend com typescript
- Use testes unitários tanto no frontend quanto no backend para assegurar a qualidade do software

## Requisitos Funcionais principais:
- Este sofware CMMS deve ter visual amigável e moderno, organizando as telas em menus funcionais
- Haverá 4 perfis de usuários, admin, manutenção, operador, analista de manutenção, organizados de maneira geral dessa forma:
-- ADMIN: possui acesso geral e irrestrito em tudo;
-- MANUTENÇÃO: responsável por visualizar e dar prosseguimento às ordens de manutenção abertas no sistema, não sendo possível atribuir ordens de manutenção à terceiros
-- OPERADOR: responsável por visualizar as ordens e abrir novas solicitações
-- ANALISTA DE MANUTENÇÃO: tem visão mais gerencial, com acesso à dashboards, consegue definir responsáveis para a manutenção, encerrar tickets, abrir ordens, etc.
- A aplicação deve conter as seguintes seções: inventário, dashboards de manutenção, visualização de dados vindos da produção (broker mqtt, sensores iiot, etc), integração com powerbi
- No inventário será possível cadastrar Unidades Fabris, Departamentos, Linhas de Produção, Ativos/Equipamentos (para cada ativo é possível colocar até 5 subníveis de ativos aninhados à ele), etc. Sendo possível visualizar as ordens de manutenção envolvidas em cada um ao selecioná-los.
- As dashboards de manutenção devem exibir a listagem das ordens de forma paginada e com filtros de seleção por Unidade Fabril, Departamento, Linha ou até mesmo a pesquisa por ativos (usar autocomplete para o campo de pesquisa de ativo e de Linha). Exibir de forma organizada seções com as ordens em aberto e sinalizar as com deadline próximo de 5 dias.
- Incluir a capacidade de export em csv das ordens de manutenção filtradas

## Integração e Conectividade
- Haverá uma tela de admin onde é possível habilitar com que o backend exponha um servidor MCP para que IAs consigam acessar o sistema com um usuário criado para isso
- Na seção de visualização de dados, a aplicação deve poder mostrar quais ativos estão conectados via integração industrial iiot , e quando selecioná-los ser possível consultar em realtime os dados vindos e o histórico existente usando filtros de data , e gráficos das variáveis
- As apis do backend devem ser expostas com autorização JWT para usuários e chaves de API para sistemas terceiros (as chaves de API são gerenciadas na tela de ADMIN)
- Os dados vindos de integração iiot são não normalizados, ou seja, salve-os e exiba-os via JSON


