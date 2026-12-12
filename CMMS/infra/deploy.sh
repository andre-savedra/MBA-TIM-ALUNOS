#!/usr/bin/env bash
# CMMS-SENAI — deploy completo no Azure (macOS/Linux).
# Cria Resource Group, PostgreSQL Flexible Server, plano B1 e dois Web Apps
# (backend Django e frontend Vue), gera segredos locais e faz o primeiro deploy
# de ambos os códigos via `az webapp deploy`.
#
# Uso:
#   ./infra/deploy.sh
#   RESOURCE_GROUP=meu-rg LOCATION=brazilsouth ./infra/deploy.sh
#
# Requisitos: az (com login), uv, node/npm, zip, curl, python3 e rsync.
set -euo pipefail
trap 'echo "ERRO: comando falhou na linha $LINENO (código $?)" >&2' ERR

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE_DIR="$ROOT/.azure"
STATE_FILE="$STATE_DIR/state.env"
TEMPLATE="$ROOT/infra/main.bicep"
PREFIX="${PREFIX:-cmms-senai}"
LOCATION="${LOCATION:-brazilsouth}"
DB_ADMIN="${DB_ADMIN:-cmmsadmin}"
DB_NAME="${DB_NAME:-cmms}"
ALLOW_LOCAL_IP="${ALLOW_LOCAL_IP:-true}"
APP_SKU="${APP_SKU:-F1}"

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"

if [ -f "$STATE_FILE" ]; then
  # shellcheck disable=SC1090
  . "$STATE_FILE"
fi

for cmd in az uv node npm zip curl python3 rsync; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERRO: comando '$cmd' não encontrado no PATH." >&2
    exit 1
  fi
done

# Python evita o SIGPIPE de `tr | head` sob `set -o pipefail` no macOS.
random_string() {
  python3 -c 'import secrets,string,sys; n=int(sys.argv[1]); print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(n)))' "${1:-32}"
}
random_suffix() {
  python3 -c 'import secrets,string; print("".join(secrets.choice(string.ascii_lowercase+string.digits) for _ in range(6)))'
}

SUFFIX="${SUFFIX:-$(random_suffix)}"
RESOURCE_GROUP="${RESOURCE_GROUP:-cmms-senai-rg-$SUFFIX}"
DB_PASSWORD="${DB_PASSWORD:-$(random_string 32)}"
DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY:-$(random_string 64)}"

write_state() {
  cat > "$STATE_FILE" <<STATE
# Arquivo local com segredos do deploy. NÃO versionar (já está no .gitignore).
SUFFIX=$SUFFIX
RESOURCE_GROUP=$RESOURCE_GROUP
LOCATION=$LOCATION
PREFIX=$PREFIX
DB_ADMIN=$DB_ADMIN
DB_NAME=$DB_NAME
DB_PASSWORD=$DB_PASSWORD
DJANGO_SECRET_KEY=$DJANGO_SECRET_KEY
STATE
  chmod 600 "$STATE_FILE"
}
write_state

echo "==> Verificando login no Azure"
if ! az account show >/dev/null 2>&1; then
  echo "Faça login primeiro: az login" >&2
  exit 1
fi
SUBSCRIPTION_ID="$(az account show --query id -o tsv)"
SUBSCRIPTION_NAME="$(az account show --query name -o tsv)"
echo "    assinatura: $SUBSCRIPTION_NAME ($SUBSCRIPTION_ID)"

if ! az bicep version >/dev/null 2>&1; then
  echo "==> Instalando Bicep CLI"
  az bicep install
fi

echo "==> Criando/atualizando Resource Group $RESOURCE_GROUP em $LOCATION"
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" --output none

LOCAL_IP=""
if [ "$ALLOW_LOCAL_IP" = "true" ]; then
  LOCAL_IP="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
  if [ -n "$LOCAL_IP" ]; then
    echo "==> Liberando acesso local ao PostgreSQL para $LOCAL_IP"
  else
    echo "    aviso: não foi possível obter o IP público local; siga apenas com Azure Services."
  fi
fi

# Tenta a região pedida e, se a cota do SKU for 0, tenta outras regiões.
# A cota de App Service é por assinatura + região + SKU.
LOCATION_CANDIDATES="${LOCATIONS:-$LOCATION eastus2 centralus westus2 eastus}"
CHOSEN_LOCATION=""
DEPLOYMENT_NAME=""
for CANDIDATE in $LOCATION_CANDIDATES; do
  ATTEMPT_NAME="cmms-senai-${SUFFIX}-${CANDIDATE}-$(date +%Y%m%d%H%M%S)"
  echo "==> Executando Bicep em $CANDIDATE com SKU $APP_SKU ($ATTEMPT_NAME)"
  set +e
  DEPLOY_OUTPUT="$(az deployment group create \
    --resource-group "$RESOURCE_GROUP" \
    --name "$ATTEMPT_NAME" \
    --template-file "$TEMPLATE" \
    --parameters "prefix=$PREFIX" "location=$CANDIDATE" "suffix=$SUFFIX" \
      "appServicePlanSku=$APP_SKU" \
      "dbAdminLogin=$DB_ADMIN" "dbAdminPassword=$DB_PASSWORD" \
      "djangoSecretKey=$DJANGO_SECRET_KEY" "databaseName=$DB_NAME" \
      "developerIpAddress=$LOCAL_IP" \
    --output none 2>&1)"
  DEPLOY_STATUS=$?
  set -e
  if [ -n "$DEPLOY_OUTPUT" ]; then
    printf '%s\n' "$DEPLOY_OUTPUT"
  fi
  if [ "$DEPLOY_STATUS" -eq 0 ]; then
    CHOSEN_LOCATION="$CANDIDATE"
    DEPLOYMENT_NAME="$ATTEMPT_NAME"
    break
  fi
  if printf '%s' "$DEPLOY_OUTPUT" | grep -q "SubscriptionIsOverQuotaForSku"; then
    echo "    sem cota de $APP_SKU em $CANDIDATE; tentando próxima região..." >&2
    continue
  fi
  echo "ERRO: deployment falhou em $CANDIDATE (exit $DEPLOY_STATUS)." >&2
  exit "$DEPLOY_STATUS"
done

if [ -z "$CHOSEN_LOCATION" ]; then
  cat >&2 <<QUOTA
ERRO: nenhuma região testada tem cota para $APP_SKU (App Service).
Solicite cota em: https://aka.ms/azure-quota
  Provider: App Service
  Região: $LOCATION
  SKU: $APP_SKU (ou B1)
Depois rode: APP_SKU=B1 ./infra/deploy.sh
QUOTA
  exit 1
fi

if [ "$CHOSEN_LOCATION" != "$LOCATION" ]; then
  echo "==> Região escolhida: $CHOSEN_LOCATION (a original $LOCATION não tinha cota)"
  LOCATION="$CHOSEN_LOCATION"
  write_state
fi

OUTPUTS_JSON="$(az deployment group show \
  --resource-group "$RESOURCE_GROUP" --name "$DEPLOYMENT_NAME" \
  --query properties.outputs -o json)"
get_output() {
  printf '%s' "$OUTPUTS_JSON" | python3 -c \
    "import json,sys; print(json.load(sys.stdin)['$1']['value'])"
}
BACKEND_APP="$(get_output backendAppName)"
FRONTEND_APP="$(get_output frontendAppName)"
BACKEND_URL="$(get_output backendUrl)"
FRONTEND_URL="$(get_output frontendUrl)"
DATABASE_HOST="$(get_output databaseHost)"

echo "==> Preparando artefatos"
BUILD_DIR="$STATE_DIR/build"
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR/stage-backend/scripts" "$BUILD_DIR/stage-frontend"

# Backend: código + requirements de produção + startup.sh na raiz do artefato.
rsync -a \
  --exclude '.venv' --exclude 'db.sqlite3' --exclude '__pycache__' \
  --exclude '.pytest_cache' --exclude '.ruff_cache' --exclude '.mypy_cache' \
  "$ROOT/backend/" "$BUILD_DIR/stage-backend/backend/"
cp "$ROOT/scripts/startup.sh" "$BUILD_DIR/stage-backend/scripts/startup.sh"

# O backend serve o .zip do app edge a partir de edge/dist (irmão de backend/).
if [ -d "$ROOT/edge/dist" ]; then
  mkdir -p "$BUILD_DIR/stage-backend/edge"
  cp -R "$ROOT/edge/dist" "$BUILD_DIR/stage-backend/edge/dist"
else
  echo "AVISO: edge/dist ausente; o download do app edge ficará indisponível. Rode edge/build.sh antes do deploy."
fi
(cd "$ROOT/backend" && uv export --frozen --no-dev --no-hashes --format requirements-txt \
  > "$BUILD_DIR/stage-backend/requirements.txt")
(cd "$BUILD_DIR/stage-backend" && zip -qr "$BUILD_DIR/backend.zip" .)

# Frontend: build Vite + proxy Node (sem dependências npm em runtime).
(cd "$ROOT/frontend" && npm ci && npm run build)
cp -R "$ROOT/frontend/dist" "$BUILD_DIR/stage-frontend/dist"
cp "$ROOT/frontend/server.mjs" "$BUILD_DIR/stage-frontend/server.mjs"
(cd "$BUILD_DIR/stage-frontend" && zip -qr "$BUILD_DIR/frontend.zip" .)

echo "==> Deploy do backend (App Service: $BACKEND_APP)"
az webapp deploy \
  --resource-group "$RESOURCE_GROUP" \
  --name "$BACKEND_APP" \
  --src-path "$BUILD_DIR/backend.zip" \
  --type zip --clean true

echo "==> Deploy do frontend (App Service: $FRONTEND_APP)"
az webapp deploy \
  --resource-group "$RESOURCE_GROUP" \
  --name "$FRONTEND_APP" \
  --src-path "$BUILD_DIR/frontend.zip" \
  --type zip --clean true

wait_url() {
  local url="$1" label="$2" attempts="${3:-60}" code=""
  for i in $(seq 1 "$attempts"); do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$url" 2>/dev/null || true)"
    if [ "$code" = "200" ]; then
      echo "    $label respondeu 200"
      return 0
    fi
    sleep 10
  done
  echo "AVISO: $label não respondeu 200 em $((attempts * 10))s (último código: $code)." >&2
  return 1
}

echo "==> Aguardando backend (migrate/collectstatic no startup)"
wait_url "$BACKEND_URL/api/v1/health" "backend" 60 || true
echo "==> Aguardando frontend"
wait_url "$FRONTEND_URL/healthz" "frontend" 30 || true

cat > "$STATE_DIR/pipeline-variables.env" <<PIPE
# Variáveis para cadastrar na pipeline do Azure DevOps (não são segredos).
backendAppName=$BACKEND_APP
frontendAppName=$FRONTEND_APP
resourceGroupName=$RESOURCE_GROUP
backendUrl=$BACKEND_URL
frontendUrl=$FRONTEND_URL
PIPE

echo
echo "======================================================================"
echo " Deploy concluído"
echo "======================================================================"
echo " Assinatura:        $SUBSCRIPTION_NAME"
echo " Resource group:    $RESOURCE_GROUP"
echo " Backend:           $BACKEND_URL"
echo " Frontend:          $FRONTEND_URL"
echo " PostgreSQL:        $DATABASE_HOST (db=$DB_NAME, user=$DB_ADMIN)"
echo " Plano App Service: $APP_SKU Linux (dois apps)"
echo
echo " Segredos e nomes ficaram em: $STATE_FILE (permissão 600, ignorado pelo git)."
echo " Variáveis da pipeline em:    $STATE_DIR/pipeline-variables.env"
echo
echo " Cadastre no Azure DevOps (Pipelines > Variables):"
echo "   azureSubscription = nome da service connection (ex.: cmms-azure)"
echo "   backendAppName    = $BACKEND_APP"
echo "   frontendAppName   = $FRONTEND_APP"
echo "   resourceGroupName = $RESOURCE_GROUP"
echo "======================================================================"
