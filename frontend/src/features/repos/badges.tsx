import { ArrowDown, ArrowUp, CircleDot, GitBranch, GitPullRequest, Tag } from 'lucide-react'

import type { AiDocInfo, GitHubRepoInfo, RepoSummary, Stacks } from '../../api/types'
import { Badge, Link } from '../../components/ui'
import { formatDateTime, formatRelative, visibilityLabel } from '../../lib/format'

export function Visibility({
  visibility,
  isPrivate,
}: {
  visibility: string | null
  isPrivate: boolean | null
}) {
  const label = visibilityLabel(visibility, isPrivate)
  return label ? <Badge tone={isPrivate ? 'amber' : 'blue'}>{label}</Badge> : null
}

export function GitBadges({ repo }: { repo: RepoSummary }) {
  const { git } = repo
  if (!git) return <Badge tone="red">Git indisponível</Badge>
  return (
    <span className="flex flex-wrap items-center gap-1">
      {git.isDetachedHead ? (
        <Badge tone="amber">HEAD destacado</Badge>
      ) : (
        <Badge>
          <GitBranch aria-hidden="true" className="size-3" />
          {git.branch}
        </Badge>
      )}
      {git.isDirty ? <Badge tone="amber">Alterado</Badge> : <Badge tone="green">Limpo</Badge>}
      {git.modifiedCount > 0 && <Badge>{git.modifiedCount} modificado(s)</Badge>}
      {git.stagedCount > 0 && <Badge>{git.stagedCount} preparado(s)</Badge>}
      {git.untrackedCount > 0 && <Badge>{git.untrackedCount} não rastreado(s)</Badge>}
      {git.ahead > 0 && (
        <Badge tone="blue" title="Commits a enviar">
          <ArrowUp aria-hidden="true" className="size-3" />
          {git.ahead} à frente
        </Badge>
      )}
      {git.behind > 0 && (
        <Badge tone="red" title="Commits a receber">
          <ArrowDown aria-hidden="true" className="size-3" />
          {git.behind} atrás
        </Badge>
      )}
      {git.hasCommits && !git.hasUpstream && <Badge>Sem upstream</Badge>}
    </span>
  )
}

export function LastCommit({ repo }: { repo: RepoSummary }) {
  const commit = repo.git?.lastCommit
  if (!commit) return <p className="text-xs text-zinc-500">Sem commits</p>
  return (
    <div className="min-w-0 text-xs">
      <p className="truncate text-zinc-300" title={commit.message}>
        <code className="mr-1.5 text-zinc-500">{commit.shortHash}</code>
        {commit.message}
      </p>
      <p className="text-zinc-500" title={formatDateTime(commit.dateIso)}>
        {commit.author} · {formatRelative(commit.dateIso)}
      </p>
    </div>
  )
}

export function GitHubCounts({ github }: { github: GitHubRepoInfo | undefined }) {
  if (!github || github.openIssuesCount === null) return null
  return (
    <span className="flex gap-1">
      <Badge title="Issues abertas">
        <CircleDot aria-hidden="true" className="size-3" />
        {github.openIssuesCount} issue(s)
      </Badge>
      <Badge title="Pull requests abertos">
        <GitPullRequest aria-hidden="true" className="size-3" />
        {github.openPrsCount ?? 0} PR(s)
      </Badge>
    </span>
  )
}

export function MappedBadge({ github }: { github: GitHubRepoInfo }) {
  if (!github.isMappedReleaseRepo || !github.releaseSourceRepo) return null
  return (
    <Badge tone="blue" title={`Release publicada em ${github.releaseSourceRepo}`}>
      via {github.releaseSourceRepo.split('/').pop()}
    </Badge>
  )
}

export function ReleaseLine({ github }: { github: GitHubRepoInfo | undefined }) {
  const release = github?.latestRelease
  if (!github || !release) return null
  return (
    <p className="flex flex-wrap items-center gap-1.5 text-xs">
      <Tag aria-hidden="true" className="size-3 text-zinc-500" />
      <Link href={release.url}>{release.tagName}</Link>
      <span className="text-zinc-500">{formatRelative(release.publishedAt)}</span>
      <MappedBadge github={github} />
    </p>
  )
}

export function StackBadges({ stacks }: { stacks: Stacks }) {
  const { android, supabase, docker, node, python } = stacks
  const extras = (base: string, frameworks: string[]) => [base, ...frameworks].join(' · ')
  return (
    <>
      {android && <Badge tone="green">Android · {android.modules.length} módulo(s)</Badge>}
      {supabase && <Badge tone="green">Supabase · {supabase.migrationsCount} migration(s)</Badge>}
      {docker && <Badge tone="blue">Docker</Badge>}
      {node && <Badge>{extras('Node', node.frameworks)}</Badge>}
      {python && <Badge>{extras('Python', python.frameworks)}</Badge>}
    </>
  )
}

export function AiDocBadges({ docs }: { docs: AiDocInfo[] }) {
  return (
    <>
      {docs.map((doc) =>
        doc.isOutdated ? (
          <Badge
            key={doc.name}
            tone="amber"
            title={`${doc.commitsSinceModified} commits desde a última edição`}
          >
            {doc.name} · Possivelmente desatualizado
          </Badge>
        ) : (
          <Badge key={doc.name}>{doc.name}</Badge>
        ),
      )}
    </>
  )
}
