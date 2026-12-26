import { LayoutGrid, RefreshCw, Search, Table as TableIcon } from 'lucide-react'
import { type MouseEvent, useState } from 'react'

import type { GitHubRepoMap, RepoSummary, StackKey } from '../../api/types'
import { Button, Empty, Link, Loading, Notice, card, input } from '../../components/ui'
import type { Resource } from '../../lib/useResource'
import {
  AiDocBadges,
  GitBadges,
  GitHubCounts,
  LastCommit,
  ReleaseLine,
  StackBadges,
  Visibility,
} from './badges'
import { type QuickFilter, STACK_KEYS, STACK_LABELS, filterRepos } from './filters'

const QUICK_FILTERS: [QuickFilter, string][] = [
  ['all', 'Todos'],
  ['dirty', 'Alterados'],
  ['sync', 'Sync pendente'],
  ['docs', 'Docs IA defasados'],
]

interface Props {
  repos: Resource<RepoSummary[]>
  github: Resource<GitHubRepoMap>
  refreshing: ReadonlySet<string>
  rowErrors: Record<string, string>
  onRefresh: (name: string) => void
  onOpen: (name: string) => void
}

interface ItemProps {
  repo: RepoSummary
  github: GitHubRepoMap
  refreshing: boolean
  rowError?: string
  onRefresh: (name: string) => void
  onOpen: (name: string) => void
}

/** Abre o detalhe ao clicar na área livre do item, sem capturar links e botões. */
function openFromClick(event: MouseEvent, open: () => void) {
  if (!(event.target as Element).closest('a, button')) open()
}

function Title({ repo, github, onOpen }: Pick<ItemProps, 'repo' | 'onOpen' | 'github'>) {
  const info = github[repo.name]
  const url =
    info?.url ?? (repo.git?.githubSlug ? `https://github.com/${repo.git.githubSlug}` : null)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => onOpen(repo.name)}
        className="cursor-pointer text-left font-semibold break-all hover:text-emerald-300 focus-visible:outline-2 focus-visible:outline-emerald-400"
      >
        {repo.name}
      </button>
      {url && <Link href={url}>GitHub</Link>}
      {info && <Visibility visibility={info.visibility} isPrivate={info.isPrivate} />}
    </div>
  )
}

function Problems({ repo, github, rowError }: Pick<ItemProps, 'repo' | 'github' | 'rowError'>) {
  const githubError = github[repo.name]?.error
  return (
    <>
      {rowError && <p className="text-xs text-red-400">{rowError}</p>}
      {repo.error && <p className="text-xs break-words text-red-400">{repo.error}</p>}
      {githubError && <p className="text-xs text-zinc-500">GitHub: {githubError}</p>}
    </>
  )
}

function RefreshButton({
  repo,
  refreshing,
  onRefresh,
}: Pick<ItemProps, 'repo' | 'refreshing' | 'onRefresh'>) {
  return (
    <Button
      variant="ghost"
      aria-label={`Atualizar ${repo.name}`}
      title="Atualizar este repositório"
      disabled={refreshing}
      onClick={() => onRefresh(repo.name)}
    >
      <RefreshCw aria-hidden="true" className={`size-4 ${refreshing ? 'animate-spin' : ''}`} />
    </Button>
  )
}

function RepoCard(props: ItemProps) {
  const { repo, github, onOpen } = props
  return (
    <article
      aria-label={repo.name}
      onClick={(event) => openFromClick(event, () => onOpen(repo.name))}
      className={`${card} flex min-w-0 cursor-pointer flex-col gap-2 p-3 hover:border-zinc-600`}
    >
      <header className="flex items-start justify-between gap-2">
        <Title {...props} />
        <RefreshButton {...props} />
      </header>
      <GitBadges repo={repo} />
      <LastCommit repo={repo} />
      <GitHubCounts github={github[repo.name]} />
      <ReleaseLine github={github[repo.name]} />
      <div className="flex flex-wrap gap-1">
        <StackBadges stacks={repo.stacks} />
        <AiDocBadges docs={repo.aiDocs} />
      </div>
      <Problems {...props} />
    </article>
  )
}

function RepoRow(props: ItemProps) {
  const { repo, github, onOpen } = props
  return (
    <tr
      onClick={(event) => openFromClick(event, () => onOpen(repo.name))}
      className="cursor-pointer border-t border-zinc-800 align-top hover:bg-zinc-800/40"
    >
      <td className="space-y-1 p-2">
        <Title {...props} />
        <Problems {...props} />
      </td>
      <td className="p-2">
        <GitBadges repo={repo} />
      </td>
      <td className="max-w-64 p-2">
        <LastCommit repo={repo} />
      </td>
      <td className="space-y-1 p-2">
        <GitHubCounts github={github[repo.name]} />
        <ReleaseLine github={github[repo.name]} />
      </td>
      <td className="p-2">
        <div className="flex flex-wrap gap-1">
          <StackBadges stacks={repo.stacks} />
          <AiDocBadges docs={repo.aiDocs} />
        </div>
      </td>
      <td className="p-2">
        <RefreshButton {...props} />
      </td>
    </tr>
  )
}

const chip = (active: boolean) =>
  `cursor-pointer rounded-full border px-3 py-1 text-xs ${
    active
      ? 'border-emerald-600 bg-emerald-950 text-emerald-200'
      : 'border-zinc-700 text-zinc-300 hover:bg-zinc-800'
  }`

export function ReposTab({
  repos,
  github,
  refreshing,
  rowErrors,
  onRefresh,
  onOpen,
}: Props) {
  const [search, setSearch] = useState('')
  const [quick, setQuick] = useState<QuickFilter>('all')
  const [stack, setStack] = useState<StackKey | null>(null)
  const [view, setView] = useState<'cards' | 'table'>('cards')

  const all = repos.data ?? []
  const visible = filterRepos(all, search, quick, stack)
  const itemProps = (repo: RepoSummary) => ({
    repo,
    github: github.data ?? {},
    refreshing: refreshing.has(repo.name),
    rowError: rowErrors[repo.name],
    onRefresh,
    onOpen,
  })

  return (
    <div className="space-y-3">
      <div className={`${card} flex flex-wrap items-center gap-3 p-3`}>
        <label className="relative min-w-56 flex-1">
          <span className="sr-only">Buscar repositórios</span>
          <Search aria-hidden="true" className="absolute top-2 left-2.5 size-4 text-zinc-500" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Buscar por nome, branch, commit ou stack…"
            className={`${input} pl-8`}
          />
        </label>
        <div role="group" aria-label="Filtros rápidos" className="flex flex-wrap gap-1">
          {QUICK_FILTERS.map(([id, label]) => (
            <button
              key={id}
              type="button"
              aria-pressed={quick === id}
              onClick={() => setQuick(id)}
              className={chip(quick === id)}
            >
              {label}
            </button>
          ))}
        </div>
        <div role="group" aria-label="Filtro por stack" className="flex flex-wrap gap-1">
          {STACK_KEYS.map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={stack === key}
              onClick={() => setStack(stack === key ? null : key)}
              className={chip(stack === key)}
            >
              {STACK_LABELS[key]}
            </button>
          ))}
        </div>
        <div role="group" aria-label="Modo de exibição" className="flex gap-1">
          <Button aria-pressed={view === 'cards'} onClick={() => setView('cards')}
            variant={view === 'cards' ? 'default' : 'ghost'}>
            <LayoutGrid aria-hidden="true" className="size-4" />
            Cards
          </Button>
          <Button aria-pressed={view === 'table'} onClick={() => setView('table')}
            variant={view === 'table' ? 'default' : 'ghost'}>
            <TableIcon aria-hidden="true" className="size-4" />
            Tabela
          </Button>
        </div>
      </div>

      {repos.error && <Notice>{repos.error}</Notice>}
      {github.error && <Notice tone="amber">Dados do GitHub indisponíveis: {github.error}</Notice>}
      {github.loading && <Loading label="Consultando o GitHub em segundo plano…" />}

      {!repos.data && repos.loading ? (
        <Loading label="Lendo repositórios locais…" />
      ) : all.length === 0 ? (
        !repos.error && (
          <Empty>Nenhum repositório encontrado. Confira o workspace em Configurações.</Empty>
        )
      ) : (
        <>
          <p className="text-xs text-zinc-500">
            {visible.length} de {all.length} repositório(s)
          </p>
          {visible.length === 0 ? (
            <Empty>Nenhum repositório corresponde aos filtros.</Empty>
          ) : view === 'cards' ? (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {visible.map((repo) => (
                <RepoCard key={repo.name} {...itemProps(repo)} />
              ))}
            </div>
          ) : (
            <div className={`${card} overflow-x-auto`}>
              <table className="w-full min-w-[60rem] text-left text-sm">
                <thead className="text-xs text-zinc-400">
                  <tr>
                    {['Repositório', 'Git', 'Último commit', 'GitHub', 'Stacks e docs'].map(
                      (title) => (
                        <th key={title} className="p-2 font-medium">
                          {title}
                        </th>
                      ),
                    )}
                    <th className="p-2">
                      <span className="sr-only">Ações</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((repo) => (
                    <RepoRow key={repo.name} {...itemProps(repo)} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  )
}
