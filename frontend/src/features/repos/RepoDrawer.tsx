import { Bot, Eye, FolderOpen, RefreshCw, Terminal, X } from 'lucide-react'
import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'

import { api, errorMessage } from '../../api/client'
import type {
  AiDocContent,
  GitHubRepoInfo,
  GitStatus,
  RepoDetail,
  RepoSummary,
  Stacks,
} from '../../api/types'
import { Button, CopyButton, Link, Loading, Notice } from '../../components/ui'
import { type DiffLineKind, parseDiff } from '../../lib/diff'
import { formatBytes, formatDateTime, formatRelative } from '../../lib/format'
import { useResource } from '../../lib/useResource'
import { GitBadges, GitHubCounts, LastCommit, MappedBadge, Visibility } from './badges'
import { ReleaseAssets } from './ReleaseAssets'

const DIFF_STYLES: Record<DiffLineKind, string> = {
  section: 'bg-zinc-800 font-semibold text-zinc-100',
  file: 'mt-2 bg-zinc-900 font-semibold text-amber-300',
  meta: 'text-zinc-500',
  hunk: 'bg-sky-950/40 text-cyan-300',
  add: 'bg-emerald-950/50 text-emerald-300',
  del: 'bg-red-950/50 text-red-300',
  context: 'text-zinc-400',
}

function DiffView({ diff }: { diff: string }) {
  return (
    <pre
      aria-label="Diff"
      className="max-h-96 overflow-auto rounded-md border border-zinc-800 bg-zinc-950 py-1 font-mono text-xs"
    >
      <div className="w-max min-w-full">
        {parseDiff(diff).map((line, index) => (
          <div key={index} data-kind={line.kind} className={`px-2 ${DIFF_STYLES[line.kind]}`}>
            {line.text || ' '}
          </div>
        ))}
      </div>
    </pre>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-2 border-t border-zinc-800 pt-4">
      <h3 className="text-sm font-semibold text-zinc-200">{title}</h3>
      {children}
    </section>
  )
}

function Items({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <h4 className="text-xs font-medium text-zinc-400">
        {title} ({items.length})
      </h4>
      {items.length === 0 ? (
        <p className="text-xs text-zinc-500">Nenhum item.</p>
      ) : (
        <ul className="max-h-40 overflow-auto font-mono text-xs break-all text-zinc-300">
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

function StackDetails({ stacks }: { stacks: Stacks }) {
  const { android, supabase, docker, node, python } = stacks
  if (!android && !supabase && !docker && !node && !python) {
    return <p className="text-xs text-zinc-500">Nenhuma stack detectada.</p>
  }
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {supabase && (
        <>
          <Items title="Migrations do Supabase" items={supabase.migrations} />
          <Items title="Edge Functions" items={supabase.functions} />
        </>
      )}
      {android && <Items title="Módulos Android/Gradle" items={android.modules} />}
      {node && (
        <>
          <Items title="Scripts do package.json" items={node.scripts} />
          <Items title="Manifestos Node" items={node.manifests} />
          <Items title="Frameworks Node" items={node.frameworks} />
        </>
      )}
      {docker && <Items title="Arquivos Docker" items={docker.files} />}
      {python && (
        <>
          <Items title="Manifestos Python" items={python.manifests} />
          <Items title="Frameworks Python" items={python.frameworks} />
        </>
      )}
    </div>
  )
}

function GitHubDetails({
  github,
  loading,
}: {
  github: GitHubRepoInfo | undefined
  loading: boolean
}) {
  if (!github) {
    return loading ? (
      <Loading label="Consultando o GitHub…" />
    ) : (
      <p className="text-xs text-zinc-500">Dados do GitHub indisponíveis.</p>
    )
  }
  const release = github.latestRelease
  return (
    <div className="space-y-2 text-sm">
      {github.error && <Notice tone="amber">{github.error}</Notice>}
      {!github.repoSlug && !release && (
        <p className="text-xs text-zinc-500">Repositório sem remoto no GitHub.</p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {github.url && <Link href={github.url}>{github.repoSlug}</Link>}
        <Visibility visibility={github.visibility} isPrivate={github.isPrivate} />
        <GitHubCounts github={github} />
      </div>
      {release ? (
        <div className="space-y-1.5 rounded-md border border-zinc-800 p-2">
          <p className="flex flex-wrap items-center gap-2">
            <Link href={release.url}>{release.tagName}</Link>
            {release.name && <span>{release.name}</span>}
            <span className="text-xs text-zinc-500" title={formatDateTime(release.publishedAt)}>
              {formatRelative(release.publishedAt)}
            </span>
            <MappedBadge github={github} />
          </p>
          {github.isMappedReleaseRepo && (
            <p className="text-xs text-sky-300">
              Release obtida do repositório mapeado {github.releaseSourceRepo}.
            </p>
          )}
          <ReleaseAssets assets={release.assets} />
        </div>
      ) : (
        // Com erro, não sabemos se há release.
        !github.error &&
        github.repoSlug && <p className="text-xs text-zinc-500">Nenhuma release publicada.</p>
      )}
    </div>
  )
}

function DocModal({ repo, name, onClose }: { repo: string; name: string; onClose: () => void }) {
  const doc = useResource<AiDocContent>()
  const { load } = doc
  const close = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    void load(() => api.aiDoc(repo, name))
    close.current?.focus()
  }, [load, repo, name])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      onClick={(event) => event.target === event.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Documento ${name}`}
        className="flex max-h-full w-full max-w-3xl flex-col rounded-lg border border-zinc-700 bg-zinc-900"
      >
        <header className="flex items-center justify-between gap-2 border-b border-zinc-800 p-3">
          <h2 className="font-semibold">
            {name} <span className="text-xs font-normal text-zinc-500">somente leitura</span>
          </h2>
          <button
            ref={close}
            type="button"
            aria-label="Fechar documento"
            onClick={onClose}
            className="cursor-pointer rounded p-1 hover:bg-zinc-800"
          >
            <X aria-hidden="true" className="size-4" />
          </button>
        </header>
        <div className="space-y-2 overflow-auto p-3">
          {doc.loading && <Loading label="Carregando documento…" />}
          {doc.error && <Notice>{doc.error}</Notice>}
          {doc.data?.truncated && (
            <Notice tone="amber">O documento é grande e foi truncado.</Notice>
          )}
          {doc.data && (
            <pre className="font-mono text-xs break-words whitespace-pre-wrap">
              {doc.data.content}
            </pre>
          )}
        </div>
      </div>
    </div>
  )
}

interface Props {
  repo: RepoSummary
  github: GitHubRepoInfo | undefined
  githubLoading: boolean
  /** Muda quando os dados são atualizados fora do painel. */
  version: number
  onClose: () => void
  onGitChange: (name: string, git: GitStatus) => void
  onRunOllama: (name: string) => void
}

type Feedback = { ok: boolean; title: string; output?: string }

export function RepoDrawer({
  repo,
  github,
  githubLoading,
  version,
  onClose,
  onGitChange,
  onRunOllama,
}: Props) {
  const detail = useResource<RepoDetail>()
  const { load } = detail
  const [doc, setDoc] = useState<string | null>(null)
  const [fetching, setFetching] = useState(false)
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const { name } = repo

  // Sem `includeGithub`: um `gh` lento não pode atrasar o diff.
  // O status lido junto com o diff também atualiza a lista, para os dois não divergirem.
  const reload = useCallback(
    () =>
      load(async () => {
        const result = await api.repo(name)
        if (result.git) onGitChange(name, result.git)
        return result
      }),
    [load, name, onGitChange],
  )

  useEffect(() => {
    void reload()
  }, [reload, version])

  useEffect(() => {
    closeButton.current?.focus()
  }, [])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (doc) setDoc(null)
      else onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [doc, onClose])

  async function runFetch() {
    setFetching(true)
    setFeedback(null)
    try {
      const result = await api.fetchRepo(name)
      setFeedback({
        ok: result.success,
        title: result.success ? 'Fetch concluído.' : 'O fetch falhou.',
        output: result.message === 'Fetch concluído.' ? undefined : result.message,
      })
      if (result.git) onGitChange(name, result.git)
      void reload()
    } catch (error) {
      setFeedback({ ok: false, title: errorMessage(error) })
    } finally {
      setFetching(false)
    }
  }

  async function launch(action: typeof api.openExplorer) {
    setFeedback(null)
    try {
      const result = await action(name)
      setFeedback({ ok: result.success, title: result.message })
    } catch (error) {
      setFeedback({ ok: false, title: errorMessage(error) })
    }
  }

  const data = detail.data
  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-black/60"
      data-testid="drawer-overlay"
      onClick={(event) => event.target === event.currentTarget && onClose()}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`Detalhes de ${name}`}
        className="drawer-in flex h-full w-full max-w-3xl flex-col border-l border-zinc-800 bg-zinc-950"
      >
        <header className="space-y-3 border-b border-zinc-800 p-4">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h2 className="text-lg font-semibold break-all">{name}</h2>
              <p className="font-mono text-xs break-all text-zinc-500">{repo.path}</p>
            </div>
            <button
              ref={closeButton}
              type="button"
              aria-label="Fechar detalhes"
              onClick={onClose}
              className="cursor-pointer rounded p-1 hover:bg-zinc-800"
            >
              <X aria-hidden="true" className="size-5" />
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button busy={fetching} onClick={() => void runFetch()}>
              {!fetching && <RefreshCw aria-hidden="true" className="size-4" />}
              Fetch
            </Button>
            <Button onClick={() => void launch(api.openExplorer)}>
              <FolderOpen aria-hidden="true" className="size-4" />
              Abrir pasta
            </Button>
            <Button onClick={() => void launch(api.openTerminal)}>
              <Terminal aria-hidden="true" className="size-4" />
              Abrir terminal
            </Button>
            <CopyButton text={repo.path} label="Copiar caminho" />
            <Button variant="primary" onClick={() => onRunOllama(name)}>
              <Bot aria-hidden="true" className="size-4" />
              Rodar no Ollama
            </Button>
          </div>
          {feedback && (
            <Notice tone={feedback.ok ? 'green' : 'red'}>
              {feedback.title}
              {feedback.output && (
                <pre className="mt-1 max-h-24 overflow-auto font-mono text-xs whitespace-pre-wrap">
                  {feedback.output}
                </pre>
              )}
            </Notice>
          )}
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {repo.error && <Notice>{repo.error}</Notice>}
          <div className="space-y-2">
            <GitBadges repo={repo} />
            <LastCommit repo={repo} />
          </div>

          <Section title="Git Status e Diff">
            {detail.loading && <Loading label="Carregando diff…" />}
            {detail.error && <Notice>{detail.error}</Notice>}
            {data && (
              <>
                {data.error && data.error !== repo.error && <Notice>{data.error}</Notice>}
                {data.statusShort.length > 0 && (
                  <pre
                    aria-label="Status curto"
                    className="max-h-40 overflow-auto font-mono text-xs text-zinc-300"
                  >
                    {data.statusShort.join('\n')}
                  </pre>
                )}
                {data.truncated && (
                  <Notice tone="amber">
                    Diff truncado: ele tem {data.totalChars.toLocaleString('pt-BR')} caracteres.
                  </Notice>
                )}
                {data.diff ? (
                  <DiffView diff={data.diff} />
                ) : (
                  <p className="text-xs text-zinc-500">
                    {data.statusShort.length > 0
                      ? 'Sem diff: arquivos não rastreados não aparecem no diff.'
                      : data.git
                        ? 'Nenhuma alteração local.'
                        : 'Diff indisponível.'}
                  </p>
                )}
              </>
            )}
          </Section>

          <Section title="Sinais de Stack">
            <StackDetails stacks={repo.stacks} />
          </Section>

          <Section title="GitHub e Última Release">
            <GitHubDetails github={github} loading={githubLoading} />
          </Section>

          <Section title="Documentos de IA">
            {repo.aiDocs.length === 0 && (
              <p className="text-xs text-zinc-500">Nenhum documento de IA na raiz.</p>
            )}
            <ul className="space-y-1">
              {repo.aiDocs.map((item) => (
                <li
                  key={item.name}
                  className="flex flex-wrap items-center justify-between gap-2 text-sm"
                >
                  <div>
                    <span className="font-medium">{item.name}</span>
                    <p className={`text-xs ${item.isOutdated ? 'text-amber-300' : 'text-zinc-500'}`}>
                      Editado {formatRelative(item.lastModifiedIso)} · {item.commitsSinceModified}{' '}
                      commit(s) desde então · {formatBytes(item.sizeBytes)}
                      {item.isOutdated && ' · Possivelmente desatualizado'}
                    </p>
                  </div>
                  <Button aria-label={`Visualizar ${item.name}`} onClick={() => setDoc(item.name)}>
                    <Eye aria-hidden="true" className="size-4" />
                    Visualizar
                  </Button>
                </li>
              ))}
            </ul>
          </Section>
        </div>
      </aside>
      {doc && <DocModal repo={name} name={doc} onClose={() => setDoc(null)} />}
    </div>
  )
}
