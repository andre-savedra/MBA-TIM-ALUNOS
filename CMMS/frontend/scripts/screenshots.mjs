import { mkdir } from 'node:fs/promises'
import { chromium } from 'playwright-core'

const BASE = process.env.BASE_URL ?? 'http://127.0.0.1:8000'
const CHROME = process.env.CHROME_PATH ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const OUT = new URL('../../docs/screenshots/', import.meta.url).pathname
const widths = [375, 768, 1440]

await mkdir(OUT, { recursive: true })
const browser = await chromium.launch({ executablePath: CHROME, headless: true })

for (const width of widths) {
  const context = await browser.newContext({
    viewport: { width, height: width === 375 ? 812 : 900 },
    deviceScaleFactor: 1,
    locale: 'pt-BR',
    timezoneId: 'America/Sao_Paulo',
  })
  const page = await context.newPage()
  page.on('pageerror', (error) => console.error(`[${width}] pageerror:`, error.message))
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
  await page.fill('#email', 'admin@cmms.local')
  await page.fill('#password', 'Admin@12345')
  await Promise.all([
    page.waitForURL((url) => !url.pathname.includes('/login'), { timeout: 15000 }),
    page.getByRole('button', { name: 'Entrar' }).click(),
  ])
  await page.waitForSelector('.stat-card', { timeout: 15000 })
  await page.waitForTimeout(1000)
  const dashboardOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  if (dashboardOverflow > 1) throw new Error(`Dashboard com overflow horizontal de ${dashboardOverflow}px em ${width}px`)
  await page.screenshot({ path: `${OUT}dashboard-${width}.png`, fullPage: true })

  await page.goto(`${BASE}/inventory`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.tree, .empty-state', { timeout: 15000 })
  await page.waitForTimeout(700)
  const inventoryOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  if (inventoryOverflow > 1) throw new Error(`Inventário com overflow horizontal de ${inventoryOverflow}px em ${width}px`)
  await page.screenshot({ path: `${OUT}inventory-${width}.png`, fullPage: true })

  await page.goto(`${BASE}/monitoring`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.source-card, .empty-state', { timeout: 15000 })
  await page.waitForTimeout(900)
  const monitoringOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  if (monitoringOverflow > 1) throw new Error(`Monitoramento com overflow horizontal de ${monitoringOverflow}px em ${width}px`)
  await page.screenshot({ path: `${OUT}monitoring-${width}.png`, fullPage: true })

  await page.goto(`${BASE}/admin/mqtt`, { waitUntil: 'networkidle' })
  await page.waitForSelector('#mqtt-url', { timeout: 15000 })
  await page.waitForTimeout(500)
  const mqttOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  if (mqttOverflow > 1) throw new Error(`Broker MQTT com overflow horizontal de ${mqttOverflow}px em ${width}px`)
  await page.screenshot({ path: `${OUT}admin-mqtt-${width}.png`, fullPage: true })
  await context.close()
  console.log(`Capturas geradas em ${width}px`)
}

await browser.close()
