import { useCallback, useRef, useState } from 'react'

import { errorMessage } from '../api/client'

export interface Resource<T> {
  data: T | null
  error: string | null
  loading: boolean
  load: (request: () => Promise<T>) => Promise<void>
  update: (change: (data: T) => T) => void
}

/** Estado de uma consulta; respostas antigas são descartadas e os dados anteriores mantidos. */
export function useResource<T>(): Resource<T> {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({
    data: null,
    error: null,
    loading: true,
  })
  const latest = useRef(0)

  const load = useCallback(async (request: () => Promise<T>) => {
    const id = ++latest.current
    setState((current) => ({ ...current, error: null, loading: true }))
    try {
      const data = await request()
      if (id === latest.current) setState({ data, error: null, loading: false })
    } catch (error) {
      if (id === latest.current) {
        setState((current) => ({ ...current, error: errorMessage(error), loading: false }))
      }
    }
  }, [])

  const update = useCallback((change: (data: T) => T) => {
    setState((current) =>
      current.data === null ? current : { ...current, data: change(current.data) },
    )
  }, [])

  return { ...state, load, update }
}
