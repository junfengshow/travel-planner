import { useEffect, useState } from 'react'
import { api } from '../../api'
import { RunDetails, statusText } from './RunDetails'
import type { ExecutionRun, RunSummary, StreamedExecution } from './types'
import './process.css'

export default function SessionProcess({
  sessionId,
  execution,
}: {
  sessionId: string
  execution: StreamedExecution | null
}) {
  const [runs, setRuns] = useState<RunSummary[] | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<ExecutionRun | null>(null)
  const [listError, setListError] = useState(false)
  const [listAttempt, setListAttempt] = useState(0)
  const [detailError, setDetailError] = useState(false)
  const [detailAttempt, setDetailAttempt] = useState(0)
  const endpoint = `/travel-agent/sessions/${encodeURIComponent(sessionId)}/runs`
  const streamedRun = execution?.run
  const records = streamedRun
    ? [streamedRun, ...(runs ?? []).filter((run) => run.id !== streamedRun.id)].sort((a, b) =>
        b.started_at.localeCompare(a.started_at),
      )
    : (runs ?? [])
  const current = records.find((item) => selected === item.id) ?? records[0]
  const currentId = current?.id
  const selectedExecution = streamedRun?.id === currentId ? execution : null
  const streamedDetail = selectedExecution?.disconnected ? null : selectedExecution?.run
  const hasStreamedDetail = Boolean(streamedDetail)
  const fetchedDetail = detail?.id === currentId ? detail : null
  const currentDetail = streamedDetail ?? fetchedDetail ?? selectedExecution?.run
  const currentStatus = currentDetail?.status ?? current?.status

  useEffect(() => {
    let active = true
    setListError(false)
    api<RunSummary[]>(endpoint)
      .then((result) => {
        if (active) setRuns(result)
      })
      .catch(() => {
        if (active) setListError(true)
      })
    return () => {
      active = false
    }
  }, [endpoint, listAttempt])

  useEffect(() => {
    // 聊天流已提供本轮详情时，打开执行过程也无需再请求该轮详情。
    if (!currentId || hasStreamedDetail) return
    let active = true
    setDetailError(false)
    api<ExecutionRun>(`${endpoint}/${currentId}`)
      .then((result) => {
        if (active) setDetail(result)
      })
      .catch(() => {
        if (active) setDetailError(true)
      })
    return () => {
      active = false
    }
  }, [endpoint, currentId, hasStreamedDetail, detailAttempt])

  return (
    <section className="assistant-settings-content process-content" aria-label="执行过程">
      {listError && (
        <div>
          <p className="process-error" role="status">
            暂时无法读取执行过程。
          </p>
          <button
            type="button"
            className="assistant-settings-secondary"
            onClick={() => setListAttempt((previous) => previous + 1)}
          >
            重试
          </button>
        </div>
      )}
      {!runs && !current && !listError && <p role="status">正在读取执行过程</p>}
      {runs && !current && <p className="process-run-meta">此会话暂无执行记录。</p>}
      {current && currentStatus && (
        <article className="process-run-detail" aria-labelledby="process-run-heading">
          <div className="process-detail-header">
            <h2 id="process-run-heading">本轮执行</h2>
            <span className="process-status" data-status={currentStatus}>
              {statusText[currentStatus]}
            </span>
            {currentDetail?.status === 'running' && !hasStreamedDetail && !detailError && (
              <button
                type="button"
                className="assistant-settings-secondary"
                onClick={() => setDetailAttempt((previous) => previous + 1)}
              >
                刷新详情
              </button>
            )}
            {records.length > 1 && (
              <select
                className="process-round-select"
                aria-label="查看执行轮次"
                value={current.id}
                onChange={(event) => setSelected(event.target.value)}
              >
                {records.map((run, index) => (
                  <option key={run.id} value={run.id}>
                    第 {records.length - index} 轮
                  </option>
                ))}
              </select>
            )}
          </div>
          {!hasStreamedDetail && detailError && (
            <div>
              <p className="process-error" role="alert">
                暂时无法读取本轮详情。
              </p>
              <button
                type="button"
                className="assistant-settings-secondary"
                onClick={() => setDetailAttempt((previous) => previous + 1)}
              >
                重试
              </button>
            </div>
          )}
          {currentDetail ? (
            <RunDetails key={currentDetail.id} run={currentDetail} />
          ) : (
            !detailError && <p role="status">正在读取本轮详情</p>
          )}
        </article>
      )}
    </section>
  )
}
