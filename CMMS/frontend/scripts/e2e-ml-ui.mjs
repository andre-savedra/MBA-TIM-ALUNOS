// Validação ponta a ponta da tela de Machine Learning em navegador real.
// Uso: BASE_URL=http://127.0.0.1:8001 node scripts/e2e-ml-ui.mjs <envelope.json>
import { access, mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8001'
const envelope = process.argv[2]
if (!envelope) throw new Error('Informe o caminho do JSON de importação.')
const DOWNLOADS = fileURLToPath(new URL('../../.tmp/downloads/', import.meta.url))
const PROFILE = fileURLToPath(new URL('./.edge-profile/', import.meta.url))
const SHOTS = fileURLToPath(new URL('../../docs/screenshots/', import.meta.url))

const candidates = [
  process.env.CHROME_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].filter(Boolean)
let executablePath = candidates[0]
for (const candidate of candidates) {
  try {
    await access(candidate)
    executablePath = candidate
    break
  } catch {
    /* próximo */
  }
}

await mkdir(DOWNLOADS, { recursive: true })
await mkdir(SHOTS, { recursive: true })
await mkdir(PROFILE, { recursive: true })

const context = await chromium.launchPersistentContext(PROFILE, {
  executablePath,
  headless: true,
  args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'],
  acceptDownloads: true,
  downloadsPath: DOWNLOADS,
  locale: 'pt-BR',
  timezoneId: 'America/Sao_Paulo',
})
const page = context.pages()[0] ?? (await context.newPage())

const consoleErrors = []
const failedRequests = []
let collecting = false
page.on('console', (message) => {
  if (collecting && message.type() === 'error') consoleErrors.push(message.text())
})
page.on('requestfailed', (request) => {
  if (collecting) failedRequests.push(`${request.method()} ${request.url()}`)
})
page.on('pageerror', (error) => {
  if (collecting) consoleErrors.push(error.message)
})

await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
await page.fill('#email', 'admin@cmms.local')
await page.fill('#password', 'Admin@12345')
await Promise.all([
  page.waitForURL((url) => !url.pathname.includes('/login'), { timeout: 15000 }),
  page.getByRole('button', { name: 'Entrar' }).click(),
])

const auth = await context.request.post(`${BASE}/api/v1/auth/jwt/create/`, {
  data: { email: 'admin@cmms.local', password: 'Admin@12345' },
})
const token = (await auth.json()).access
const grouped = await (
  await context.request.get(`${BASE}/api/v1/telemetry/sources/?grouped=true`, {
    headers: { Authorization: `Bearer ${token}` },
  })
).json()
const source = [...(grouped.connected ?? []), ...(grouped.disconnected ?? [])][0]
if (!source) throw new Error('Sem fonte MQTT para o teste de UI.')

await page.goto(`${BASE}/ml?asset=${source.asset}`, { waitUntil: 'networkidle' })
collecting = true
await page.waitForSelector('[data-test="step-data"]')
await page.check('[data-test="origin-import"]')
await page.setInputFiles('[data-test="file-input"]', envelope)
await page.click('[data-test="load-data"]')
await page.waitForSelector('[data-test="step-variables"]', { timeout: 20000 })
await page.click('[data-test="select-all"]')
await page.screenshot({ path: `${SHOTS}ml-variables-1440.png`, fullPage: true })

await page.click('[data-test="step-tab-3"]')
await page.waitForSelector('[data-test="step-training"]')
await page.fill('[data-test="model-name"]', 'Detector UI E2E')
await page.click('[data-test="train"]')
await page.waitForSelector('[data-test="metric-threshold"]', { timeout: 30000 })
const thresholdText = await page.textContent('[data-test="metric-threshold"]')
const failuresText = await page.textContent('[data-test="metric-failures"]')
const ordersText = await page.textContent('[data-test="metric-orders"]')
const modelsResponse = await context.request.get(
  `${BASE}/api/v1/ml/models/?asset=${source.asset}`,
  { headers: { Authorization: `Bearer ${token}` } },
)
const modelId = (await modelsResponse.json()).results[0].id
console.log('treino UI:', thresholdText.trim(), '|', failuresText.trim(), '|', ordersText.trim())
await page.screenshot({ path: `${SHOTS}ml-trained-1440.png`, fullPage: true })

await page.click('[data-test="go-deploy"]')
await page.waitForSelector('[data-test="step-deploy"]')
await page.click('[data-test="deploy-background"]')
await page.waitForTimeout(1500)
const deployText = await page.textContent('[data-test="step-deploy"]')
if (!deployText.includes('Background')) throw new Error('Painel de implantação sem status de background.')

await page.fill('[data-test="edge-broker"]', '127.0.0.1:1883')
await page.fill('[data-test="edge-topic"]', source.topic)
await page.waitForTimeout(6000) // mais que o polling de 5 s do painel
const brokerValue = await page.inputValue('[data-test="edge-broker"]')
if (brokerValue !== '127.0.0.1:1883') {
  throw new Error(`Campo do broker foi apagado durante a digitação: ${brokerValue}`)
}
console.log('broker digitado permaneceu:', brokerValue)
await page.click('[data-test="deploy-edge"]')
await page.waitForTimeout(1500)
const deployed = await (
  await context.request.get(`${BASE}/api/v1/ml/models/${modelId}/`, {
    headers: { Authorization: `Bearer ${token}` },
  })
).json()
if (deployed.edge?.broker_url !== 'mqtt://127.0.0.1:1883') {
  throw new Error(`Broker não normalizado para TCP: ${deployed.edge?.broker_url}`)
}
console.log('broker no modelo:', deployed.edge.broker_url)
const downloadPromise = page.waitForEvent('download', { timeout: 30000 })
await page.click('[data-test="download-edge"]')
const download = await downloadPromise
const failure = await download.failure()
console.log('download:', download.suggestedFilename(), '| falha:', failure ?? 'nenhuma')
if (failure) throw new Error(`Download do pacote falhou: ${failure}`)

await page.waitForTimeout(1000)
await page.screenshot({ path: `${SHOTS}ml-deploy-1440.png`, fullPage: true })

if (consoleErrors.length) throw new Error(`Erros de console: ${consoleErrors.join(' | ')}`)
if (failedRequests.length) throw new Error(`Requisições falharam: ${failedRequests.join(' | ')}`)

await context.close()
console.log('UI E2E concluído sem erros de console ou de rede.')
