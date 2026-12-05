import type { RagFilters, RagSource } from '@/api/client'

const BASE_URL: string = import.meta.env.VITE_API_BASE ?? '/api'

export type LiteratureKind = 'review' | 'proposal'
export type LiteratureSource = 'local' | 'online' | 'both'

export interface LiteratureStreamEvent {
  sources?: RagSource[]
  delta?: string
  done?: boolean
  error?: string
  warning?: string
}

export async function streamLiterature(
  topic: string,
  kind: LiteratureKind,
  source: LiteratureSource,
  topK: number,
  filters: RagFilters | undefined,
  onEvent: (event: LiteratureStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${BASE_URL}/literature/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ topic, kind, source, top_k: topK, stream: true, filters }),
    signal,
  })

  if (!res.ok || !res.body) {
    let detail = `HTTP ${res.status}`
    try {
      const data = await res.json()
      if (data?.detail) detail = String(data.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const dispatch = (frame: string) => {
    for (const line of frame.split('\n')) {
      const trimmed = line.trim()
      if (!trimmed.startsWith('data:')) continue
      const data = trimmed.slice(5).trim()
      if (!data || data === '[DONE]') continue
      try {
        onEvent(JSON.parse(data) as LiteratureStreamEvent)
      } catch {
        /* ignore malformed frame */
      }
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx: number
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      dispatch(frame)
    }
  }

  if (buffer.trim()) dispatch(buffer)
}
