> Revisão atual: o MQTT preserva o envelope MFM e publica por sensor. Veja [ALTERACOES_PAYLOAD_MFM.md](ALTERACOES_PAYLOAD_MFM.md) para os três blocos atualizados. Exemplos antigos de payload/tópico abaixo foram substituídos por essa revisão.

# Aula 4 — selecionar os sensores que o Node-RED vai consultar

## O que foi mantido

Continuamos com o fluxo que a turma já conhece:

```text
Inject periódico → Coleta de novos dados → Adaptar → Split
→ Guardar último instante do sensor → Debug / Preparar MQTT → MQTT out
```

Não foi adicionado nem excluído nenhum nó. O Inject continua configurado em **2 segundos**, com disparo inicial após 2 segundos. A publicação continua no tópico `senai/tim2026/<MQTT_TEAM>/medicoes`, com o mesmo JSON `schema_version: 1.0`. A variável publicada continua sendo **surfaceTemperature**, como antes. Esta alteração seleciona sensores; não muda o contrato para publicar todas as grandezas do Motor Scan.

## Diferenças exatas

| Onde | Antes | Agora |
|---|---|---|
| Function **Coleta de novos dados** | Chamava o coletor sem seleção de sensores | Declara `const sensores = [...]` e passa `sensorIds: sensores` e `apiKey: env.get('MFM_API_KEY')` |
| Inject **3 - Listar medições** | Topic `data`, ligado a **Preparar consultas**, com um sensor e período fixo | Renomeado **3 - Consultar sensores agora**, topic `manual`, ligado a **Coleta de novos dados**; consulta os IDs da mesma lista e respeita os últimos timestamps |
| Inject sem nome, topic `retomar` | Sem nome na tela | Nome **Retomar leitura automática**; topic e ligação iguais |
| **debug 1**, na saída de POST /auth | Ativo; podia mostrar o token bruto | Desativado; continua no canvas |
| `src/collect.cjs` | Descobria unidades → plantas → ativos → todos os sensores | Com `sensorIds`, chama diretamente `/sensors/<ID>/data` para cada ID. API key opcional; Bearer continua como alternativa |
| `.env` e `.env.example` | URL do simulador local | URL HTTPS do simulador Azure, terminando em `/exchange`, e campo `MFM_API_KEY` |

Os IDs dos nós e as posições no canvas foram preservados. **Adaptar**, **Split**, **Guardar último instante do sensor**, **Preparar MQTT**, **MQTT out** e a configuração do broker estão idênticos ao arquivo anterior. Não foram alteradas credenciais MQTT, histórico do contexto em disco ou o simulador local que ainda acompanha esta pasta.

O coletor ainda sabe percorrer a árvore se outro fluxo antigo o chamar **sem** `sensorIds`. Na nova Function a lista sempre é enviada. Uma lista vazia ou inválida gera aviso; ela não vira uma consulta de todos os sensores.

## 1. Preparar o MFM

1. No painel MFM, selecione o sensor da equipe e copie o **ID**, não o nome nem o número de série.
2. Configure e inicie o programador de sinais desse sensor. A consulta do Node-RED não gera medições; ela lê o histórico que o simulador grava.
3. Em **Integração / API keys**, crie uma chave de leitura e copie o valor exibido.

Os dois IDs já escritos no fluxo são os sensores de demonstração. Troque-os pelos sensores da equipe; para ler só um sensor, deixe só uma linha na lista.

## 2. Atualização de arquivo necessária, antes da interface

A Function já usava `global.get('coletarSensores')`. Essa função vem do arquivo **src/collect.cjs**, carregado pelo programa que inicia o Node-RED. Portanto, **alterar somente o texto no editor não basta se o aluno estiver com esse arquivo antigo**: o coletor antigo ignoraria a nova lista e continuaria descobrindo todos os sensores.

Para cada computador:

1. Pare o Node-RED com `Ctrl+C` no terminal.
2. Atualize **apenas `src/collect.cjs`** usando o arquivo entregue nesta pasta. Não é necessário reinstalar dependências ou substituir `src/nodered.cjs`.
3. No `.env` da pasta `Aula4/nodered`, configure:

```dotenv
MFM_BASE_URL=https://mfm-weg-app.eastus.cloudapp.azure.com/exchange
MFM_MODE=simulado
MFM_API_KEY=COLE_A_CHAVE_DA_EQUIPE_AQUI
```

A chave real não vem preenchida na entrega. Não a coloque na Function nem em um flow exportado. A URL deve terminar em **/exchange**, sem acrescentar `/auth` ou o ID do sensor.

4. Inicie novamente com `npm run nodered` e abra/recarregue `http://127.0.0.1:1880`.

Como usamos o MFM na Azure, não é necessário executar `npm start` para abrir o simulador local. O fluxo de MQTT continua usando sua configuração existente.

Se estiver usando diretamente a pasta que foi atualizada pelo assistente, o `flows.json` já contém os ajustes abaixo: reinicie o Node-RED e recarregue o editor **antes de dar Deploy**, para não sobrescrever o arquivo novo com o canvas antigo. Para ensinar aos alunos sem entregar o fluxo pronto, aplique as etapas seguintes no fluxo deles.

## 3. Reproduzir na interface: Function de coleta

1. Dê dois cliques em **Coleta de novos dados**.
2. No início do código, coloque a lista abaixo, antes do `if (msg.topic === 'pausar')`:

```javascript
const sensores = [
    '400000000000000000000001', // MotorScan_DEMO_01
    '400000000000000000000002'  // MotorScan_DEMO_02
];
```

Para usar um único sensor:

```javascript
const sensores = [
    'COLE_AQUI_O_ID_DE_24_CARACTERES'
];
```

O texto acima é um marcador: deve ser substituído pelo ID real. Para incluir outro sensor, acrescente uma linha com seu ID entre aspas, separada por vírgula. IDs repetidos são consultados somente uma vez por ciclo.

3. Dentro da chamada `global.get('coletarSensores')({ ... })`, acrescente:

```javascript
sensorIds: sensores,
apiKey: env.get('MFM_API_KEY'),
```

4. A expressão de `base` também foi ajustada para produzir uma mensagem clara se a variável estiver ausente:

```javascript
base: String(env.get('MFM_BASE_URL') || '').replace(/\/$/, ''),
```

O restante da função continua com pausa, trava contra ciclos sobrepostos, espera após 429, callbacks e status. Para evitar erro de cópia, esta é a Function completa da entrega:

```javascript
// EDITE AQUI: IDs dos sensores que esta equipe vai consultar.
// Copie cada ID do painel MFM. Estes dois são os sensores de demonstração.
const sensores = [
    '400000000000000000000001', // MotorScan_DEMO_01
    '400000000000000000000002'  // MotorScan_DEMO_02
];

if (msg.topic === 'pausar') {
    flow.set('coleta_pausada', true);
    node.status({ fill: 'grey', shape: 'ring', text: 'Automático pausado' });
    return;
}
if (msg.topic === 'retomar') flow.set('coleta_pausada', false);
if (msg.topic === 'timer' && (flow.get('coleta_pausada') ?? (env.get('MFM_AUTO') === 'false'))) return;
if (context.get('ocupado') || Date.now() < (context.get('aguardar') || 0)) return;
if (env.get('MFM_MODE') !== 'simulado') {
    node.warn('Conferir o contrato do MFM real antes de iniciar a coleta');
    return;
}
context.set('ocupado', true);
node.status({ fill: 'blue', shape: 'dot', text: 'Consultando sensores selecionados' });
let falhas = 0;
try {
    const total = await global.get('coletarSensores')({
        base: String(env.get('MFM_BASE_URL') || '').replace(/\/$/, ''),
        sensorIds: sensores,
        apiKey: env.get('MFM_API_KEY'),
        username: env.get('MFM_USERNAME'), password: env.get('MFM_PASSWORD'),
        getToken: () => flow.get('mfm_token'),
        setToken: token => flow.set('mfm_token', token),
        since: id => (flow.get('ultimasMedicoes', 'disco') || {})[id],
        series: payload => node.send({ payload, isSimulator: true, coleta: true }),
        warn: aviso => { falhas++; node.warn(aviso); }
    });
    node.status({ fill: falhas ? 'yellow' : 'green', shape: 'dot', text: total + ' sensores · ' + falhas + ' falhas' });
} catch (error) {
    if (error.status === 429) context.set('aguardar', Date.now() + error.retryAfter * 1000);
    node.status({ fill: 'red', shape: 'ring', text: error.message });
    node.warn(error.message);
} finally {
    context.set('ocupado', false);
}

```

Clique **Done / Concluído**.

## 4. Reproduzir na interface: consulta manual

1. Abra o Inject **3 - Listar medições**.
2. Troque o nome para **3 - Consultar sensores agora**.
3. Na propriedade `msg.topic`, mantenha o tipo **string** e troque `data` por `manual`.
4. Deixe sem repetição e sem disparo automático ao iniciar.
5. Clique **Done**.
6. Selecione somente o fio desse Inject até **Preparar consultas** e apague esse fio.
7. Ligue a saída do Inject à entrada de **Coleta de novos dados**.

Agora a consulta manual usa a mesma lista e o mesmo controle de duplicatas. Funciona mesmo com a coleta automática pausada, sem retomar o temporizador. Diferente da antiga consulta histórica manual, não reenvia os mesmos timestamps já registrados.

## 5. Reproduzir na interface: temporizador, pausa e retomada

- **Habilitar Leitura Automática**: nenhuma alteração obrigatória. Já repete a cada **2 segundos**. Para mudar X, abra o Inject → **Repeat / Repetir → interval / intervalo** e escolha, por exemplo, **10 segundos**. Essa é a frequência de consulta, independente da frequência de geração configurada no MFM.
- **Desabilitar Leitura Automática**: sem mudanças; `msg.topic = pausar`.
- Inject com `msg.topic = retomar`: dê o nome **Retomar leitura automática**. Não altere o topic nem o fio. Ele retoma e também executa uma consulta imediata.
- Clique no botão de ativação do **debug 1** para desativá-lo, caso esteja ativo: a saída bruta de login contém o token. O restante dos Debugs fica como estava.

Clique **Deploy**. Mudanças de `.env` ou de `src/collect.cjs` exigem **reiniciar o processo**, não apenas Deploy.

## 6. Testar com os alunos

1. Configure apenas o sensor A na lista. Inicie seu programador no MFM.
2. Acione **3 - Consultar sensores agora**. No **debug 4**, confira `sensor_id`, `value` e `measured_at`.
3. Repita sem uma medição nova: não deve aparecer outra mensagem com o mesmo timestamp.
4. Aguarde a próxima medição no MFM. Ela deve aparecer no próximo ciclo do Node-RED.
5. Acrescente o sensor B na lista e dê Deploy. A e B devem aparecer; sensores fora da lista não devem ser consultados.
6. Clique **Desabilitar Leitura Automática**. Aguarde; o timer deixa de coletar. Uma requisição que já estava em andamento pode terminar.
7. Clique **3 - Consultar sensores agora**: roda um ciclo mesmo pausado.
8. Clique **Retomar leitura automática**: o temporizador volta a produzir consultas.
9. Confira o assinante MQTT/Django: contrato e tópico continuam iguais, distinguindo os sensores por `sensor_id`.

A primeira consulta de um sensor sem checkpoint lê todo o histórico disponível. Depois, cada sensor usa seu próprio último timestamp (`ultimasMedicoes`, contexto `disco`) no parâmetro `initial_timestamp`. A API inclui o instante inicial; o coletor e a Function de checkpoint descartam essa repetição.

A pausa e o controle de ocupação são compartilhados nessa Function. Evite duplicar a Function inteira por sensor: basta acrescentar IDs à lista para manter o desenho e as proteções existentes.

## 7. Diagnóstico rápido

- **HTTP 401 com API key:** confira a chave no `.env`, se foi revogada, e reinicie o Node-RED. A coleta não tenta login com senha quando uma API key foi informada.
- **Lista de sensorId inválida:** use IDs de 24 caracteres hexadecimais, não nomes. Não deixe a lista vazia.
- **HTTP 403:** o sensor pode não existir ou o ID estar incorreto.
- **Nenhuma mensagem nova:** confira se o programa do sensor está ativo no MFM e se o timestamp é posterior ao último já lido.
- **API key vazia:** o coletor mantém o login Bearer antigo, usando `MFM_USERNAME` e `MFM_PASSWORD`. As credenciais fictícias do simulador local não autenticam automaticamente no MFM da Azure.
- Os botões antigos **1 - Fazer login** e **2 - Listar unidades** continuam como demonstração do caminho Bearer. Não são necessários para a nova coleta com API key e não foram reconfigurados nesta alteração.

O checkpoint continua sendo salvo antes da confirmação de entrega MQTT, como no projeto anterior. A proteção evita reprocessar leituras em ciclos normais; não representa garantia de entrega ponta a ponta após falhas.

## Arquivos alterados

- `node-red/userdir/flows.json`: quatro nós descritos na tabela, sem novos nós.
- `src/collect.cjs`: consulta direta por IDs e autenticação opcional por API key.
- `.env` / `.env.example`: endereço e campo da API key; outros valores preservados.
- `README.md`: orientação para esta etapa.
- `test/collect-selected.test.cjs`: testes sem acesso ao MFM ou ao broker real.
- Este guia: reprodução passo a passo.

Validação: cinco testes passaram, cobrindo seleção de IDs, timestamp, autenticação, erros, pausa/manual e contrato MQTT. Nenhuma publicação de teste foi enviada ao broker da turma.
