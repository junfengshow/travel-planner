import { Pending } from '../ui/Pending'
import { useEffect, useState, type FormEvent } from 'react'
import { Alert, Button, Input, Modal, Select } from 'antd'
import { api } from '../api'
import CaseAssertionFields from './CaseAssertionFields'
import type { CaseDefinition, CaseDraft, CaseOptions } from './types'

const casesPath = '/evaluations/cases'

type Editor = { draft: CaseDraft; options: CaseOptions; revision?: number }

function blankCase(options: CaseOptions): CaseDraft {
  return {
    title: '',
    scenario: 'normal-plan',
    origin: options.origins[0],
    days: 4,
    travelers: 2,
    budget_yuan: null,
    edit_text: null,
    assertions: [],
  }
}

export default function CaseEditor({
  caseId,
  onClose,
  onSave,
}: {
  caseId: string | null
  onClose: () => void
  onSave: (entry: CaseDefinition) => void
}) {
  const [editor, setEditor] = useState<Editor | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const path = caseId ? `${casesPath}/${encodeURIComponent(caseId)}` : casesPath

  useEffect(() => {
    let active = true
    Promise.all([
      api<CaseOptions>(`${casesPath}/options`),
      caseId ? api<CaseDefinition>(path) : Promise.resolve(null),
    ])
      .then(([options, entry]) => {
        if (!active) return
        if (entry) {
          const { id: _id, revision, ...draft } = entry
          setEditor({ draft, options, revision })
        } else {
          setEditor({ draft: blankCase(options), options })
        }
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message)
      })
    return () => {
      active = false
    }
  }, [caseId, path, attempt])

  function update(changes: Partial<CaseDraft>) {
    setEditor((current) => current && { ...current, draft: { ...current.draft, ...changes } })
  }

  function changeScenario(scenario: string) {
    if (!editor) return
    update({
      scenario,
      budget_yuan: null,
      edit_text: null,
      travelers: scenario === 'missing-requirements' ? 2 : editor.draft.travelers,
      assertions: editor.draft.assertions.filter(
        (assertion) =>
          (assertion.field === 'question_count') === (scenario === 'missing-requirements'),
      ),
    })
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editor || saving) return
    const { draft, revision } = editor
    if (!draft.title.trim()) {
      setError('请填写用例名称。')
      return
    }
    if (draft.scenario === 'custom-plan' && !draft.assertions.length) {
      setError('请添加至少一条断言。')
      return
    }
    setSaving(true)
    setError('')
    try {
      const input = {
        ...draft,
        title: draft.title.trim(),
        edit_text: draft.edit_text?.trim() || null,
        revision,
      }
      const result = await api<CaseDefinition>(path, input, caseId ? 'PUT' : 'POST')
      onSave(result)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setSaving(false)
    }
  }

  const draft = editor?.draft
  const options = editor?.options
  const missing = draft?.scenario === 'missing-requirements'
  const scenario = options?.scenarios.find((entry) => entry.value === draft?.scenario)

  return (
    <Modal
      open
      title={caseId ? '编辑用例' : '新增用例'}
      width={620}
      footer={null}
      closable={!saving}
      keyboard={!saving}
      mask={{ closable: false }}
      onCancel={onClose}
    >
      {error && <Alert type="error" showIcon title={error} className="mt-3" />}
      {!editor && !error && <Pending className="mt-3">正在读取用例</Pending>}
      {!editor && error && (
        <Button
          onClick={() => {
            setError('')
            setAttempt(attempt + 1)
          }}
        >
          重试
        </Button>
      )}
      {draft && options && (
        <form className="case-editor" onSubmit={save}>
          <div className="case-editor-fields">
            <label className="col-span-full">
              用例名称
              <Input
                value={draft.title}
                onChange={(event) => update({ title: event.target.value })}
                maxLength={100}
                required
                disabled={saving}
              />
            </label>
            <label>
              场景
              <Select<string>
                aria-label="场景"
                value={draft.scenario}
                onChange={changeScenario}
                disabled={saving}
                options={options.scenarios}
              />
            </label>
            <label>
              出发地
              <Select<string>
                aria-label="出发地"
                value={draft.origin}
                onChange={(origin) => update({ origin })}
                disabled={saving}
                options={options.origins.map((origin) => ({ value: origin, label: origin }))}
              />
            </label>
            {!missing && (
              <>
                <label>
                  行程天数
                  <Select<number>
                    aria-label="行程天数"
                    value={draft.days}
                    onChange={(days) => update({ days })}
                    disabled={saving}
                    options={[3, 4, 5].map((days) => ({ value: days, label: `${days} 天` }))}
                  />
                </label>
                <label>
                  人数
                  <Input
                    type="number"
                    min={1}
                    max={20}
                    required
                    value={draft.travelers ?? ''}
                    onChange={(event) =>
                      update({ travelers: event.target.value ? event.target.valueAsNumber : null })
                    }
                    disabled={saving}
                  />
                </label>
                <label>
                  总预算（元）
                  <Input
                    type="number"
                    min={1}
                    max={1000000}
                    placeholder={String(scenario?.budget_yuan ?? '')}
                    value={draft.budget_yuan ?? ''}
                    onChange={(event) =>
                      update({
                        budget_yuan: event.target.value ? event.target.valueAsNumber : null,
                      })
                    }
                    disabled={saving}
                  />
                </label>
              </>
            )}
            {draft.scenario === 'locked-flight-edit' && (
              <label className="col-span-full">
                修改指令
                <Input.TextArea
                  rows={2}
                  value={draft.edit_text ?? ''}
                  maxLength={300}
                  placeholder={options.default_edit_text}
                  onChange={(event) => update({ edit_text: event.target.value })}
                  disabled={saving}
                />
              </label>
            )}
          </div>
          <CaseAssertionFields
            assertions={draft.assertions}
            fields={options.assertions.filter(
              (field) => (field.field === 'question_count') === missing,
            )}
            disabled={saving}
            onChange={(assertions) => update({ assertions })}
          />
          <div className="case-editor-actions">
            <Button onClick={onClose} disabled={saving}>
              取消
            </Button>
            <Button type="primary" htmlType="submit" disabled={saving}>
              {saving ? '正在保存' : '保存用例'}
            </Button>
          </div>
        </form>
      )}
    </Modal>
  )
}
