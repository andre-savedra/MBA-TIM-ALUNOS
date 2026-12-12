# Detector de anomalias (Machine Learning)

O CMMS treina um detector **explicável e portátil** (`rms-z-v1`) por ativo e pode
executá-lo de duas formas:

- **background no CMMS**: cada mensagem MQTT aceita é avaliada pelo modelo ativo
  daquele ativo;
- **app edge**: um executável Windows/macOS escuta um broker MQTT local
  (`127.0.0.1:1883`, TCP; WebSocket continua aceito como `ws://`/`wss://`), aplica o
  mesmo motor e conversa com o CMMS por chave de API.

Quando o detector confirma **N leituras anômalas seguidas** (padrão 3), o CMMS
abre automaticamente uma ordem de manutenção de prioridade alta. Se já existir
uma ordem aberta gerada pelo mesmo modelo, ela recebe uma **anotação** em vez de
uma nova ordem.

## Motor `rms-z-v1`

Para cada variável escolhida, usando **apenas o período normal** (leituras não
marcadas como falha):

```
z = (x - média) / desvio
score = sqrt(média(z²))          # das variáveis presentes na leitura
anômala se score >= limiar
```

- **Sem falhas marcadas**: limiar = `max(percentil 99,5% dos scores normais × 1,10; 1,0)`.
- **Com falhas marcadas**: testa cada score como candidato, escolhe o de maior F1
  (falhas detectadas × falsos alarmes no normal), descarta candidatos com mais de
  2% de falso alarme e usa o ponto médio entre o candidato e o maior score normal
  abaixo dele. Se as marcações não se distinguirem do normal, usa o limiar
  estatístico e **avisa** no resultado.
- Variáveis constantes (desvio ≈ 0) ou com menos de 20 valores são descartadas com
  o motivo; o treino exige ao menos 20 leituras normais.
- As contribuições (variáveis ordenadas por `|z|`) explicam a anomalia e aparecem
  na descrição da ordem de serviço.

## Variáveis aninhadas (payload com listas)

O payload do gateway costuma trazer listas de leituras:

```json
{
  "sensorId": "0cdf...",
  "data": [
    {"timestamp": "2026-12-12T09:31:30.449Z", "data": {"surfaceTemperature": 49.2, "velX": 1.77}}
  ]
}
```

A expansão em leituras percorre o JSON e gera **uma linha por elemento de lista**,
com caminhos como `data[].data.velX`, agrupados na interface por nível
(`data[ ] › data`). O horário de cada ponto é o `timestamp` da própria leitura
(não o horário de chegada da mensagem); payloads sem lista continuam gerando uma
leitura por mensagem, como antes. A mesma leitura chegando em mensagens repetidas
é deduplicada pelo instante.

## Treino na interface

**Dados de produção → Machine Learning** (ou `/ml?asset=<id>`), em 4 passos:

1. **Dados** — ativo com fonte MQTT; histórico por período ou JSON importado
   (envelope do gateway, lista de envelopes/leituras ou export do CMMS; até 25 MB,
   sem gravar no banco).
2. **Variáveis e falhas** — checkboxes agrupadas (temperatura/vibração
   pré-selecionadas), gráfico multissérie com opção de escala z, marcação de falhas
   por ponto ou por intervalo (dois cliques) e triângulos vermelhos.
3. **Treino** — nome, persistência N e resultado: limiar, falhas detectadas,
   falsos alarmes (%), ordens que o histórico teria aberto, avisos, variáveis
   descartadas e gráfico do score com a linha do limiar.
4. **Implantação** — ativar em background, configurar broker/tópico do edge e
   baixar o pacote, acompanhar o funcionamento (atualiza a cada 5 s) e ver as
   ordens abertas pelo detector.

Treinar, implantar e baixar o pacote exigem `telemetry.manage` (admin ou analista);
os demais perfis apenas visualizam.

## Background

Um sinal `post_save` em `TelemetryMessage`, executado em `transaction.on_commit`,
avalia a mensagem nos modelos em modo `background` daquela fonte (ou do ativo,
quando o modelo não tem fonte vinculada):

- leitura com instante ≤ último avaliado é ignorada (repetida/fora de ordem);
- intervalo maior que o máximo (padrão 30 min) zera a sequência;
- anômala soma 1, normal zera; ao atingir **exatamente N** o episódio é registrado;
- erros são capturados e registrados: a avaliação nunca derruba a ingestão.

O detector guarda último score, último status, último instante avaliado, contagem
consecutiva e total avaliado; o evento tem restrição única `(modelo, instante)`,
o que torna idempotente o reenvio do mesmo episódio.

## App edge

O CMMS gera um `.zip` com executável, `config.json` e `LEIA-ME.txt`. O app:

- abre um painel em `http://127.0.0.1:8765` (tentando as portas seguintes) com os
  cartões **CMMS**, **Broker local**, **Recebendo dados** e **Último score**;
- conecta em `mqtt://`, `mqtts://`, `ws://` ou `wss://`, assina o tópico e aplica
  o mesmo motor;
- envia **heartbeat a cada 10 s** e, em cada episódio, chama
  `POST /api/v1/ml/edge/anomaly/` com nova tentativa a cada 10 s;
- permite trocar broker, tópico, credenciais MQTT e URL do CMMS pelo painel
  (formulário aceita somente `POST` com `Content-Type: application/json`).

O código, o build e os avisos de primeira execução estão em
[`edge/README.md`](../edge/README.md). O binário macOS é universal (Intel + Apple
Silicon); sem certificado de desenvolvedor, o Gatekeeper exige liberação manual e,
em Apple Silicon, pode ser necessário `codesign --force --sign -` localmente.

### Node-RED entregando os dados ao broker local

No fluxo que já publica a mensagem na nuvem, acrescente **um segundo nó `mqtt out`
em paralelo** (mesma saída da função que prepara o payload), apontando para
`127.0.0.1:1883` com tópico, QoS e retain vazios (herdados do `msg`). As duas
saídas são independentes: a nuvem continua recebendo pelo broker remoto e o app
edge recebe pelo broker local. Para o broker local use o **Mosquitto**
(`mosquitto -v`) ou, sem instalar nada, o nó **Aedes**
(`node-red-contrib-aedes`), que pode ficar solto no fluxo.

## Paridade entre backend e edge

`python manage.py ml_parity_vectors` grava `edge/parity_vectors.json` com casos de
expansão (envelope com listas, payload plano, falhas injetadas e payload parcial),
scores e decisões esperadas. O teste do app edge (`go test ./...`) exige que o
motor Go reproduza os mesmos valores (tolerância 1e-9 por ser ponto flutuante).

## Configuração

| Variável | Descrição |
| --- | --- |
| `ML_EDGE_DIST_DIR` | diretório dos binários do edge (padrão `edge/dist`) |
| `CMMS_PUBLIC_BASE_URL` | URL pública usada no `config.json` do pacote (vazio = host da requisição) |

A senha do broker MQTT do CMMS continua sendo configurada em
**Administração → Broker MQTT** (criptografada no banco).
