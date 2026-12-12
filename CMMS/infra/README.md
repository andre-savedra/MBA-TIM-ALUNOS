# Deploy no Azure — App Service + PostgreSQL

Infraestrutura mínima para o CMMS-SENAI, com **segredos apenas nas App Settings**
(não há Key Vault), três serviços e o primeiro deploy já automatizado.

## O que é criado

| Recurso | SKU/configuração | Finalidade |
| --- | --- | --- |
| Resource Group | — | agrupa tudo |
| App Service Plan Linux | **F1 gratuito**, 1 GB / 60 CPU min/dia | plano compartilhado pelos dois Web Apps |
| `cmms-senai-back-*` | Python 3.13 | API Django/ASGI + worker MQTT |
| `cmms-senai-front-*` | Node 20 LTS | build Vue + proxy `/api` e `/mcp` |
| PostgreSQL Flexible Server | **Standard_B1ms**, 32 GB, sem HA | banco `cmms` |
| Firewall do PostgreSQL | Azure Services + IP local | acesso do App Service e da sua máquina |

O frontend faz proxy de `/api` e `/mcp` para o backend no próprio host. Assim o
cookie de refresh continua **same-origin** e não é necessário CORS/cookie
cross-site entre dois domínios `azurewebsites.net`.

A senha do PostgreSQL e a `SECRET_KEY` do Django são gravadas como App Settings
do backend pelo Bicep. O frontend não recebe segredo algum.

Custo aproximado: **US$ 13–20/mês** (PostgreSQL B1ms + storage; o plano F1 é
gratuito), variando por região e câmbio.

### F1 versus B1

- **F1 (padrão)**: gratuito, 60 minutos de CPU/dia, sem Always On. O app pode
  dormir após ociosidade e o worker MQTT para junto; suficiente para demo,
  homologação e uso esporádico.
- **B1 (opcional)**: Always On, necessário para manter a conexão MQTT 24/7.
  Assinaturas novas frequentemente começam com cota **0** para B1. Solicite
  aumento em **Azure Portal > Quotas > App Service** e depois rode:

  ```bash
  APP_SKU=B1 ./infra/deploy.sh
  # Windows:
  .\infra\deploy.ps1 -AppSku B1
  ```

  A assinatura usada no primeiro teste retornou
  `SubscriptionIsOverQuotaForSku` (B1 = 0). O F1 também estava com 0 nessa
  assinatura/região, então o script tenta automaticamente, em sequência:
  `brazilsouth`, `eastus2`, `centralus`, `westus2` e `eastus`. Se **todas**
  retornarem cota 0, é necessário solicitar cota no portal; não há como criar o
  App Service sem ela.

  ```bash
  # ver o erro completo e as regiões testadas
  ./infra/deploy.sh
  ```

## Pré-requisitos

- Azure CLI autenticado: `az login`
- `uv`, Node.js 20+/npm, `zip`, `curl` e `rsync` (macOS/Linux)
- Permissão para criar Resource Group, Web Apps e PostgreSQL na assinatura

## Opção 1 — script único (recomendado)

### macOS/Linux

```bash
chmod +x infra/deploy.sh
./infra/deploy.sh
```

Personalização:

```bash
RESOURCE_GROUP=meu-rg LOCATION=brazilsouth ./infra/deploy.sh
```

### Windows (PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\deploy.ps1
```

Personalização:

```powershell
.\infra\deploy.ps1 -ResourceGroup meu-rg -Location brazilsouth
```

O script:

1. cria/atualiza o Resource Group;
2. executa `infra/main.bicep` (plano, dois Web Apps, PostgreSQL, firewall);
3. gera senhas aleatórias na primeira execução e guarda em `.azure/` (ignorado
   pelo git, permissão restrita);
4. gera `requirements.txt`, builda o frontend e monta os dois artefatos;
5. faz o **primeiro deploy** do backend e do frontend com `az webapp deploy`;
6. aguarda `/api/v1/health` e `/healthz` responderem;
7. imprime as variáveis que devem ser cadastradas na pipeline.

## Opção 2 — Bicep manual

```bash
RG=cmms-senai-rg
LOCATION=brazilsouth
SUFFIX=$(LC_ALL=C tr -dc 'a-z0-9' </dev/urandom | head -c 6)

az group create -n "$RG" -l "$LOCATION"

az deployment group create \
  -g "$RG" -n "cmms-senai-$SUFFIX" \
  --template-file infra/main.bicep \
  --parameters \
    prefix=cmms-senai location="$LOCATION" suffix="$SUFFIX" \
    dbAdminLogin=cmmsadmin \
    dbAdminPassword='<senha-forte>' \
    djangoSecretKey='<secret-key-forte>' \
    developerIpAddress="$(curl -s https://api.ipify.org)"
```

A senha e a `SECRET_KEY` devem ser geradas localmente, por exemplo:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

O Bicep devolve `backendAppName`, `frontendAppName`, `backendUrl`,
`frontendUrl`, `databaseHost` e `resourceGroupName`.

Depois, faça o primeiro deploy manual:

```bash
# backend (requirements.txt + backend/ + scripts/startup.sh na raiz do zip)
az webapp deploy -g "$RG" -n "cmms-senai-back-$SUFFIX" \
  --src-path backend.zip --type zip --clean true

# frontend (dist/ + server.mjs na raiz do zip)
az webapp deploy -g "$RG" -n "cmms-senai-front-$SUFFIX" \
  --src-path frontend.zip --type zip --clean true
```

## Pipeline do Azure DevOps

1. Crie uma **service connection** Azure Resource Manager chamada `cmms-azure`
   (ou ajuste `azureSubscription` no YAML).
2. Em **Pipelines > Variables**, cadastre:

   | Variável | Onde obter |
   | --- | --- |
   | `azureSubscription` | nome da service connection |
   | `resourceGroupName` | `.azure/pipeline-variables.env` |
   | `backendAppName` | `.azure/pipeline-variables.env` |
   | `frontendAppName` | `.azure/pipeline-variables.env` |

3. Crie a pipeline apontando para `azure-pipelines.yml` no repositório.

A pipeline executa lint, testes (backend com PostgreSQL), build dos dois
artefatos e deploy em `main`. **Ela não grava segredos**: as App Settings já
foram configuradas pelo Bicep/primeiro deploy. O frontend só é publicado depois
do backend.

## App Settings relevantes (backend)

| Setting | Origem |
| --- | --- |
| `SECRET_KEY` | parâmetro `djangoSecretKey` |
| `DATABASE_URL` | montado pelo Bicep com a senha do PostgreSQL |
| `ALLOWED_HOSTS` | hostname do backend |
| `CSRF_TRUSTED_ORIGINS` / `CORS_ALLOWED_ORIGINS` | hostname do frontend |
| `MQTT_WORKER_ENABLED` | `true` |
| `MQTT_CREDENTIALS_KEY` | vazio (deriva de `SECRET_KEY`) ou valor estável |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true` (Oryx instala `requirements.txt`) |

O broker MQTT é configurado depois em **Administração > Broker MQTT**; a senha
do broker fica criptografada no PostgreSQL, não em App Setting.

## Operação

- Logs: `az webapp log tail -g <rg> -n <app>`
- Reiniciar: `az webapp restart -g <rg> -n <app>`
- Health: `https://<backend>/api/v1/health` e `https://<frontend>/healthz`
- O worker MQTT deve rodar em **uma instância**. No F1 ele pode ser suspenso
  quando o app fica ocioso; para operação contínua use B1 com Always On ou um
  processo `mqtt_worker` com instância persistente. Se aumentar o número de
  instâncias, use `MQTT_WORKER_ENABLED=false` e um worker dedicado.
- O PostgreSQL B1ms é o menor SKU; para produção real avalie backup/HA e
  connection pooling.
- Se a região ainda não oferecer Python 3.13, altere `linuxFxVersion` e
  `PYTHON_VERSION` no Bicep para `3.12` (o backend exige `>=3.12`).

## Remover tudo

```bash
az group delete -n <resource-group> --yes --no-wait
```


## Diagnóstico rápido

- **O script sai sem imprimir nada no macOS**: versões antigas usavam
  `tr </dev/urandom | head`, que retorna 141 sob `set -o pipefail`. A versão
  atual gera segredos com `python3` e tem um trap que mostra a linha da falha.
  Se ainda houver um `.azure/state.env` incompleto, apague-o e rode novamente.
- **`az bicep` não encontrado**: o script instala automaticamente; para rodar
  manualmente use `az bicep install`.
- **Backend não sobe**: `az webapp log tail -g <rg> -n <backend>`; verifique o
  build do Oryx (`requirements.txt`) e as App Settings `DATABASE_URL`/`SECRET_KEY`.
- **Frontend 503**: confirme que o zip contém `server.mjs` e `dist/`, e que o
  startup command é `node server.mjs`.
- **PostgreSQL recusando conexão**: confirme a regra de firewall
  `AllowAzureServices` e, para acesso local, o IP em `LocalDeveloper`.
- **Python 3.13 indisponível na região**: troque para `3.12` no Bicep e no
  startup; o projeto suporta `>=3.12`.
- **Erro no meio do script**: rode `bash -x infra/deploy.sh` para ver o comando
  exato. Nenhum segredo é impresso pelo script além do conteúdo local de
  `.azure/`.
- **`SubscriptionIsOverQuotaForSku` em todas as regiões**: a assinatura não tem
  cota de App Service para o SKU. Abra <https://aka.ms/azure-quota>, selecione
  Provider **App Service**, a região desejada e solicite `F1` ou `B1`. Depois:
  `APP_SKU=B1 ./infra/deploy.sh`. Se a assinatura for restrita (trial/estudante),
  o aumento pode exigir upgrade do plano de assinatura.

## Deploy manual via Kudu SCM

O `az webapp deploy --type zip` usado por `infra/deploy.sh` e pela pipeline é um
wrapper para o **ZipDeploy do Kudu**. Se quiser usar o SCM diretamente (portal ou
API), o procedimento é o mesmo: gerar um zip com o layout correto e enviá-lo para
`https://<app>.scm.azurewebsites.net/api/zipdeploy`.

### 1. Gerar os zips

Backend (raiz do zip):

```text
requirements.txt
backend/                 # código Django
scripts/startup.sh
```

Frontend (raiz do zip):

```text
dist/                    # build Vite
server.mjs               # servidor estático + proxy /api e /mcp
```

O script `infra/deploy.sh` gera esses zips em `.azure/build/backend.zip` e
`.azure/build/frontend.zip`. Para gerar manualmente:

```bash
mkdir -p /tmp/backend-drop/scripts
cd backend
uv export --frozen --no-dev --no-hashes --format requirements-txt > /tmp/backend-drop/requirements.txt
rsync -a --exclude '.venv' --exclude 'db.sqlite3' --exclude '__pycache__' \
  ./ /tmp/backend-drop/backend/
cp ../scripts/startup.sh /tmp/backend-drop/scripts/startup.sh
(cd /tmp/backend-drop && zip -qr /tmp/backend.zip .)

cd ../frontend
npm ci && npm run build
mkdir -p /tmp/frontend-drop
cp -R dist /tmp/frontend-drop/dist
cp server.mjs /tmp/frontend-drop/server.mjs
(cd /tmp/frontend-drop && zip -qr /tmp/frontend.zip .)
```

### 2. Credenciais de publicação

No portal: **Web App > Deployment Center > FTPS credentials** (ou
**Configuration > General settings > SCM Basic Auth Publishing Credentials**).
Por CLI:

```bash
RG=cmms-senai-rg-xxxxxx
BACK=cmms-senai-back-xxxxxx
FRONT=cmms-senai-front-xxxxxx

BACK_USER="$(az webapp deployment list-publishing-credentials -g "$RG" -n "$BACK" --query publishingUserName -o tsv)"
BACK_PASS="$(az webapp deployment list-publishing-credentials -g "$RG" -n "$BACK" --query publishingPassword -o tsv)"
FRONT_USER="$(az webapp deployment list-publishing-credentials -g "$RG" -n "$FRONT" --query publishingUserName -o tsv)"
FRONT_PASS="$(az webapp deployment list-publishing-credentials -g "$RG" -n "$FRONT" --query publishingPassword -o tsv)"
```

Se o comando falhar, habilite **SCM Basic Auth Publishing Credentials** no
portal. Evite imprimir essas variáveis em logs/CI; para automação prefira
`az webapp deploy` com service connection.

### 3. Enviar via API Kudu

Backend:

```bash
curl -fS -u "$BACK_USER:$BACK_PASS" \
  -H "Content-Type: application/zip" \
  --data-binary @/tmp/backend.zip \
  "https://$BACK.scm.azurewebsites.net/api/zipdeploy?isAsync=true"
```

Frontend:

```bash
curl -fS -u "$FRONT_USER:$FRONT_PASS" \
  -H "Content-Type: application/zip" \
  --data-binary @/tmp/frontend.zip \
  "https://$FRONT.scm.azurewebsites.net/api/zipdeploy?isAsync=true"
```

Acompanhe o deployment:

```bash
curl -s -u "$BACK_USER:$BACK_PASS" \
  "https://$BACK.scm.azurewebsites.net/api/deployments/latest" | python3 -m json.tool
```

O backend precisa de `SCM_DO_BUILD_DURING_DEPLOYMENT=true` (o Oryx instala o
`requirements.txt`). O frontend já vai buildado no zip, então use
`SCM_DO_BUILD_DURING_DEPLOYMENT=false` para não tentar buildar de novo.

### 4. Startup command

O Bicep já configura, mas se estiver criando os Web Apps manualmente:

```bash
az webapp config set -g "$RG" -n "$BACK" --startup-file "bash scripts/startup.sh"
az webapp config set -g "$RG" -n "$FRONT" --startup-file "node server.mjs"
```

O frontend também precisa de:

```bash
az webapp config appsettings set -g "$RG" -n "$FRONT" --settings \
  WEBSITES_PORT=8080 \
  BACKEND_ORIGIN="https://$BACK.azurewebsites.net" \
  SCM_DO_BUILD_DURING_DEPLOYMENT=false
```

### 5. Pelo portal (ZipDeployUI)

1. Abra `https://<app>.scm.azurewebsites.net/ZipDeployUI`.
2. Arraste o zip correspondente.
3. Para o backend, acompanhe o build do Oryx em
   `https://<app>.scm.azurewebsites.net/api/deployments/latest/log`.
4. Teste:
   - backend: `https://<backend>/api/v1/health`
   - frontend: `https://<frontend>/healthz`

### 6. Pelo console Kudu

1. Abra `https://<app>.scm.azurewebsites.net/DebugConsole`.
2. Vá para `/home/site/wwwroot`.
3. Confirme `scripts/startup.sh` (backend) ou `server.mjs` + `dist/` (frontend).
4. Reinicie o app:
   ```bash
   az webapp restart -g "$RG" -n "$BACK"
   az webapp restart -g "$RG" -n "$FRONT"
   ```

### 7. Pipeline

O task `AzureWebApp@1` da [pipeline](../azure-pipelines.yml) também usa Kudu
ZipDeploy. Não é necessário configurar Git deployment nem FTP; basta publicar os
zips com os layouts acima. O pipeline não envia segredos: as App Settings são
gerenciadas pelo Bicep/portal.
