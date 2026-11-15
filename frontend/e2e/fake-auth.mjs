// A stand-in for Supabase Auth, for the browser tests only: the four endpoints
// supabase-js calls for email + password, with accounts kept in memory and
// tokens signed with a shared secret the test API is told to trust.
import { createHmac, randomUUID } from 'node:crypto'
import { createServer } from 'node:http'

const [port, secret] = process.argv.slice(2)
const users = new Map()         // email -> { id, email, password, user_metadata }
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url')

function session(u) {
  const now = Math.floor(Date.now() / 1000)
  const user = {
    id: u.id, aud: 'authenticated', role: 'authenticated', email: u.email,
    user_metadata: u.user_metadata, app_metadata: {}, created_at: new Date().toISOString(),
  }
  const body = `${b64({ alg: 'HS256', typ: 'JWT' })}.${b64({
    sub: u.id, email: u.email, aud: 'authenticated', role: 'authenticated',
    iat: now, exp: now + 3600, user_metadata: u.user_metadata,
  })}`
  const signature = createHmac('sha256', secret).update(body).digest('base64url')
  return {
    access_token: `${body}.${signature}`, token_type: 'bearer', expires_in: 3600,
    expires_at: now + 3600, refresh_token: u.email, user,
  }
}

createServer(async (req, res) => {
  const send = (status, body) => {
    res.writeHead(status, {
      'Content-Type': 'application/json',
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Headers': '*',
      'Access-Control-Allow-Methods': '*',
    })
    res.end(body === undefined ? '' : JSON.stringify(body))
  }
  const fail = (msg) => send(400, { code: 400, error_code: 'invalid_credentials', msg })
  if (req.method === 'OPTIONS') return send(204)

  let raw = ''
  for await (const chunk of req) raw += chunk
  const data = raw ? JSON.parse(raw) : {}
  const url = new URL(req.url, 'http://x')
  const grant = url.searchParams.get('grant_type')

  if (url.pathname === '/auth/v1/signup') {
    const email = String(data.email).toLowerCase()
    if (users.has(email)) return fail('User already registered')
    users.set(email, {
      id: randomUUID(), email, password: data.password, user_metadata: data.data ?? {},
    })
    return send(200, session(users.get(email)))
  }
  if (url.pathname === '/auth/v1/token' && grant === 'password') {
    const u = users.get(String(data.email).toLowerCase())
    return u && u.password === data.password
      ? send(200, session(u)) : fail('Invalid login credentials')
  }
  if (url.pathname === '/auth/v1/token' && grant === 'refresh_token') {
    const u = users.get(data.refresh_token)
    return u ? send(200, session(u)) : fail('Invalid Refresh Token')
  }
  if (url.pathname === '/auth/v1/logout') return send(204)
  send(404, { msg: `fake-auth: no ${req.method} ${url.pathname}` })
}).listen(Number(port), () => console.log(`fake auth on ${port}`))
