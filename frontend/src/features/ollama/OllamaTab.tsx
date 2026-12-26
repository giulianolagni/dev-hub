import { Play, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { errorMessage, isAbort, streamOllama } from '../../api/client'
import type {
  OllamaPreset,
  OllamaRunRequest,
  OllamaStatus,
  PresetId,
  RepoSummary,
} from '../../api/types'
import { Markdown } from '../../components/Markdown'
import { Badge, Button, CopyButton, Loading, Notice, card, input } from '../../components/ui'
import type { Resource } from '../../lib/useResource'

const RECOMMENDED = ['gemma4:12b', 'qwen3.5:9b']
const isRecommended = (name: string) =>
  RECOMMENDED.some((model) => name === model || name.startsWith(`${model}-`))

const OPTIONS = [
  ['includeStatus', 'git status'],
  ['includeDiff', 'git diff'],
  ['includeCommits', 'últimos 10 commits'],
  ['includeClaudeMd', 'CLAUDE.md'],
] as const

type OptionKey = (typeof OPTIONS)[number][0]

interface Run {
  title: string
  text: string
  truncated: boolean
  state: 'running' | 'done' | 'stopped' | 'error'
  error?: string
}

interface Props {
  status: Resource<OllamaStatus>
  presets: Resource<OllamaPreset[]>
  repos: RepoSummary[]
  repoName: string | null
  onRepoChange: (name: string) => void
}

export function OllamaTab({ status, presets, repos, repoName, onRepoChange }: Props) {
  const [chosenModel, setChosenModel] = useState<string | null>(null)
  const [preset, setPreset] = useState<PresetId>('summarize_changes')
  const [prompt, setPrompt] = useState('')
  const [options, setOptions] = useState<Record<OptionKey, boolean>>({
    includeStatus: true,
    includeDiff: false,
    includeCommits: false,
    includeClaudeMd: false,
  })
  const [run, setRun] = useState<Run | null>(null)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  const models = status.data?.online ? status.data.models : []
  const installed = (name: string | null | undefined) =>
    models.find((model) => model.name === name)?.name
  const model =
    installed(chosenModel) ??
    installed(status.data?.defaultModel) ??
    models.find((item) => isRecommended(item.name))?.name ??
    models[0]?.name ??
    ''
  const repo = repos.find((item) => item.name === repoName)?.name ?? repos[0]?.name ?? ''

  const running = run?.state === 'running'
  const ready = Boolean(model && repo) && !running
  const canRun = ready && (preset !== 'custom' || prompt.trim() !== '')

  async function execute(id: PresetId) {
    const body: OllamaRunRequest = { repoName: repo, model, preset: id }
    if (id === 'custom') Object.assign(body, options, { customPrompt: prompt })
    const label = presets.data?.find((item) => item.id === id)?.label ?? 'Prompt livre'
    const abort = new AbortController()
    controller.current = abort
    setRun({ title: `${label} · ${repo} · ${model}`, text: '', truncated: false, state: 'running' })
    const patch = (change: (current: Run) => Partial<Run>) => {
      if (controller.current !== abort) return
      setRun((current) => current && { ...current, ...change(current) })
    }

    try {
      await streamOllama(
        body,
        (event) => {
          if (event.type === 'meta') patch(() => ({ truncated: event.contextTruncated }))
          else if (event.type === 'chunk') {
            patch((current) => ({ text: current.text + event.content }))
          } else if (event.type === 'done') patch(() => ({ state: 'done' }))
          else patch(() => ({ state: 'error', error: event.message }))
        },
        abort.signal,
      )
    } catch (error) {
      if (isAbort(error) || abort.signal.aborted) patch(() => ({ state: 'stopped' }))
      else patch(() => ({ state: 'error', error: errorMessage(error) }))
    }
  }

  return (
    <div className="space-y-3">
      <div className={`${card} flex flex-wrap items-center gap-2 p-3 text-sm`}>
        {status.data ? (
          <>
            <Badge tone={status.data.online ? 'green' : 'red'}>
              {status.data.online ? 'Online' : 'Offline'}
            </Badge>
            <code className="text-xs break-all text-zinc-400">{status.data.url}</code>
          </>
        ) : status.loading ? (
          <Loading label="Verificando o Ollama…" />
        ) : (
          <Badge tone="red">Offline</Badge>
        )}
      </div>
      {status.error && <Notice>{status.error}</Notice>}
      {status.data && !status.data.online && (
        <Notice tone="amber">
          {status.data.error} O restante do Dev Hub continua funcionando normalmente.
        </Notice>
      )}
      {status.data?.online && models.length === 0 && (
        <Notice tone="amber">Nenhum modelo instalado no Ollama.</Notice>
      )}
      {presets.error && <Notice>{presets.error}</Notice>}

      <div className="grid items-start gap-3 lg:grid-cols-[22rem_1fr]">
        <div className={`${card} space-y-3 p-3`}>
          <label className="block text-xs text-zinc-400">
            Repositório
            <select
              value={repo}
              onChange={(event) => onRepoChange(event.target.value)}
              className={`${input} mt-1`}
            >
              {repos.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs text-zinc-400">
            Modelo local
            <select
              value={model}
              disabled={models.length === 0}
              onChange={(event) => setChosenModel(event.target.value)}
              className={`${input} mt-1`}
            >
              {models.length === 0 && <option value="">Nenhum modelo disponível</option>}
              {models.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                  {isRecommended(item.name) ? ' — Recomendado' : ''}
                </option>
              ))}
            </select>
          </label>
          {isRecommended(model) && <Badge tone="green">Recomendado</Badge>}

          <div className="grid gap-1.5" role="group" aria-label="Tipo de tarefa">
            {presets.loading && !presets.data && <Loading label="Carregando tarefas…" />}
            {presets.data
              ?.filter((item) => item.id !== 'custom')
              .map((item) => (
                <Button
                  key={item.id}
                  title={item.description.replaceAll('`', '')}
                  aria-pressed={preset === item.id}
                  disabled={!ready}
                  className={preset === item.id ? 'border-emerald-600' : ''}
                  onClick={() => {
                    setPreset(item.id)
                    void execute(item.id)
                  }}
                >
                  {item.label}
                </Button>
              ))}
            <Button
              aria-pressed={preset === 'custom'}
              className={preset === 'custom' ? 'border-emerald-600' : ''}
              onClick={() => setPreset('custom')}
            >
              Prompt livre
            </Button>
          </div>

          {preset === 'custom' && (
            <div className="space-y-2">
              <textarea
                aria-label="Seu prompt"
                rows={5}
                value={prompt}
                onChange={(event) => setPrompt(event.target.value)}
                placeholder="O que você quer perguntar sobre este repositório?"
                className={input}
              />
              <fieldset className="flex flex-wrap gap-3 text-xs">
                <legend className="mb-1 text-zinc-400">Incluir no contexto</legend>
                {OPTIONS.map(([key, label]) => (
                  <label key={key} className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={options[key]}
                      onChange={(event) =>
                        setOptions({ ...options, [key]: event.target.checked })
                      }
                    />
                    {label}
                  </label>
                ))}
              </fieldset>
            </div>
          )}

          <div className="flex gap-2">
            <Button
              variant="primary"
              className="flex-1"
              disabled={!canRun}
              onClick={() => void execute(preset)}
            >
              <Play aria-hidden="true" className="size-4" />
              Executar
            </Button>
            <Button disabled={!running} onClick={() => controller.current?.abort()}>
              <Square aria-hidden="true" className="size-4" />
              Parar
            </Button>
          </div>
        </div>

        <section aria-label="Resposta" className={`${card} min-w-0 space-y-3 p-4`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold">Resposta</h2>
              {run && <p className="text-xs break-all text-zinc-500">{run.title}</p>}
            </div>
            {run?.text && <CopyButton text={run.text} />}
          </div>
          <p className="text-xs text-zinc-500">
            Nenhuma alteração é gravada nos arquivos do repositório.
          </p>
          {run?.truncated && (
            <Notice tone="amber">O contexto era grande demais e foi truncado.</Notice>
          )}
          {running && <Loading label="Gerando resposta…" />}
          {run?.state === 'stopped' && <Notice tone="neutral">Geração interrompida.</Notice>}
          {run?.state === 'error' && <Notice>{run.error}</Notice>}
          {run ? (
            <Markdown source={run.text} />
          ) : (
            <p className="text-sm text-zinc-500">Escolha uma tarefa para começar.</p>
          )}
        </section>
      </div>
    </div>
  )
}
