import type { DevHubConfig } from '../../api/types'

export interface MapRow {
  id: number
  repo: string
  target: string
}

export interface ConfigForm {
  workspaceRoot: string
  ignoreDirs: string[]
  releaseRows: MapRow[]
  remoteOnlyRepos: string[]
  ollamaUrl: string
  defaultOllamaModel: string
  ttl: string
}

let nextRowId = 0
export const newRow = (repo = '', target = ''): MapRow => ({ id: ++nextRowId, repo, target })

export function toForm(config: DevHubConfig): ConfigForm {
  return {
    workspaceRoot: config.workspaceRoot,
    ignoreDirs: config.ignoreDirs,
    releaseRows: Object.entries(config.releaseRepoMap).map(([repo, target]) =>
      newRow(repo, target),
    ),
    remoteOnlyRepos: config.remoteOnlyRepos,
    ollamaUrl: config.ollamaUrl,
    defaultOllamaModel: config.defaultOllamaModel,
    ttl: String(config.githubCacheTtlSeconds),
  }
}

export function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value)
    return (url.protocol === 'http:' || url.protocol === 'https:') && url.hostname !== ''
  } catch {
    return false
  }
}

const LOCAL_HOSTNAMES = ['127.0.0.1', 'localhost', '::1', '[::1]']

/** URL válida que aponta para fora desta máquina. */
export function isRemoteUrl(value: string): boolean {
  const url = value.trim()
  if (!isHttpUrl(url)) return false
  // O navegador lê `\` como `/`, mas o backend não: o host pode ser outro, então avisa.
  return url.includes('\\') || !LOCAL_HOSTNAMES.includes(new URL(url).hostname)
}

// O backend aceita tanto `repo` quanto `owner/repo`.
const REPO_REFERENCE = /^([A-Za-z0-9_-]+\/)?[A-Za-z0-9_.-]+$/

export function validateForm(form: ConfigForm): string[] {
  const errors: string[] = []
  if (!form.workspaceRoot.trim()) errors.push('Informe a pasta do workspace.')

  const seen = new Set<string>()
  for (const row of form.releaseRows) {
    const repo = row.repo.trim()
    const target = row.target.trim()
    if (!repo || !target) {
      errors.push('Preencha os dois campos de cada mapeamento de release.')
    } else {
      if (seen.has(repo.toLowerCase())) errors.push(`Mapeamento duplicado para "${repo}".`)
      seen.add(repo.toLowerCase())
      if (!REPO_REFERENCE.test(target)) {
        errors.push(`Destino inválido "${target}": use repo ou owner/repo.`)
      }
    }
  }
  for (const entry of form.remoteOnlyRepos) {
    if (!REPO_REFERENCE.test(entry)) {
      errors.push(`Repositório remoto inválido "${entry}": use repo ou owner/repo.`)
    }
  }
  if (!isHttpUrl(form.ollamaUrl.trim())) {
    errors.push('A URL do Ollama deve começar com http:// ou https://.')
  }
  if (!form.defaultOllamaModel.trim()) errors.push('Informe o modelo padrão do Ollama.')
  const ttl = Number(form.ttl)
  if (!Number.isInteger(ttl) || ttl < 10 || ttl > 86400) {
    errors.push('O tempo de cache do GitHub deve ser um inteiro entre 10 e 86400 segundos.')
  }
  return [...new Set(errors)]
}

export function toConfig(form: ConfigForm): DevHubConfig {
  return {
    workspaceRoot: form.workspaceRoot.trim(),
    ignoreDirs: form.ignoreDirs,
    releaseRepoMap: Object.fromEntries(
      form.releaseRows.map((row) => [row.repo.trim(), row.target.trim()]),
    ),
    remoteOnlyRepos: form.remoteOnlyRepos,
    ollamaUrl: form.ollamaUrl.trim(),
    defaultOllamaModel: form.defaultOllamaModel.trim(),
    githubCacheTtlSeconds: Number(form.ttl),
  }
}
