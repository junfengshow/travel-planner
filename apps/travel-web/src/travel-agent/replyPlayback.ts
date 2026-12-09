import type { Itinerary, ItineraryStage } from './types'

const textFrameMs = 28
const planSectionMs = 140

interface ReplyPlaybackOptions {
  signal: AbortSignal
  onText: (text: string) => void
  onPlan: (plan: Itinerary, stage: ItineraryStage) => void
}

export function createReplyPlayback({ signal, onText, onPlan }: ReplyPlaybackOptions) {
  const characters: string[] = []
  const stages: ItineraryStage[] = []
  let plan: Itinerary | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let finished = false
  let resolveDone: () => void
  const done = new Promise<void>((resolve) => {
    resolveDone = resolve
  })

  function settle() {
    clearTimeout(timer)
    signal.removeEventListener('abort', settle)
    resolveDone()
  }

  function schedule() {
    if (timer !== undefined || signal.aborted) return
    if (characters.length || stages.length) {
      timer = setTimeout(nextFrame, characters.length ? textFrameMs : planSectionMs)
    } else if (finished) {
      settle()
    }
  }

  function nextFrame() {
    timer = undefined
    // 先显示文字，再展示行程。收到大分片时每次多显示几个字，控制积压。
    if (characters.length) {
      const count = Math.max(2, Math.ceil(characters.length / 20))
      onText(characters.splice(0, count).join(''))
    } else {
      const stage = stages.shift()
      if (plan && stage) onPlan(plan, stage)
    }
    schedule()
  }

  signal.addEventListener('abort', settle, { once: true })

  return {
    appendText(text: string) {
      for (const character of text) characters.push(character)
      schedule()
    },
    appendPlan(itinerary: Itinerary) {
      plan = itinerary
      stages.push('overview')
      if (plan.transport.length) stages.push('transport')
      stages.push('days', 'complete')
      schedule()
    },
    finish() {
      if (signal.aborted) return
      finished = true
      schedule()
      return done
    },
  }
}
