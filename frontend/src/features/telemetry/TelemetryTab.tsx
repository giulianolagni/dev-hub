import { useState } from 'react'

import type { TelemetrySummary } from '../../api/types'
import { Empty, Loading, Notice, card, input } from '../../components/ui'
import { fold, formatNumber, formatUsd } from '../../lib/format'
import type { Resource } from '../../lib/useResource'

interface Bar {
  label: string
  value: number
  detail: string
}

/** Barras horizontais de uma única série: um só matiz, com rótulos diretos. */
function BarChart({ title, bars }: { title: string; bars: Bar[] }) {
  const max = Math.max(0, ...bars.map((bar) => bar.value))
  return (
    <figure aria-label={title} className={`${card} min-w-0 p-4`}>
      <figcaption className="mb-3 text-sm font-semibold">{title}</figcaption>
      <ul className="space-y-3">
        {bars.map((bar) => (
          <li key={bar.label} title={`${bar.label}: ${formatUsd(bar.value)} · ${bar.detail}`}>
            <div className="flex flex-wrap justify-between gap-x-3 text-xs">
              <span className="font-medium break-all text-zinc-200">{bar.label}</span>
              <span className="text-zinc-400 tabular-nums">
                {formatUsd(bar.value)} · {bar.detail}
              </span>
            </div>
            <div className="mt-1 h-2 border-l border-zinc-600">
              <div
                className="h-full rounded-r bg-[#3987e5] hover:brightness-125"
                style={{ width: `${max > 0 ? (bar.value / max) * 100 : 0}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
    </figure>
  )
}

const percent = (value: number, total: number) =>
  `${(total > 0 ? (value / total) * 100 : 0).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`

const COLUMNS = [
  'Projeto',
  'Arquivo',
  'Fase',
  'Modelo / Effort',
  'Turnos',
  'Tokens',
  'Custo',
  'Tempo',
  'Commit',
]

export function TelemetryTab({ telemetry }: { telemetry: Resource<TelemetrySummary> }) {
  const [project, setProject] = useState('')
  const [search, setSearch] = useState('')
  const data = telemetry.data

  if (!data) {
    return telemetry.error ? (
      <Notice>{telemetry.error}</Notice>
    ) : (
      <Loading label="Lendo a telemetria…" />
    )
  }

  const term = fold(search.trim())
  const entries = data.entries.filter(
    (entry) =>
      (!project || entry.repo === project) &&
      (!term ||
        fold(
          [entry.repo, entry.file, entry.phase, entry.model, entry.effort, entry.commit]
            .filter(Boolean)
            .join('\n'),
        ).includes(term)),
  )
  const cards = [
    ['Custo total (USD)', formatUsd(data.totalCostUsd)],
    ['Total de turnos', formatNumber(data.totalTurns)],
    ['Fases registradas', formatNumber(data.totalEntries)],
    ['Projetos analisados', formatNumber(data.reposWithTelemetry)],
  ]

  return (
    <div className="space-y-3">
      {telemetry.error && <Notice>{telemetry.error}</Notice>}
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map(([label, value]) => (
          <div key={label} className={`${card} p-4`}>
            <dt className="text-xs text-zinc-400">{label}</dt>
            <dd className="mt-1 text-2xl font-semibold">{value}</dd>
          </div>
        ))}
      </dl>

      {data.entries.length === 0 ? (
        <Empty>Nenhum arquivo TELEMETRIA*.md com dados foi encontrado no workspace.</Empty>
      ) : (
        <>
          <div className="grid items-start gap-3 lg:grid-cols-2">
            <BarChart
              title="Custo por projeto"
              bars={data.byProject.map((item) => ({
                label: item.repo,
                value: item.costUsd,
                detail: `${formatNumber(item.turns)} turnos · ${item.entries} fase(s)`,
              }))}
            />
            <BarChart
              title="Distribuição por modelo"
              bars={data.byModel.map((item) => ({
                label: item.model,
                value: item.costUsd,
                detail: `${percent(item.costUsd, data.totalCostUsd)} do custo · ${formatNumber(item.turns)} turnos`,
              }))}
            />
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Filtrar por projeto"
              value={project}
              onChange={(event) => setProject(event.target.value)}
              className={`${input} sm:w-56`}
            >
              <option value="">Todos os projetos</option>
              {data.byProject.map((item) => (
                <option key={item.repo} value={item.repo}>
                  {item.repo}
                </option>
              ))}
            </select>
            <input
              type="search"
              aria-label="Buscar fases"
              placeholder="Buscar fase, modelo, commit…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className={`${input} sm:w-72`}
            />
          </div>
          <div className={`${card} overflow-x-auto`}>
            <table className="w-full min-w-[64rem] text-left text-xs">
              <thead className="text-zinc-400">
                <tr>
                  {COLUMNS.map((column) => (
                    <th key={column} className="p-2 font-medium">
                      {column}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {entries.map((entry, index) => (
                  <tr key={index} className="border-t border-zinc-800 align-top">
                    <td className="p-2">{entry.repo}</td>
                    <td className="p-2 text-zinc-500">{entry.file}</td>
                    <td className="p-2">{entry.phase ?? '—'}</td>
                    <td className="p-2">
                      {[entry.model, entry.effort].filter(Boolean).join(' / ') || '—'}
                    </td>
                    <td className="p-2">{formatNumber(entry.turns)}</td>
                    <td className="p-2">{entry.tokensRaw ?? '—'}</td>
                    <td className="p-2">{formatUsd(entry.costUsd)}</td>
                    <td className="p-2">{entry.durationRaw ?? '—'}</td>
                    <td className="p-2 font-mono">{entry.commit ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {entries.length === 0 && (
              <p className="p-4 text-center text-sm text-zinc-400">
                Nenhuma fase corresponde ao filtro.
              </p>
            )}
          </div>
        </>
      )}
    </div>
  )
}
