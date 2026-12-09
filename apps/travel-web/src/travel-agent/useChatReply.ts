import { useEffect, useRef, useState } from 'react'
import type { ExecutionRun, StreamedExecution } from './process/types'
import { createReplyPlayback } from './replyPlayback'
import { streamChat } from './stream'
import type { ChatInput, ConversationMessage, ItineraryStage } from './types'

export interface ChatReplyOptions {
  sessionId: string
  initialMessages: ConversationMessage[]
  onStart: (id: string) => void
  onPlanShown: (messageId: number) => void
  onExecution: (execution: StreamedExecution) => void
  onSave: (id: string, messages: ConversationMessage[]) => void
}

function chatHistory(messages: ConversationMessage[]): ChatInput[] {
  const recent = messages
    .filter((item) => item.itinerary || (!item.error && !item.interrupted && item.content.trim()))
    .slice(-24)
  const lastPlan = [...recent].reverse().find((item) => item.itinerary)
  return recent.map((item) => ({
    role: item.role,
    content: item.content.trim().slice(0, 4500) || '行程已生成。',
    ...(item === lastPlan ? { itinerary: item.itinerary } : {}),
  }))
}

export function useChatReply({
  sessionId,
  initialMessages,
  onStart,
  onPlanShown,
  onExecution,
  onSave,
}: ChatReplyOptions) {
  const [messages, setMessages] = useState(initialMessages)
  const [pendingId, setPendingId] = useState<number | null>(null)
  const [status, setStatus] = useState('')
  const [planStage, setPlanStage] = useState<ItineraryStage>('complete')
  const activeRequest = useRef<{ controller: AbortController; leave: () => void } | null>(null)
  const nextId = useRef((initialMessages.at(-1)?.id ?? -1) + 1)

  useEffect(
    () => () => {
      const request = activeRequest.current
      activeRequest.current = null
      request?.leave()
    },
    [],
  )

  async function send(content: string) {
    const text = content.trim()
    if (!text || activeRequest.current) return
    const controller = new AbortController()
    const user: ConversationMessage = { id: nextId.current++, role: 'user', content: text }
    let reply: ConversationMessage = { id: nextId.current++, role: 'assistant', content: '' }
    const received = { ...reply }
    const turn = [...messages, user]
    let streamComplete = false
    let execution: ExecutionRun | undefined

    function reportDisconnect() {
      if (execution?.status === 'running') onExecution({ run: execution, disconnected: true })
    }

    const request = {
      controller,
      leave: () => {
        // 切换会话时保存已收到的内容，主动停止后则保留用户已看到的内容。
        const stopped = controller.signal.aborted
        const snapshot = stopped ? reply : received
        controller.abort()
        reportDisconnect()
        const interrupted = !snapshot.itinerary && !snapshot.error && (stopped || !streamComplete)
        onSave(sessionId, [...turn, { ...snapshot, interrupted }])
      },
    }

    // 第一步，保存用户消息。回复在展示结束或离开会话时保存。
    activeRequest.current = request
    setMessages([...turn, reply])
    setPendingId(reply.id)
    setStatus('正在理解旅行需求')
    onSave(sessionId, turn)
    onStart(sessionId)

    function updateReply(change: Partial<ConversationMessage>) {
      reply = { ...reply, ...change }
      setMessages([...turn, reply])
    }

    const playback = createReplyPlayback({
      signal: controller.signal,
      onText: (delta) => updateReply({ content: reply.content + delta }),
      onPlan: (itinerary, stage) => {
        setPlanStage(stage)
        if (stage !== 'overview') return
        setStatus('正在展示行程')
        onPlanShown(reply.id)
        updateReply({ itinerary })
      },
    })

    // 第二步，缓存收到的流式数据，页面按展示节奏更新回复。
    try {
      await streamChat(sessionId, chatHistory(turn), controller.signal, (event) => {
        if (controller.signal.aborted) return
        switch (event.type) {
          case 'execution':
            execution = event.run
            onExecution({ run: execution })
            break
          case 'status':
            setStatus(event.message)
            break
          case 'delta':
            received.content += event.text
            if (event.text.trim()) setStatus('正在生成回复')
            playback.appendText(event.text)
            break
          case 'plan':
            received.itinerary = event.itinerary
            playback.appendPlan(event.itinerary)
            break
        }
      })
      streamComplete = true
    } catch (failure) {
      if (activeRequest.current === request) reportDisconnect()
      if (!controller.signal.aborted) {
        received.error =
          failure instanceof TypeError || !(failure instanceof Error)
            ? '无法连接旅行助手，请重试。'
            : failure.message
      }
    }

    // 第三步，展示完收到的内容后再结束本轮加载。
    await playback.finish()
    if (activeRequest.current !== request) return
    activeRequest.current = null
    if (controller.signal.aborted && !reply.itinerary) {
      updateReply({ interrupted: true })
    } else if (received.error && !controller.signal.aborted) {
      updateReply({ error: received.error })
    }
    onSave(sessionId, [...turn, reply])
    setPendingId(null)
    setStatus('')
  }

  function stop() {
    activeRequest.current?.controller.abort()
  }

  const pending = pendingId === null ? null : { id: pendingId, status, planStage }
  return { messages, pending, send, stop }
}
