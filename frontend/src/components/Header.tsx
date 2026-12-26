import { LayoutDashboard, RefreshCw } from 'lucide-react'

import type { GitHubAuthStatus, OllamaStatus, RepoSummary } from '../api/types'
import { needsSync, isDirty } from '../features/repos/filters'
import type { Resource } from '../lib/useResource'
import { Badge, Button, type Tone } from './ui'

function githubBadge({ data, error, loading }: Resource<GitHubAuthStatus>): [Tone, string] {
  if (!data) return loading ? ['neutral', 'verificando…'] : ['red', error ? 'offline' : '—']
  if (data.authenticated) return ['green', `@${data.username}`]
  if (!data.available) return ['red', 'não instalado']
  if (/conexão|tempo limite/i.test(data.error ?? '')) return ['red', 'offline']
  if (/não autenticado/i.test(data.error ?? '')) return ['amber', 'não autenticado']
  return ['amber', 'indisponível']
}

function ollamaBadge({ data, loading }: Resource<OllamaStatus>): [Tone, string] {
  if (!data) return loading ? ['neutral', 'verificando…'] : ['red', 'Offline']
  return data.online
    ? ['green', `Online · ${data.models.length} modelo(s)`]
    : ['red', 'Offline']
}

interface Props {
  repos: Resource<RepoSummary[]>
  github: Resource<GitHubAuthStatus>
  ollama: Resource<OllamaStatus>
  busy: boolean
  onRefreshAll: () => void
}

export function Header({ repos, github, ollama, busy, onRefreshAll }: Props) {
  const list = repos.data
  const [githubTone, githubText] = githubBadge(github)
  const [ollamaTone, ollamaText] = ollamaBadge(ollama)
  const count = (match: (repo: RepoSummary) => boolean) => list?.filter(match).length ?? '…'

  return (
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-2">
        <LayoutDashboard aria-hidden="true" className="size-7 text-emerald-400" />
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Dev Hub</h1>
          <p className="text-xs text-zinc-400">Repositórios, releases e Ollama</p>
        </div>
      </div>
      <div aria-label="Resumo" role="group" className="flex flex-wrap items-center gap-1.5">
        <Badge>Repositórios: {list?.length ?? '…'}</Badge>
        <Badge tone="amber">Alterados: {count(isDirty)}</Badge>
        <Badge tone="blue">Sync pendente: {count(needsSync)}</Badge>
        <Badge tone={githubTone}>gh: {githubText}</Badge>
        <Badge tone={ollamaTone}>Ollama: {ollamaText}</Badge>
        <Button busy={busy} onClick={onRefreshAll}>
          {!busy && <RefreshCw aria-hidden="true" className="size-4" />}
          Atualizar tudo
        </Button>
      </div>
    </header>
  )
}
