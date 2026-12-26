import { useCallback, useEffect, useState } from 'react'

import { api, errorMessage } from './api/client'
import type {
  GitHubAuthStatus,
  GitHubRepoMap,
  GitStatus,
  OllamaPreset,
  OllamaStatus,
  RemoteRepoInfo,
  RepoSummary,
  TelemetrySummary,
} from './api/types'
import { Header } from './components/Header'
import { ConfigTab } from './features/config/ConfigTab'
import { OllamaTab } from './features/ollama/OllamaTab'
import { RemoteTab } from './features/remote/RemoteTab'
import { RepoDrawer } from './features/repos/RepoDrawer'
import { ReposTab } from './features/repos/ReposTab'
import { TelemetryTab } from './features/telemetry/TelemetryTab'
import { useResource } from './lib/useResource'

const TABS = [
  ['repos', 'Repositórios'],
  ['remote', 'Só-Remotos'],
  ['telemetry', 'Telemetria'],
  ['ollama', 'Ollama'],
  ['config', 'Configurações'],
] as const

type TabId = (typeof TABS)[number][0]

export default function App() {
  const [tab, setTab] = useState<TabId>('repos')
  // Uma aba é montada na primeira visita e preservada depois (formulários e streaming).
  const [visited, setVisited] = useState<ReadonlySet<TabId>>(new Set(['repos']))
  const [selected, setSelected] = useState<string | null>(null)
  const [ollamaRepo, setOllamaRepo] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  const [refreshing, setRefreshing] = useState<ReadonlySet<string>>(new Set())
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({})
  // Atualizações individuais, sobrepostas ao mapa geral do GitHub.
  const [githubPatches, setGithubPatches] = useState<GitHubRepoMap>({})

  const repos = useResource<RepoSummary[]>()
  const github = useResource<GitHubRepoMap>()
  const ghStatus = useResource<GitHubAuthStatus>()
  const remotes = useResource<RemoteRepoInfo[]>()
  const telemetry = useResource<TelemetrySummary>()
  const ollama = useResource<OllamaStatus>()
  const presets = useResource<OllamaPreset[]>()

  const { load: loadRepos, update: updateRepos } = repos
  const { load: loadGithub } = github
  const { load: loadGhStatus } = ghStatus
  const { load: loadRemotes } = remotes
  const { load: loadTelemetry } = telemetry
  const { load: loadOllama } = ollama
  const { load: loadPresets } = presets

  // Consultas independentes: um `gh` ou Ollama lento não segura o restante.
  const loadAll = useCallback(
    (refresh: boolean) => {
      void loadRepos(() => api.repos(refresh))
      void loadGithub(() => api.githubRepos(refresh))
      void loadGhStatus(() => api.githubStatus(refresh))
      void loadRemotes(() => api.remoteRepos(refresh))
      void loadTelemetry(api.telemetry)
      void loadOllama(api.ollamaStatus)
      void loadPresets(api.ollamaPresets)
    },
    [loadRepos, loadGithub, loadGhStatus, loadRemotes, loadTelemetry, loadOllama, loadPresets],
  )

  useEffect(() => {
    loadAll(false)
  }, [loadAll])

  const refreshAll = () => {
    setGithubPatches({})
    setRowErrors({})
    setVersion((current) => current + 1)
    loadAll(true)
  }

  const openTab = (id: TabId) => {
    setTab(id)
    setVisited((current) => new Set(current).add(id))
  }

  async function refreshRepo(name: string) {
    setRefreshing((current) => new Set(current).add(name))
    setRowErrors(({ [name]: _, ...rest }) => rest)
    try {
      const detail = await api.repo(name, { includeGithub: true, refresh: true })
      updateRepos((list) =>
        list.map((repo) => (repo.name === name ? { ...detail, github: null } : repo)),
      )
      const info = detail.github
      if (info) setGithubPatches((current) => ({ ...current, [name]: info }))
    } catch (error) {
      setRowErrors((current) => ({ ...current, [name]: errorMessage(error) }))
    } finally {
      setRefreshing((current) => new Set([...current].filter((item) => item !== name)))
    }
  }

  const changeGit = useCallback(
    (name: string, git: GitStatus) =>
      updateRepos((list) => list.map((repo) => (repo.name === name ? { ...repo, git } : repo))),
    [updateRepos],
  )
  const closeDrawer = useCallback(() => setSelected(null), [])

  const githubMap: GitHubRepoMap = { ...github.data, ...githubPatches }
  const githubMerged = { ...github, data: githubMap }
  const selectedRepo = repos.data?.find((repo) => repo.name === selected)
  const busy = [repos, github, ghStatus, remotes, telemetry, ollama].some((item) => item.loading)

  const panels: Record<TabId, () => React.ReactNode> = {
    repos: () => (
      <ReposTab
        repos={repos}
        github={githubMerged}
        refreshing={refreshing}
        rowErrors={rowErrors}
        onRefresh={(name) => void refreshRepo(name)}
        onOpen={setSelected}
      />
    ),
    remote: () => (
      <RemoteTab
        remotes={remotes}
        onRefresh={() => void loadRemotes(() => api.remoteRepos(true))}
      />
    ),
    telemetry: () => <TelemetryTab telemetry={telemetry} />,
    ollama: () => (
      <OllamaTab
        status={ollama}
        presets={presets}
        repos={repos.data ?? []}
        repoName={ollamaRepo}
        onRepoChange={setOllamaRepo}
      />
    ),
    config: () => <ConfigTab version={version} onSaved={refreshAll} />,
  }

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <div className="mx-auto max-w-[100rem] space-y-4 p-3 sm:p-5">
        <Header
          repos={repos}
          github={ghStatus}
          ollama={ollama}
          busy={busy}
          onRefreshAll={refreshAll}
        />
        <nav
          aria-label="Seções"
          role="tablist"
          className="flex flex-wrap gap-1 border-b border-zinc-800"
        >
          {TABS.map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`tab-${id}`}
              aria-selected={tab === id}
              onClick={() => openTab(id)}
              className={`cursor-pointer border-b-2 px-3 py-2 text-sm whitespace-nowrap ${
                tab === id
                  ? 'border-emerald-400 text-zinc-50'
                  : 'border-transparent text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
        <main>
          {TABS.filter(([id]) => visited.has(id)).map(([id]) => (
            <div key={id} role="tabpanel" aria-labelledby={`tab-${id}`} hidden={tab !== id}>
              {panels[id]()}
            </div>
          ))}
        </main>
      </div>
      {selectedRepo && (
        <RepoDrawer
          key={selectedRepo.name}
          repo={selectedRepo}
          github={githubMap[selectedRepo.name]}
          githubLoading={github.loading}
          version={version}
          onClose={closeDrawer}
          onGitChange={changeGit}
          onRunOllama={(name) => {
            setOllamaRepo(name)
            setSelected(null)
            openTab('ollama')
          }}
        />
      )}
    </div>
  )
}
