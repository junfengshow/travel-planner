import { dateAt } from '../api'
import type { Draft } from '../types'

export const demoDraft = (
  budget = 10000,
  simulate_timeout: Draft['simulate_timeout'] = null,
): Draft => ({
  origin: '北京',
  destination: '杭州',
  start_date: dateAt(14),
  end_date: dateAt(17),
  travelers: 2,
  budget_yuan: budget,
  interests: ['自然风光', '历史人文', '茶文化'],
  hotel_area: null,
  room_type: null,
  hotel_max_night: null,
  hotel_max_km: null,
  refundable_only: false,
  booked: [],
  simulate_timeout,
})
