import { SseParser } from '../lib/sse'
import type {
  ActionResponse,
  AiDocContent,
  CacheClearResponse,
  ConfigResponse,
  DevHubConfig,
  FetchResponse,
  GitHubAuthStatus,
  GitHubRepoMap,
  HealthResponse,
  OllamaPreset,
  OllamaRunRequest,
  OllamaStatus,
  OllamaStreamEvent,
  RemoteRepoInfo,
  RepoDetail,
  RepoDiff,
  RepoSummary,
  TelemetrySummary,
  TestConnectionsResponse,
} from './types'

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Ocorreu um erro inesperado.'
}

export function isAbort(error: unknown): boolean {
  return error instanceof Error && error.name === 'AbortError'
}

async function toApiError(response: Response): Promise<ApiError> {
  let detail: unknown
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail
  } catch {
    detail = undefined
  }
  if (typeof detail === 'string') return new ApiError(detail, response.status)
  // Erros de validação do FastAPI vêm em inglês: mostramos apenas os campos.
  if (Array.isArray(detail)) {
    const fields = detail
      .map((item: { loc?: unknown[] }) => item.loc?.filter((part) => part !== 'body').join('.'))
      .filter(Boolean)
    const suffix = fields.length ? ` Verifique: ${[...new Set(fields)].join(', ')}.` : ''
    return new ApiError(`Dados inválidos.${suffix}`, response.status)
  }
  return new ApiError(
    `O backend não respondeu corretamente (HTTP ${response.status}).`,
    response.status,
  )
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch (error) {
    if (isAbort(error)) throw error
    throw new ApiError('Não foi possível conectar ao backend do Dev Hub.', 0)
  }
  if (!response.ok) throw await toApiError(response)
  return response
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init)
  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError('Resposta inesperada do backend.', response.status)
  }
}

function withJson(method: string, body: unknown, signal?: AbortSignal): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  }
}

const repoPath = (name: string) => `/api/repos/${encodeURIComponent(name)}`
const refreshQuery = (refresh: boolean) => (refresh ? '?refresh=true' : '')

export const api = {
  health: () => request<HealthResponse>('/api/health'),

  repos: (refresh = false) => request<RepoSummary[]>(`/api/repos${refreshQuery(refresh)}`),
  repo: (name: string, options: { includeGithub?: boolean; refresh?: boolean } = {}) => {
    const params = new URLSearchParams()
    if (options.includeGithub) params.set('includeGithub', 'true')
    if (options.refresh) params.set('refresh', 'true')
    const query = params.toString()
    return request<RepoDetail>(`${repoPath(name)}${query ? `?${query}` : ''}`)
  },
  repoDiff: (name: string) => request<RepoDiff>(`${repoPath(name)}/diff`),
  aiDoc: (name: string, doc: string) =>
    request<AiDocContent>(`${repoPath(name)}/ai-docs/${encodeURIComponent(doc)}`),
  fetchRepo: (name: string) =>
    request<FetchResponse>(`${repoPath(name)}/fetch`, { method: 'POST' }),
  openExplorer: (name: string) =>
    request<ActionResponse>(`${repoPath(name)}/open-explorer`, { method: 'POST' }),
  openTerminal: (name: string) =>
    request<ActionResponse>(`${repoPath(name)}/open-terminal`, { method: 'POST' }),

  githubStatus: (refresh = false) =>
    request<GitHubAuthStatus>(`/api/github/status${refreshQuery(refresh)}`),
  githubRepos: (refresh = false) =>
    request<GitHubRepoMap>(`/api/github/repos${refreshQuery(refresh)}`),
  remoteRepos: (refresh = false) =>
    request<RemoteRepoInfo[]>(`/api/remote-repos${refreshQuery(refresh)}`),
  clearGithubCache: () =>
    request<CacheClearResponse>('/api/github/cache/clear', { method: 'POST' }),

  telemetry: () => request<TelemetrySummary>('/api/telemetry'),

  ollamaStatus: () => request<OllamaStatus>('/api/ollama/status'),
  ollamaPresets: () => request<OllamaPreset[]>('/api/ollama/presets'),

  config: () => request<ConfigResponse>('/api/config'),
  saveConfig: (config: DevHubConfig) =>
    request<ConfigResponse>('/api/config', withJson('PUT', config)),
  testConnections: (ollamaUrl: string) =>
    request<TestConnectionsResponse>(
      '/api/config/test-connections',
      withJson('POST', { ollamaUrl }),
    ),
}

/** Consome o SSE de `/api/ollama/stream`; resolve quando o fluxo termina. */
export async function streamOllama(
  body: OllamaRunRequest,
  onEvent: (event: OllamaStreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await send('/api/ollama/stream', withJson('POST', body, signal))
  if (!response.body) throw new ApiError('Resposta inesperada do backend.', response.status)

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const parser = new SseParser()
  let finished = false
  const emit = (text: string) => {
    for (const event of parser.push(text)) {
      if (event.type === 'done' || event.type === 'error') finished = true
      onEvent(event)
    }
  }

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      emit(decoder.decode(value, { stream: true }))
    }
    emit(`${decoder.decode()}\n\n`)
  } catch (error) {
    if (isAbort(error) || signal.aborted) throw error
    throw new ApiError('A conexão foi interrompida durante a resposta.', 0)
  }
  if (!finished) {
    throw new ApiError('A conexão terminou antes de a resposta ser concluída.', 0)
  }
}
