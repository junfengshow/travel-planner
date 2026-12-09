import { Alert, Collapse, Tag } from 'antd'
import { formatDuration, formatTimestamp } from '../format/time'
import { JudgeReport } from './JudgeReport'
import type { CaseStatus, EvaluationRun, EvaluationSummary } from './types'

const statusLabels: Record<CaseStatus, string> = {
  passed: '通过',
  failed: '未通过',
  error: '执行出错',
}

export function CaseStatusTag({ status }: { status: CaseStatus }) {
  const color = { passed: 'success', failed: 'error', error: 'warning' }[status]
  return (
    <Tag color={color} data-status={status} className="m-0">
      {statusLabels[status]}
    </Tag>
  )
}

export function evaluationLabel(run: EvaluationSummary) {
  const count = run.passed_count + run.failed_count + run.error_count
  const judge = run.judge ? ' · LLM 裁判' : ''
  return `${formatTimestamp(run.started_at)} · ${run.passed_count}/${count} 通过${judge}`
}

export function EvaluationReport({ run }: { run: EvaluationRun }) {
  return (
    <>
      <dl className="evaluation-metrics">
        <div>
          <dt>断言通过率</dt>
          <dd>{Math.round((100 * run.passed_count) / run.results.length)}%</dd>
        </div>
        <div>
          <dt>通过用例</dt>
          <dd>
            {run.passed_count} / {run.results.length}
          </dd>
        </div>
        <div>
          <dt>总耗时</dt>
          <dd>{formatDuration(run.duration_ms)}</dd>
        </div>
        {run.judge && (
          <div>
            <dt>LLM 平均分</dt>
            <dd>{run.judge.average_score === null ? '—' : `${run.judge.average_score} / 5`}</dd>
          </div>
        )}
      </dl>
      {run.langfuse && (
        <div className="evaluation-langfuse-meta">
          <span>
            Langfuse 已同步 {run.langfuse.synced_count} / {run.results.length} 个用例
          </span>
          {run.langfuse.synced_count > 0 && (
            <span>
              实验名称 <code>travel-eval-{run.id}</code>
            </span>
          )}
          {run.langfuse.error && <span role="status">{run.langfuse.error}</span>}
        </div>
      )}
      {run.judge && (
        <div className="evaluation-judge-meta muted">
          <span>裁判模型 {run.judge.model}</span>
          <span>评分标准 V{run.judge.rubric_version}</span>
          <span>{run.judge.scored_count} 个用例已评分</span>
          {run.judge.error_count > 0 && <span>{run.judge.error_count} 个评分失败</span>}
        </div>
      )}
      <Collapse
        size="small"
        bordered={false}
        expandIconPlacement="end"
        defaultActiveKey={run.results
          .filter((result) => result.status !== 'passed' || result.judge?.status === 'error')
          .map((result) => result.case.id)}
        items={run.results.map((result) => ({
          key: result.case.id,
          label: (
            <span className="flex flex-wrap items-center gap-2">
              <strong className="mr-auto">{result.case.title}</strong>
              <CaseStatusTag status={result.status} />
              {result.judge?.status === 'scored' && (
                <span className="muted">LLM {result.judge.score} / 5</span>
              )}
              <span className="muted" title="结构化检查耗时">
                {formatDuration(result.duration_ms)}
              </span>
            </span>
          ),
          children: (
            <>
              {result.error && (
                <Alert className="evaluation-case-error" type="error" title={result.error} />
              )}
              {result.trace_id && (
                <p className="evaluation-trace-reference">
                  Trace ID <code>{result.trace_id}</code>
                </p>
              )}
              {result.checks.length > 0 && (
                <ul className="evaluation-checks">
                  {result.checks.map((check) => (
                    <li key={check.label}>
                      <div className="section-line">
                        <strong>{check.label}</strong>
                        <CaseStatusTag status={check.passed ? 'passed' : 'failed'} />
                      </div>
                      <dl>
                        <div>
                          <dt>预期</dt>
                          <dd>{check.expected}</dd>
                        </div>
                        <div>
                          <dt>实际</dt>
                          <dd>{check.actual}</dd>
                        </div>
                      </dl>
                    </li>
                  ))}
                </ul>
              )}
              {result.judge && <JudgeReport result={result.judge} />}
            </>
          ),
        }))}
      />
    </>
  )
}
