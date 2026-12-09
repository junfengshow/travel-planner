import { Pending } from '../ui/Pending'
import { useEffect, useState, type FormEvent } from 'react'
import { Alert, Button, Input } from 'antd'
import { Check, RefreshCw, Save } from 'lucide-react'
import { api } from '../api'

type ConnectionSettings = {
  address_configured: boolean
  configured: boolean
}

const settingsPath = '/settings/langfuse'

export default function LangfuseSettings() {
  const [settings, setSettings] = useState<ConnectionSettings | null>(null)
  const [baseUrl, setBaseUrl] = useState('')
  const [publicKey, setPublicKey] = useState('')
  const [secretKey, setSecretKey] = useState('')
  const [clearKeys, setClearKeys] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [error, setError] = useState('')
  const [status, setStatus] = useState<'saved' | 'connected' | null>(null)
  const [attempt, setAttempt] = useState(0)
  const busy = saving || testing
  const usesSavedAddress = !baseUrl.trim() && settings?.address_configured
  const canTest = settings?.configured && usesSavedAddress && !publicKey && !secretKey && !clearKeys

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    api<ConnectionSettings>(settingsPath)
      .then((response) => {
        if (!active) return
        setSettings(response)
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

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!settings || busy) return
    setSaving(true)
    setStatus(null)
    setError('')
    try {
      const result = await api<ConnectionSettings>(settingsPath, {
        base_url: baseUrl.trim() || undefined,
        public_key: publicKey.trim() || undefined,
        secret_key: secretKey.trim() || undefined,
        clear_keys: clearKeys,
      })
      setSettings(result)
      setBaseUrl('')
      setPublicKey('')
      setSecretKey('')
      setClearKeys(false)
      setStatus('saved')
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function testConnection() {
    if (!canTest || busy) return
    setTesting(true)
    setError('')
    setStatus(null)
    try {
      await api<{ connected: boolean }>(`${settingsPath}/test`, {})
      setStatus('connected')
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setTesting(false)
    }
  }

  function toggleClear() {
    setClearKeys(!clearKeys)
    setPublicKey('')
    setSecretKey('')
    setStatus(null)
  }

  const keyPlaceholder = clearKeys
    ? '保存后清除'
    : settings?.configured && usesSavedAddress
      ? '两项留空保留现有密钥'
      : null

  return (
    <section className="panel settings-panel" aria-labelledby="langfuse-title">
      <div className="section-line mb-4">
        <h2 id="langfuse-title">Langfuse 配置</h2>
        {settings && (
          <span className="text-[12px] text-muted">
            {clearKeys ? '待清除' : settings.configured ? '已保存密钥' : '未配置'}
          </span>
        )}
      </div>
      {loading && <Pending className="mt-3">正在读取 Langfuse 配置</Pending>}
      {error && <Alert type="error" showIcon title={error} className="mt-3" />}
      {!loading && !settings && (
        <Button onClick={() => setAttempt(attempt + 1)}>
          <RefreshCw size={15} /> 重试
        </Button>
      )}
      {settings && (
        <form className="settings-form" onSubmit={save} autoComplete="off">
          <div className="grid grid-cols-1 gap-2">
            <label htmlFor="langfuse-address">服务地址</label>
            <Input.Password
              id="langfuse-address"
              autoComplete="off"
              required={!settings.address_configured}
              placeholder={
                settings.address_configured ? '留空保留已保存地址' : '输入 Langfuse 服务地址'
              }
              value={baseUrl}
              onChange={(event) => {
                setBaseUrl(event.target.value)
                setStatus(null)
              }}
              maxLength={2083}
              disabled={busy}
            />
          </div>
          <div className="grid grid-cols-1 gap-2">
            <label htmlFor="langfuse-public-key">Public Key</label>
            <Input.Password
              id="langfuse-public-key"
              autoComplete="new-password"
              value={publicKey}
              onChange={(event) => {
                setPublicKey(event.target.value)
                setStatus(null)
              }}
              placeholder={keyPlaceholder ?? 'pk-lf-…'}
              maxLength={4096}
              disabled={busy || clearKeys}
            />
          </div>
          <div className="grid grid-cols-1 gap-2">
            <label htmlFor="langfuse-secret-key">Secret Key</label>
            <Input.Password
              id="langfuse-secret-key"
              autoComplete="new-password"
              value={secretKey}
              onChange={(event) => {
                setSecretKey(event.target.value)
                setStatus(null)
              }}
              placeholder={keyPlaceholder ?? 'sk-lf-…'}
              maxLength={4096}
              disabled={busy || clearKeys}
            />
            {settings.configured && (
              <Button
                type="link"
                size="small"
                className="justify-self-start"
                onClick={toggleClear}
                disabled={busy}
              >
                {clearKeys ? '撤销清除' : '清除密钥'}
              </Button>
            )}
          </div>
          <div className="section-line settings-actions">
            <span
              className="inline-flex items-center gap-[5px] text-[13px] text-[#1a624a]"
              role="status"
            >
              {status && (
                <>
                  <Check size={15} /> {status === 'connected' ? 'Langfuse 连接成功' : '配置已保存'}
                </>
              )}
            </span>
            <div className="flex flex-wrap justify-end gap-2">
              <Button onClick={testConnection} disabled={!canTest || busy}>
                {testing ? '正在测试' : '测试连接'}
              </Button>
              <Button type="primary" htmlType="submit" disabled={busy}>
                <Save size={16} /> {saving ? '正在保存' : '保存 Langfuse 配置'}
              </Button>
            </div>
          </div>
        </form>
      )}
    </section>
  )
}
