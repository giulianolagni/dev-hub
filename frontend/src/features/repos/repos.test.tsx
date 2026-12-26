import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import App from '../../App'
import { detail, githubInfo, repos } from '../../test/fixtures'
import { json, mockApi } from '../../test/mockApi'

const names = () => screen.queryAllByRole('article').map((item) => item.getAttribute('aria-label'))
const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

async function renderApp() {
  render(<App />)
  await screen.findByRole('article', { name: 'alfa' })
}

describe('aba Repositórios', () => {
  it('busca por nome, branch e stack, ignorando acentos', async () => {
    mockApi()
    await renderApp()
    const search = screen.getByRole('searchbox')

    for (const [term, expected] of [
      ['bet', ['beta']],
      ['feature/log', ['alfa']],
      ['fastapi', ['alfa']],
      ['relatorio', ['alfa', 'beta', 'gama']],
    ] as const) {
      fireEvent.change(search, { target: { value: term } })
      expect(names()).toEqual(expected)
    }
  })

  it('aplica os filtros rápidos e por stack', async () => {
    mockApi()
    await renderApp()

    click('Alterados')
    expect(names()).toEqual(['alfa'])
    click('Sync pendente')
    expect(names()).toEqual(['beta'])
    click('Docs IA defasados')
    expect(names()).toEqual(['gama'])
    expect(screen.getByText('CLAUDE.md · Possivelmente desatualizado')).toBeInTheDocument()
    click('Todos')
    click('Android')
    expect(names()).toEqual(['beta'])
  })

  it('alterna para tabela e mostra a release mapeada', async () => {
    mockApi()
    await renderApp()

    expect(await screen.findByText('via alfa-releases')).toBeInTheDocument()
    expect(screen.getByText('Privado')).toBeInTheDocument()
    click('Tabela')
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByText('via alfa-releases')).toBeInTheDocument()
    click('Cards')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('atualiza um repositório isolado', async () => {
    const fetchMock = mockApi({
      'GET /api/repos/alfa': () =>
        json({ ...detail, github: { ...githubInfo, openIssuesCount: 8 } }),
    })
    await renderApp()

    click('Atualizar alfa')

    expect(await screen.findByText('8 issue(s)')).toBeInTheDocument()
    expect(fetchMock.mock.calls.map(([url]) => url)).toContain(
      '/api/repos/alfa?includeGithub=true&refresh=true',
    )
  })
})

describe('drawer de detalhe', () => {
  it('exibe o diff e fecha com Escape', async () => {
    mockApi()
    await renderApp()

    click('alfa')
    const drawer = screen.getByRole('dialog', { name: 'Detalhes de alfa' })

    expect(await within(drawer).findByText('+novo')).toHaveAttribute('data-kind', 'add')
    expect(within(drawer).getByText('-velho')).toHaveAttribute('data-kind', 'del')
    expect(within(drawer).getByText(/Diff truncado/)).toBeInTheDocument()
    expect(within(drawer).getByRole('link', { name: 'app.apk' })).toBeInTheDocument()
    expect(within(drawer).getByText('1,5 MB')).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('não afirma que falta release quando o GitHub falhou', async () => {
    mockApi({
      'GET /api/github/repos': () =>
        json({
          alfa: { ...githubInfo, latestRelease: null, error: 'Sem conexão com o GitHub.' },
        }),
    })
    await renderApp()
    await screen.findByText('GitHub: Sem conexão com o GitHub.')

    click('alfa')

    const drawer = screen.getByRole('dialog')
    expect(within(drawer).getByText('Sem conexão com o GitHub.')).toBeInTheDocument()
    expect(within(drawer).queryByText('Nenhuma release publicada.')).not.toBeInTheDocument()
  })

  it('atualiza o status Git junto com o diff', async () => {
    mockApi({
      'GET /api/repos/beta': () =>
        json({ ...detail, ...repos[1], git: { ...repos[1].git, isDirty: true } }),
    })
    await renderApp()

    click('beta')

    const drawer = screen.getByRole('dialog')
    expect(await within(drawer).findByText('Alterado')).toBeInTheDocument()
  })

  it('executa as ações seguras e copia o caminho', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const fetchMock = mockApi({
      'POST /api/repos/alfa/fetch': () =>
        json({ success: false, message: 'sem acesso ao remoto', git: repos[0].git }),
      'POST /api/repos/alfa/open-explorer': () =>
        json({ success: true, message: 'Explorer aberto.' }),
      'POST /api/repos/alfa/open-terminal': () =>
        json({ success: true, message: 'Terminal aberto.' }),
    })
    await renderApp()
    click('alfa')

    click('Fetch')
    expect(await screen.findByText('O fetch falhou.')).toBeInTheDocument()
    expect(screen.getByText('sem acesso ao remoto')).toBeInTheDocument()
    click('Abrir pasta')
    expect(await screen.findByText('Explorer aberto.')).toBeInTheDocument()
    click('Abrir terminal')
    expect(await screen.findByText('Terminal aberto.')).toBeInTheDocument()
    click('Copiar caminho')
    expect(await screen.findByRole('button', { name: 'Copiado!' })).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('C:\\ws\\alfa')
    expect(fetchMock.mock.calls.map(([url]) => url)).toContain('/api/repos/alfa/fetch')
  })

  it('abre o documento de IA; Escape fecha só o modal', async () => {
    mockApi({
      'GET /api/repos/gama': () => json({ ...detail, ...repos[2], diff: '', statusShort: [] }),
      'GET /api/repos/gama/ai-docs/CLAUDE.md': () =>
        json({ ...repos[2].aiDocs[0], content: '# Instruções <script>', truncated: false }),
    })
    await renderApp()
    click('gama')

    click('Visualizar CLAUDE.md')
    expect(await screen.findByText('# Instruções <script>')).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'Escape' })

    expect(screen.queryByRole('dialog', { name: 'Documento CLAUDE.md' })).not.toBeInTheDocument()
    expect(screen.getByRole('dialog', { name: 'Detalhes de gama' })).toBeInTheDocument()
  })

  it('"Rodar no Ollama" abre a aba com o repositório selecionado', async () => {
    mockApi()
    await renderApp()
    click('beta')

    click('Rodar no Ollama')

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Ollama' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Repositório')).toHaveValue('beta')
  })
})
