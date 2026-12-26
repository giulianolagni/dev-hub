import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from './App'
import { json, mockApi } from './test/mockApi'

const openTab = (name: string) => fireEvent.click(screen.getByRole('tab', { name }))

describe('App', () => {
  it('mostra o título, o resumo e navega entre as 5 abas', async () => {
    mockApi()
    render(<App />)

    expect(screen.getByRole('heading', { level: 1, name: 'Dev Hub' })).toBeInTheDocument()
    expect(await screen.findByText('gh: @eu')).toBeInTheDocument()
    expect(await screen.findByText('Ollama: Online · 2 modelo(s)')).toBeInTheDocument()
    expect(screen.getByText('Repositórios: 3')).toBeInTheDocument()
    expect(screen.getByText('Alterados: 1')).toBeInTheDocument()
    expect(screen.getByText('Sync pendente: 1')).toBeInTheDocument()

    openTab('Só-Remotos')
    expect(await screen.findByRole('article', { name: 'alfa-releases' })).toBeInTheDocument()
    openTab('Telemetria')
    expect(await screen.findByText('Custo total (USD)')).toBeInTheDocument()
    openTab('Ollama')
    expect(screen.getByLabelText('Modelo local')).toBeInTheDocument()
    openTab('Configurações')
    expect(await screen.findByRole('button', { name: 'Salvar configurações' })).toBeInTheDocument()
  })

  it('não bloqueia a lista local quando gh e Ollama não respondem', async () => {
    const never = () => new Promise<Response>(() => {})
    mockApi({
      'GET /api/github/repos': never,
      'GET /api/github/status': never,
      'GET /api/ollama/status': never,
    })
    render(<App />)

    expect(await screen.findByRole('article', { name: 'alfa' })).toBeInTheDocument()
    expect(screen.getByText('gh: Verificando…')).toBeInTheDocument()
  })

  it('mostra gh Offline e erro de backend em português', async () => {
    mockApi({
      'GET /api/repos': () => new Response('', { status: 500 }),
      'GET /api/github/status': () =>
        json({
          available: true,
          authenticated: false,
          username: null,
          error: 'Sem conexão com o GitHub.',
        }),
    })
    render(<App />)

    expect(await screen.findByText('gh: Offline')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('HTTP 500')
  })

  it('"Atualizar tudo" força refresh', async () => {
    const fetchMock = mockApi()
    render(<App />)
    await screen.findByText('gh: @eu')
    const button = screen.getByRole('button', { name: 'Atualizar tudo' })
    await expect.poll(() => button.hasAttribute('disabled')).toBe(false)

    fireEvent.click(button)

    const urls = fetchMock.mock.calls.map(([url]) => url)
    for (const path of ['repos', 'github/repos', 'github/status', 'remote-repos']) {
      expect(urls).toContain(`/api/${path}?refresh=true`)
    }
    await within(document.body).findByText('gh: @eu')
  })
})
