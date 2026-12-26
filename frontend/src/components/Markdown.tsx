// Renderizador Markdown mínimo: gera apenas elementos React, sem HTML bruto.
import type { ReactNode } from 'react'

const INLINE =
  /(`[^`\n]+`)|(\*\*(?=\S)[^\n]+?\*\*|(?<!\w)__(?=\S)[^_\n]+__(?!\w))|(\*(?=[^\s*])[^*\n]+\*|(?<!\w)_(?=[^\s_])[^_\n]+_(?!\w))|\[([^\]\n]+)\]\(([^)\s]+)\)/g

function inline(text: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(INLINE)) {
    const [whole, code, bold, italic, label, href] = match
    if (match.index > last) nodes.push(text.slice(last, match.index))
    const key = match.index
    if (code) {
      nodes.push(
        <code key={key} className="rounded bg-zinc-800 px-1 py-0.5 font-mono text-[0.9em]">
          {code.slice(1, -1)}
        </code>,
      )
    } else if (bold) {
      nodes.push(<strong key={key}>{inline(bold.slice(2, -2))}</strong>)
    } else if (italic) {
      nodes.push(<em key={key}>{inline(italic.slice(1, -1))}</em>)
    } else if (/^https?:\/\//i.test(href)) {
      nodes.push(
        <a
          key={key}
          href={href}
          target="_blank"
          rel="noreferrer noopener"
          className="text-sky-400 underline"
        >
          {label}
        </a>,
      )
    } else {
      nodes.push(whole)
    }
    last = match.index + whole.length
  }
  if (last < text.length) nodes.push(text.slice(last))
  return nodes
}

const FENCE = /^\s*(```|~~~)/
const HEADING = /^(#{1,6})\s+(.*)$/
const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/
const QUOTE = /^\s*>\s?/
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/

interface ListItem {
  indent: number
  ordered: boolean
  start?: number
  text: string
}

/** Agrupa itens do mesmo tipo; os mais recuados viram uma sublista do item anterior. */
function lists(items: ListItem[]): ReactNode[] {
  const output: ReactNode[] = []
  let index = 0
  while (index < items.length) {
    const { ordered, start } = items[index]
    const key = index
    const entries: ReactNode[] = []
    while (index < items.length && items[index].ordered === ordered) {
      const item = items[index++]
      const children: ListItem[] = []
      while (index < items.length && items[index].indent > item.indent) {
        children.push(items[index++])
      }
      entries.push(
        <li key={entries.length}>
          {inline(item.text)}
          {lists(children)}
        </li>,
      )
    }
    const List = ordered ? 'ol' : 'ul'
    output.push(
      <List key={key} start={start} className={`pl-5 ${ordered ? 'list-decimal' : 'list-disc'}`}>
        {entries}
      </List>,
    )
  }
  return output
}

const startsBlock = (line: string) =>
  [FENCE, HEADING, ITEM, QUOTE, RULE].some((pattern) => pattern.test(line))

function blocks(source: string): ReactNode[] {
  const lines = source.replace(/\r\n/g, '\n').split('\n')
  const output: ReactNode[] = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index]
    const key = index
    const fence = FENCE.exec(line)
    const heading = HEADING.exec(line)

    if (!line.trim()) {
      index += 1
    } else if (fence) {
      const code: string[] = []
      index += 1
      while (index < lines.length && !lines[index].trim().startsWith(fence[1])) {
        code.push(lines[index++])
      }
      index += 1
      output.push(
        <pre
          key={key}
          className="overflow-x-auto rounded-md border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs"
        >
          <code>{code.join('\n')}</code>
        </pre>,
      )
    } else if (heading) {
      const level = heading[1].length
      const Tag = `h${Math.min(level + 2, 6)}` as 'h3' | 'h4' | 'h5' | 'h6'
      const size = level === 1 ? 'text-lg' : level === 2 ? 'text-base' : 'text-sm'
      output.push(
        <Tag key={key} className={`font-semibold text-zinc-50 ${size}`}>
          {inline(heading[2])}
        </Tag>,
      )
      index += 1
    } else if (RULE.test(line)) {
      output.push(<hr key={key} className="border-zinc-800" />)
      index += 1
    } else if (ITEM.test(line)) {
      const items: ListItem[] = []
      while (index < lines.length) {
        const item = ITEM.exec(lines[index])
        if (item) {
          const ordered = /^\d/.test(item[2])
          items.push({
            indent: item[1].length,
            ordered,
            start: ordered ? Number.parseInt(item[2], 10) : undefined,
            text: item[3],
          })
        } else if (items.length && /^\s+\S/.test(lines[index]) && !FENCE.test(lines[index])) {
          items[items.length - 1].text += ` ${lines[index].trim()}`
        } else {
          break
        }
        index += 1
      }
      output.push(<div key={key}>{lists(items)}</div>)
    } else if (QUOTE.test(line)) {
      const quoted: string[] = []
      while (index < lines.length && QUOTE.test(lines[index])) {
        quoted.push(lines[index++].replace(QUOTE, ''))
      }
      output.push(
        <blockquote key={key} className="space-y-2 border-l-2 border-zinc-700 pl-3 text-zinc-400">
          {blocks(quoted.join('\n'))}
        </blockquote>,
      )
    } else {
      const paragraph = [line]
      index += 1
      while (index < lines.length && lines[index].trim() && !startsBlock(lines[index])) {
        paragraph.push(lines[index++])
      }
      output.push(
        <p key={key} className="whitespace-pre-line">
          {inline(paragraph.join('\n'))}
        </p>,
      )
    }
  }
  return output
}

export function Markdown({ source }: { source: string }) {
  return <div className="space-y-3 text-sm leading-relaxed break-words">{blocks(source)}</div>
}
