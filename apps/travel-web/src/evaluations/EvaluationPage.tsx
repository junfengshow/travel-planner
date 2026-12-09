import { Pending } from '../ui/Pending'
import { Alert, Button, Checkbox, Select } from 'antd'
import { useEffect, useState } from 'react'
import { Play } from 'lucide-react'
import { WorkspaceLink, type Navigate } from '../admin/AdminShell'
import { api } from '../api'
import EvaluationCaseList from './EvaluationCaseList'
import { evaluationLabel, EvaluationReport } from './EvaluationReport'
import type { EvaluationCase, EvaluationRun, EvaluationSummary } from './types'
import './evaluation.css'

const casesPath = '/evaluations/cases'
const runsPath = '/evaluations/runs'

type Catalogue = {
  cases: EvaluationCase[]
  history: EvaluationSummary[]
  judgeModel: string | null
  langfuseConfigured: boolean
}

export default function EvaluationPage({ onNavigate }: { onNavigate: Navigate }) {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null)
  const [selected, setSelected] = useState('')
  const [report, setReport] = useState<EvaluationRun | null>(null)
  const [loadingError, setLoadingError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [runError, setRunError] = useState('')
  const [loadAttempt, setLoadAttempt] = useState(0)
  const [detailAttempt, setDetailAttempt] = useState(0)
  const [running, setRunning] = useState(false)
  const [useJudge, setUseJudge] = useState(false)
  const [useLangfuse, setUseLangfuse] = useState(false)

  useEffect(() => {
    let active = true
    Promise.all([
      api<EvaluationCase[]>(casesPath),
      api<EvaluationSummary[]>(runsPath),
      api<{ model: string | null }>('/evaluations/judge'),
      api<{ configured: boolean }>('/evaluations/langfuse'),
    ])
      .then(([cases, history, judge, langfuse]) => {
        if (!active) return
        setCatalogue({
          cases,
          history,
          judgeModel: judge.model,
          langfuseConfigured: langfuse.configured,
        })
        setSelected(history[0]?.id ?? '')
      })
      .catch((failure: Error) => {
        if (active) setLoadingError(failure.message)
      })
    return () => {
      active = false
    }
  }, [loadAttempt])

  useEffect(() => {
    if (!selected || report?.id === selected) return
    let active = true
    api<EvaluationRun>(`${runsPath}/${encodeURIComponent(selected)}`)
      .then((run) => {
        if (active) setReport(run)
      })
      .catch((failure: Error) => {
        if (active) setDetailError(failure.message)
      })
    return () => {
      active = false
    }
  }, [selected, report?.id, detailAttempt])

  async function runCases(caseId?: string) {
    if (!catalogue || running) return
    setRunning(true)
    setRunError('')
    try {
      const run = await api<EvaluationRun>(runsPath, {
        case_ids: caseId ? [caseId] : undefined,
        judge: useJudge,
        langfuse: useLangfuse,
      })
      setCatalogue(
        (current) => current && { ...current, history: [run, ...current.history].slice(0, 20) },
      )
      setReport(run)
      setDetailError('')
      setSelected(run.id)
    } catch (failure) {
      setRunError((failure as Error).message)
    } finally {
      setRunning(false)
    }
  }

  const current = report?.id === selected ? report : null
  return (
    <>
      <div className="page-heading page-heading--actions">
        <h1>评测集</h1>
        <div className="evaluation-actions">
          <Checkbox
            className="evaluation-toggle"
            title={
              catalogue && !catalogue.langfuseConfigured ? '请先配置 Langfuse 项目密钥' : undefined
            }
            checked={useLangfuse}
            disabled={!catalogue?.langfuseConfigured || running}
            onChange={(event) => setUseLangfuse(event.target.checked)}
          >
            记录到 Langfuse
          </Checkbox>
          {catalogue && !catalogue.langfuseConfigured && (
            <WorkspaceLink page={{ name: 'settings' }} onNavigate={onNavigate} buttonType="link">
              配置 Langfuse
            </WorkspaceLink>
          )}
          <Checkbox
            className="evaluation-toggle"
            checked={useJudge}
            disabled={!catalogue?.judgeModel || running}
            onChange={(event) => setUseJudge(event.target.checked)}
          >
            LLM 裁判
          </Checkbox>
          {catalogue?.judgeModel && (
            <span className="muted max-w-40 truncate">{catalogue.judgeModel}</span>
          )}
          {catalogue && !catalogue.judgeModel && (
            <WorkspaceLink page={{ name: 'settings' }} onNavigate={onNavigate} buttonType="link">
              配置 LLM
            </WorkspaceLink>
          )}
          <Button
            type="primary"
            disabled={!catalogue?.cases.length || running}
            onClick={() => void runCases()}
          >
            <Play size={16} /> 运行全部
          </Button>
        </div>
      </div>
      {!catalogue && !loadingError && <Pending className="mt-3">正在读取评测集</Pending>}
      {loadingError && (
        <Alert
          type="error"
          showIcon
          title={loadingError}
          action={
            <Button
              type="link"
              size="small"
              onClick={() => {
                setLoadingError('')
                setLoadAttempt((value) => value + 1)
              }}
            >
              重试
            </Button>
          }
          className="mb-3"
        />
      )}
      {running && (
        <Pending className="mt-3 mb-3">
          {useJudge ? '正在运行评测与裁判评分' : '正在运行评测'}
          {useLangfuse && '并同步 Langfuse'}
        </Pending>
      )}
      {runError && <Alert type="error" showIcon title={runError} className="mb-3" />}
      {catalogue && (
        <div className="evaluation-layout">
          <EvaluationCaseList
            cases={catalogue.cases}
            results={current?.results ?? []}
            running={running}
            onRun={(id) => void runCases(id)}
            onChange={(update) =>
              setCatalogue((previous) => previous && { ...previous, cases: update(previous.cases) })
            }
          />
          <section className="panel evaluation-panel" aria-labelledby="evaluation-results-title">
            <div className="section-line evaluation-heading">
              <h2 id="evaluation-results-title">评测结果</h2>
              {catalogue.history.length > 0 && (
                <label className="evaluation-history">
                  <span>运行记录</span>
                  <Select<string>
                    size="small"
                    aria-label="运行记录"
                    value={selected}
                    onChange={(value) => {
                      setDetailError('')
                      setSelected(value)
                    }}
                    options={catalogue.history.map((entry) => ({
                      value: entry.id,
                      label: evaluationLabel(entry),
                    }))}
                  />
                </label>
              )}
            </div>
            {current && <EvaluationReport key={current.id} run={current} />}
            {selected && !current && !detailError && (
              <Pending className="mt-3">正在读取评测结果</Pending>
            )}
            {detailError && (
              <Alert
                type="error"
                showIcon
                title={detailError}
                action={
                  <Button
                    type="link"
                    size="small"
                    onClick={() => {
                      setDetailError('')
                      setDetailAttempt((value) => value + 1)
                    }}
                  >
                    重试
                  </Button>
                }
                className="mt-3"
              />
            )}
            {!selected && <p className="muted evaluation-empty">暂无评测记录</p>}
          </section>
        </div>
      )}
    </>
  )
}
