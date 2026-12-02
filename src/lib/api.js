const base = (import.meta.env.VITE_API_URL || (import.meta.env.PROD ? '/api' : 'http://localhost:18000/api')).replace(/\/$/, '')
export async function api(path, options = {}) {
  const { body, ...rest } = options
  const multipart = typeof FormData !== 'undefined' && body instanceof FormData
  const response = await fetch(`${base}${path}`, {
    credentials: 'include',
    ...rest,
    headers: { ...(body !== undefined && !multipart ? { 'Content-Type': 'application/json' } : {}), ...rest.headers },
    ...(body !== undefined ? { body: multipart ? body : JSON.stringify(body) } : {}),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const message = Array.isArray(data.detail) ? data.detail.map(e => e.msg).join(', ') : data.detail
    const error = new Error(message || 'Request failed. Please try again.')
    error.status = response.status
    throw error
  }
  return data
}
export const money = paise => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(paise / 100)

export const assetUrl = value => value?.startsWith('/api/media/') ? base.replace(/\/api$/, '') + value : value
