// Captura as telas em 375, 768 e 1440 px usando o Microsoft Edge instalado.
// Uso: node scripts/screenshots.mjs [url-base]
import { mkdir } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { chromium } from 'playwright-core'

const here = dirname(fileURLToPath(import.meta.url))
const outputDir = resolve(here, '..', '..', 'docs', 'screenshots')
const baseUrl = process.argv[2] ?? 'http://127.0.0.1:8000'
const executablePath =
  process.env.EDGE_PATH ?? 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
const userDataDir = process.env.EDGE_PROFILE ?? resolve(here, '..', '..', '.tmp', 'edge-profile')

const viewports = [
  { label: '375', width: 375, height: 812 },
  { label: '768', width: 768, height: 1024 },
  { label: '1440', width: 1440, height: 900 },
]

const email = process.env.DEMO_EMAIL ?? 'analista@senai.br'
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

for (const viewport of viewports) {
  await context.clearCookies()
  await page.setViewportSize({ width: viewport.width, height: viewport.height })
  await page.goto(baseUrl, { waitUntil: 'networkidle' })

  if (!page.url().includes('/login')) {
    await page.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
  }
  await page.screenshot({ path: resolve(outputDir, `login-${viewport.label}.png`) })

  await page.fill('#email', email)
  await page.locator('input[type="password"]').first().fill(password)
  await page.click('button[type="submit"]')

  try {
    await page.waitForSelector('text=Dashboard de manutenção', { timeout: 20000 })
    await page.waitForTimeout(1200)
    await page.screenshot({ path: resolve(outputDir, `dashboard-${viewport.label}.png`) })
    console.log(`ok ${viewport.label}px`)
  } catch (error) {
    failures += 1
    console.error(`falha em ${viewport.label}px:`, error.message)
    await page.screenshot({ path: resolve(outputDir, `erro-${viewport.label}.png`) })
  }
}

await context.close()
process.exit(failures === 0 ? 0 : 1)
