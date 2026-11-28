# Aula 4 — Node-RED e simulador MFM local/Azure

O projeto já contém o fluxo atualizado: coleta periódica por sensor, preservação do envelope MFM e publicação em `senai/tim2026/<equipe>/medicoes/<sensorId>`. Não é necessário reconstruir o fluxo.

O simulador local agora usa o mesmo backend, painel e contrato OpenAPI da versão Azure. O Swagger público da Azure foi consultado em 28/11/2026: o JSON OpenAPI é idêntico ao incluído aqui, com **30 caminhos documentados**. São funcionalidades do nosso simulador didático, não uma afirmação de equivalência completa à API comercial WEG.

## Instalar

Requer Node.js **22.13 ou superior** (SQLite integrado), npm e dois terminais. Dentro de `Aula4/nodered`:

```bash
npm install
```

Se ainda não existir `.env`, copie `.env.example` para `.env`. Não substitua seu `.env` existente: ele contém as configurações da turma. `npm install` é necessário apenas na preparação/atualização. Depois disso o painel e Swagger usam arquivos locais, sem CDN.

## Continuar usando a Azure

Mantenha no `.env`:

```dotenv
MFM_BASE_URL=https://mfm-weg-app.eastus.cloudapp.azure.com/exchange
MFM_API_KEY=SUA_CHAVE_DA_AZURE
MFM_MODE=simulado
```

Inicie somente o Node-RED:

```bash
npm run nodered
```

Editor: http://127.0.0.1:1880. Se o Node-RED já estiver aberto, pare com Ctrl+C e reinicie para carregar a revisão dos arquivos. Não importe uma segunda cópia do fluxo.

## Trocar para o simulador local

1. Pare o Node-RED com Ctrl+C.
2. No mesmo `.env`, altere os campos abaixo. As credenciais são exemplos didáticos; `MFM_USERNAME/MFM_PASSWORD` precisam corresponder a `SIM_USERNAME/SIM_PASSWORD`:

```dotenv
SIM_PORT=3000
SIM_USERNAME=aluno@simulador.local
SIM_PASSWORD=senai-aula1
MFM_BASE_URL=http://127.0.0.1:3000/exchange
MFM_API_KEY=
MFM_USERNAME=aluno@simulador.local
MFM_PASSWORD=senai-aula1
MFM_MODE=simulado
```

**Esvazie `MFM_API_KEY`** nesse primeiro acesso local. A chave da Azure não pertence ao banco local. Com o campo vazio, a coleta faz login Bearer automaticamente, como já fazia antes.

3. Terminal 1:

```bash
npm start
```

4. Abra:

- Painel: http://127.0.0.1:3000/
- Swagger: http://127.0.0.1:3000/docs
- OpenAPI: http://127.0.0.1:3000/openapi.json

5. Entre no painel com `SIM_USERNAME` e `SIM_PASSWORD`. Escolha o sensor, configure o programador para gerar novas medições, por exemplo a cada 5 segundos, com temperatura 40–55 °C. Programas não iniciam automaticamente no primeiro uso.
6. Terminal 2:

```bash
npm run nodered
```

7. Retome a leitura automática no editor, se estiver pausada. Debug deve mostrar `sensorId`, `deviceId`, `data[].timestamp` e todos os campos de `data[].data`.

O banco inicial já inclui os sensores da lista atual do fluxo:

- `0cdf340984cbae93dcc4d193` — MotorScan_Aula4, ativo `300000000000000000000002`;
- `400000000000000000000001` — MotorScan_DEMO_01.

Também permanece o segundo sensor demo `400000000000000000000002`. O sensor da aula inclui as 194 medições do JSON fornecido pelo professor; não é uma cópia integral do banco Azure. Os demais ativos/sensores cadastrados depois na nuvem não são sincronizados automaticamente.

O checkpoint anterior continua existindo. **Gere medições novas** para testar a troca: o histórico de exemplo pode já ter sido processado. Não apague checkpoints só para forçar o envio. O Edge também ignora histórico antigo por projeto.

## Usar API key local, como na Azure

No painel local, vá à área de integração/chaves e crie uma chave. Copie o valor exibido para `MFM_API_KEY` no `.env` e reinicie apenas o Node-RED. A chave serve às consultas Exchange; o Bearer de login continua sendo usado nas operações administrativas.

No Swagger:

1. Execute `POST /exchange/auth` com as credenciais locais.
2. Use **Authorize**, esquema Bearer, com o token retornado.
3. Teste a árvore, CRUD, medições, programas e criação de chaves.
4. Para testar consulta externa por chave, preencha o esquema `X-API-Key`. Use a chave desse ambiente, nunca uma chave da outra instalação.

URLs relativas no Swagger fazem as requisições ao servidor que você abriu, local ou Azure; não há endereço Azure fixo no contrato.

## Voltar para a Azure

Pare o Node-RED, restaure `MFM_BASE_URL` e a `MFM_API_KEY` da Azure no `.env`, depois execute `npm run nodered`. Nenhum nó precisa ser editado para os sensores já presentes nos dois ambientes. Você pode parar o simulador local com Ctrl+C.

## O que está disponível localmente

- Mesmo painel de clientes, unidades, plantas, ativos e sensores.
- Mesmo Swagger e endpoints Exchange de autenticação e consulta.
- API keys, CRUD administrativo e inserção de medições.
- Programador de sinais por sensor, intervalos/faixas, pausa e exportação JSON.
- Temperatura, vibração, aceleração, rotação e demais campos suportados pelo simulador Azure.
- Persistência SQLite, com histórico mantido entre reinícios.
- Processo de geração contínuo enquanto `npm start` estiver executando.

O arquivo padrão do banco é `simulador/data/mfm.sqlite`, criado no primeiro acesso. Não exclua a pasta `simulador/data` se quiser preservar os dados. Para backup simples, pare o simulador e copie essa pasta inteira. Pode configurar `SIM_DB_PATH` com um caminho absoluto alternativo.

## Dados antigos de db.json

O `db.json` e o antigo `src/server.cjs` foram preservados para referência e testes da Aula 1. **Não são mais usados por `npm start`**. Não há migração automática nem sobrescrita de dados antigos.

Se precisar importar um banco JSON completo antigo, pare o simulador e escolha um SQLite novo/vazio no `.env` usando `SIM_DB_PATH`. Então:

```bash
npm run import:json -- db.json
```

O importador recusa banco destino já inicializado e deixa programas pausados. Esse comando exige um banco completo, não apenas uma exportação de medições de um sensor. A importação substitui a carga inicial pelo conteúdo do banco antigo: confira os IDs presentes antes de usar a lista de sensores atual. Para uma instalação simples da aula, use a carga inicial incluída, sem importar.

## Limite importante: broker MQTT

Trocar `MFM_BASE_URL` muda a **origem HTTP** dos dados, não o broker MQTT. A conexão MQTT existente foi preservada. Se o broker Azure também for encerrado, será necessário apontar o nó MQTT out e o Edge para outro broker/local. O simulador local não é um broker.

## Arquivos e validação

- `src/start-simulator.cjs`: carrega o `.env` existente, gera os assets do Swagger e inicia o backend atual.
- `simulador/src/`, `simulador/public/`: cópia independente do backend/painel usados na Azure; não depende de outra pasta do curso.
- `simulador/seed.json`: carga inicial compatível com a lista atual de sensores.
- `node-red/userdir/flows.json`: fluxo já atualizado, sem novos nós nesta entrega.
- [Alterações do payload](ALTERACOES_PAYLOAD_MFM.md): as três Functions alteradas anteriormente.
- [README antigo](README_AULA1_LEGADO.md): material histórico; comandos e Swagger antigos não são a referência atual.

```bash
npm test
npm run test:simulador
```

Os testes ativos cobrem coleta, payload MQTT, autenticação, API keys, CRUD, geração e persistência. Os antigos testes da Aula 1 ficaram em `npm run test:legado`; eles exercitam o servidor antigo preservado, não o backend atual.

Chaves, credenciais e arquivos de estado existentes do Node-RED não foram substituídos. Esta entrega não encerra nem altera serviços na Azure.
