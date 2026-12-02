const BASE = import.meta.env.VITE_API_BASE || (import.meta.env.DEV ? 'http://127.0.0.1:8765' : '')

async function parseError(res) {
  // enrichit l'erreur avec le detail du backend (messages FastAPI) — jamais de crash ici
  let detail = `${res.status} ${res.statusText}`
  try {
    const body = await res.json()
    if (body && body.detail) {
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    }
  } catch { /* reponse non json — on garde le statut */ }
  const err = new Error(detail)
  err.detail = detail
  err.status = res.status
  return err
}

export async function get(path) {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw await parseError(res)
  return res.json()
}

export async function post(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw await parseError(res)
  return res.json()
}

export async function put(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw await parseError(res)
  return res.json()
}

export async function del(path) {
  const res = await fetch(`${BASE}${path}`, { method: 'DELETE' })
  if (!res.ok) throw await parseError(res)
  return res.json()
}
