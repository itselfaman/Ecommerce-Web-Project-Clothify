import { spawnSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'

export function backendOrigin(value) {
  if (!value) throw new Error('Set CLOTHIFY_BACKEND_URL in Netlify to the public HTTPS backend origin.')
  const url = new URL(value)
  if (url.protocol !== 'https:' || url.username || url.password || url.pathname !== '/' || url.search || url.hash || /^(localhost|127\.|0\.|\[::1\])/.test(url.hostname)) {
    throw new Error('CLOTHIFY_BACKEND_URL must be an HTTPS origin, for example https://your-api.onrender.com, without /api or credentials.')
  }
  return url.origin
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  const origin = backendOrigin(process.env.CLOTHIFY_BACKEND_URL)
  const npm = process.env.npm_execpath
  if (!npm) throw new Error('Run this script using npm run build:netlify.')
  const result = spawnSync(process.execPath, [npm, 'run', 'build'], {
    stdio: 'inherit', env: { ...process.env, VITE_API_URL: '/api' },
  })
  if (result.status !== 0) process.exit(result.status || 1)
  writeFileSync('dist/_redirects', `/api/* ${origin}/api/:splat 200!\n/* /index.html 200\n`)
  console.log('Built Netlify frontend with same-origin API proxy and SPA routing.')
}
