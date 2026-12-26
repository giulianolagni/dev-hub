const MINUTE = 60
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR
const MONTH = 30 * DAY
const YEAR = 365 * DAY

/** Data relativa em PT-BR: "há 2h", "há 3 dias". */
export function formatRelative(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return 'sem data'
  const time = Date.parse(iso)
  if (Number.isNaN(time)) return 'sem data'
  const seconds = Math.max(0, Math.floor((now.getTime() - time) / 1000))
  const plural = (value: number, one: string, many: string) =>
    `há ${value} ${value === 1 ? one : many}`

  if (seconds < MINUTE) return 'agora'
  if (seconds < HOUR) return `há ${Math.floor(seconds / MINUTE)} min`
  if (seconds < DAY) return `há ${Math.floor(seconds / HOUR)}h`
  if (seconds < MONTH) return plural(Math.floor(seconds / DAY), 'dia', 'dias')
  if (seconds < YEAR) return plural(Math.floor(seconds / MONTH), 'mês', 'meses')
  return plural(Math.floor(seconds / YEAR), 'ano', 'anos')
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return 'sem data'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? 'sem data' : date.toLocaleString('pt-BR')
}

export function formatBytes(bytes: number): string {
  const units = ['B', 'KB', 'MB', 'GB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} ${units[unit]}`
}

const usd = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
})

export function formatUsd(value: number | null | undefined): string {
  return value == null ? '—' : usd.format(value)
}

export function formatNumber(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString('pt-BR')
}

/** Minúsculas e sem acentos, para buscas. */
export function fold(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
}

export function visibilityLabel(
  visibility: string | null,
  isPrivate: boolean | null,
): string | null {
  if (visibility === 'INTERNAL') return 'Interno'
  if (isPrivate === null) return null
  return isPrivate ? 'Privado' : 'Público'
}
