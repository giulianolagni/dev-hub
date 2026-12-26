import type { RepoSummary, StackKey } from '../../api/types'
import { fold } from '../../lib/format'

export type QuickFilter = 'all' | 'dirty' | 'sync' | 'docs'

export const STACK_LABELS: Record<StackKey, string> = {
  android: 'Android',
  supabase: 'Supabase',
  docker: 'Docker',
  node: 'Node',
  python: 'Python',
}

export const STACK_KEYS = Object.keys(STACK_LABELS) as StackKey[]

export const isDirty = (repo: RepoSummary) => repo.git?.isDirty ?? false
export const needsSync = (repo: RepoSummary) =>
  repo.git !== null && (repo.git.ahead > 0 || repo.git.behind > 0)
export const hasOutdatedDocs = (repo: RepoSummary) => repo.aiDocs.some((doc) => doc.isOutdated)

function searchText(repo: RepoSummary): string {
  const stacks = STACK_KEYS.flatMap((key) => {
    const stack = repo.stacks[key]
    if (!stack) return []
    return [STACK_LABELS[key], ...('frameworks' in stack ? stack.frameworks : [])]
  })
  return fold(
    [repo.name, repo.git?.branch, repo.git?.lastCommit?.message, ...stacks]
      .filter(Boolean)
      .join('\n'),
  )
}

export function filterRepos(
  repos: RepoSummary[],
  search: string,
  quick: QuickFilter,
  stack: StackKey | null,
): RepoSummary[] {
  const term = fold(search.trim())
  const matches = { all: () => true, dirty: isDirty, sync: needsSync, docs: hasOutdatedDocs }
  return repos.filter(
    (repo) =>
      matches[quick](repo) &&
      (!stack || repo.stacks[stack] !== null) &&
      (!term || searchText(repo).includes(term)),
  )
}
