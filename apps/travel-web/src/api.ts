import type { Draft, DraftBooking } from './types'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

export async function api<T>(
  path: string,
  body?: object,
  method: 'POST' | 'PUT' = 'POST',
): Promise<T> {
  const response = await request(
    path,
    body
      ? {
          method,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }
      : undefined,
  )
  return response.json()
}

export async function deleteApi(path: string): Promise<void> {
  await request(path, { method: 'DELETE' })
}

async function request(path: string, options?: RequestInit): Promise<Response> {
  const response = await fetch('/api' + path, options)
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const details = data?.detail
    const message =
      typeof details === 'string'
        ? details
        : Array.isArray(details)
          ? '有字段未填写或格式有误，请检查日期、人数和金额。'
          : '暂时无法连接规划服务，请重试。'
    throw new ApiError(message, response.status)
  }
  return response
}

export function draftPayload(draft: Draft) {
  return {
    ...draft,
    start_date: draft.start_date || null,
    end_date: draft.end_date || null,
    booked: draft.booked.map((item: DraftBooking) => ({
      ...item,
      start: item.start
        ? item.start + (item.slot === 'stay' ? 'T14:00:00+08:00' : ':00+08:00')
        : null,
      end: item.end ? item.end + (item.slot === 'stay' ? 'T12:00:00+08:00' : ':00+08:00') : null,
    })),
  }
}

const amount = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
export const yuan = (minor: number) => '¥' + amount.format(minor / 100)
export const signed = (minor: number) =>
  (minor < 0 ? '−' : minor > 0 ? '+' : '') + yuan(Math.abs(minor))

export function shortDate(value: string) {
  const [, month, date] = value.slice(0, 10).split('-')
  return `${Number(month)}月${Number(date)}日`
}

export function timeOf(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(value))
}

export function dateInfo(date: string) {
  const calendar = new Date(date + 'T12:00:00+08:00')
  return new Intl.DateTimeFormat('zh-CN', { weekday: 'long', timeZone: 'Asia/Shanghai' }).format(
    calendar,
  )
}

export function dateAt(offset = 0) {
  const day = new Date(Date.now() + offset * 86_400_000)
  const parts = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(day)
  return ['year', 'month', 'day']
    .map((type) => parts.find((part) => part.type === type)?.value)
    .join('-')
}
