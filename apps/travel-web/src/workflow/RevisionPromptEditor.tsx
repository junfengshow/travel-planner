import { Pending } from '../ui/Pending'
import { Alert, Button, Input } from 'antd'
import { Check, FileText, RefreshCw, RotateCcw, Save } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api'

type RevisionPrompt = {
  content: string
  default_content: string
  max_length: number
  model_enabled: boolean
}

const promptPath = '/settings/prompts/revision'

export function RevisionPromptEditor() {
  const [prompt, setPrompt] = useState<RevisionPrompt | null>(null)
  const [draft, setDraft] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const content = draft.trim()
  const canSave = !!prompt && !!content && content !== prompt.content && !saving

  useEffect(() => {
    let active = true
    api<RevisionPrompt>(promptPath)
      .then((result) => {
        if (!active) return
        setPrompt(result)
        setDraft(result.content)
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message)
      })
    return () => {
      active = false
    }
  }, [attempt])

  function edit(value: string) {
    setDraft(value)
    setSaved(false)
    setError('')
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!prompt || !canSave) return
    setSaving(true)
    setError('')
    try {
      // 保存默认文本时清除覆盖值，使后续调用沿用内置提示词。
      const result = await api<RevisionPrompt>(
        promptPath,
        { content: content === prompt.default_content ? null : content },
        'PUT',
      )
      setPrompt(result)
      setDraft(result.content)
      setSaved(true)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="grid gap-3" aria-labelledby="revision-prompt-title">
      <div className="section-line">
        <h3 id="revision-prompt-title">系统提示词</h3>
        <span className="section-icon">
          <FileText size={18} aria-hidden="true" />
        </span>
      </div>
      {!prompt && !error && <Pending>正在读取提示词</Pending>}
      {error && (
        <Alert
          type="error"
          title={error}
          showIcon
          action={
            !prompt && (
              <Button
                size="small"
                type="link"
                icon={<RefreshCw size={14} />}
                onClick={() => {
                  setError('')
                  setAttempt((current) => current + 1)
                }}
              >
                重试
              </Button>
            )
          }
        />
      )}
      {prompt && (
        <form className="grid gap-3" onSubmit={save}>
          <div className="grid gap-2">
            <div className="section-line flex-wrap">
              <label htmlFor="revision-system-prompt">解析修改指令</label>
              {!prompt.model_enabled && <span className="muted">配置 LLM 后生效</span>}
            </div>
            <Input.TextArea
              id="revision-system-prompt"
              aria-describedby="revision-prompt-context"
              rows={10}
              value={draft}
              maxLength={prompt.max_length}
              disabled={saving}
              required
              spellCheck={false}
              onChange={(event) => edit(event.currentTarget.value)}
            />
            <p id="revision-prompt-context" className="muted">
              调用时会追加当前行程的候选项。
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-t-line pt-3">
            <Button
              type="link"
              icon={<RotateCcw size={15} />}
              disabled={saving || draft === prompt.default_content}
              onClick={() => edit(prompt.default_content)}
            >
              填入默认提示词
            </Button>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className="inline-flex items-center gap-1 text-[12px] text-[#1a624a]"
                role="status"
              >
                {saved && (
                  <>
                    <Check size={15} /> 已保存
                  </>
                )}
              </span>
              <Button
                type="primary"
                htmlType="submit"
                icon={<Save size={16} />}
                loading={saving}
                disabled={!canSave}
              >
                {saving ? '正在保存' : '保存提示词'}
              </Button>
            </div>
          </div>
        </form>
      )}
    </section>
  )
}
