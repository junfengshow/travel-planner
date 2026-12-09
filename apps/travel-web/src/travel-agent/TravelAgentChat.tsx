import { ArrowUp, Compass, LoaderCircle, Square } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { AssistantMarkdown } from './AssistantMarkdown'
import { Itinerary } from './Itinerary'
import type { Capabilities } from './types'
import { useChatReply, type ChatReplyOptions } from './useChatReply'

const examples = [
  { title: '杭州周末', text: '从上海去杭州玩三天，两个人，想看西湖和吃杭州小吃。' },
  { title: '成都亲子游', text: '从重庆去成都玩四天，三个人，带孩子，想看熊猫和吃清淡一点。' },
  { title: '西安历史游', text: '从郑州去西安玩三天，两个人，总预算 3000 元，想看历史景点。' },
]

interface Props extends Omit<ChatReplyOptions, 'onPlanShown'> {
  capabilities: Capabilities | null
  visible: boolean
}

export function TravelAgentChat({ capabilities, visible, onStart, ...replyOptions }: Props) {
  const [input, setInput] = useState('')
  const follow = useRef(true)
  const revealPlan = useRef<number | null>(null)
  const panel = useRef<HTMLDivElement>(null)
  const { messages, pending, send, stop } = useChatReply({
    ...replyOptions,
    onStart(id) {
      follow.current = true
      setInput('')
      onStart(id)
    },
    onPlanShown(id) {
      // 行程卡片逐步展开时，从该条回复的开头开始阅读。
      if (follow.current) revealPlan.current = id
      follow.current = false
    },
  })
  const status = pending?.status

  useEffect(() => {
    const list = panel.current
    if (!visible || !list || !messages.length) return
    if (revealPlan.current !== null) {
      const reply = list.querySelector(`[data-chat-message="${revealPlan.current}"]`)
      revealPlan.current = null
      if (reply)
        list.scrollTop += reply.getBoundingClientRect().top - list.getBoundingClientRect().top - 10
    } else if (follow.current) {
      list.scrollTop = list.scrollHeight
    }
  }, [messages, status, visible])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void send(input)
  }

  return (
    <section className="assistant-chat-body" aria-label="对话">
      <div
        className="chat-messages"
        ref={panel}
        role="region"
        aria-label="对话记录"
        tabIndex={0}
        onScroll={(event) => {
          const list = event.currentTarget
          follow.current = list.scrollHeight - list.scrollTop - list.clientHeight < 100
        }}
      >
        {messages.length === 0 && (
          <div className="chat-intro">
            <h2>下一站，去哪里？</h2>
            <p>告诉我从哪里出发、想去哪儿，或先试试下面的行程。</p>
            <div className="chat-examples">
              {examples.map((example) => (
                <button key={example.title} type="button" onClick={() => void send(example.text)}>
                  {example.title}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((message) => (
          <article
            key={message.id}
            data-chat-message={message.id}
            className={`chat-turn ${message.role}`}
            aria-label={message.role === 'user' ? '你' : '旅行助手'}
          >
            {message.role === 'assistant' && (
              <span className="chat-avatar" aria-hidden="true">
                <Compass />
              </span>
            )}
            <div className="chat-turn-content">
              {message.content &&
                (message.role === 'assistant' ? (
                  <AssistantMarkdown
                    content={message.content}
                    streaming={message.id === pending?.id}
                    className="chat-bubble"
                  />
                ) : (
                  <p className="chat-bubble">{message.content}</p>
                ))}
              {pending?.id === message.id && (
                <p className="chat-progress chat-loading" role="status">
                  <LoaderCircle aria-hidden="true" />
                  {pending.status}
                </p>
              )}
              {message.itinerary && (
                <Itinerary
                  plan={message.itinerary}
                  localDestinations={capabilities?.localDestinations ?? []}
                  stage={pending?.id === message.id ? pending.planStage : undefined}
                />
              )}
              {message.interrupted && <p className="chat-progress">已停止回复</p>}
              {message.error && (
                <p className="chat-error" role="alert">
                  {message.error}
                </p>
              )}
            </div>
          </article>
        ))}
      </div>

      <form className="chat-composer" onSubmit={submit}>
        <textarea
          aria-label="旅行需求"
          placeholder="例如从上海去杭州三天，两个人，想轻松一点……"
          value={input}
          maxLength={1500}
          rows={2}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
            event.preventDefault()
            void send(input)
          }}
        />
        {pending !== null ? (
          <button type="button" className="chat-send" onClick={stop} aria-label="停止回复">
            <Square aria-hidden="true" />
          </button>
        ) : (
          <button
            type="submit"
            className="chat-send"
            disabled={!input.trim()}
            aria-label="发送消息"
          >
            <ArrowUp aria-hidden="true" />
          </button>
        )}
      </form>
    </section>
  )
}
