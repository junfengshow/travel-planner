import { useState } from 'react'
import { Alert, Button, Popconfirm } from 'antd'
import { Pencil, Play, Plus, Trash2 } from 'lucide-react'
import { deleteApi } from '../api'
import CaseEditor from './CaseEditor'
import { CaseStatusTag } from './EvaluationReport'
import type { CaseResult, EvaluationCase } from './types'

type CaseListUpdate = (cases: EvaluationCase[]) => EvaluationCase[]

export default function EvaluationCaseList({
  cases,
  results,
  running,
  onRun,
  onChange,
}: {
  cases: EvaluationCase[]
  results: CaseResult[]
  running: boolean
  onRun: (id: string) => void
  onChange: (update: CaseListUpdate) => void
}) {
  const [editor, setEditor] = useState<{ id: string | null } | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')
  const statuses = new Map(results.map((result) => [result.case.id, result]))
  const disabled = running || deleting

  async function remove(entry: EvaluationCase) {
    setDeleting(true)
    setError('')
    try {
      await deleteApi(
        `/evaluations/cases/${encodeURIComponent(entry.id)}?revision=${entry.revision}`,
      )
      onChange((current) => current.filter((item) => item.id !== entry.id))
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <>
      <section className="panel evaluation-panel" aria-labelledby="evaluation-cases-title">
        <div className="section-line evaluation-heading">
          <h2 id="evaluation-cases-title">评测用例</h2>
          <Button disabled={disabled} onClick={() => setEditor({ id: null })}>
            <Plus size={15} /> 新增用例
          </Button>
        </div>
        {error && <Alert type="error" showIcon title={error} className="evaluation-case-error" />}
        {cases.length === 0 && <p className="muted evaluation-empty">暂无评测用例</p>}
        <ul className="evaluation-cases">
          {cases.map((entry) => {
            const result = statuses.get(entry.id)
            return (
              <li key={entry.id}>
                <div className="evaluation-case-title">
                  <strong>{entry.title}</strong>
                  {result && (result.case.revision ?? 1) === entry.revision && (
                    <CaseStatusTag status={result.status} />
                  )}
                </div>
                <div className="evaluation-case-actions">
                  <Button
                    type="link"
                    size="small"
                    aria-label={`运行${entry.title}`}
                    disabled={disabled}
                    onClick={() => onRun(entry.id)}
                  >
                    <Play size={14} /> 运行
                  </Button>
                  <Button
                    type="text"
                    size="small"
                    aria-label={`编辑${entry.title}`}
                    title="编辑"
                    disabled={disabled}
                    onClick={() => setEditor({ id: entry.id })}
                  >
                    <Pencil size={15} />
                  </Button>
                  <Popconfirm
                    title={`删除「${entry.title}」？`}
                    description="历史报告仍可查看。"
                    okText="删除"
                    cancelText="取消"
                    okButtonProps={{ danger: true }}
                    onConfirm={() => remove(entry)}
                  >
                    <Button
                      type="text"
                      size="small"
                      aria-label={`删除${entry.title}`}
                      title="删除"
                      disabled={disabled}
                    >
                      <Trash2 size={15} />
                    </Button>
                  </Popconfirm>
                </div>
              </li>
            )
          })}
        </ul>
      </section>
      {editor && (
        <CaseEditor
          caseId={editor.id}
          onClose={() => setEditor(null)}
          onSave={({ id, title, revision }) => {
            const info = { id, title, revision }
            onChange((current) =>
              current.some((entry) => entry.id === id)
                ? current.map((entry) => (entry.id === id ? info : entry))
                : [...current, info],
            )
            setEditor(null)
          }}
        />
      )}
    </>
  )
}
