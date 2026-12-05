const BASE_URL: string = import.meta.env.VITE_API_BASE ?? '/api'

interface Envelope<T> {
  code: number
  message: string
  data: T
}

export interface DatasetSchema {
  columns: string[]
  dtypes: Record<string, string>
  shape: { rows: number; cols: number }
  time_col: string | null
  target_cols: string[]
  nodes: number
  features: number
  interval_seconds: number | null
  regular: boolean
  missing_rate: number
  ndim?: number
  array_shape?: number[]
  time_steps?: number
  layout?: string
}

export interface DatasetItem {
  id: string
  name: string
  filename: string
  format: string
  size_bytes: number
  status: string
  error: string
  time_col: string | null
  target_cols: string[]
  schema: DatasetSchema
  created_at: string | null
}

export interface DatasetAnalysisRow {
  kind: string
  status: string
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  result: any
  error: string
  created_at: string | null
}

export interface DatasetDetail extends DatasetItem {
  analyses: Record<string, DatasetAnalysisRow>
}

export interface PreviewData {
  columns: string[]
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  rows: Record<string, any>[]
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AnalysisPayload = { ok: boolean; data?: any; error?: string }

export interface PreprocessResult {
  id: string
  status: string
  error: string
  applied: Record<string, unknown>[] | null
  before_stats: { missing_rate: number; by_column: Record<string, number | null> } | null
  after_stats: { missing_rate: number; by_column: Record<string, number | null> } | null
  download_url: string | null
}

async function parse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      if (body?.detail) detail = String(body.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  const envelope = (await res.json()) as Envelope<T>
  return envelope.data
}

export async function listDatasets(): Promise<DatasetItem[]> {
  const data = await parse<{ items: DatasetItem[] }>(
    await fetch(`${BASE_URL}/datasets`, { headers: { Accept: 'application/json' } }),
  )
  return data.items
}

export async function getDataset(id: string): Promise<DatasetDetail> {
  return parse<DatasetDetail>(
    await fetch(`${BASE_URL}/datasets/${id}`, { headers: { Accept: 'application/json' } }),
  )
}

export async function previewDataset(id: string, rows = 20): Promise<PreviewData> {
  return parse<PreviewData>(
    await fetch(`${BASE_URL}/datasets/${id}/preview?rows=${rows}`, {
      headers: { Accept: 'application/json' },
    }),
  )
}

export async function uploadDataset(file: File): Promise<DatasetItem> {
  const form = new FormData()
  form.append('file', file)
  return parse<DatasetItem>(await fetch(`${BASE_URL}/datasets/upload`, { method: 'POST', body: form }))
}

export async function analyzeDataset(
  id: string,
  kinds?: string[],
): Promise<Record<string, AnalysisPayload>> {
  const data = await parse<{ analyses: Record<string, AnalysisPayload> }>(
    await fetch(`${BASE_URL}/datasets/${id}/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kinds }),
    }),
  )
  return data.analyses
}

export async function preprocessDataset(
  id: string,
  steps: Record<string, unknown>[],
  trainRatio = 0.8,
): Promise<PreprocessResult> {
  return parse<PreprocessResult>(
    await fetch(`${BASE_URL}/datasets/${id}/preprocess`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ steps, train_ratio: trainRatio }),
    }),
  )
}

export async function deleteDataset(id: string): Promise<void> {
  await fetch(`${BASE_URL}/datasets/${id}`, { method: 'DELETE' })
}
