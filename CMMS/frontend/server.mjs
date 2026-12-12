/**
 * Servidor estático do frontend no Azure App Service (Linux/Node 20).
 *
 * - serve o build Vite em dist/ (assets em /static/...)
 * - faz proxy de /api e /mcp para o backend, mantendo a sessão same-origin
 *   (cookie de refresh e ausência de CORS entre os dois Web Apps)
 */
import { createReadStream, statSync } from 'node:fs'
import http from 'node:http'
import https from 'node:https'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const DIST = path.join(__dirname, 'dist')
const PORT = Number(process.env.PORT || process.env.WEBSITES_PORT || 8080)
const BACKEND_ORIGIN = (process.env.BACKEND_ORIGIN || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const BACKEND = new URL(BACKEND_ORIGIN)
const STATIC_PREFIX = '/static/'

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.eot': 'application/vnd.ms-fontobject',
  '.map': 'application/json; charset=utf-8',
}

const isProxyPath = (pathname) =>
  pathname === '/api' ||
  pathname.startsWith('/api/') ||
  pathname === '/mcp' ||
  pathname.startsWith('/mcp/')

function proxy(request, response) {
  let target
  try {
    target = new URL(request.url, BACKEND)
  } catch {
    response.writeHead(400, { 'content-type': 'application/json; charset=utf-8' })
    response.end(JSON.stringify({ detail: 'URL inválida.' }))
    return
  }
  const transport = target.protocol === 'https:' ? https : http
  const headers = { ...request.headers, host: target.host }
  headers['x-forwarded-host'] = request.headers.host || ''
  headers['x-forwarded-proto'] = 'https'
  const upstream = transport.request(
    {
      protocol: target.protocol,
      hostname: target.hostname,
      port: target.port || (target.protocol === 'https:' ? 443 : 80),
      path: `${target.pathname}${target.search}`,
      method: request.method,
      headers,
      timeout: 60000,
    },
    (upstreamResponse) => {
      response.writeHead(upstreamResponse.statusCode || 502, upstreamResponse.headers)
      upstreamResponse.pipe(response)
    },
  )
  upstream.on('timeout', () => upstream.destroy(new Error('timeout')))
  upstream.on('error', () => {
    if (!response.headersSent) {
      response.writeHead(502, { 'content-type': 'application/json; charset=utf-8' })
    }
    response.end(JSON.stringify({ detail: 'Backend indisponível no momento.' }))
  })
  request.pipe(upstream)
}

function safeFilePath(pathname) {
  const relative =
    pathname === '/' ? 'index.html' : pathname.replace(/^\/+/, '')
  const withoutPrefix = pathname.startsWith(STATIC_PREFIX)
    ? relative.slice(STATIC_PREFIX.length - 1)
    : relative
  const candidate = path.resolve(DIST, withoutPrefix)
  if (!candidate.startsWith(`${path.resolve(DIST)}${path.sep}`) && candidate !== path.resolve(DIST, 'index.html')) {
    return null
  }
  return candidate
}

function sendFile(request, response, filePath, status = 200) {
  let stat
  try {
    stat = statSync(filePath)
  } catch {
    return false
  }
  if (!stat.isFile()) return false
  const extension = path.extname(filePath).toLowerCase()
  const headers = {
    'content-type': MIME[extension] || 'application/octet-stream',
    'content-length': stat.size,
    'x-content-type-options': 'nosniff',
  }
  if (filePath.includes(`${path.sep}assets${path.sep}`)) {
    headers['cache-control'] = 'public, max-age=31536000, immutable'
  } else {
    headers['cache-control'] = 'no-cache'
  }
  response.writeHead(status, headers)
  if (request.method === 'HEAD') {
    response.end()
    return true
  }
  createReadStream(filePath).pipe(response)
  return true
}

const server = http.createServer((request, response) => {
  const url = new URL(request.url || '/', 'http://localhost')
  const pathname = decodeURIComponent(url.pathname)
  if (pathname === '/healthz') {
    response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' })
    response.end(JSON.stringify({ status: 'ok' }))
    return
  }
  if (isProxyPath(pathname)) {
    proxy(request, response)
    return
  }
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    response.writeHead(405, { 'content-type': 'application/json; charset=utf-8' })
    response.end(JSON.stringify({ detail: 'Método não permitido.' }))
    return
  }
  const filePath = safeFilePath(pathname)
  if (filePath && sendFile(request, response, filePath)) return
  if (sendFile(request, response, path.join(DIST, 'index.html'))) return
  response.writeHead(503, { 'content-type': 'text/plain; charset=utf-8' })
  response.end('Frontend ainda não publicado. Execute o deploy do build Vite.')
})

server.listen(PORT, '0.0.0.0', () => {
  console.log(`CMMS frontend em :${PORT} proxy -> ${BACKEND_ORIGIN}`)
})

function shutdown() {
  server.close(() => process.exit(0))
  setTimeout(() => process.exit(1), 5000).unref()
}

process.on('SIGTERM', shutdown)
process.on('SIGINT', shutdown)
