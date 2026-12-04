const BASE_URL: string = import.meta.env.VITE_API_BASE ?? '/api'

export interface ApiEnvelope<T> {
  code: number
  message: string
  data: T
}

export async function apiGet<T>(path: string): Promise<ApiEnvelope<T>> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { Accept: 'application/json' },
  })
  if (!res.ok) {
    throw new Error(`API ${path} failed with ${res.status}`)
  }
  return (await res.json()) as ApiEnvelope<T>
}

export interface HealthData {
  status: string
  service: string
  version: string
  time: string
}

export function checkHealth(): Promise<ApiEnvelope<HealthData>> {
  return apiGet<HealthData>('/health')
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatStreamEvent {
  session_id?: string
  delta?: string
  done?: boolean
  error?: string
}

/**
 * Stream a chat completion from the backend via SSE.
 * Calls onEvent for every parsed `data:` frame (session_id / delta / done / error).
 */
export async function streamChat(
  messages: ChatMessage[],
  sessionId: string | null,
  onEvent: (event: ChatStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${BASE_URL}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ messages, stream: true, session_id: sessionId ?? undefined }),
    signal,
  })

  if (!res.ok || !res.body) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      if (body?.detail) detail = String(body.detail)
    } catch {
      /* ignore non-JSON error body */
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
        onEvent(JSON.parse(data) as ChatStreamEvent)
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
