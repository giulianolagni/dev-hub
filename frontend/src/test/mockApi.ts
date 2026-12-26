import { vi } from 'vitest'

import * as data from './fixtures'

type Handler = (init?: RequestInit) => Response | Promise<Response>

export const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** Resposta em streaming, um pedaço por item. */
export function stream(chunks: (string | Uint8Array)[], close = true): Response {
  const encoder = new TextEncoder()
  return new Response(
    new ReadableStream({
      start(controller) {
        for (const chunk of chunks) {
          controller.enqueue(typeof chunk === 'string' ? encoder.encode(chunk) : chunk)
        }
        if (close) controller.close()
      },
    }),
  )
}

export const sse = (event: object) => `data: ${JSON.stringify(event)}\n\n`

/** Substitui o `fetch` global; chaves são "MÉTODO /caminho" (sem query string). */
export function mockApi(overrides: Record<string, Handler> = {}) {
  const routes: Record<string, Handler> = {
    'GET /api/repos': () => json(data.repos),
    'GET /api/repos/alfa': () => json(data.detail),
    'GET /api/github/repos': () => json({ alfa: data.githubInfo }),
    'GET /api/github/status': () =>
      json({ available: true, authenticated: true, username: 'eu', error: null }),
    'GET /api/remote-repos': () => json([data.remote]),
    'GET /api/telemetry': () => json(data.telemetry),
    'GET /api/ollama/status': () => json(data.ollamaStatus),
    'GET /api/ollama/presets': () => json(data.presets),
    'GET /api/config': () => json(data.config),
    ...overrides,
  }
  const mock = vi.fn(async (url: string, init?: RequestInit) => {
    const handler = routes[`${init?.method ?? 'GET'} ${url.split('?')[0]}`]
    return handler ? handler(init) : json({ detail: `Rota não simulada: ${url}` }, 404)
  })
  vi.stubGlobal('fetch', mock)
  return mock
}
