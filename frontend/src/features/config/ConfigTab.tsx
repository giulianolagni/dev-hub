import { PlugZap, Plus, Save, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'

import { api, errorMessage } from '../../api/client'
import type { ConfigResponse, TestConnectionsResponse } from '../../api/types'
import { Badge, Button, Loading, Notice, card, input } from '../../components/ui'
import { useResource } from '../../lib/useResource'
import {
  type ConfigForm,
  isHttpUrl,
  isRemoteUrl,
  newRow,
  toConfig,
  toForm,
  validateForm,
} from './form'

function StringList({
  title,
  itemLabel,
  items,
  draft,
  onDraft: setDraft,
  onChange,
}: {
  title: string
  itemLabel: string
  items: string[]
  draft: string
  onDraft: (draft: string) => void
  onChange: (items: string[]) => void
}) {
  function add() {
    const value = draft.trim()
    if (value && !items.includes(value)) onChange([...items, value])
    setDraft('')
  }

  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm font-medium">{title}</legend>
      <ul className="flex flex-wrap gap-1.5">
        {items.map((item) => (
          <li
            key={item}
            className="flex items-center gap-1 rounded border border-zinc-700 px-2 py-0.5 text-xs"
          >
            {item}
            <button
              type="button"
              aria-label={`Remover ${item}`}
              onClick={() => onChange(items.filter((other) => other !== item))}
              className="cursor-pointer text-zinc-400 hover:text-red-400"
            >
              <X aria-hidden="true" className="size-3" />
            </button>
          </li>
        ))}
        {items.length === 0 && <li className="text-xs text-zinc-500">Lista vazia.</li>}
      </ul>
      <div className="flex gap-2">
        <input
          aria-label={itemLabel}
          placeholder={itemLabel}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              add()
            }
          }}
          className={input}
        />
        <Button aria-label={`Adicionar em ${title}`} onClick={add}>
          <Plus aria-hidden="true" className="size-4" />
          Adicionar
        </Button>
      </div>
    </fieldset>
  )
}

export function ConfigTab({ version, onSaved }: { version: number; onSaved: () => void }) {
  const config = useResource<ConfigResponse>()
  const { load } = config
  // `edited` é null enquanto não há alterações: atualizar tudo não apaga o que se digitou.
  const [edited, setEdited] = useState<ConfigForm | null>(null)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [test, setTest] = useState<TestConnectionsResponse | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [success, setSuccess] = useState(false)
  // Texto digitado nas listas e ainda não adicionado.
  const [ignoreDraft, setIgnoreDraft] = useState('')
  const [remoteDraft, setRemoteDraft] = useState('')

  useEffect(() => {
    void load(api.config)
  }, [load, version])

  const response = config.data
  const stored = useMemo(() => (response ? toForm(response.config) : null), [response])
  const form = edited ?? stored

  if (!response || !form) {
    return config.error ? (
      <Notice>{config.error}</Notice>
    ) : (
      <Loading label="Carregando configurações…" />
    )
  }

  const change = (patch: Partial<ConfigForm>) => {
    setEdited({ ...form, ...patch })
    setSuccess(false)
    setErrors([])
  }

  async function save(current: ConfigForm) {
    setSuccess(false)
    const problems = validateForm(current)
    for (const [draft, list] of [
      [ignoreDraft, 'Pastas ignoradas'],
      [remoteDraft, 'Repositórios só-remotos'],
    ]) {
      if (draft.trim()) {
        problems.push(
          `"${draft.trim()}" ainda não foi adicionado em ${list}: clique em Adicionar ou apague.`,
        )
      }
    }
    setErrors(problems)
    if (problems.length) return
    setSaving(true)
    try {
      const result = await api.saveConfig(toConfig(current))
      config.update(() => result)
      setEdited(null)
      setSuccess(true)
      onSaved()
    } catch (error) {
      setErrors([errorMessage(error)])
    } finally {
      setSaving(false)
    }
  }

  async function testConnections(url: string) {
    setTest(null)
    setErrors([])
    if (!isHttpUrl(url)) {
      setErrors(['A URL do Ollama deve começar com http:// ou https://.'])
      return
    }
    setTesting(true)
    try {
      setTest(await api.testConnections(url))
    } catch (error) {
      setErrors([errorMessage(error)])
    } finally {
      setTesting(false)
    }
  }

  const rows = form.releaseRows
  const setRow = (id: number, patch: { repo?: string; target?: string }) =>
    change({ releaseRows: rows.map((row) => (row.id === id ? { ...row, ...patch } : row)) })

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        void save(form)
      }}
      className="mx-auto max-w-3xl space-y-3"
    >
      {config.error && <Notice>{config.error}</Notice>}
      {!response.configFileExists && (
        <Notice tone="neutral">
          Ainda não há devhub.config.json: estes são os valores padrão. Salve para criar o arquivo.
        </Notice>
      )}

      <div className={`${card} space-y-4 p-4`}>
        <div className="space-y-1">
          <label className="block text-sm font-medium">
            Pasta do workspace (workspaceRoot)
            <input
              value={form.workspaceRoot}
              readOnly={response.workspaceEnvOverride}
              onChange={(event) => change({ workspaceRoot: event.target.value })}
              className={`${input} mt-1 font-mono read-only:text-zinc-500`}
            />
          </label>
          <p className="text-xs break-all text-zinc-500">
            Caminho resolvido: {response.resolvedWorkspacePath}
          </p>
          {response.workspaceEnvOverride && (
            <Notice tone="amber">
              A variável de ambiente DEVHUB_WORKSPACE está sobrescrevendo este valor. O que está no
              arquivo será preservado.
            </Notice>
          )}
        </div>
        <StringList
          title="Pastas ignoradas (ignoreDirs)"
          itemLabel="Nome da pasta"
          items={form.ignoreDirs}
          draft={ignoreDraft}
          onDraft={setIgnoreDraft}
          onChange={(ignoreDirs) => change({ ignoreDirs })}
        />
      </div>

      <div className={`${card} space-y-4 p-4`}>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-medium">
            Mapeamento de releases (releaseRepoMap)
          </legend>
          <table className="w-full text-left text-xs text-zinc-400">
            <thead>
              <tr>
                <th className="pr-2 font-medium">Repositório local</th>
                <th className="pr-2 font-medium">Repositório de releases</th>
                <th>
                  <span className="sr-only">Ações</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={row.id}>
                  <td className="py-1 pr-2">
                    <input
                      aria-label={`Repositório local ${index + 1}`}
                      value={row.repo}
                      onChange={(event) => setRow(row.id, { repo: event.target.value })}
                      className={input}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <input
                      aria-label={`Destino ${index + 1}`}
                      placeholder="owner/repo"
                      value={row.target}
                      onChange={(event) => setRow(row.id, { target: event.target.value })}
                      className={input}
                    />
                  </td>
                  <td>
                    <Button
                      variant="ghost"
                      aria-label={`Remover mapeamento ${index + 1}`}
                      onClick={() =>
                        change({ releaseRows: rows.filter((other) => other.id !== row.id) })
                      }
                    >
                      <Trash2 aria-hidden="true" className="size-4" />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Button onClick={() => change({ releaseRows: [...rows, newRow()] })}>
            <Plus aria-hidden="true" className="size-4" />
            Adicionar mapeamento
          </Button>
        </fieldset>
        <StringList
          title="Repositórios só-remotos (remoteOnlyRepos)"
          itemLabel="repo ou owner/repo"
          items={form.remoteOnlyRepos}
          draft={remoteDraft}
          onDraft={setRemoteDraft}
          onChange={(remoteOnlyRepos) => change({ remoteOnlyRepos })}
        />
      </div>

      <div className={`${card} grid gap-3 p-4 sm:grid-cols-2`}>
        <label className="block text-sm font-medium sm:col-span-2">
          URL do Ollama
          <input
            type="url"
            value={form.ollamaUrl}
            onChange={(event) => {
              setTest(null)
              change({ ollamaUrl: event.target.value })
            }}
            className={`${input} mt-1 font-mono`}
          />
        </label>
        {isRemoteUrl(form.ollamaUrl) && (
          <div className="sm:col-span-2">
            <Notice tone="amber">
              Este endereço não é local: diffs e documentos dos repositórios serão enviados para um
              servidor externo a esta máquina.
            </Notice>
          </div>
        )}
        <label className="block text-sm font-medium">
          Modelo padrão do Ollama
          <input
            value={form.defaultOllamaModel}
            onChange={(event) => change({ defaultOllamaModel: event.target.value })}
            className={`${input} mt-1`}
          />
        </label>
        <label className="block text-sm font-medium">
          Cache do GitHub (segundos)
          <input
            type="number"
            min={10}
            max={86400}
            value={form.ttl}
            onChange={(event) => change({ ttl: event.target.value })}
            className={`${input} mt-1`}
          />
        </label>
      </div>

      {test && (
        <div aria-label="Resultado do teste" className={`${card} space-y-2 p-4 text-sm`}>
          <p className="flex flex-wrap items-center gap-2">
            <strong>GitHub CLI:</strong>
            <Badge tone={test.github.authenticated ? 'green' : 'red'}>
              {test.github.authenticated
                ? `Autenticado como @${test.github.username}`
                : test.github.available
                  ? 'Indisponível'
                  : 'Não instalado'}
            </Badge>
            {test.github.error && <span className="text-zinc-400">{test.github.error}</span>}
          </p>
          <p className="flex flex-wrap items-center gap-2">
            <strong>Ollama:</strong>
            <Badge tone={test.ollama.online ? 'green' : 'red'}>
              {test.ollama.online ? `Online · ${test.ollama.models.length} modelo(s)` : 'Offline'}
            </Badge>
            <code className="text-xs break-all text-zinc-500">{test.ollama.url}</code>
            {test.ollama.error && <span className="text-zinc-400">{test.ollama.error}</span>}
          </p>
          {test.ollama.models.length > 0 && (
            <p className="text-xs break-words text-zinc-500">
              {test.ollama.models.map((model) => model.name).join(', ')}
            </p>
          )}
        </div>
      )}

      {errors.length > 0 && (
        <Notice>
          <ul>
            {errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        </Notice>
      )}
      {success && <Notice tone="green">Configurações salvas com sucesso.</Notice>}

      <div className="flex flex-wrap justify-end gap-2">
        {edited && (
          <Button
            variant="ghost"
            onClick={() => {
              setEdited(null)
              setErrors([])
              setIgnoreDraft('')
              setRemoteDraft('')
            }}
          >
            Descartar alterações
          </Button>
        )}
        <Button busy={testing} onClick={() => void testConnections(form.ollamaUrl.trim())}>
          {!testing && <PlugZap aria-hidden="true" className="size-4" />}
          Testar conexões
        </Button>
        <Button type="submit" variant="primary" busy={saving}>
          {!saving && <Save aria-hidden="true" className="size-4" />}
          Salvar configurações
        </Button>
      </div>
    </form>
  )
}
