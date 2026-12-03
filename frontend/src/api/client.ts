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
