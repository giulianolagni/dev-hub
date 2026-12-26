import { Download } from 'lucide-react'

import type { ReleaseAsset } from '../../api/types'
import { Link } from '../../components/ui'
import { formatBytes } from '../../lib/format'

export function ReleaseAssets({ assets }: { assets: ReleaseAsset[] }) {
  if (assets.length === 0) return <p className="text-xs text-zinc-500">Sem arquivos anexados.</p>
  return (
    <ul className="space-y-1 text-xs">
      {assets.map((asset) => (
        <li key={asset.name} className="flex items-center justify-between gap-2">
          <span className="flex min-w-0 items-center gap-1.5 break-all">
            <Download aria-hidden="true" className="size-3 shrink-0 text-zinc-500" />
            <Link href={asset.downloadUrl}>{asset.name}</Link>
          </span>
          <span className="shrink-0 text-zinc-500">{formatBytes(asset.size)}</span>
        </li>
      ))}
    </ul>
  )
}
