import type { ExecutionStep } from './types'

const names: Record<ExecutionStep['kind'], Record<string, string>> = {
  agent: {
    requirements: '需求 Agent',
    transport: '出行 Agent',
    stay: '住宿 Agent',
    activity: '游玩 Agent',
    itinerary: '行程 Agent',
    check: '检查 Agent',
    prepare_retry: '准备重排',
    interpret_revision: '解析修改指令',
  },
  tool: {
    transport: '跨城交通查询',
    stay: '住宿查询',
    activity: '景点与活动查询',
    route: '市内路线查询',
    llm: 'LLM 调用',
  },
  snapshot: { attempt: '行程快照', candidates: '候选数据' },
}

export const stepStatusLabel: Record<ExecutionStep['status'], string> = {
  ok: '完成',
  error: '失败',
  timeout: '超时',
  fallback: '使用回退结果',
  snapshot: '快照',
  cancelled: '已取消',
}

export const stepStatusColor: Record<ExecutionStep['status'], string> = {
  ok: 'success',
  error: 'error',
  timeout: 'warning',
  fallback: 'warning',
  snapshot: 'default',
  cancelled: 'default',
}

export function stepLabel(step: ExecutionStep) {
  return names[step.kind][step.name] ?? step.name
}

export function roundLabel(round: number) {
  return round === 0 ? '首轮' : `重排 ${round}`
}
