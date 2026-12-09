import type { ConversationMessage } from './types'

const sessionPrefix = 'xingjian:assistant-session:'
const deletedPrefix = 'xingjian:assistant-deleted-session:'

export interface ChatSession {
  id: string
  title: string
  messages: ConversationMessage[]
  updatedAt: number
}

export function newSessionId() {
  return crypto.randomUUID()
}

export function sessionSnapshot(id: string, messages: ConversationMessage[]): ChatSession {
  const firstPrompt = messages.find((message) => message.role === 'user')?.content ?? ''
  const title = firstPrompt.replace(/\s+/g, ' ').trim()
  const characters = Array.from(title)
  return {
    id,
    title: characters.length > 26 ? `${characters.slice(0, 26).join('')}…` : title || '新建对话',
    messages,
    updatedAt: Date.now(),
  }
}

export function readSessions(): ChatSession[] {
  const sessions: ChatSession[] = []
  try {
    for (let index = 0; index < localStorage.length; index += 1) {
      const key = localStorage.key(index)
      if (!key?.startsWith(sessionPrefix)) continue
      const id = key.slice(sessionPrefix.length)
      if (isSessionDeleted(id)) continue
      try {
        const session = JSON.parse(localStorage.getItem(key) ?? 'null') as ChatSession | null
        if (session?.id === id && Array.isArray(session.messages)) {
          sessions.push(session)
        }
      } catch {
        // 单个损坏的会话无需影响其他记录。
      }
    }
  } catch {
    return []
  }
  return sessions.sort((left, right) => right.updatedAt - left.updatedAt)
}

export function storeSession(session: ChatSession): boolean {
  try {
    if (isSessionDeleted(session.id)) return false
    localStorage.setItem(sessionPrefix + session.id, JSON.stringify(session))
    if (isSessionDeleted(session.id)) {
      localStorage.removeItem(sessionPrefix + session.id)
      return false
    }
    return true
  } catch {
    return false
  }
}

export function isSessionDeleted(id: string): boolean {
  try {
    return localStorage.getItem(deletedPrefix + id) !== null
  } catch {
    return false
  }
}

export function deleteStoredSession(id: string): boolean {
  try {
    try {
      localStorage.setItem(deletedPrefix + id, '1')
    } finally {
      localStorage.removeItem(sessionPrefix + id)
    }
    return true
  } catch {
    return false
  }
}

export function deletedSessionId(event: StorageEvent): string | null {
  if (!event.key?.startsWith(deletedPrefix) || event.newValue === null) return null
  return event.key.slice(deletedPrefix.length)
}
