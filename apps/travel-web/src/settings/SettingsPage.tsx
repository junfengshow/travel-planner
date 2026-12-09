import { Pending } from '../ui/Pending'
import { useEffect, useState, type FormEvent } from 'react'
import { Alert, Button, Input } from 'antd'
import { Check, RefreshCw, Save, SlidersHorizontal } from 'lucide-react'
import { api } from '../api'
import LangfuseSettings from './LangfuseSettings'
import './settings.css'

interface LLMSettings {
  base_url: string
  model: string
  key_configured: boolean
}

const settingsPath = '/settings/llm'

function urlOrigin(value: string) {
  try {
    return new URL(value).origin
  } catch {
    return null
  }
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<LLMSettings | null>(null)
  const [savedBaseUrl, setSavedBaseUrl] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [clearKey, setClearKey] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const addressChanged = urlOrigin(settings?.base_url ?? '') !== urlOrigin(savedBaseUrl)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    api<LLMSettings>(settingsPath)
      .then((result) => {
        if (!active) return
        setSettings(result)
        setSavedBaseUrl(result.base_url)
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [attempt])

  function editField(field: 'base_url' | 'model', value: string) {
    if (settings) setSettings({ ...settings, [field]: value })
    setSaved(false)
  }

  function toggleClear() {
    setClearKey(!clearKey)
    setApiKey('')
    setSaved(false)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!settings || saving) return
    setSaving(true)
    setError('')
    setSaved(false)
    try {
      // 留空时不提交 Key 字段；仅在用户选择清除时发送 null。
      const key = clearKey ? { api_key: null } : apiKey.trim() ? { api_key: apiKey.trim() } : {}
      const result = await api<LLMSettings>(settingsPath, {
        base_url: settings.base_url.trim(),
        model: settings.model.trim(),
        ...key,
      })
      setSettings(result)
      setSavedBaseUrl(result.base_url)
      setApiKey('')
      setClearKey(false)
      setSaved(true)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <div className="page-heading">
        <h1>配置</h1>
      </div>
      <section className="panel settings-panel" aria-labelledby="llm-title">
        <div className="section-line mb-4">
          <h2 id="llm-title">LLM 配置</h2>
          <span className="section-icon">
            <SlidersHorizontal size={18} />
          </span>
        </div>
        {loading && <Pending className="mt-3">正在读取配置</Pending>}
        {error && <Alert type="error" showIcon title={error} className="mt-3" />}
        {!loading && !settings && (
          <Button onClick={() => setAttempt(attempt + 1)}>
            <RefreshCw size={15} /> 重试
          </Button>
        )}
        {settings && (
          <form className="settings-form" onSubmit={save} autoComplete="off">
            <div className="grid grid-cols-1 gap-2">
              <label htmlFor="llm-address">LLM 地址</label>
              <Input
                id="llm-address"
                type="url"
                value={settings.base_url}
                onChange={(event) => editField('base_url', event.target.value)}
                placeholder="https://api.example.com/v1"
                maxLength={2083}
                disabled={saving}
              />
            </div>
            <div className="grid grid-cols-1 gap-2">
              <label htmlFor="llm-model">模型</label>
              <Input
                id="llm-model"
                value={settings.model}
                onChange={(event) => editField('model', event.target.value)}
                placeholder="模型名称或 ID"
                maxLength={200}
                disabled={saving}
              />
            </div>
            <div className="grid grid-cols-1 gap-2">
              <div className="section-line">
                <label htmlFor="llm-key">LLM Key</label>
                <span className="text-[12px] text-muted">
                  {clearKey || (settings.key_configured && addressChanged)
                    ? '待更新'
                    : settings.key_configured
                      ? '已配置'
                      : '未配置'}
                </span>
              </div>
              <Input.Password
                id="llm-key"
                autoComplete="new-password"
                value={apiKey}
                onChange={(event) => {
                  setApiKey(event.target.value)
                  setSaved(false)
                }}
                maxLength={4096}
                disabled={saving || clearKey}
                placeholder={
                  clearKey
                    ? '保存后清除'
                    : settings.key_configured
                      ? '留空保留当前 Key'
                      : '输入 API Key'
                }
              />
              {settings.key_configured && (
                <Button
                  type="link"
                  size="small"
                  className="justify-self-start"
                  onClick={toggleClear}
                  disabled={saving}
                >
                  {clearKey ? '撤销清除' : '清除 Key'}
                </Button>
              )}
            </div>
            <div className="section-line settings-actions">
              <span
                className="inline-flex items-center gap-[5px] text-[13px] text-[#1a624a]"
                role="status"
              >
                {saved && (
                  <>
                    <Check size={15} /> 配置已保存
                  </>
                )}
              </span>
              <Button type="primary" htmlType="submit" loading={saving}>
                <Save size={16} /> {saving ? '正在保存' : '保存配置'}
              </Button>
            </div>
          </form>
        )}
      </section>
      <LangfuseSettings />
    </>
  )
}
