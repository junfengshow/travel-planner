export type Slot = 'outbound' | 'return' | 'stay' | 'activity'
export type Scope = 'transport' | 'stay' | 'activity' | 'route'
export type PlanStatus = 'ready' | 'partial' | 'conflict'

export interface DraftBooking {
  slot: Slot
  name: string
  paid_minor: number | null
  start: string
  end: string
  location_id: string | null
  mode: 'flight' | 'train' | null
}

export interface Draft {
  origin: string
  destination: string
  start_date: string
  end_date: string
  travelers: number | null
  budget_yuan: number | null
  interests: string[]
  hotel_area: string | null
  room_type: string | null
  hotel_max_night: number | null
  hotel_max_km: number | null
  refundable_only: boolean
  booked: DraftBooking[]
  simulate_timeout: Scope | null
}

export interface Place {
  id: string
  name: string
  area: string
  lat: number
  lon: number
}
export interface Options {
  origins: string[]
  destinations: string[]
  places: Place[]
  interests: string[]
}
export interface Requirements extends Omit<Draft, 'booked'> {
  timezone: string
}
export interface Intake {
  requirements: Requirements | null
  locks: Pin[]
  questions: Record<string, string>
}
export interface Quote {
  amount_minor: number | null
  queried_at: string
  expires_at: string | null
  currency: string
  source: string
  status: 'live' | 'estimated' | 'pending' | 'demo' | 'confirmed'
  booking_url: string | null
}

export interface Leg {
  id: string
  slot: 'outbound' | 'return'
  name: string
  mode: 'flight' | 'train'
  departure: Place
  arrival: Place
  start: string
  end: string
  quote: Quote
}

export interface Stay {
  id: string
  name: string
  place: Place
  room_type: string
  rooms: number
  checkin: string
  checkout: string
  cancellation: string
  tax_included: boolean
  quote: Quote
}

export interface Activity {
  id: string
  name: string
  detail: string
  place: Place
  reservation: string
  windows: { start: string; end: string }[]
  minutes: number
  quote: Quote
}

export interface Pin {
  slot: Slot
  leg: Leg | null
  stay: Stay | null
  activity: Activity | null
}
export interface Transfer {
  origin: Place
  destination: Place
  route: { mode: string; minutes: number; km: number; quote: Quote }
  buffer_minutes: number
}

export interface TripEvent {
  id: string
  item_id: string
  kind: Slot
  name: string
  start: string
  end: string
  place: Place
  arrival: Place | null
  quote: Quote | null
  detail: string
  route_before: Transfer | null
}

export interface Day {
  date: string
  events: TripEvent[]
}
export interface Cost {
  id: string
  category: Scope | 'meals'
  label: string
  quote: Quote
}
export interface Issue {
  code: string
  severity: 'hard' | 'warning'
  reason: string
  date: string | null
  item_ids: string[]
  rerun: Scope[]
  adjustable: string[]
}
export interface Notice {
  scope: Scope
  code: string
  message: string
}
export interface Plan {
  days: Day[]
  legs: Leg[]
  stay: Stay | null
  activities: Activity[]
  costs: Cost[]
  total_minor: number
  budget_gap_minor: number
  cost_complete: boolean
  status: PlanStatus
  issues: Issue[]
  notices: Notice[]
}
export interface Attempt {
  number: number
  stages: string[]
  plan: Plan
}
export interface Change {
  kind: string
  label: string
  before: string | null
  after: string | null
}
export interface Version {
  trip_id: string
  number: number
  created_at: string
  reason: string
  requirements: Requirements
  locks: Pin[]
  pools: { transport: Leg[]; stay: Stay[]; activity: Activity[] }
  plan: Plan
  attempts: Attempt[]
  changes: Change[]
  price_delta_minor: number | null
}
export interface HistoryEntry {
  number: number
  reason: string
  created_at: string
  total_minor: number
  status: PlanStatus
  price_delta_minor: number | null
}
export interface Adjustment {
  scope: 'stay' | 'transport' | 'activity'
  day?: number
  target_id: string
  replace_id?: string
}
export interface Health {
  status: string
  providers: Record<Scope, string>
  model: string
}
