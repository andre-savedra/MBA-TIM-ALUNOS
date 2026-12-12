# CMMS Edge — detector de anomalias `rms-z-v1`

Aplicativo de borda (Go, somente biblioteca padrão) que roda no computador da
fábrica, escuta o broker MQTT local, aplica o mesmo motor de detecção do
backend Django e, ao confirmar **N leituras anômalas seguidas**, abre uma ordem
de manutenção no CMMS via HTTPS com chave de API.

O pacote gerado pelo CMMS contém o executável, o `config.json` e o
`LEIA-ME.txt`. O painel local abre em `http://127.0.0.1:8765` (ou na próxima
porta livre) e mostra o estado do CMMS, do broker, do fluxo de dados e do último
score.

## Arquivos

| Arquivo | Papel |
| --- | --- |
| `engine.go` | motor puro: expansão do payload, `computeScore`, `sequenceStep` |
| `engine_test.go` | teste de paridade com `parity_vectors.json` e testes de regras |
| `mqtt.go` | cliente MQTT 3.1.1 mínimo + WebSocket + TLS |
| `main.go` | `config.json`, estado em memória, heartbeat, ordens, sinais |
| `panel.go` | servidor HTTP somente em `127.0.0.1` e API do painel |
| `web/index.html` | painel embutido com `//go:embed` (HTML/CSS/JS puro) |
| `cmd/fat/main.go` | monta o Mach-O universal (arm64 + amd64) |
| `build.ps1` / `build.sh` | testam e compilam Windows, Linux e macOS universal |
| `parity_vectors.json` | vetores gerados pelo backend para o teste de paridade |

## Compilar

Requisito: Go 1.22 ou superior. Nenhuma dependência externa é usada
(`go.mod` sem `require`).

### Windows

```powershell
cd CMMS\edge
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Se o Go não estiver instalado, o script procura o toolchain local em
`CMMS\.tools\go\go\bin\go.exe`. Para instalá-lo manualmente:

```powershell
python -c "import urllib.request; urllib.request.urlretrieve('https://go.dev/dl/go1.23.4.windows-amd64.zip', 'CMMS/.tools/go.zip')"
python -c "import zipfile; zipfile.ZipFile('CMMS/.tools/go.zip').extractall('CMMS/.tools/go')"
```

### Linux / macOS

```bash
cd CMMS/edge
chmod +x build.sh
./build.sh
```

O script usa o Go do `PATH` (ou `CMMS/.tools/go/go/bin/go`, quando presente) com
`CGO_ENABLED=0`, `GOFLAGS=-mod=mod`, `GOTOOLCHAIN=local` e caches em
`CMMS/.tools/{gopath,gocache,tmp}`.

### Saídas em `edge/dist`

| Arquivo | Destino |
| --- | --- |
| `cmms-edge-windows-amd64.exe` | Windows x64 |
| `cmms-edge-linux-amd64` | Linux x64 |
| `cmms-edge-macos-universal` | macOS Apple Silicon + Intel (Mach-O fat) |

Os dois scripts rodam `go test ./...` antes de compilar e imprimem o caminho e o
tamanho de cada binário. O binário universal é montado por `go run ./cmd/fat`,
que escreve o cabeçalho `0xcafebabe` big-endian com `nfat_arch=2`, cputypes
`0x0100000c` (arm64) e `0x01000007` (amd64), `align=14` e slices alinhadas em
4096 bytes.

## Rodar

1. Descompacte o `.zip` gerado pelo CMMS em uma pasta (o `.zip` contém
   `cmms-edge.exe` ou `cmms-edge`, `config.json` e `LEIA-ME.txt`).
2. Dê dois cliques no executável (ou rode no terminal, na mesma pasta).
3. O painel abre automaticamente em `http://127.0.0.1:8765`.

Opções de linha de comando:

```text
-config <arquivo>   caminho alternativo do config.json
                    (padrão: config.json ao lado do executável)
-no-browser         não abre o navegador automaticamente
```

No macOS/Linux, libere a execução com `chmod +x cmms-edge` antes de rodar.

## `config.json`

O backend grava este contrato; campos extras são aceitos e preservados na
gravação feita pelo painel:

```json
{
  "cmms_base_url": "http://127.0.0.1:8000",
  "api_key": "valor-secreto",
  "model_id": "uuid",
  "model_name": "Detector X",
  "asset_name": "Compressor",
  "asset_code": "AT-1000",
  "broker_url": "127.0.0.1:1883",
  "topic": "cmms/uf1/at-1000",
  "username": "",
  "password": "",
  "persistence": 3,
  "max_gap_minutes": 30,
  "panel_port": 8765,
  "model": {
    "method": "rms-z-v1",
    "threshold": 1.23,
    "stats": {"var": {"mean": 0, "std": 1}},
    "persistence": 3,
    "max_gap_minutes": 30
  }
}
```

- `persistence` e `max_gap_minutes` do topo têm prioridade; se estiverem
  ausentes/zerados, o app usa os valores dentro de `model`.
- `panel_port` tenta a porta indicada e, se estiver ocupada, as dez seguintes
  (`8765` → `8766..8775`).
- A `api_key` nunca é exibida no painel nem no `/api/status`.
- O arquivo fica ao lado do executável e deve ser legível somente pelo usuário
  do app (o painel grava com permissão `0600` em sistemas Unix).

Brokers aceitos: `mqtt://` (1883), `mqtts://` (8883), `ws://` (80, path padrão
`/mqtt`) e `wss://` (443, path padrão `/mqtt`).

## Como o detector funciona

Para cada mensagem JSON recebida no tópico:

1. O payload é expandido em leituras: objetos viram caminhos com ponto
   (`motor.temperatura`); listas de objetos geram uma linha por elemento, com
   `[]` no caminho (`data[].data.velX`); listas de valores simples permanecem
   como valor. Limite de 5.000 linhas por payload.
2. O horário da leitura é a chave mais profunda cujo último segmento é
   `timestamp` e cujo valor é uma string ISO; sem ela, usa o horário de
   recebimento. Leituras sem nenhum valor são descartadas.
3. Para as variáveis presentes e com `std > 1e-9`:
   `z = (x - mean) / std` e `score = sqrt(mean(z²))`. As contribuições são
   ordenadas por `-|z|` e depois pelo nome.
4. A regra de sequência ignora instantes iguais/anteriores ao último, zera a
   contagem quando o intervalo passa de `max_gap_minutes`, incrementa em leitura
   anômala (`score >= threshold`) e zera em leitura normal. O episódio nasce na
   N-ésima leitura anômala seguida (`consecutive == persistence`).

O teste `TestParityWithBackend` lê `parity_vectors.json` e compara leituras,
scores (tolerância `1e-9`), contribuições e os sinalizadores `anomaly`,
`episode` e `ignored` com a saída do backend.

## Integração com o CMMS

- **Heartbeat** a cada 10 s:
  `POST {cmms_base_url}/api/v1/ml/edge/heartbeat/`
  com `X-API-Key: {api_key}` e
  `{"connected","broker_url","topic","messages","last_score","hostname","status"}`.
  `status` é `ok`, `anomalia` ou `conectando`.
- **Episódio**:
  `POST {cmms_base_url}/api/v1/ml/edge/anomaly/`
  com `{"reading_at","score","threshold","contributions","hostname","consecutive"}`.
  Se falhar, a ordem fica em memória e é reenviada a cada 10 s até o CMMS
  responder 2xx. O número da ordem é lido de `{"order":{"number":...}}`,
  `{"order":...}` ou `{"event":{"order":...}}`.

Os cartões do painel mostram o resultado das chamadas: CMMS online/offline,
última resposta e último sucesso; broker conectado/desconectado, URL e tópico;
mensagens recebidas e idade da última; último score com veredito OK/anomalia.

## Painel e API local

- O servidor escuta **somente** `127.0.0.1`; não é acessível pela rede.
- `GET /api/status` devolve o estado completo: modelo, ativo, limiar,
  `broker_connected`, `cmms_online`, `cmms_last_ok_at`, contadores, último score,
  veredito, últimas 120 leituras, contribuições e episódios com número da ordem.
- `POST /api/config` aceita apenas `Content-Type: application/json` (proteção
  CSRF; caso contrário responde **415**). Valida broker, tópico e URL do CMMS,
  grava o `config.json` e reconecta o broker.
- O HTML é embutido no executável (`//go:embed web/index.html`); não há arquivos
  externos para o painel.

## Primeira execução, avisos e assinatura

### Windows

O executável não é assinado. O SmartScreen pode exibir
“O Windows protegeu o computador”:

1. Clique em **Mais informações**.
2. Clique em **Executar assim mesmo**.

Se o arquivo veio de outro computador e estiver bloqueado, use
`Unblock-File .\cmms-edge.exe` (PowerShell) ou Propriedades → **Desbloquear**.

### macOS (Gatekeeper)

O binário não tem assinatura de desenvolvedor Apple nem notarização. No primeiro
uso o Gatekeeper pode bloquear:

- **Ajustes do Sistema → Privacidade e Segurança → “Abrir mesmo assim”**; ou
- remova o atributo de quarentena:

  ```bash
  xattr -dr com.apple.quarantine /caminho/para/cmms-edge
  ```

Em Apple Silicon, o macOS exige ao menos uma assinatura ad-hoc para binários
baixados. Se necessário:

```bash
codesign --force --sign - /caminho/para/cmms-edge
```

Esse comando cria uma assinatura **ad-hoc local**, não uma assinatura de
desenvolvedor. Para distribuir sem avisos seria necessário certificado Apple
Developer ID + notarização, o que está fora do escopo deste pacote.

### Linux

```bash
chmod +x cmms-edge-linux-amd64
./cmms-edge-linux-amd64
```

## Limitações conhecidas

- **Sem assinatura de código**: SmartScreen/Gatekeeper podem alertar; a
  assinatura ad-hoc do macOS não substitui notarização.
- **Fila de anomalias somente em memória**: se o processo for encerrado antes de
  o CMMS responder, o reenvio pendente é perdido. O histórico do gráfico também
  é em memória (últimas 120 leituras; últimos 100 episódios).
- **MQTT mínimo**: QoS 0 e 1, sem QoS 2, sem will/retain especial, sem
  autenticação por certificado cliente. TLS usa as raízes do sistema; não há
  opção de aceitar certificado inválido.
- **WebSocket mínimo**: handshake `Upgrade`, frames mascarados, ping/pong e
  close; sem extensões (permessage-deflate) nem proxy HTTP.
- **Sem auto-atualização**: para atualizar, substitua o executável mantendo o
  `config.json`.
- O painel é local por design; para monitorar de outro computador use a API do
  CMMS.

## Solução de problemas

| Sintoma | Verificação |
| --- | --- |
| “não foi possível ler config.json” | o `config.json` precisa estar ao lado do executável; use `-config` se estiver em outro lugar |
| cartão Broker “Desconectado” | URL/tópico, firewall local e credenciais; o erro aparece no próprio cartão |
| cartão CMMS “Offline” | `cmms_base_url`, `api_key` e se o CMMS está acessível; a última resposta aparece no cartão |
| painel não abre na porta esperada | outra instância pode estar rodando; o app tenta `panel_port+1` até `+10` |
| `go test` falha em `parity_vectors.json` | o arquivo deve estar em `CMMS/edge`; os vetores são gerados pelo backend |
| data/hora estranha no gráfico | o payload deve trazer `timestamp` ISO 8601; sem ele vale o horário de recebimento |
