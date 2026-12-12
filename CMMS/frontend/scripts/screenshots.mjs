import { access, mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8000'
const OUT = fileURLToPath(new URL('../../docs/screenshots/', import.meta.url))
const PROFILE = process.env.EDGE_PROFILE ?? fileURLToPath(new URL('./.edge-profile/', import.meta.url))
const widths = [375, 768, 1440]
const candidates = [
  process.env.CHROME_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].filter(Boolean)

let CHROME = candidates[0]
for (const candidate of candidates) {
  try {
    await access(candidate)
    CHROME = candidate
    break
  } catch {
    // tenta o próximo navegador instalado
  }
}
if (!CHROME) throw new Error('Nenhum navegador encontrado; defina CHROME_PATH.')

await mkdir(OUT, { recursive: true })
await mkdir(PROFILE, { recursive: true })

const context = await chromium.launchPersistentContext(PROFILE, {
  executablePath: CHROME,
  headless: true,
  args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'],
  locale: 'pt-BR',
  timezoneId: 'America/Sao_Paulo',
})
const page = context.pages()[0] ?? (await context.newPage())
page.on('pageerror', (error) => console.error('pageerror:', error.message))

function checkOverflow(label, width) {
  return page
    .evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    .then((overflow) => {
      if (overflow > 1) throw new Error(`${label} com overflow horizontal de ${overflow}px em ${width}px`)
    })
}

// Login único; a sessão persiste no contexto para as três larguras.
await page.setViewportSize({ width: 1440, height: 900 })
await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
await page.fill('#email', 'admin@cmms.local')
await page.fill('#password', 'Admin@12345')
await Promise.all([
  page.waitForURL((url) => !url.pathname.includes('/login'), { timeout: 15000 }),
  page.getByRole('button', { name: 'Entrar' }).click(),
])
await page.waitForSelector('.stat-card', { timeout: 15000 })

for (const width of widths) {
  await page.setViewportSize({ width, height: width === 375 ? 812 : 900 })
  await page.goto(`${BASE}/`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.stat-card', { timeout: 15000 })
  await page.waitForTimeout(1000)
  await checkOverflow('Dashboard', width)
  await page.screenshot({ path: `${OUT}dashboard-${width}.png`, fullPage: true })

  await page.goto(`${BASE}/inventory`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.tree, .empty-state', { timeout: 15000 })
  await page.waitForTimeout(700)
  await checkOverflow('Inventário', width)
  await page.screenshot({ path: `${OUT}inventory-${width}.png`, fullPage: true })

  await page.goto(`${BASE}/monitoring`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.source-card, .empty-state', { timeout: 15000 })
  await page.waitForTimeout(900)
  await checkOverflow('Monitoramento', width)
  await page.screenshot({ path: `${OUT}monitoring-${width}.png`, fullPage: true })

  await page.goto(`${BASE}/admin/mqtt`, { waitUntil: 'networkidle' })
  await page.waitForSelector('#mqtt-url', { timeout: 15000 })
  await page.waitForTimeout(500)
  await checkOverflow('Broker MQTT', width)
  await page.screenshot({ path: `${OUT}admin-mqtt-${width}.png`, fullPage: true })

  // Machine Learning: usa a primeira fonte MQTT para pré-selecionar o ativo.
  const auth = await context.request.post(`${BASE}/api/v1/auth/jwt/create/`, {
    data: { email: 'admin@cmms.local', password: 'Admin@12345' },
  })
  const token = (await auth.json()).access
  const groupedResponse = await context.request.get(
    `${BASE}/api/v1/telemetry/sources/?grouped=true`,
    { headers: { Authorization: `Bearer ${token}` } },
  )
  const groupedBody = await groupedResponse.json()
  const firstSource = [...(groupedBody.connected ?? []), ...(groupedBody.disconnected ?? [])][0]
  if (firstSource) {
    await page.goto(`${BASE}/ml?asset=${firstSource.asset}`, { waitUntil: 'networkidle' })
    await page.waitForSelector('text=Machine Learning', { timeout: 15000 })
    await page.waitForTimeout(900)
    await checkOverflow('Machine Learning', width)
    await page.screenshot({ path: `${OUT}ml-training-${width}.png`, fullPage: true })
  }

  console.log(`Capturas geradas em ${width}px`)
}

await context.close()
