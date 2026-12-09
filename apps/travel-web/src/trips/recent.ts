import type { PlanStatus, Version } from '../types'

const storageKey = 'xingjian:recent-trips'
const maxRecentTrips = 30

export interface RecentTrip {
  tripId: string
  origin: string
  destination: string
  startDate: string
  endDate: string
  version: number
  status: PlanStatus
  totalMinor: number
  costComplete: boolean
}

export function readRecentTrips(): RecentTrip[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(storageKey) ?? '[]')
    return Array.isArray(value) ? value.slice(0, maxRecentTrips) : []
  } catch {
    return []
  }
}

export function persistRecentTrips(trips: RecentTrip[]) {
  try {
    localStorage.setItem(storageKey, JSON.stringify(trips))
  } catch {
    // 浏览器存储受限时，当前会话仍可查看已打开的行程。
  }
}

export function rememberTrip(trips: RecentTrip[], current: Version): RecentTrip[] {
  const trip: RecentTrip = {
    tripId: current.trip_id,
    origin: current.requirements.origin,
    destination: current.requirements.destination,
    startDate: current.requirements.start_date,
    endDate: current.requirements.end_date,
    version: current.number,
    status: current.plan.status,
    totalMinor: current.plan.total_minor,
    costComplete: current.plan.cost_complete,
  }
  return [trip, ...trips.filter((existing) => existing.tripId !== trip.tripId)].slice(
    0,
    maxRecentTrips,
  )
}
