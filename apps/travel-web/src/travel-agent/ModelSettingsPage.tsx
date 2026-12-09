import { Save, Settings2 } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api'

interface ModelSettings {
  base_url: string
  model: string
  key_configured: boolean
  enabled: boolean
}

const endpoint = '/travel-agent/settings/model'

function origin(value: string) {
  try {
    return new URL(value).origin
  } catch {
    return ''
  }
}

export function ModelSettingsPage({ onSave }: { onSave: () => void }) {
  const [settings, setSettings] = useState<ModelSettings | null>(null)
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [key, setKey] = useState('')
  const [clearKey, setClearKey] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const changedOrigin = settings && origin(baseUrl) !== origin(settings.base_url)

  useEffect(() => {
    let active = true
    api<ModelSettings>(endpoint)
      .then((result) => {
        if (!active) return
        setSettings(result)
        setBaseUrl(result.base_url)
        setModel(result.model)
      })
      .catch(() => {
        if (active) setError('无法读取模型配置，请重试。')
      })
    return () => {
      active = false
    }
  }, [attempt])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    setSaving(true)
    setError('')
    setSaved(false)
    // 留空保留同源密钥，只有明确清除才发送 null。
    const apiKey = clearKey ? { api_key: null } : key.trim() ? { api_key: key.trim() } : {}
    try {
      const result = await api<ModelSettings>(
        endpoint,
        { base_url: baseUrl, model, ...apiKey },
        'PUT',
      )
      setSettings(result)
      setBaseUrl(result.base_url)
      setModel(result.model)
      setKey('')
      setClearKey(false)
      setSaved(true)
      onSave()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : '无法保存模型配置，请重试。')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section
      className="travel-agent-page assistant-settings"
      aria-labelledby="assistant-model-title"
    >
      <header className="chat-header">
        <span className="chat-avatar" aria-hidden="true">
          <Settings2 />
        </span>
        <div>
          <h1 id="assistant-model-title">模型配置</h1>
          {settings && <p>{settings.enabled ? 'AI 规划已启用' : '使用本地规划'}</p>}
        </div>
      </header>
      <div className="assistant-settings-content">
        {error && (
          <p className="assistant-settings-error" role="alert">
            {error}
          </p>
        )}
        {!settings && !error && <p role="status">正在读取配置</p>}
        {!settings && error && (
          <button
            type="button"
            className="assistant-settings-secondary"
            onClick={() => {
              setError('')
              setAttempt((value) => value + 1)
            }}
          >
            重试
          </button>
        )}
        {settings && (
          <form
            className="assistant-settings-form"
            onSubmit={save}
            onChange={() => setSaved(false)}
            autoComplete="off"
          >
            <fieldset disabled={saving}>
              <label htmlFor="assistant-model-url">模型地址</label>
              <input
                id="assistant-model-url"
                type="url"
                value={baseUrl}
                onChange={(event) => {
                  setBaseUrl(event.target.value)
                  setClearKey(false)
                }}
                placeholder="https://api.example.com/v1"
                maxLength={2083}
              />
              <label htmlFor="assistant-model-id">模型 ID</label>
              <input
                id="assistant-model-id"
                value={model}
                onChange={(event) => setModel(event.target.value)}
                placeholder="例如 deepseek-flash"
                maxLength={200}
              />
              <label htmlFor="assistant-model-key">
                API Key{' '}
                <span>
                  {changedOrigin || clearKey
                    ? '待更新'
                    : settings.key_configured
                      ? '已配置'
                      : '未配置'}
                </span>
              </label>
              <input
                id="assistant-model-key"
                type="password"
                autoComplete="new-password"
                value={key}
                onChange={(event) => setKey(event.target.value)}
                placeholder={
                  clearKey
                    ? '保存后清除'
                    : settings.key_configured && !changedOrigin
                      ? '留空保留当前 Key'
                      : '输入 API Key'
                }
                maxLength={4096}
                disabled={clearKey}
              />
              {settings.key_configured && !changedOrigin && (
                <label className="assistant-clear-key">
                  <input
                    type="checkbox"
                    checked={clearKey}
                    onChange={(event) => {
                      setClearKey(event.target.checked)
                      setKey('')
                    }}
                  />{' '}
                  清除已保存的 Key
                </label>
              )}
              <div className="assistant-settings-actions">
                <button type="submit">
                  <Save aria-hidden="true" />
                  {saving ? '正在保存' : '保存配置'}
                </button>
                {saved && <span role="status">配置已保存</span>}
              </div>
            </fieldset>
          </form>
        )}
      </div>
    </section>
  )
}
