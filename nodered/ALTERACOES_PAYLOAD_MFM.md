# Mudança do payload MQTT — Aula 4

O MQTT agora preserva a estrutura e todos os campos recebidos do MFM. Mantivemos os mesmos nós e ligações; somente o conteúdo de três Functions mudou. Intervalo de coleta, lista de sensores, credenciais e broker não foram alterados.

Antes: payload normalizado (`sensor_id`, `value`, `measured_at`), apenas temperatura, tópico compartilhado.

Agora: `{sensorId, deviceId, data: [{timestamp, data: {...}}]}`, uma medição completa por publicação, tópico `senai/tim2026/professor/medicoes/<sensorId>`. O array `data` continua sendo array; apenas repartimos o lote para aproveitar o Split existente. Não publicamos novamente o histórico inteiro a cada consulta.

## Reproduzir com os alunos

1. Pause a coleta automática e exporte uma cópia do fluxo atual.
2. Abra cada Function abaixo e substitua seu código. Preserve as ligações.
3. Confira que o nó MQTT out usa `msg.topic` (campo Topic vazio), QoS 1 e retain desativado.
4. Clique Deploy e retome a coleta. Gere dados novos no simulador; não apague o checkpoint para testar.
5. No consumidor MQTT, assine `senai/tim2026/professor/medicoes/+` para visualizar todos, ou o tópico completo para um sensor. Ajuste `professor` se usar outra equipe.
6. No Edge, atualize `topic` em cada entrada de `config.json`, acrescentando `/sensorId`, e selecione `modelos/mfm_sensor_ativo_v2.json` para o sensor do anexo. Reinicie o Python. Os modelos antigos de temperatura continuam compatíveis, mas o modelo v2 usa as 194 medições anexadas.

Se carregar o projeto por arquivos, pare o Node-RED antes de substituir `flows.json` e reinicie-o; o processo aberto pode sobrescrever alterações externas. Importar o fluxo inteiro sem substituir o anterior pode duplicar a coleta. O arquivo do projeto já foi atualizado, mas a sessão aberta no editor precisa carregar a revisão ou receber as três alterações abaixo.

## Function: Adaptar

```javascript
// Mantém o envelope MFM e todos os campos; um item por mensagem após o Split.
const body = msg.payload;
if (env.get('MFM_MODE') !== 'simulado' || !msg.isSimulator) {
    node.error('Fluxo didático exige resposta do simulador.', msg); return null;
}
if (!body || !/^[0-9a-f]{24}$/.test(body.sensorId) || typeof body.deviceId !== 'string' || !Array.isArray(body.data)) {
    node.error('Envelope MFM inválido.', msg); return null;
}
msg.payload = body.data.map(row => ({ ...body, data: [row] }));
return msg;
```

## Function: Guardar último instante do sensor

```javascript
const p = msg.payload;
const row = p?.data?.[0];
const instante = Date.parse(row?.timestamp);
if (!p || !/^[0-9a-f]{24}$/.test(p.sensorId) || typeof p.deviceId !== 'string'
    || !Array.isArray(p.data) || p.data.length !== 1 || !Number.isFinite(instante)
    || !row.data || typeof row.data !== 'object' || Array.isArray(row.data)) return null;
if (!msg.coleta) return msg;
const ultimas = flow.get('ultimasMedicoes', 'disco') || {};
if (instante <= Date.parse(ultimas[p.sensorId])) return null;
ultimas[p.sensorId] = new Date(instante).toISOString();
flow.set('ultimasMedicoes', ultimas, 'disco');
return msg;
```

## Function: Preparar MQTT

```javascript
// Preserva o payload MFM, sem tokens, headers ou campos de normalização.
const p = msg.payload;
if (!p || !/^[0-9a-f]{24}$/.test(p.sensorId) || typeof p.deviceId !== 'string'
    || !Array.isArray(p.data) || p.data.length !== 1
    || !Number.isFinite(Date.parse(p.data[0]?.timestamp)) || !p.data[0]?.data) {
    node.warn('MQTT: envelope MFM inválido'); return null;
}
const team = String(env.get('MQTT_TEAM') || 'professor').trim();
if (!/^[a-zA-Z0-9_-]+$/.test(team)) { node.error('MQTT_TEAM inválido'); return null; }
node.status({ fill: 'green', shape: 'dot', text: team + ' | ' + p.sensorId });
return {
    topic: 'senai/tim2026/' + team + '/medicoes/' + p.sensorId,
    payload: JSON.stringify(p), qos: 1, retain: false
};
```

## O que verificar

- Debug e MQTT mostram os mesmos nomes/campos do MFM, incluindo vibração e rotação.
- Tópico termina com o `sensorId` presente no JSON.
- Uma nova medição gera uma publicação; repetir seu timestamp não gera outra na coleta automática.
- Os checkpoints anteriores permanecem válidos: as chaves já eram os IDs dos sensores.
- O checkpoint continua anterior à confirmação MQTT, como no projeto anterior; isto não é garantia de entrega exatamente uma vez.
- O Edge não criará ordens para timestamps históricos. Use `testar` ou gere novas medições para validar online.
- Outros consumidores do tópico antigo precisam atualizar a assinatura e o parser. O CMMS não foi modificado; a integração de ordens continua via Edge/HTTP.

Validação: 194 medições comparadas campo a campo entre entrada e publicação; nenhum campo do objeto de medição foi removido. Testes do Edge verificam o envelope, lote com múltiplos registros, deduplicação e equivalência entre dataset exportado e mensagens MQTT para treinamento.
