type Interest = '自然风光' | '历史人文' | '地道美食' | '亲子出游' | '轻松慢游'

export interface Trip {
  origin: string
  destination: string
  startDate: string | null
  days: number
  travelers: number
  budget: number | null
  interests: Interest[]
  preferences: string
}

export interface Transport {
  direction: 'outbound' | 'return'
  mode: 'rail' | 'flight' | 'car' | 'transit' | 'other'
  from: string
  to: string
  note: string
}

export interface Activity {
  time: string
  kind: 'sight' | 'food'
  name: string
  area: string
  detail: string
}

export interface Day {
  number: number
  date: string | null
  title: string
  area: string
  gettingAround: string
  activities: Activity[]
}

export interface Itinerary {
  trip: Trip
  source: 'agent' | 'local'
  transport: Transport[]
  days: Day[]
  allocations: { label: string; amount: number }[]
  notices: string[]
}

export type ItineraryStage = 'overview' | 'transport' | 'days' | 'complete'

export interface Capabilities {
  modelEnabled: boolean
  localDestinations: string[]
}

export interface ChatInput {
  role: 'user' | 'assistant'
  content: string
  itinerary?: Itinerary
}

export type ConversationMessage = ChatInput & {
  id: number
  interrupted?: boolean
  error?: string
}
