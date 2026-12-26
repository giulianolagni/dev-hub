import { RefreshCw } from 'lucide-react'

import type { RemoteRepoInfo } from '../../api/types'
import { Button, Empty, Link, Loading, Notice, card } from '../../components/ui'
import { formatDateTime, formatRelative } from '../../lib/format'
import type { Resource } from '../../lib/useResource'
import { Visibility } from '../repos/badges'
import { ReleaseAssets } from '../repos/ReleaseAssets'

function RemoteCard({ repo }: { repo: RemoteRepoInfo }) {
  const release = repo.latestRelease
  return (
    <article aria-label={repo.configuredName} className={`${card} min-w-0 space-y-3 p-4`}>
      <header className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-semibold break-all">{repo.configuredName}</h3>
          <Visibility visibility={repo.visibility} isPrivate={repo.isPrivate} />
        </div>
        <p className="text-xs break-all">
          {repo.url && repo.slug ? (
            <Link href={repo.url}>{repo.slug}</Link>
          ) : (
            <span className="text-zinc-500">Endereço não resolvido</span>
          )}
        </p>
      </header>
      {repo.error && <Notice tone="amber">{repo.error}</Notice>}

      {release ? (
        <div className="space-y-2 rounded-md border border-emerald-900 bg-emerald-950/20 p-3">
          <p className="text-xs font-medium text-emerald-300">Última release</p>
          <p className="flex flex-wrap items-center gap-2 text-sm">
            <Link href={release.url}>{release.tagName}</Link>
            {release.name && <span>{release.name}</span>}
            <span className="text-xs text-zinc-500" title={formatDateTime(release.publishedAt)}>
              {formatRelative(release.publishedAt)}
            </span>
          </p>
          <ReleaseAssets assets={release.assets} />
        </div>
      ) : (
        !repo.error && <p className="text-xs text-zinc-500">Nenhuma release publicada.</p>
      )}

      {repo.recentReleases.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm">
            Releases recentes ({repo.recentReleases.length})
          </summary>
          <ul className="mt-2 space-y-1 text-xs">
            {repo.recentReleases.map((item) => (
              <li key={item.url} className="flex justify-between gap-2">
                <Link href={item.url}>{item.tagName}</Link>
                <span className="text-zinc-500">{formatRelative(item.publishedAt)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {repo.recentTags.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm">
            Tags recentes ({repo.recentTags.length})
          </summary>
          <ul className="mt-2 space-y-1 text-xs">
            {repo.recentTags.map((tag) => (
              <li key={tag.name} className="flex justify-between gap-2">
                <span className="break-all">{tag.name}</span>
                <code className="text-zinc-500">{tag.commitSha.slice(0, 7)}</code>
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  )
}

export function RemoteTab({
  remotes,
  onRefresh,
}: {
  remotes: Resource<RemoteRepoInfo[]>
  onRefresh: () => void
}) {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Repositórios só-remotos</h2>
        <Button busy={remotes.loading} onClick={onRefresh}>
          {!remotes.loading && <RefreshCw aria-hidden="true" className="size-4" />}
          Atualizar
        </Button>
      </div>
      {remotes.error && <Notice>{remotes.error}</Notice>}
      {!remotes.data && remotes.loading && <Loading label="Consultando o GitHub…" />}
      {remotes.data?.length === 0 && (
        <Empty>
          Nenhum repositório só-remoto configurado. Adicione entradas na aba Configurações.
        </Empty>
      )}
      <div className="grid items-start gap-3 lg:grid-cols-2">
        {remotes.data?.map((repo) => (
          <RemoteCard key={repo.configuredName} repo={repo} />
        ))}
      </div>
    </div>
  )
}
