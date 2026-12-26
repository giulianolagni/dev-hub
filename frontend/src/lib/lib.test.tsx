import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Markdown } from '../components/Markdown'
import { parseDiff } from './diff'
import { formatBytes, formatRelative, formatUsd } from './format'
import { SseParser } from './sse'

const plain = (text: string) => text.replace(/\s/g, ' ')

describe('formatação', () => {
  const now = new Date('2026-06-10T12:00:00Z')

  it.each([
    ['2026-06-10T11:59:30Z', 'agora'],
    ['2026-06-10T11:55:00Z', 'há 5 min'],
    ['2026-06-10T10:00:00Z', 'há 2h'],
    ['2026-06-09T12:00:00Z', 'há 1 dia'],
    ['2026-06-07T12:00:00Z', 'há 3 dias'],
    ['2026-04-01T12:00:00Z', 'há 2 meses'],
    ['2024-06-01T12:00:00Z', 'há 2 anos'],
    [null, 'sem data'],
  ])('data relativa de %s é "%s"', (iso, expected) => {
    expect(formatRelative(iso, now)).toBe(expected)
  })

  it('formata bytes e dólares em PT-BR', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(1_572_864)).toBe('1,5 MB')
    expect(plain(formatUsd(1234.5))).toBe('US$ 1.234,50')
    expect(plain(formatUsd(0.7534))).toBe('US$ 0,7534')
    expect(formatUsd(null)).toBe('—')
  })
})

describe('SseParser', () => {
  it('junta eventos cortados e ignora blocos inválidos', () => {
    const parser = new SseParser()

    expect(parser.push('data: {"type":"chu')).toEqual([])
    expect(parser.push('nk","content":"olá"}\n')).toEqual([])
    expect(parser.push('\ndata: lixo\n\ndata: {"type":"done"}\r\n\r\n')).toEqual([
      { type: 'chunk', content: 'olá' },
      { type: 'done' },
    ])
  })
})

describe('parseDiff', () => {
  it('não confunde cabeçalhos com linhas alteradas', () => {
    const kinds = parseDiff(
      '### Preparadas\ndiff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n---y\n+++z\n',
    ).map((line) => line.kind)

    expect(kinds).toEqual(['section', 'file', 'meta', 'meta', 'hunk', 'del', 'add'])
  })
})

describe('Markdown', () => {
  it('trata HTML como texto e nunca cria elementos a partir dele', () => {
    const source =
      '# <script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n```\n<script>x</script>\n```'
    const { container } = render(<Markdown source={source} />)

    expect(container.querySelector('script, img')).toBeNull()
    expect(container.textContent).toContain('<script>alert(1)</script>')
    expect(container.textContent).toContain('<img src=x onerror=alert(1)>')
  })

  it('só cria links para http(s)', () => {
    const { container } = render(
      <Markdown source="[ok](https://exemplo.dev) [não](javascript:alert(1))" />,
    )

    const links = container.querySelectorAll('a')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('href', 'https://exemplo.dev')
  })

  it('mantém a estrutura dentro de citações', () => {
    const { container } = render(<Markdown source={'> título\n>\n> - um\n> - dois'} />)

    expect(container.querySelectorAll('blockquote li')).toHaveLength(2)
  })

  it('aninha sublistas de outro tipo sem quebrar a numeração', () => {
    const { container } = render(<Markdown source={'1. A\n   - sub\n2. B'} />)

    const outer = container.querySelectorAll('ol > li')
    expect(container.querySelectorAll('ol')).toHaveLength(1)
    expect(outer).toHaveLength(2)
    expect(outer[0].querySelector('ul > li')).toHaveTextContent('sub')
  })

  it('renderiza títulos, listas, ênfases e código', () => {
    const source = '## Título\n\n- **negrito** e *itálico*\n- `__init__` e snake_case_aqui\n\n1. um'
    const { container } = render(<Markdown source={source} />)

    expect(container.querySelector('h4')).toHaveTextContent('Título')
    expect(container.querySelectorAll('ul li')).toHaveLength(2)
    expect(container.querySelectorAll('ol li')).toHaveLength(1)
    expect(container.querySelector('strong')).toHaveTextContent('negrito')
    expect(container.querySelectorAll('em')).toHaveLength(1)
    expect(container.querySelector('code')).toHaveTextContent('__init__')
  })
})
