export type ExecutionTarget = { tripId: string; version?: number }
type ExecutionStatus = 'ready' | 'partial' | 'conflict' | 'failed' | 'needs_input'

export interface ExecutionSummary {
  id: string
  request_id: string | null
  version: number | null
  operation: string
  started_at: string
  duration_ms: number | null
  status: ExecutionStatus
  source: 'recorded' | 'snapshot'
}

export interface ExecutionStep {
  id: number
  parent_id: number | null
  kind: 'agent' | 'tool' | 'snapshot'
  name: string
  round: number | null
  started_at: string | null
  duration_ms: number | null
  status: 'ok' | 'error' | 'timeout' | 'fallback' | 'snapshot' | 'cancelled'
  input: unknown
  output: unknown
  error: string | null
}

export interface ExecutionRun extends ExecutionSummary {
  input: unknown
  steps: ExecutionStep[]
  error: string | null
}

export type AgentLog = ExecutionSummary & { trip_id: string | null }
