import { LayoutDashboard } from 'lucide-react'

export default function App() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-zinc-950 px-6 text-center text-zinc-100">
      <LayoutDashboard aria-hidden="true" className="size-12 text-emerald-400" />
      <h1 className="text-4xl font-semibold tracking-tight">Dev Hub</h1>
      <p className="max-w-md text-zinc-400">
        Painel central de repositórios, releases e Ollama.
      </p>
    </main>
  )
}
