import type {
  ConfigResponse,
  GitHubRepoInfo,
  GitStatus,
  OllamaPreset,
  OllamaStatus,
  RemoteRepoInfo,
  RepoDetail,
  RepoSummary,
  Stacks,
  TelemetrySummary,
} from '../api/types'

const noStacks: Stacks = {
  android: null,
  supabase: null,
  docker: null,
  node: null,
  python: null,
}

const cleanGit: GitStatus = {
  branch: 'main',
  isDetachedHead: false,
  hasCommits: true,
  isDirty: false,
  modifiedCount: 0,
  stagedCount: 0,
  untrackedCount: 0,
  statusShort: [],
  ahead: 0,
  behind: 0,
  hasUpstream: true,
  lastCommit: {
    hash: 'a'.repeat(40),
    shortHash: 'aaaaaaa',
    message: 'ajusta relatório',
    author: 'Ana',
    dateIso: '2026-01-01T10:00:00+00:00',
  },
  originUrl: null,
  githubSlug: null,
}

function repo(name: string, extra: Partial<RepoSummary> = {}): RepoSummary {
  return {
    name,
    path: `C:\\ws\\${name}`,
    git: cleanGit,
    stacks: noStacks,
    aiDocs: [],
    error: null,
    github: null,
    ...extra,
  }
}

export const repos: RepoSummary[] = [
  repo('alfa', {
    git: {
      ...cleanGit,
      branch: 'feature/login',
      isDirty: true,
      modifiedCount: 1,
      statusShort: [' M app.py'],
    },
    stacks: { ...noStacks, python: { manifests: ['pyproject.toml'], frameworks: ['FastAPI'] } },
  }),
  repo('beta', {
    git: { ...cleanGit, ahead: 2 },
    stacks: { ...noStacks, android: { modules: [':app'] } },
  }),
  repo('gama', {
    aiDocs: [
      {
        name: 'CLAUDE.md',
        sizeBytes: 2048,
        lastModifiedIso: '2026-01-01T00:00:00+00:00',
        commitsSinceModified: 9,
        isOutdated: true,
      },
    ],
  }),
]

const release = {
  tagName: 'v2.0.0',
  name: 'Versão 2',
  publishedAt: '2026-01-01T00:00:00Z',
  url: 'https://github.com/eu/alfa-releases/releases/v2.0.0',
  assets: [
    { name: 'app.apk', size: 1_572_864, downloadUrl: 'https://github.com/eu/alfa-releases/app.apk' },
  ],
}

export const githubInfo: GitHubRepoInfo = {
  repoSlug: 'eu/alfa',
  url: 'https://github.com/eu/alfa',
  visibility: 'PRIVATE',
  isPrivate: true,
  openIssuesCount: 3,
  openPrsCount: 1,
  latestRelease: release,
  releaseSourceRepo: 'eu/alfa-releases',
  isMappedReleaseRepo: true,
  cachedAt: null,
  error: null,
}

export const detail: RepoDetail = {
  ...repos[0],
  statusShort: [' M app.py'],
  diff: 'diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-velho\n+novo',
  truncated: true,
  totalChars: 70000,
}

export const remote: RemoteRepoInfo = {
  configuredName: 'alfa-releases',
  slug: 'eu/alfa-releases',
  url: 'https://github.com/eu/alfa-releases',
  visibility: 'PUBLIC',
  isPrivate: false,
  latestRelease: release,
  recentReleases: [release],
  recentTags: [{ name: 'v2.0.0', commitSha: 'b'.repeat(40) }],
  cachedAt: null,
  error: null,
}

export const telemetry: TelemetrySummary = {
  totalCostUsd: 3,
  totalTurns: 30,
  totalEntries: 2,
  reposWithTelemetry: 2,
  byProject: [
    { repo: 'alfa', costUsd: 2, turns: 20, entries: 1 },
    { repo: 'beta', costUsd: 1, turns: 10, entries: 1 },
  ],
  byModel: [{ model: 'sonnet', costUsd: 3, turns: 30, entries: 2 }],
  entries: ['alfa', 'beta'].map((name, index) => ({
    repo: name,
    file: 'TELEMETRIA.md',
    phase: `Fase ${index}`,
    model: 'sonnet',
    effort: 'high',
    turns: 10,
    tokensRaw: '1 / 2',
    costUsd: 1,
    durationRaw: '2m',
    commit: null,
  })),
}

export const ollamaStatus: OllamaStatus = {
  online: true,
  url: 'http://127.0.0.1:11434',
  defaultModel: 'gemma4:12b',
  models: ['llama3:8b', 'gemma4:12b'].map((name) => ({
    name,
    sizeBytes: 1,
    modifiedAt: null,
    parameterSize: null,
    family: null,
    isHighlighted: name === 'gemma4:12b',
  })),
  error: null,
}

export const presets: OllamaPreset[] = [
  { id: 'summarize_changes', label: 'Resumir alterações atuais', description: '', options: [] },
  { id: 'suggest_commit', label: 'Sugerir mensagem de commit', description: '', options: [] },
  { id: 'audit_ai_docs', label: 'Auditar docs de IA', description: '', options: [] },
  { id: 'review_readme', label: 'Revisar README', description: '', options: [] },
  { id: 'custom', label: 'Prompt livre', description: '', options: [] },
]

export const config: ConfigResponse = {
  config: {
    workspaceRoot: '..',
    ignoreDirs: ['.git'],
    releaseRepoMap: { alfa: 'alfa-releases' },
    remoteOnlyRepos: ['alfa-releases'],
    ollamaUrl: 'http://127.0.0.1:11434',
    defaultOllamaModel: 'gemma4:12b',
    githubCacheTtlSeconds: 300,
  },
  configFileExists: true,
  workspaceEnvOverride: false,
  resolvedWorkspacePath: 'C:\\ws',
}
