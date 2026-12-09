import { Save } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api } from '../../api'
import { agentEndpoint, type AgentPrompt } from './types'

export function AgentPromptEditor({
  initialPrompts,
  modelEnabled,
}: {
  initialPrompts: AgentPrompt[]
  modelEnabled: boolean
}) {
  const [prompts, setPrompts] = useState(initialPrompts)
  const [selected, setSelected] = useState<AgentPrompt['id']>('planning')
  const [drafts, setDrafts] = useState<Partial<Record<AgentPrompt['id'], string>>>({})
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const prompt = prompts.find((entry) => entry.id === selected)
  if (!prompt) return null
  const content = drafts[prompt.id] ?? prompt.content
  const dirty = content.trim() !== prompt.content

  function edit(value: string) {
    setDrafts((previous) => ({ ...previous, [selected]: value }))
    setSaved(false)
    setError('')
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (saving || !dirty || !content.trim()) return
    setSaving(true)
    setSaved(false)
    setError('')
    try {
      const updated = await api<AgentPrompt>(
        `${agentEndpoint}/prompts/${selected}`,
        { content },
        'PUT',
      )
      setPrompts((entries) => entries.map((entry) => (entry.id === updated.id ? updated : entry)))
      setDrafts((entries) => ({ ...entries, [updated.id]: updated.content }))
      setSaved(true)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : '暂时无法保存提示词。')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section
      className="agent-details-panel agent-prompt-panel"
      aria-labelledby="agent-prompt-heading"
    >
      <h2 id="agent-prompt-heading" tabIndex={-1}>
        Agent 提示词
      </h2>
      <div className="agent-prompt-tabs" role="group" aria-label="选择提示词">
        {prompts.map((entry) => (
          <button
            key={entry.id}
            type="button"
            aria-pressed={selected === entry.id}
            disabled={saving}
            onClick={() => {
              setSelected(entry.id)
              setSaved(false)
              setError('')
            }}
          >
            {entry.name}
          </button>
        ))}
      </div>
      <form onSubmit={save}>
        <div className="agent-prompt-caption">
          <label htmlFor="agent-prompt-content">{prompt.name}</label>
          <span>{dirty ? '有未保存修改' : prompt.customized ? '已自定义' : '默认'}</span>
        </div>
        <p id="agent-prompt-scope">
          {prompt.id === 'planning' ? '用于生成行程和聊天。' : '聊天时追加到规划提示词后。'}
          {!modelEnabled && '启用模型后应用提示词。'}
        </p>
        <textarea
          id="agent-prompt-content"
          aria-describedby="agent-prompt-scope"
          rows={10}
          maxLength={16000}
          required
          value={content}
          readOnly={saving}
          onChange={(event) => edit(event.target.value)}
        />
        <div className="agent-prompt-actions">
          <button
            type="button"
            onClick={() => edit(prompt.default_content)}
            disabled={saving || content === prompt.default_content}
          >
            填入默认提示词
          </button>
          <button type="submit" disabled={saving || !dirty || !content.trim()}>
            <Save aria-hidden="true" /> {saving ? '正在保存' : '保存提示词'}
          </button>
          {saved && <span role="status">已保存，下次模型调用生效。</span>}
        </div>
        {error && (
          <p className="assistant-settings-error" role="alert">
            {error}
          </p>
        )}
      </form>
    </section>
  )
}
