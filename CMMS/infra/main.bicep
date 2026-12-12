// CMMS-SENAI — infraestrutura mínima no Azure App Service + PostgreSQL.
// Segredos ficam nas App Settings dos Web Apps (sem Key Vault), conforme solicitado.
// Execute preferencialmente por infra/deploy.sh (macOS/Linux) ou infra/deploy.ps1 (Windows).

targetScope = 'resourceGroup'

@description('Prefixo dos nomes dos recursos.')
param prefix string = 'cmms-senai'

@description('Região do Azure.')
param location string = resourceGroup().location

@description('Sufixo único para nomes globais.')
param suffix string = uniqueString(subscription().id, resourceGroup().id)

@description('Plano do App Service. F1 é gratuito (sem Always On); B1 é o menor com Always On após liberar cota.')
param appServicePlanSku string = 'F1'

@description('Login do administrador do PostgreSQL.')
param dbAdminLogin string = 'cmmsadmin'

@secure()
@description('Senha do administrador do PostgreSQL (App Setting DATABASE_URL).')
param dbAdminPassword string

@secure()
@description('SECRET_KEY do Django (App Setting).')
param djangoSecretKey string

@description('Nome do banco de dados.')
param databaseName string = 'cmms'

@description('IP local opcional para liberar acesso direto ao PostgreSQL.')
param developerIpAddress string = ''

@description('Versão do PostgreSQL Flexible Server.')
param postgresVersion string = '16'

var backendAppName = toLower('${prefix}-back-${suffix}')
var frontendAppName = toLower('${prefix}-front-${suffix}')
var postgresServerName = toLower('${prefix}-pg-${suffix}')
var backendUrl = 'https://${backendAppName}.azurewebsites.net'
var frontendUrl = 'https://${frontendAppName}.azurewebsites.net'

// ---------------------------------------------------------------------------
// PostgreSQL Flexible Server — menor SKU Burstable
// ---------------------------------------------------------------------------
resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: postgresServerName
  location: location
  sku: {
    name: 'Standard_B1ms'
    tier: 'Burstable'
  }
  properties: {
    version: postgresVersion
    administratorLogin: dbAdminLogin
    administratorLoginPassword: dbAdminPassword
    storage: {
      storageSizeGB: 32
    }
    backup: {
      backupRetentionDays: 7
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: {
      mode: 'Disabled'
    }
    network: {
      publicNetworkAccess: 'Enabled'
    }
  }
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-12-01-preview' = {
  parent: postgres
  name: databaseName
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

// Permite que os Web Apps (IPs variáveis do App Service) acessem o banco.
resource allowAzureServices 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-12-01-preview' = {
  parent: postgres
  name: 'AllowAzureServices'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

resource allowDeveloper 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-12-01-preview' = if (!empty(developerIpAddress)) {
  parent: postgres
  name: 'LocalDeveloper'
  properties: {
    startIpAddress: developerIpAddress
    endIpAddress: developerIpAddress
  }
}

// ---------------------------------------------------------------------------
// App Service Plan único (dois Web Apps no plano mais barato)
// ---------------------------------------------------------------------------
resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: '${prefix}-plan-${suffix}'
  location: location
  kind: 'linux'
  sku: {
    name: appServicePlanSku
    tier: appServicePlanSku == 'F1' ? 'Free' : (appServicePlanSku == 'D1' ? 'Shared' : 'Basic')
    capacity: 1
  }
  properties: {
    reserved: true
    zoneRedundant: false
  }
}

// ---------------------------------------------------------------------------
// Backend — Django/ASGI + worker MQTT
// ---------------------------------------------------------------------------
resource backend 'Microsoft.Web/sites@2024-04-01' = {
  name: backendAppName
  location: location
  kind: 'app,linux'
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    clientAffinityEnabled: false
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.13'
      alwaysOn: appServicePlanSku != 'F1' && appServicePlanSku != 'D1'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true
      appCommandLine: 'bash scripts/startup.sh'
      appSettings: [
        { name: 'DEBUG', value: 'false' }
        { name: 'SECRET_KEY', value: djangoSecretKey }
        { name: 'ALLOWED_HOSTS', value: '${backendAppName}.azurewebsites.net' }
        { name: 'CSRF_TRUSTED_ORIGINS', value: '${frontendUrl},${backendUrl}' }
        { name: 'CORS_ALLOWED_ORIGINS', value: frontendUrl }
        { name: 'DATABASE_URL', value: 'postgresql://${dbAdminLogin}:${uriComponent(dbAdminPassword)}@${postgres.properties.fullyQualifiedDomainName}:5432/${databaseName}?sslmode=require' }
        { name: 'DASHBOARD_DUE_SOON_DAYS', value: '5' }
        { name: 'CSV_EXPORT_MAX_ROWS', value: '50000' }
        { name: 'MQTT_WORKER_ENABLED', value: 'true' }
        { name: 'MQTT_CREDENTIALS_KEY', value: '' }
        { name: 'TELEMETRY_INACTIVITY_MINUTES', value: '30' }
        { name: 'POWERBI_TENANT_ID', value: '' }
        { name: 'POWERBI_CLIENT_ID', value: '' }
        { name: 'POWERBI_CLIENT_SECRET', value: '' }
        { name: 'POWERBI_WORKSPACE_ID', value: '' }
        { name: 'SCM_DO_BUILD_DURING_DEPLOYMENT', value: 'true' }
        { name: 'WEBSITES_PORT', value: '8000' }
        { name: 'PYTHONUNBUFFERED', value: '1' }
        { name: 'PYTHON_VERSION', value: '3.13' }
      ]
    }
  }
}

// ---------------------------------------------------------------------------
// Frontend — static Vue + proxy /api e /mcp para o backend
// ---------------------------------------------------------------------------
resource frontend 'Microsoft.Web/sites@2024-04-01' = {
  name: frontendAppName
  location: location
  kind: 'app,linux'
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    clientAffinityEnabled: false
    siteConfig: {
      linuxFxVersion: 'NODE|20-lts'
      alwaysOn: appServicePlanSku != 'F1' && appServicePlanSku != 'D1'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true
      appCommandLine: 'node server.mjs'
      appSettings: [
        { name: 'BACKEND_ORIGIN', value: backendUrl }
        { name: 'WEBSITES_PORT', value: '8080' }
        { name: 'NODE_ENV', value: 'production' }
        { name: 'SCM_DO_BUILD_DURING_DEPLOYMENT', value: 'false' }
      ]
    }
  }
}

// ---------------------------------------------------------------------------
// Outputs usados pelos scripts e pela pipeline
// ---------------------------------------------------------------------------
output backendAppName string = backend.name
output frontendAppName string = frontend.name
output backendUrl string = backendUrl
output frontendUrl string = frontendUrl
output databaseHost string = postgres.properties.fullyQualifiedDomainName
output resourceGroupName string = resourceGroup().name
output appServicePlanName string = plan.name
output backendHealthUrl string = '${backendUrl}/api/v1/health'
