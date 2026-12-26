import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { config, ollamaStatus, remote } from '../test/fixtures'
import { json, mockApi, sse, stream } from '../test/mockApi'

const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })

function renderTab(name: string) {
  render(<App />)
  fireEvent.click(screen.getByRole('tab', { name }))
}

describe('Telemetria', () => {
  it('mostra totais, gráficos e filtra a tabela', async () => {
    mockApi()
    renderTab('Telemetria')

    const chart = await screen.findByRole('figure', { name: 'Distribuição por modelo' })
    expect(chart).toHaveTextContent('100% do custo')
    expect(screen.getAllByRole('row')).toHaveLength(3)
    type('Filtrar por projeto', 'beta')
    expect(screen.getAllByRole('row')).toHaveLength(2)
    type('Buscar fases', 'inexistente')
    expect(screen.getByText('Nenhuma fase corresponde ao filtro.')).toBeInTheDocument()
  })
})

describe('Só-Remotos', () => {
  it('mostra release, assets e tags', async () => {
    mockApi()
    renderTab('Só-Remotos')

    const card = await screen.findByRole('article', { name: 'alfa-releases' })
    expect(within(card).getByText('Público')).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'app.apk' })).toBeInTheDocument()
    expect(within(card).getByText('Tags recentes (1)')).toBeInTheDocument()
  })

  it('mostra o erro e o estado vazio', async () => {
    mockApi({
      'GET /api/remote-repos': () =>
        json([{ ...remote, latestRelease: null, error: 'Sem conexão com o GitHub.' }]),
    })
    renderTab('Só-Remotos')
    expect(await screen.findByText('Sem conexão com o GitHub.')).toBeInTheDocument()
  })

  it('avisa quando nada está configurado', async () => {
    mockApi({ 'GET /api/remote-repos': () => json([]) })
    renderTab('Só-Remotos')
    expect(await screen.findByText(/Nenhum repositório só-remoto/)).toBeInTheDocument()
  })
})

describe('Ollama', () => {
  async function ready() {
    renderTab('Ollama')
    const preset = await screen.findByRole('button', { name: 'Sugerir mensagem de commit' })
    await expect.poll(() => preset.hasAttribute('disabled')).toBe(false)
  }

  it('faz streaming com eventos e acentos cortados entre pedaços', async () => {
    const bytes = new TextEncoder().encode(
      sse({ type: 'meta', model: 'gemma4:12b', contextTruncated: true }) +
        sse({ type: 'chunk', content: '**correção** ' }) +
        sse({ type: 'chunk', content: 'pronta' }) +
        sse({ type: 'done', done: true }),
    )
    const cut = bytes.indexOf(0xc3) + 1
    const fetchMock = mockApi({
      'POST /api/ollama/stream': () => stream([bytes.slice(0, cut), bytes.slice(cut)]),
    })
    await ready()
    expect(screen.getByLabelText('Modelo local')).toHaveValue('gemma4:12b')

    click('Sugerir mensagem de commit')

    expect(await screen.findByText('correção')).toBeInTheDocument()
    expect(await screen.findByText(/foi truncado/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copiar' })).toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/ollama/stream')
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      repoName: 'alfa',
      model: 'gemma4:12b',
      preset: 'suggest_commit',
    })
  })

  it('envia o prompt livre e preserva o texto parcial em caso de erro', async () => {
    const fetchMock = mockApi({
      'POST /api/ollama/stream': () =>
        stream([
          sse({ type: 'chunk', content: 'parcial' }),
          sse({ type: 'error', message: 'O Ollama não respondeu a tempo.' }),
        ]),
    })
    await ready()

    click('Prompt livre')
    expect(screen.getByRole('button', { name: 'Executar' })).toBeDisabled()
    type('Seu prompt', 'explique')
    fireEvent.click(screen.getByLabelText('git diff'))
    click('Executar')

    expect(await screen.findByText('O Ollama não respondeu a tempo.')).toBeInTheDocument()
    expect(screen.getByText('parcial')).toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/ollama/stream')
    expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
      preset: 'custom',
      customPrompt: 'explique',
      includeStatus: true,
      includeDiff: true,
      includeCommits: false,
      includeClaudeMd: false,
    })
  })

  it('interrompe a geração com Parar', async () => {
    mockApi({
      'POST /api/ollama/stream': (init) => {
        const body = new ReadableStream({
          start(controller) {
            controller.enqueue(new TextEncoder().encode(sse({ type: 'chunk', content: 'início' })))
            init?.signal?.addEventListener('abort', () =>
              controller.error(new DOMException('abortado', 'AbortError')),
            )
          },
        })
        return new Response(body)
      },
    })
    await ready()

    click('Executar')
    expect(await screen.findByText('início')).toBeInTheDocument()
    click('Parar')

    expect(await screen.findByText('Geração interrompida.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Parar' })).toBeDisabled()
  })

  it('mostra o carregamento enquanto as tarefas não chegam', async () => {
    mockApi({ 'GET /api/ollama/presets': () => new Promise<Response>(() => {}) })
    renderTab('Ollama')

    expect(screen.getByText('Carregando tarefas…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Prompt livre' })).toBeInTheDocument()
  })

  it('continua utilizável quando o Ollama está offline', async () => {
    mockApi({
      'GET /api/ollama/status': () =>
        json({ ...ollamaStatus, online: false, models: [], error: 'Ollama offline.' }),
    })
    renderTab('Ollama')

    expect(await screen.findByText(/continua funcionando/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Executar' })).toBeDisabled()
  })
})

describe('Configurações', () => {
  async function ready() {
    renderTab('Configurações')
    await screen.findByLabelText('Repositório local 1')
  }

  it('edita o releaseRepoMap e salva todos os campos', async () => {
    let stored = config
    const fetchMock = mockApi({
      'GET /api/config': () => json(stored),
      'PUT /api/config': (init) => {
        stored = { ...config, config: JSON.parse(String(init?.body)) }
        return json(stored)
      },
    })
    await ready()

    click('Adicionar mapeamento')
    type('Repositório local 2', 'beta')
    type('Destino 2', 'eu/beta-releases')
    click('Salvar configurações')

    expect(await screen.findByText('Configurações salvas com sucesso.')).toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT')
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      ...config.config,
      releaseRepoMap: { alfa: 'alfa-releases', beta: 'eu/beta-releases' },
    })
    expect(screen.getByLabelText('Destino 2')).toHaveValue('eu/beta-releases')
  })

  it('valida antes de enviar', async () => {
    const fetchMock = mockApi()
    await ready()

    click('Adicionar mapeamento')
    type('Repositório local 2', 'ALFA')
    type('Destino 2', 'x')
    type('URL do Ollama', 'ftp://x')
    type('Cache do GitHub (segundos)', '5')
    click('Salvar configurações')

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Mapeamento duplicado')
    expect(alert).toHaveTextContent('http:// ou https://')
    expect(alert).toHaveTextContent('entre 10 e 86400')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT')).toBe(false)
  })

  it('não salva descartando um item digitado e não adicionado', async () => {
    const fetchMock = mockApi()
    await ready()

    type('Nome da pasta', 'dist')
    click('Salvar configurações')

    expect(screen.getByRole('alert')).toHaveTextContent('"dist" ainda não foi adicionado')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT')).toBe(false)
  })

  it('mostra o erro de validação do backend', async () => {
    mockApi({
      'PUT /api/config': () =>
        json({ detail: [{ loc: ['body', 'workspaceRoot'], msg: 'String too short' }] }, 422),
    })
    await ready()

    click('Salvar configurações')

    expect(await screen.findByText('Dados inválidos. Verifique: workspaceRoot.')).toBeInTheDocument()
  })

  it('testa as conexões com a URL do formulário', async () => {
    const fetchMock = mockApi({
      'POST /api/config/test-connections': () =>
        json({
          github: { available: true, authenticated: true, username: 'eu', error: null },
          ollama: ollamaStatus,
        }),
    })
    await ready()

    type('URL do Ollama', 'http://localhost:9999')
    click('Testar conexões')

    expect(await screen.findByText('Autenticado como @eu')).toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([url]) => url.endsWith('test-connections'))
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ ollamaUrl: 'http://localhost:9999' })
  })

  it('avisa apenas quando a URL do Ollama é válida e não é local', async () => {
    mockApi()
    await ready()
    const warning = () => screen.queryByText(/servidor externo a esta máquina/)
    expect(warning()).not.toBeInTheDocument()

    for (const url of [
      'http://192.168.0.10:11434',
      'https://ollama.exemplo.com',
      'http://localhost@exemplo.com',
      'http://127.0.0.1\\@exemplo.com',
    ]) {
      type('URL do Ollama', url)
      expect(warning(), url).toBeInTheDocument()
    }
    for (const url of [
      'http://127.0.0.1:11434',
      'https://localhost:11434',
      'http://[::1]:11434',
      'ftp://exemplo.com',
      'exemplo.com',
    ]) {
      type('URL do Ollama', url)
      expect(warning(), url).not.toBeInTheDocument()
    }
  })

  it('preserva edições não salvas ao atualizar tudo', async () => {
    mockApi()
    await ready()
    type('Modelo padrão do Ollama', 'qwen3.5:9b')
    const refresh = screen.getByRole('button', { name: 'Atualizar tudo' })
    await expect.poll(() => refresh.hasAttribute('disabled')).toBe(false)

    fireEvent.click(refresh)
    await expect.poll(() => refresh.hasAttribute('disabled')).toBe(false)

    expect(screen.getByLabelText('Modelo padrão do Ollama')).toHaveValue('qwen3.5:9b')
  })
})
