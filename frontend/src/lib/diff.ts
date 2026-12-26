export type DiffLineKind = 'section' | 'file' | 'meta' | 'hunk' | 'add' | 'del' | 'context'

export interface DiffLine {
  kind: DiffLineKind
  text: string
}

export function parseDiff(diff: string): DiffLine[] {
  // Dentro de um hunk, "+++x" é uma linha adicionada, não um cabeçalho.
  let inHunk = false
  return diff
    .replace(/\n$/, '')
    .split('\n')
    .map((text): DiffLine => {
      if (text.startsWith('### ')) {
        inHunk = false
        return { kind: 'section', text: text.slice(4) }
      }
      if (text.startsWith('diff --')) {
        inHunk = false
        return { kind: 'file', text }
      }
      if (text.startsWith('@@')) {
        inHunk = true
        return { kind: 'hunk', text }
      }
      if (!inHunk) return { kind: 'meta', text }
      if (text.startsWith('+')) return { kind: 'add', text }
      if (text.startsWith('-')) return { kind: 'del', text }
      return { kind: 'context', text }
    })
}
