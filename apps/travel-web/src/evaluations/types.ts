export type EvaluationCase = { id: string; title: string; revision: number }
export type CaseField =
  'status' | 'days' | 'total_minor' | 'activity_count' | 'has_stay' | 'question_count'

export type CaseAssertion = {
  field: CaseField
  operator: 'eq' | 'gte' | 'lte'
  expected: number | boolean | string
}

export type CaseDraft = {
  title: string
  scenario: string
  origin: string
  days: number
  travelers: number | null
  budget_yuan: number | null
  edit_text: string | null
  assertions: CaseAssertion[]
}

export type CaseDefinition = CaseDraft & EvaluationCase

export type CaseOptions = {
  scenarios: { value: string; label: string; budget_yuan: number }[]
  origins: string[]
  assertions: { field: CaseField; label: string }[]
  default_edit_text: string
}
export type CaseStatus = 'passed' | 'failed' | 'error'

export type EvaluationCheck = {
  label: string
  expected: string
  actual: string
  passed: boolean
}

export type JudgeDimension = 'preference_fit' | 'pacing' | 'routing' | 'practicality'
export type JudgeFeedback = Record<JudgeDimension, { score: number; reason: string }> & {
  summary: string
}

export type JudgeResult =
  | { status: 'scored'; score: number; feedback: JudgeFeedback; duration_ms: number }
  | { status: 'skipped' | 'error'; message: string }

export type JudgeRunSummary = {
  model: string
  rubric_version: string
  average_score: number | null
  scored_count: number
  error_count: number
}

export type CaseResult = {
  case: EvaluationCase
  status: CaseStatus
  duration_ms: number
  checks: EvaluationCheck[]
  error: string | null
  judge: JudgeResult | null
  trace_id: string | null
}

export type LangfuseRun = {
  synced_count: number
  error: string | null
}

export type EvaluationSummary = {
  id: string
  request_id: string
  started_at: string
  duration_ms: number
  passed_count: number
  failed_count: number
  error_count: number
  judge: JudgeRunSummary | null
  langfuse: LangfuseRun | null
}

export type EvaluationRun = EvaluationSummary & { results: CaseResult[] }
