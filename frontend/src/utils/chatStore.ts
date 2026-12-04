import type { ChatMessage } from '@/api/client'

export interface ChatSession {
  id: string
  title: string
  messages: ChatMessage[]
  sessionId: string | null
  createdAt: number
  updatedAt: number
}

const KEY = 'tsr_chat_sessions_v1'
const LEGACY_KEY = 'tsr_chat_history_v1'

function uid(): string {
  try {
    return crypto.randomUUID()
  } catch {
    return `s_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
  }
}

export function deriveTitle(messages: ChatMessage[]): string {
  const first = messages.find((m) => m.role === 'user' && m.content.trim())
  if (!first) return '新对话'
  const text = first.content.trim().replace(/\s+/g, ' ')
  return text.length > 22 ? `${text.slice(0, 22)}…` : text
}

function migrateLegacy(): ChatSession[] {
  try {
    const raw = localStorage.getItem(LEGACY_KEY)
    if (!raw) return []
    const data = JSON.parse(raw) as { messages?: ChatMessage[]; sessionId?: string | null }
    if (!Array.isArray(data.messages) || !data.messages.length) return []
    const now = Date.now()
    const session: ChatSession = {
      id: uid(),
      title: deriveTitle(data.messages),
      messages: data.messages,
      sessionId: data.sessionId ?? null,
      createdAt: now,
      updatedAt: now,
    }
    localStorage.setItem(KEY, JSON.stringify([session]))
    localStorage.removeItem(LEGACY_KEY)
    return [session]
  } catch {
    return []
  }
}

export function loadSessions(): ChatSession[] {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return migrateLegacy()
    const arr = JSON.parse(raw) as ChatSession[]
    if (!Array.isArray(arr)) return []
    return arr.filter((s) => s && typeof s.id === 'string' && Array.isArray(s.messages))
  } catch {
    return []
  }
}

export function saveSessions(list: ChatSession[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list.slice(0, 50)))
  } catch {
    /* ignore quota errors */
  }
}

export function getSession(id: string): ChatSession | undefined {
  return loadSessions().find((s) => s.id === id)
}

export function upsertSession(session: ChatSession) {
  const list = loadSessions()
  const idx = list.findIndex((s) => s.id === session.id)
  if (idx >= 0) list[idx] = session
  else list.unshift(session)
  saveSessions(list)
}

export function deleteSession(id: string) {
  saveSessions(loadSessions().filter((s) => s.id !== id))
}

export function newSession(): ChatSession {
  const now = Date.now()
  return { id: uid(), title: '新对话', messages: [], sessionId: null, createdAt: now, updatedAt: now }
}
