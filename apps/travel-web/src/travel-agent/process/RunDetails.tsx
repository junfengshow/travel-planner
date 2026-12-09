import { ChevronRight } from 'lucide-react'
import { formatDuration, formatTimestamp } from '../../format/time'
import { AssistantMarkdown } from '../AssistantMarkdown'
import type { ExecutionRun, RunStatus, RunStep, TokenUsage } from './types'

export const statusText: Record<RunStatus, string> = {
  running: '进行中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已中止',
}

const sourceText = { agent: 'AI 规划', local: '本地规划', fallback: '本地回退' }
const kindText = { model: '模型', tool: '工具', local: '本地规划' }
const toolNames: Record<string, string> = {
  lookup_destination: '目的地查询',
  lookup_transport: '交通建议',
  submit_itinerary: '提交行程',
}
const number = new Intl.NumberFormat('zh-CN')
const tokenCount = (value: number | null | undefined) =>
  value == null ? '—' : number.format(value)

function Usage({ usage }: { usage: TokenUsage | null }) {
  return (
    <dl className="process-metrics" aria-label="Token 用量">
      <div>
        <dt>输入 Token</dt>
        <dd>{tokenCount(usage?.prompt_tokens)}</dd>
      </div>
      <div>
        <dt>输出 Token</dt>
        <dd>{tokenCount(usage?.completion_tokens)}</dd>
      </div>
      <div>
        <dt>总 Token</dt>
        <dd>{tokenCount(usage?.total_tokens)}</dd>
      </div>
    </dl>
  )
}

function DataBlock({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="process-data">
      <h4>{label}</h4>
      <pre>
        {typeof value === 'string' ? value || '—' : (JSON.stringify(value, null, 2) ?? '—')}
      </pre>
    </div>
  )
}

function Step({ step }: { step: RunStep }) {
  return (
    <li>
      <details className="process-step">
        <summary>
          <span className="process-step-title">
            <ChevronRight aria-hidden="true" />
            <strong>
              {step.kind === 'tool' ? (toolNames[step.name] ?? step.name) : step.name}
            </strong>
            <span>
              {kindText[step.kind]}
              {step.round && ` · 第 ${step.round} 轮`}
            </span>
          </span>
          <span className="process-step-meta">
            {step.duration_ms !== null && formatDuration(step.duration_ms)}
            <span className="process-status" data-status={step.status}>
              {statusText[step.status]}
            </span>
          </span>
        </summary>
        <div className="process-step-content">
          {step.kind === 'tool' && (
            <div className="process-tool-id">
              <code>{step.name}</code>
              {step.call_id && <code>{step.call_id}</code>}
            </div>
          )}
          {step.kind === 'model' &&
            (step.usage ? (
              <Usage usage={step.usage} />
            ) : (
              <p>{step.status === 'running' ? '等待模型上报 Token' : '模型未上报 Token'}</p>
            ))}
          {step.kind === 'tool' && <DataBlock label="工具参数" value={step.arguments} />}
          {step.output !== null && (
            <DataBlock label={step.kind === 'tool' ? '工具结果' : '输出'} value={step.output} />
          )}
          {step.error && (
            <p className="process-error" role="status">
              {step.error}
            </p>
          )}
        </div>
      </details>
    </li>
  )
}

export function RunDetails({ run }: { run: ExecutionRun }) {
  return (
    <>
      <p className="process-run-meta">
        <time dateTime={run.started_at}>{formatTimestamp(run.started_at)}</time>
        {run.source && <span>{sourceText[run.source]}</span>}
        {run.duration_ms !== null && <span>总耗时 {formatDuration(run.duration_ms)}</span>}
        <span>模型调用 {run.model_calls} 次</span>
      </p>
      <Usage usage={run.usage} />
      {run.reported_calls < run.model_calls && (
        <p className="process-run-meta">
          Token 已上报 {run.reported_calls}/{run.model_calls} 轮
        </p>
      )}

      <section className="process-output-section" aria-label="本轮输入输出">
        <DataBlock label="用户输入" value={run.input} />
        {(run.output || run.status !== 'running') && (
          <div className="process-data">
            <h4>最终回复</h4>
            <AssistantMarkdown
              content={run.output || '—'}
              streaming={run.status === 'running'}
              className="process-reply"
            />
          </div>
        )}
        {run.itinerary && (
          <details className="process-step">
            <summary>结构化行程</summary>
            <DataBlock label="行程数据" value={run.itinerary} />
          </details>
        )}
      </section>
      <section className="process-steps" aria-labelledby="process-step-heading">
        <h3 id="process-step-heading">执行步骤</h3>
        {run.steps.length ? (
          <ol>
            {run.steps.map((step, index) => (
              <Step step={step} key={index} />
            ))}
          </ol>
        ) : (
          <p className="process-run-meta">
            {run.status === 'running' ? '正在等待首个步骤' : '没有执行步骤'}
          </p>
        )}
      </section>
    </>
  )
}
