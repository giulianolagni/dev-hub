// Espelho dos modelos Pydantic do backend (JSON em camelCase).

export interface HealthResponse {
  status: 'ok'
  service: 'dev-hub'
  version: string
}

export interface CommitInfo {
  hash: string
  shortHash: string
  message: string
  author: string
  dateIso: string
}

export interface GitStatus {
  branch: string | null
  isDetachedHead: boolean
  hasCommits: boolean
  isDirty: boolean
  modifiedCount: number
  stagedCount: number
  untrackedCount: number
  statusShort: string[]
  ahead: number
  behind: number
  hasUpstream: boolean
  lastCommit: CommitInfo | null
  originUrl: string | null
  githubSlug: string | null
}

export interface AndroidStack {
  modules: string[]
}

export interface SupabaseStack {
  migrationsCount: number
  lastMigration: string | null
  migrations: string[]
  functions: string[]
}

export interface DockerStack {
  files: string[]
}

export interface NodeStack {
  manifests: string[]
  frameworks: string[]
  scripts: string[]
}

export interface PythonStack {
  manifests: string[]
  frameworks: string[]
}

export interface Stacks {
  android: AndroidStack | null
  supabase: SupabaseStack | null
  docker: DockerStack | null
  node: NodeStack | null
  python: PythonStack | null
}

export type StackKey = keyof Stacks

export interface AiDocInfo {
  name: string
  sizeBytes: number
  lastModifiedIso: string
  commitsSinceModified: number
  isOutdated: boolean
}

export interface AiDocContent extends AiDocInfo {
  content: string
  truncated: boolean
}

export interface ReleaseAsset {
  name: string
  size: number
  downloadUrl: string
}

export interface ReleaseInfo {
  tagName: string
  name: string | null
  publishedAt: string | null
  url: string
  assets: ReleaseAsset[]
}

export interface TagInfo {
  name: string
  commitSha: string
}

export interface GitHubRepoInfo {
  repoSlug: string | null
  url: string | null
  visibility: string | null
  isPrivate: boolean | null
  openIssuesCount: number | null
  openPrsCount: number | null
  latestRelease: ReleaseInfo | null
  releaseSourceRepo: string | null
  isMappedReleaseRepo: boolean
  cachedAt: string | null
  error: string | null
}

export type GitHubRepoMap = Record<string, GitHubRepoInfo>

export interface RemoteRepoInfo {
  configuredName: string
  slug: string | null
  url: string | null
  visibility: string | null
  isPrivate: boolean | null
  latestRelease: ReleaseInfo | null
  recentReleases: ReleaseInfo[]
  recentTags: TagInfo[]
  cachedAt: string | null
  error: string | null
}

export interface GitHubAuthStatus {
  available: boolean
  authenticated: boolean
  username: string | null
  error: string | null
}

export interface RepoSummary {
  name: string
  path: string
  git: GitStatus | null
  stacks: Stacks
  aiDocs: AiDocInfo[]
  error: string | null
  github: GitHubRepoInfo | null
}

export interface RepoDiff {
  statusShort: string[]
  diff: string
  truncated: boolean
  totalChars: number
}

export interface RepoDetail extends RepoSummary, RepoDiff {}

export interface FetchResponse {
  success: boolean
  message: string
  git: GitStatus | null
}

export interface ActionResponse {
  success: boolean
  message: string
}

export interface TelemetryEntry {
  repo: string
  file: string
  phase: string | null
  model: string | null
  effort: string | null
  turns: number | null
  tokensRaw: string | null
  costUsd: number | null
  durationRaw: string | null
  commit: string | null
}

export interface ProjectTotals {
  repo: string
  costUsd: number
  turns: number
  entries: number
}

export interface ModelTotals {
  model: string
  costUsd: number
  turns: number
  entries: number
}

export interface TelemetrySummary {
  totalCostUsd: number
  totalTurns: number
  totalEntries: number
  reposWithTelemetry: number
  byProject: ProjectTotals[]
  byModel: ModelTotals[]
  entries: TelemetryEntry[]
}

export interface OllamaModelInfo {
  name: string
  sizeBytes: number
  modifiedAt: string | null
  parameterSize: string | null
  family: string | null
  isHighlighted: boolean
}

export interface OllamaStatus {
  online: boolean
  url: string
  defaultModel: string
  models: OllamaModelInfo[]
  error: string | null
}

export type PresetId =
  | 'summarize_changes'
  | 'suggest_commit'
  | 'audit_ai_docs'
  | 'review_readme'
  | 'custom'

export interface OllamaPreset {
  id: PresetId
  label: string
  description: string
  options: string[]
}

export interface OllamaRunRequest {
  repoName: string
  model: string
  preset: PresetId
  customPrompt?: string
  includeStatus?: boolean
  includeDiff?: boolean
  includeCommits?: boolean
  includeClaudeMd?: boolean
}

export type OllamaStreamEvent =
  | { type: 'meta'; model: string; contextTruncated: boolean }
  | { type: 'chunk'; content: string; done: boolean }
  | { type: 'done'; done: boolean }
  | { type: 'error'; message: string }

export interface DevHubConfig {
  workspaceRoot: string
  ignoreDirs: string[]
  releaseRepoMap: Record<string, string>
  remoteOnlyRepos: string[]
  ollamaUrl: string
  defaultOllamaModel: string
  githubCacheTtlSeconds: number
}

export interface ConfigResponse {
  config: DevHubConfig
  configFileExists: boolean
  workspaceEnvOverride: boolean
  resolvedWorkspacePath: string
}

export interface TestConnectionsResponse {
  github: GitHubAuthStatus
  ollama: OllamaStatus
}

export interface CacheClearResponse {
  success: boolean
  message: string
}
