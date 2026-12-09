import type { ExecutionRun } from './process/types'
import type { ChatInput, Itinerary } from './types'

type ChatEvent =
  | { type: 'status'; message: string }
  | { type: 'delta'; text: string }
  | { type: 'plan'; itinerary: Itinerary }
  | { type: 'execution'; run: ExecutionRun }

export async function streamChat(
  sessionId: string,
  messages: ChatInput[],
  signal: AbortSignal,
  onEvent: (event: ChatEvent) => void,
) {
  const response = await fetch('/api/travel-agent/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ session_id: sessionId, messages }),
    signal,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : '无法连接旅行助手，请重试。')
  }
  if (!response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new Error('旅行助手没有返回流式回复，请重试。')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    // 文本分片可能拆开汉字和事件边界，读到完整事件后再解析。
    for (;;) {
      const chunk = await reader.read()
      buffer += decoder.decode(chunk.value, { stream: !chunk.done })
      let separator = /\r?\n\r?\n/.exec(buffer)
      while (separator) {
        const frame = buffer.slice(0, separator.index)
        buffer = buffer.slice(separator.index + separator[0].length)
        if (handleFrame(frame, onEvent)) return
        separator = /\r?\n\r?\n/.exec(buffer)
      }
      if (chunk.done) throw new Error('回复中断，请重新发送。')
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

function handleFrame(frame: string, onEvent: (event: ChatEvent) => void) {
  const lines = frame.split(/\r?\n/)
  const event = lines
    .find((line) => line.startsWith('event:'))
    ?.slice(6)
    .trim()
  const data = lines
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())
    .join('\n')
  if (!data) return false
  if (event === 'done') return true
  if (event === 'status' || event === 'delta') {
    onEvent({ ...JSON.parse(data), type: event })
  } else if (event === 'plan') {
    onEvent({ type: 'plan', itinerary: JSON.parse(data) })
  } else if (event === 'execution') {
    onEvent({ type: 'execution', run: JSON.parse(data) })
  }
  return false
}
