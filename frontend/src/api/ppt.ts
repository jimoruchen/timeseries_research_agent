const BASE_URL: string = import.meta.env.VITE_API_BASE ?? '/api'

interface Envelope<T> {
  code: number
  message: string
  data: T
}

export interface PptSlide {
  title: string
  bullets: string[]
  notes?: string
}

export interface PptAsset {
  caption: string
  page: number
  paper: string
  kind: string
}

export interface PptResult {
  filename: string
  download_url: string
  slides: PptSlide[]
  assets: PptAsset[]
  count: number
  text_slides: number
  figure_slides: number
}

export async function generatePpt(paperIds: string[], slides = 12): Promise<PptResult> {
  const res = await fetch(`${BASE_URL}/ppt/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ paper_ids: paperIds, slides }),
  })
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
  const envelope = (await res.json()) as Envelope<PptResult>
  return envelope.data
}
