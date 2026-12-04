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

async function apiPost<T>(path: string, body: unknown): Promise<ApiEnvelope<T>> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const data = await res.json()
      if (data?.detail) detail = String(data.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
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

export interface PaperItem {
  id: string
  title: string
  authors: string
  year: number | null
  venue: string
  model_name?: string
  status: string
  created_at?: string | null
}

export interface PaperInsights {
  model_name: string
  model_full_name: string
  research_problem: string
  core_method: string
  innovations: string[]
  model_architecture: string
  datasets: string[]
  metrics: string[]
  experimental_setup: string
  venue: string
  status: string
}

export type PaperDetail = PaperItem & { insights: PaperInsights | null }

export interface JournalImpact {
  name: string
  impact_factor: string | null
  letpub_url: string
}

export interface RagSource {
  id: string
  paper_id: string
  title: string
  section: string
  page: number
  year?: number
  venue?: string
  models?: string
  datasets?: string
  text: string
  score: number
}

export interface RagFilters {
  year_gte?: number
  year_lte?: number
  venue?: string
  models?: string[]
  datasets?: string[]
}

export function listPapers(): Promise<ApiEnvelope<{ items: PaperItem[] }>> {
  return apiGet<{ items: PaperItem[] }>('/papers')
}

export function getPaper(id: string): Promise<ApiEnvelope<PaperDetail>> {
  return apiGet<PaperDetail>(`/papers/${id}`)
}

export function journalImpact(name: string): Promise<ApiEnvelope<JournalImpact>> {
  return apiGet<JournalImpact>(`/journals/impact?name=${encodeURIComponent(name)}`)
}

export interface ArxivIngestResult {
  created: { arxiv_id: string; paper_id: string; title: string }[]
  skipped: { arxiv_id?: string; reason?: string }[]
}

export function ingestArxiv(input: string, maxResults = 5): Promise<ApiEnvelope<ArxivIngestResult>> {
  const text = input.trim()
  const isId = /^\d{4}\.\d{4,5}(v\d+)?$/.test(text)
  return apiPost<ArxivIngestResult>(
    '/papers/arxiv',
    isId ? { arxiv_id: text } : { query: text, max_results: maxResults },
  )
}

export async function uploadPaper(file: File): Promise<ApiEnvelope<{ id: string; status: string }>> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`${BASE_URL}/papers/upload`, { method: 'POST', body: form })
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const data = await res.json()
      if (data?.detail) detail = String(data.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return (await res.json()) as ApiEnvelope<{ id: string; status: string }>
}

export function deletePaper(id: string): Promise<Response> {
  return fetch(`${BASE_URL}/papers/${id}`, { method: 'DELETE' })
}

export function ragSearch(
  query: string,
  topK = 5,
  filters?: RagFilters,
): Promise<ApiEnvelope<{ sources: RagSource[] }>> {
  return apiPost<{ sources: RagSource[] }>('/rag/search', { query, top_k: topK, filters })
}

export function ragQuery(
  query: string,
  topK = 5,
  filters?: RagFilters,
): Promise<ApiEnvelope<{ answer: string; sources: RagSource[] }>> {
  return apiPost<{ answer: string; sources: RagSource[] }>('/rag/query', {
    query,
    top_k: topK,
    stream: false,
    filters,
  })
}

export interface RagStreamEvent {
  sources?: RagSource[]
  delta?: string
  done?: boolean
  error?: string
}

/** Stream a RAG answer via SSE: emits sources first, then text deltas, then done. */
export async function streamRagQuery(
  query: string,
  topK: number,
  filters: RagFilters | undefined,
  onEvent: (event: RagStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${BASE_URL}/rag/query`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ query, top_k: topK, stream: true, filters }),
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
        onEvent(JSON.parse(data) as RagStreamEvent)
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
