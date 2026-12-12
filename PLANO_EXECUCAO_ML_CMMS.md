# Plano de execução — detector de anomalias (Machine Learning) num CMMS com telemetria MQTT

Este documento descreve, passo a passo, como um CMMS que já recebia telemetria por MQTT ganhou:

1. gráficos das variáveis **aninhadas** do JSON recebido;
2. uma tela de **treino interativo** de um detector de anomalias (histórico próprio ou JSON importado, marcação de falhas passadas no gráfico);
3. duas formas de **rodar o modelo**: em **background no CMMS** (a cada mensagem do broker) ou num **app edge** baixável para Windows/Mac, que escuta um broker local;
4. **abertura automática da ordem de manutenção** do ativo quando o detector confirma uma anomalia.

Foi escrito para ser entregue a outra IA de programação. Os nomes de telas, arquivos e tecnologias do CMMS de cada aluno podem diferir: adapte os nomes e mantenha os **comportamentos, contratos e critérios de aceite**.

---

## 1. Ponto de partida (pré-requisitos do CMMS)

O plano assume um CMMS web com backend de API e frontend SPA que **já** faz o seguinte:

- cadastra **ativos** (equipamentos);
- associa a um ativo uma **fonte de telemetria**: um tópico MQTT exato;
- mantém uma **conexão persistente com um broker MQTT** (WebSocket `ws://host:80/mqtt` ou TCP `mqtt://host:1883`) e **grava cada mensagem bruta** (JSON original, tópico, horário de recebimento, ativo vinculado);
- tem uma tela de **dados de produção**: lista os ativos conectados, mostra o último JSON, o histórico e um **gráfico por variável**;
- cria **ordens de manutenção** (solicitações) para um ativo, com perfis de usuário e permissões;
- tem **chaves de API** com escopos para sistemas externos.

Payload real recebido (gerado pelo simulador MFM e publicado pelo Node-RED). Uma mensagem pode trazer uma ou várias leituras:

```json
{
  "sensorId": "0cdf340984cbae93dcc4d193",
  "deviceId": "300000000000000000000002",
  "data": [
    {
      "timestamp": "2026-12-12T09:31:30.449Z",
      "data": {
        "surfaceTemperature": 49.2, "velX": 1.77, "velY": 2.58, "velZ": 2.56,
        "accelerationX": 0.25, "accelerationY": 0.20, "accelerationZ": 0.45,
        "speed": 1756.5, "fundamentalFrequency": 60, "operationTime": 1.15,
        "status": true, "lastTimestamp": "2026-12-12T09:31:30.449Z",
        "gatewayId": "gateway-simulado"
      }
    }
  ]
}
```

O **arquivo de importação** usado no treino tem o mesmo envelope, com centenas de itens em `data`.

---

## 2. Resultado esperado ao final

| Funcionalidade | Comportamento |
|---|---|
| Gráfico de variáveis | O seletor lista as variáveis **de dentro das listas** (`data[].data.velX`…), agrupadas por nível do JSON e com busca. Cada ponto do gráfico usa o **horário da leitura**, não o de chegada da mensagem. |
| Botão "Machine Learning" | Na tela de dados de produção; abre a tela de treino com o ativo já selecionado. |
| Treino interativo | 1) escolher a origem dos dados (histórico do ativo por período **ou** upload de JSON); 2) marcar as variáveis; ver o gráfico; **clicar para marcar falhas passadas** (ponto a ponto ou intervalo); 3) treinar e ver limiar, falhas detectadas, falsos alarmes e quantas ordens o histórico teria aberto, além do gráfico do score; 4) escolher onde o modelo roda. |
| Background | Cada nova mensagem do broker é avaliada pelo modelo ativo daquele ativo. |
| Edge | Download de um `.zip` (Windows ou Mac) com executável + configuração. Dois cliques → painel no navegador mostrando conexão com o CMMS, conexão com o Mosquitto local, se está recebendo dados e se está OK/anomalia. Endereço do broker e tópico editáveis no painel. |
| Ordem automática | Após **N leituras anômalas seguidas** (padrão 3), abre uma ordem de prioridade alta no ativo, com descrição explicando o que foi detectado. Se já houver uma ordem aberta por aquele modelo, **anota** nela em vez de duplicar. |

---

## 3. Arquitetura

```
Simulador/API ─HTTP─▶ Node-RED (gateway) ─MQTT─▶ Broker na nuvem ─▶ CMMS (grava mensagens)
                              │                                        │
                              │                                        ├─ avaliação em background ─▶ ordem
                              └─MQTT─▶ Broker local (Mosquitto/Aedes) ─▶ App edge ─HTTPS─▶ CMMS ─▶ ordem
```

- **Um único motor de detecção** com a mesma matemática no backend e no edge (o edge é reimplementado em outra linguagem, verificado por teste de paridade).
- O treino acontece **no CMMS**. O modelo é um JSON pequeno (média e desvio de cada variável + limiar). Ele roda no CMMS ou vai embutido no pacote do edge.
- O edge fala com o CMMS por **HTTP com chave de API** de escopo exclusivo, vinculada ao modelo.

---

## 4. Etapas de execução

### Etapa 1 — Variáveis aninhadas no gráfico (correção do que existia)

**Diagnóstico.** A função que achatava o JSON (`{"a":{"b":1}}` → `a.b`) **parava em listas**: `data` era tratado como um valor opaco. O seletor mostrava só `data`, não numérica, e o gráfico ficava vazio.

**Solução.** Criar uma função nova de **expansão em leituras** — sem alterar a antiga, para não quebrar o comportamento e os testes que dependem dela:

- percorrer o JSON; ao encontrar uma **lista de objetos**, gerar **uma linha por elemento**, marcando o caminho com `[]` (`data[].data.velX`);
- objetos aninhados viram caminhos com ponto; listas de valores simples continuam como valor;
- limitar a ~5.000 linhas por mensagem (proteção contra explosão combinatória);
- **horário da leitura**: procurar chaves cujo último segmento seja `timestamp`, preferindo a mais profunda (`data[].timestamp`); sem ela, usar o horário de recebimento;
- payloads sem lista continuam gerando **uma** leitura com as mesmas chaves de antes (compatibilidade).

Aplicar a expansão em:

- **lista de variáveis disponíveis**: devolver também `group` (`data[].data`) e `label` (`velX`) para o frontend agrupar;
- **série do gráfico**: um ponto por leitura, ordenado pelo horário da leitura, **deduplicado por instante** (a mesma leitura pode chegar em mais de uma mensagem; vale a última que tiver valor), limitado aos ~5.000 pontos mais recentes.

No frontend: seletor com **grupos** (ex.: "data[ ] › data", "Raiz da mensagem"), variáveis numéricas primeiro, as textuais marcadas "(texto)", e campo de busca.

Ajuste visual encontrado no caminho: o componente de gráfico não ocupava a altura do contêiner. Passar `height: 100%` ao componente.

**Aceite:** com o payload do item 1, o seletor mostra `surfaceTemperature`, `velX`, etc. sob o grupo `data[ ] › data`, e o gráfico de `surfaceTemperature` tem um ponto por leitura.

### Etapa 2 — Motor do detector (puro, sem bibliotecas)

**Método `rms-z-v1`** (escolhido por ser explicável em aula e portátil para o edge):

- para cada variável *v* escolhida: `z_v = (x_v − média_v) / desvio_v`, com média e desvio calculados **só no período normal**;
- **score** da leitura = `√(média dos z²)` das variáveis presentes na leitura;
- **anômala** se `score ≥ limiar`;
- contribuições = variáveis ordenadas por `|z|` (explicam a anomalia na ordem de serviço).

**Treino** — entrada: `readings = [{t: ISO, v: {variavel: número}}]`, lista de variáveis, lista de instantes marcados como falha, persistência N:

1. ordenar por tempo; leituras marcadas ficam **fora** do cálculo de média e desvio;
2. exigir ≥ 20 leituras normais;
3. descartar automaticamente variáveis **constantes** (desvio ≈ 0) ou com < 20 valores, e informar o motivo;
4. **limiar**:
   - sem marcações: `max(percentil 99,5% dos scores normais × 1,10; 1,0)`;
   - com marcações: testar cada score como candidato e escolher o de maior F1 (falhas marcadas detectadas × alarmes no normal), **descartando candidatos com mais de 2% de falso alarme**. O limiar final fica no meio entre o candidato e o maior score normal abaixo dele;
   - se nenhuma falha marcada se distingue: usar o limiar estatístico e **avisar** ("as falhas marcadas não se distinguem do comportamento normal nas variáveis escolhidas");
5. métricas: leituras, normais, falhas marcadas/detectadas, falsos alarmes e taxa, limiar e justificativa, variáveis descartadas, aviso, período, e **quantas ordens o histórico teria aberto** (episódios de N anômalas seguidas);
6. devolver também o score de cada leitura, para o gráfico de resultado.

**Aceite (dados sintéticos):** com 300 leituras normais e 5 leituras de falha marcadas (temperatura 75, vibração 6), detecta 5/5, zero falso alarme, 1 ordem histórica, e descarta a variável constante.

### Etapa 3 — Modelo de dados no backend

**Modelo detector:** nome; ativo; fonte de telemetria (opcional); origem dos dados (histórico/importado); variáveis; parâmetros (JSON do motor); métricas; falhas marcadas; persistência (padrão 3); intervalo máximo entre leituras para manter a sequência (padrão 30 min); **modo de implantação** (nenhum/background/edge); para o edge: endereço do broker local, tópico, chave de API vinculada, último contato e status reportado. Estado de execução: último score, último status (ok/anomalia), última leitura avaliada, contagem consecutiva, leituras avaliadas.

**Evento de anomalia:** modelo, instante da leitura, score, limiar, contribuições, origem (background/edge), ordem vinculada, se a ordem foi criada agora. **Restrição única (modelo, instante)**: torna idempotente o reenvio do mesmo episódio.

### Etapa 4 — API

| Método | Rota (exemplo) | Permissão | Função |
|---|---|---|---|
| GET | `/ml/sources/{fonte}/dataset/?start&end` | ver telemetria | histórico do ativo convertido em leituras numéricas + lista de variáveis (grupo/rótulo/contagem); booleanos ficam de fora |
| POST | `/ml/dataset/import/` (multipart `file`) | ver telemetria | aceita o envelope do MFM, uma lista de envelopes ou de leituras, ou o histórico exportado do próprio CMMS; **não grava** no banco; até 25 MB |
| GET/POST/DELETE | `/ml/models/` | ver / **gerenciar** telemetria | listar por ativo; **POST treina e salva**, devolvendo métricas e scores |
| POST | `/ml/models/{id}/deploy/` | gerenciar | modo (nenhum/background/edge), persistência, broker e tópico do edge; zera a sequência ao trocar de modo |
| POST | `/ml/models/{id}/edge-package/` | gerenciar | gera **chave nova** (revoga a anterior) e devolve o `.zip` |
| GET | `/ml/models/{id}/events/` | ver | episódios com número e status da ordem |
| POST | `/ml/edge/heartbeat/` | **chave de API com escopo `ml:edge` vinculada ao modelo** | status do edge: conectado ao broker?, mensagens, último score… |
| POST | `/ml/edge/anomaly/` | idem | episódio detectado no edge → abre/anota a ordem; recusa (409) se o modelo não estiver em modo edge |

Criar o escopo de API `ml:edge`.

### Etapa 5 — Avaliação contínua em background

- Gancho **após gravar** cada mensagem aceita: em Django, um sinal `post_save` + `transaction.on_commit`. A avaliação nunca pode derrubar a ingestão: capturar e registrar qualquer erro.
- Buscar os modelos em modo background **daquela fonte**; expandir a mensagem em leituras (Etapa 1); avaliar em ordem de tempo.
- Regras de sequência:
  - leitura com instante ≤ último avaliado é **ignorada** (repetida ou fora de ordem);
  - intervalo maior que o máximo **zera** a contagem;
  - anômala soma 1; normal zera;
  - ao atingir exatamente N → registrar o episódio e tratar a ordem.
- Atualizar no modelo: último score, status, instante, contagem consecutiva, total avaliado.

### Etapa 6 — Abertura automática da ordem

- Usar um **usuário de serviço** dedicado (ex.: "Detector de anomalias (IA)"), criado sob demanda, sem senha utilizável, com perfil que possa criar solicitações.
- Criar a ordem pelo **mesmo serviço** que a interface usa: prioridade **alta**, status inicial "solicitada", com descrição contendo o modelo, N leituras seguidas, o ativo, horário e score versus limiar, as 3 variáveis que mais se afastaram (com z e valor), a origem (CMMS ou edge + nome do computador) e uma orientação ("verificar o ativo e confirmar ou descartar").
- Se já existe ordem **aberta** gerada por esse modelo → **não abrir outra**: acrescentar uma anotação na linha do tempo da ordem existente.

### Etapa 7 — App edge

**Requisitos:** executável único, sem instalar nada, para Windows e Mac (Intel e Apple Silicon); dois cliques → abre o painel no navegador; zero edição de arquivos pelo usuário.

**Decisões:**

- **Go apenas com a biblioteca padrão**: compila de qualquer sistema para Windows e Mac e gera binário estático. Sem bibliotecas MQTT de terceiros (o ambiente não permitia baixá-las sem desligar a verificação de checksum), escreveu-se um cliente **MQTT 3.1.1 mínimo** (CONNECT com usuário/senha, SUBSCRIBE QoS 1, receber PUBLISH, PUBACK, PINGREQ, reconexão com backoff) e um cliente **WebSocket** mínimo (handshake, quadros mascarados, ping/pong). Aceita `mqtt://`, `mqtts://`, `ws://`, `wss://`.
- **Mesmo motor da Etapa 2**: expansão de leituras + score + persistência + regra de instante repetido e de intervalo. **Teste de paridade**: o backend gera vetores (envelopes reais, falhas injetadas, payload sem lista, payload parcial) com scores e decisões esperadas, e o teste do edge exige igualdade exata.
- `config.json` ao lado do executável: URL do CMMS, chave de API, id e nome do modelo, ativo, broker, tópico, persistência, parâmetros do modelo, porta do painel (8765; tenta as seguintes se estiver ocupada).
- **Painel local** (só em `127.0.0.1`): cartões CMMS / Mosquitto local / Recebendo dados / Último score; veredito OK ou anomalia; gráfico das últimas 120 leituras com o limiar; tabela de contribuições; lista de episódios com o número da ordem; formulário para trocar broker, tópico, usuário/senha MQTT e URL do CMMS ("Salvar e reconectar", grava no `config.json`). Para evitar alterações vindas de outros sites, o formulário só aceita POST com JSON.
- **Heartbeat** a cada 10 s; **episódio** enviado ao CMMS com nova tentativa a cada 10 s se o CMMS estiver fora do ar.
- **Pacote** gerado pelo CMMS: pasta com executável (permissão de execução gravada no zip), `config.json` e `LEIA-ME.txt`. A URL do CMMS vem do endereço da própria requisição (atenção ao proxy do frontend em desenvolvimento: deve resultar no endereço do backend).
- **Build:** Windows amd64 (`.exe`), Mac arm64 + amd64 unidos num **binário universal** (o cabeçalho Mach-O "fat" é escrito por uma ferramenta própria em Go) e Linux amd64 para testes. Conferir que a fatia arm64 tem **assinatura ad-hoc** (`LC_CODE_SIGNATURE`): o Apple Silicon mata binário arm64 sem assinatura.
- **Primeira execução:** sem certificado de desenvolvedor, o macOS mostra "Apple could not verify…" (liberar em *Ajustes › Privacidade e Segurança › Abrir mesmo assim* ou com `xattr -dr com.apple.quarantine <pasta>`) e o Windows mostra o SmartScreen (*Mais informações › Executar assim mesmo*).

### Etapa 8 — Frontend

- Na tela de dados de produção: seletor agrupado (Etapa 1) e botão **"Machine Learning"**, que leva o ativo selecionado como parâmetro.
- Tela de treino em **4 passos numerados**:
  1. **Dados:** ativo (só os que têm fonte MQTT); origem "Histórico" (período) ou "Importar JSON" (upload). Se não existir nenhum ativo com MQTT, mostrar um aviso explícito, porque o modelo sempre pertence a um ativo.
  2. **Variáveis e falhas:** lista de checkboxes agrupada por nível do JSON (pré-selecionar temperatura e vibrações); gráfico multissérie com opção "mesma escala (z)"; modos "marcar ponto" e "marcar intervalo" (dois cliques), com triângulos vermelhos nas marcações; botão "limpar marcações".
  3. **Treino:** nome, persistência N, botão "Treinar"; cartões de limiar, falhas detectadas x/y, falsos alarmes (%) e ordens que o histórico teria aberto; aviso quando houver; gráfico do score com linha do limiar, leituras anômalas e marcadas; explicação curta do método.
  4. **Implantação:** dois cartões, "Background no CMMS" (ativar) e "Edge computing" (broker local, tópico, sistema Windows/Mac, baixar). Painel "Funcionamento agora" com atualização a cada 5 s: status, score, sequência x/N, leituras avaliadas, última leitura; no edge, se o app está online, se o broker está conectado, o computador e as mensagens recebidas. Tabela das ordens abertas pelo detector com link. Botão "Desativar".
- Lista dos modelos do ativo, com "Abrir".
- Treinar e implantar exigem a permissão de gerenciar telemetria; os demais perfis só visualizam.

### Etapa 9 — Fazer o Node-RED entregar os dados ao broker local (para o edge)

Na saída da função que prepara a mensagem MQTT, ligar **um segundo nó mqtt out em paralelo** ao que vai para a nuvem, apontando para `127.0.0.1:1883`, com tópico, QoS e retain vazios (vêm do `msg`). Broker local: **Mosquitto** (`mosquitto -v`) ou, sem instalar nada, o nó **Aedes** (`node-red-contrib-aedes`), que fica solto no fluxo, sem fios. As duas saídas são independentes.

### Etapa 10 — Testes e validação

- **Backend:** expansão de variáveis e série por leitura; compatibilidade de payload sem lista; treino com falhas marcadas e variável constante; mínimo de leituras; API de treino e permissões; dataset do histórico e importação (inclusive JSON inválido); background abrindo **uma** ordem por episódio, ignorando reenvio e anotando um novo episódio na ordem aberta; pacote edge, heartbeat, anomalia, chave errada, rotação de chave e recusa quando o modelo não está em edge.
- **Edge:** teste de paridade com o backend e teste de parsing das URLs de broker.
- **Frontend:** seletor agrupado; navegação com o ativo; treino enviando só as variáveis escolhidas e as falhas; ativação em background; download edge; aviso sem ativos; perfil sem permissão.
- **Ponta a ponta real:** broker com TCP e WebSocket; CMMS rodando com a conexão MQTT; publicação no formato exato do Node-RED; importação do JSON; treino; background abrindo a ordem; executável edge conectando no broker local, conversando com o CMMS e abrindo outra ordem; troca de broker pelo painel.
- **Navegador:** telas reais com o backend no ar (login, seletor, marcação por clique, treino, download), verificando erros de console e de rede.

---

## 5. Armadilhas encontradas

| Armadilha | Como evitar |
|---|---|
| Achatamento de JSON que ignora listas | Expandir listas de objetos em leituras (Etapa 1), sem alterar a função antiga. |
| Campo obrigatório que não existe no payload (ex.: `quality`) | Conferir o contrato real antes de validar; preencher o padrão quando faltar. |
| Mesma leitura chegando em várias mensagens | Deduplicar por instante no gráfico; ignorar instante ≤ último no detector; restrição única no evento. |
| Marcar pontos normais como falha | O treino avisa e usa o limiar estatístico, em vez de baixar o limiar e gerar falsos alarmes. |
| Variável constante (ex.: frequência 60 Hz) | Descartar automaticamente e informar. |
| Binário arm64 sem assinatura no Mac | Conferir a assinatura ad-hoc na fatia arm64 do binário universal. |
| Gatekeeper/SmartScreen bloqueiam na 1ª execução | Documentar a liberação (ou `xattr -dr com.apple.quarantine`). |
| URL do CMMS errada no pacote edge (proxy de desenvolvimento) | Gerar a partir do endereço do backend e permitir corrigir no painel. |
| Gráfico com um terço da altura | `height: 100%` no componente de gráfico. |
| Botão de treino sem efeito em base nova | Avisar quando não há ativo com MQTT e desabilitar o botão. |
| Testes que compartilham o mesmo cliente HTTP | Reautenticar o cliente antes de cada ator (admin x chave do edge). |

---

## 6. Prompt sugerido para outra IA

> Você vai evoluir um CMMS web que já cadastra ativos, associa cada ativo a um tópico MQTT, mantém conexão com um broker, grava as mensagens JSON brutas e abre ordens de manutenção. Siga o documento "Plano de execução — detector de anomalias" anexo, etapa por etapa, adaptando nomes ao projeto. Antes de codar: leia o código atual e mostre onde ficam a ingestão MQTT, a tela de dados de produção, o gráfico por variável e o serviço de criação de ordens. Comece pela Etapa 1 e valide com o payload de exemplo. Não use bibliotecas novas no backend para o detector. Escreva testes para cada etapa e rode toda a suíte ao final de cada uma. No fim, faça a validação ponta a ponta descrita na Etapa 10.

---

## 7. Checklist de aceite

- [ ] Seletor do gráfico mostra variáveis de dentro de `data[]`, agrupadas e com busca.
- [ ] Botão Machine Learning abre o treino com o ativo selecionado.
- [ ] Treino com histórico e com JSON importado.
- [ ] Marcação por ponto e por intervalo; aviso quando a marcação não se distingue do normal.
- [ ] Métricas e gráfico do score com limiar.
- [ ] Background: 3 leituras anômalas seguidas abrem **uma** ordem de prioridade alta; nova detecção vira anotação.
- [ ] Edge: download Windows/Mac; painel com os 4 cartões; troca de broker pelo painel; ordem aberta via edge; o CMMS vê o edge online.
- [ ] Testes de backend, edge (paridade) e frontend passando.
