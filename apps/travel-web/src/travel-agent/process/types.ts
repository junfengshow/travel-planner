import type { Itinerary } from '../types'

export type RunStatus = 'running' | 'completed' | 'failed' | 'cancelled'

export interface TokenUsage {
  prompt_tokens: number | null
  completion_tokens: number | null
  total_tokens: number | null
}

export interface RunSummary {
  id: string
  session_id: string
  started_at: string
  updated_at: string
  duration_ms: number | null
  title: string
  status: RunStatus
  source: 'agent' | 'local' | 'fallback' | null
  model_calls: number
  reported_calls: number
  usage: TokenUsage | null
}

export interface RunStep {
  kind: 'model' | 'tool' | 'local'
  name: string
  round: number | null
  call_id: string | null
  started_ms: number
  duration_ms: number | null
  status: RunStatus
  arguments: unknown
  output: unknown
  usage: TokenUsage | null
  error: string | null
}

export interface ExecutionRun extends RunSummary {
  input: string
  output: string
  itinerary: Itinerary | null
  steps: RunStep[]
}

export interface StreamedExecution {
  run: ExecutionRun
  disconnected?: boolean
}
