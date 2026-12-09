import { Pending } from '../../ui/Pending'
import { useEffect, useState } from 'react'
import { Alert, Button, Drawer, Select } from 'antd'
import { adminAccentStyles } from '../../admin/theme'
import { api } from '../../api'
import { ExecutionDetails, runLabel } from './ExecutionDetails'
import type { ExecutionRun, ExecutionSummary, ExecutionTarget } from './types'

export default function ExecutionDrawer({
  target,
  onClose,
}: {
  target: ExecutionTarget
  onClose: () => void
}) {
  const [open, setOpen] = useState(true)
  const [runs, setRuns] = useState<ExecutionSummary[] | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [run, setRun] = useState<ExecutionRun | null>(null)
  const [listError, setListError] = useState('')
  const [runError, setRunError] = useState('')
  const [retry, setRetry] = useState(0)
  const path = `/trips/${encodeURIComponent(target.tripId)}/runs`

  useEffect(() => {
    let active = true
    setListError('')
    api<ExecutionSummary[]>(path)
      .then((entries) => {
        if (!active) return
        setRuns(entries)
        setSelected(
          (previous) =>
            entries.find((entry) => entry.id === previous)?.id ??
            entries.find((entry) => entry.version === target.version)?.id ??
            entries[0]?.id ??
            null,
        )
      })
      .catch((error: Error) => {
        if (active) setListError(error.message)
      })
    return () => {
      active = false
    }
  }, [path, target.version, retry])

  useEffect(() => {
    if (!selected) return
    let active = true
    setRunError('')
    api<ExecutionRun>(`${path}/${encodeURIComponent(selected)}`)
      .then((record) => {
        if (active) setRun(record)
      })
      .catch((error: Error) => {
        if (active) setRunError(error.message)
      })
    return () => {
      active = false
    }
  }, [path, selected, retry])

  const error = listError || runError
  const current = run?.id === selected ? run : null
  const loading = !error && (runs === null || (!!selected && !current))
  return (
    <>
      <Drawer
        open={open}
        onClose={() => setOpen(false)}
        afterOpenChange={(visible) => {
          if (!visible) onClose()
        }}
        title="执行过程"
        size="min(760px, 100vw)"
        styles={{ body: adminAccentStyles }}
      >
        <div className="grid gap-[15px]">
          {!!runs?.length && (
            <div className="relative grid gap-[7px]">
              <label htmlFor="execution-run">执行记录</label>
              <Select<string>
                id="execution-run"
                value={selected ?? undefined}
                options={runs.map((entry) => ({ value: entry.id, label: runLabel(entry) }))}
                style={{ width: '100%' }}
                getPopupContainer={(element) => element.parentElement ?? document.body}
                onChange={(value) => {
                  setRun(null)
                  setRunError('')
                  setSelected(value)
                }}
              />
            </div>
          )}
          {loading && <Pending className="mt-3">正在读取执行记录</Pending>}
          {error && (
            <Alert
              type="error"
              showIcon
              title={error}
              action={
                <Button type="link" size="small" onClick={() => setRetry(retry + 1)}>
                  重试
                </Button>
              }
              className="mt-3"
            />
          )}
          {!error && runs?.length === 0 && <p className="muted">暂无执行记录</p>}
          {current && <ExecutionDetails key={current.id} run={current} />}
        </div>
      </Drawer>
    </>
  )
}
