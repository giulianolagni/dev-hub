import { Check, Copy, ExternalLink, LoaderCircle, TriangleAlert } from 'lucide-react'
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useState } from 'react'

export const card = 'rounded-lg border border-zinc-800 bg-zinc-900/80'
export const input =
  'w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none'

const tones = {
  neutral: 'border-zinc-700 bg-zinc-800/60 text-zinc-300',
  green: 'border-emerald-800 bg-emerald-950/60 text-emerald-300',
  amber: 'border-amber-800 bg-amber-950/60 text-amber-300',
  red: 'border-red-800 bg-red-950/60 text-red-300',
  blue: 'border-sky-800 bg-sky-950/60 text-sky-300',
}

export type Tone = keyof typeof tones

export function Badge({
  tone = 'neutral',
  title,
  children,
}: {
  tone?: Tone
  title?: string
  children: ReactNode
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-xs whitespace-nowrap ${tones[tone]}`}
    >
      {children}
    </span>
  )
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'default' | 'primary' | 'ghost'
  busy?: boolean
}

export function Button({
  variant = 'default',
  busy = false,
  className = '',
  disabled,
  children,
  ...props
}: ButtonProps) {
  const styles = {
    default: 'border-zinc-700 bg-zinc-800 hover:bg-zinc-700',
    primary: 'border-emerald-600 bg-emerald-700 text-white hover:bg-emerald-600',
    ghost: 'border-transparent hover:bg-zinc-800',
  }
  return (
    <button
      type="button"
      {...props}
      disabled={disabled || busy}
      className={`inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-md border px-2.5 py-1.5 text-sm focus-visible:outline-2 focus-visible:outline-emerald-400 disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${className}`}
    >
      {busy && <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />}
      {children}
    </button>
  )
}

export function Link({ href, children }: { href: string; children: ReactNode }) {
  // Só abrimos endereços web; qualquer outro esquema vira texto.
  if (!/^https?:\/\//i.test(href)) return <span>{children}</span>
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      className="inline-flex items-center gap-1 text-sky-400 hover:underline"
    >
      {children}
      <ExternalLink aria-hidden="true" className="size-3 shrink-0" />
    </a>
  )
}

export function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-4 text-sm text-zinc-400">
      <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
      {label}
    </p>
  )
}

export function Notice({
  tone = 'red',
  children,
}: {
  tone?: 'red' | 'amber' | 'green' | 'neutral'
  children: ReactNode
}) {
  return (
    <div
      role={tone === 'red' ? 'alert' : 'status'}
      className={`flex items-start gap-2 rounded-md border px-3 py-2 text-sm ${tones[tone]}`}
    >
      {(tone === 'red' || tone === 'amber') && (
        <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      )}
      <div className="min-w-0 break-words">{children}</div>
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg border border-dashed border-zinc-800 p-6 text-center text-sm text-zinc-400">
      {children}
    </p>
  )
}

export function CopyButton({ text, label = 'Copiar' }: { text: string; label?: string }) {
  const [state, setState] = useState<'idle' | 'ok' | 'fail'>('idle')

  useEffect(() => {
    if (state === 'idle') return
    const timer = setTimeout(() => setState('idle'), 2000)
    return () => clearTimeout(timer)
  }, [state])

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setState('ok')
    } catch {
      setState('fail')
    }
  }

  const Icon = state === 'ok' ? Check : Copy
  return (
    <Button onClick={() => void copy()}>
      <Icon aria-hidden="true" className="size-4" />
      {state === 'ok' ? 'Copiado!' : state === 'fail' ? 'Falha ao copiar' : label}
    </Button>
  )
}
