// Captura a tela de detalhe do ativo (com foto e gráfico MQTT).
// Uso: node scripts/screenshot-asset.mjs <asset-id> [url-base]
import { mkdir } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { chromium } from 'playwright-core'

const here = dirname(fileURLToPath(import.meta.url))
const outputDir = resolve(here, '..', '..', 'docs', 'screenshots')
const assetId = process.argv[2]
const baseUrl = process.argv[3] ?? 'http://127.0.0.1:8000'

if (!assetId) {
  console.error('Informe o id do ativo: node scripts/screenshot-asset.mjs <asset-id>')
  process.exit(2)
}

const executablePath =
  process.env.EDGE_PATH ?? 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
const userDataDir = process.env.EDGE_PROFILE ?? resolve(here, '..', '..', '.tmp', 'edge-profile')
const email = process.env.DEMO_EMAIL ?? 'admin@senai.br'
const password = process.env.DEMO_PASSWORD ?? 'SenhaForte#2024'

await mkdir(outputDir, { recursive: true })
await mkdir(userDataDir, { recursive: true })

const context = await chromium.launchPersistentContext(userDataDir, {
  executablePath,
  headless: true,
  args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'],
  locale: 'pt-BR',
})

const page = context.pages()[0] ?? (await context.newPage())
let failures = 0

for (const viewport of [
  { label: '1440', width: 1440, height: 1100 },
  { label: '375', width: 375, height: 1000 },
]) {
  await context.clearCookies()
  await page.setViewportSize({ width: viewport.width, height: viewport.height })

  await page.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
  await page.fill('#email', email)
  await page.locator('input[type="password"]').first().fill(password)
  await page.click('button[type="submit"]')
  await page.waitForSelector('text=Dashboard de manutenção', { timeout: 20000 })

  await page.goto(`${baseUrl}/inventory/assets/${assetId}`, { waitUntil: 'networkidle' })

  try {
    await page.waitForSelector('text=Dados MQTT recebidos', { timeout: 15000 })
    await page.waitForTimeout(1500)
    await page.screenshot({
      path: resolve(outputDir, `ativo-${viewport.label}.png`),
      fullPage: true,
    })
    console.log(`ok ${viewport.label}px`)
  } catch (error) {
    failures += 1
    console.error(`falha em ${viewport.label}px:`, error.message)
    await page.screenshot({ path: resolve(outputDir, `ativo-erro-${viewport.label}.png`) })
  }
}

await context.close()
process.exit(failures === 0 ? 0 : 1)
