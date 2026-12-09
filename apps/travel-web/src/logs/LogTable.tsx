import { Pending } from '../ui/Pending'
import { useEffect, useState } from 'react'
import { Alert, Button, Empty, Popconfirm, Table, type TableProps } from 'antd'
import { ChevronLeft, ChevronRight, RefreshCw, Trash2 } from 'lucide-react'
import { api, deleteApi } from '../api'

type LogPage<T> = { items: T[]; next_cursor: number | null }

export function LogTable<T extends object>({
  path,
  title,
  columns,
  rowKey,
  components,
  expandable,
  clearDescription = '将清空此分类的全部日志。',
}: {
  path: string
  title: string
  columns: TableProps<T>['columns']
  rowKey: (entry: T) => string
  components?: TableProps<T>['components']
  expandable?: TableProps<T>['expandable']
  clearDescription?: string
}) {
  const [cursors, setCursors] = useState<(number | null)[]>([null])
  const [revision, setRevision] = useState(0)
  const [result, setResult] = useState<LogPage<T> | null>(null)
  const [error, setError] = useState('')
  const [clearing, setClearing] = useState(false)
  const [clearError, setClearError] = useState('')
  const cursor = cursors[cursors.length - 1]

  useEffect(() => {
    let active = true
    const query = cursor === null ? '' : `?before=${cursor}`
    api<LogPage<T>>(path + query)
      .then((page) => {
        if (active) setResult(page)
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message)
      })
    return () => {
      active = false
    }
  }, [path, cursor, revision])

  function load(next: (number | null)[]) {
    setResult(null)
    setError('')
    setClearError('')
    setCursors(next)
    setRevision((value) => value + 1)
  }

  async function clearLogs() {
    setClearing(true)
    setClearError('')
    try {
      await deleteApi(path)
      load([null])
    } catch (failure) {
      setClearError((failure as Error).message)
    } finally {
      setClearing(false)
    }
  }

  const loading = !result && !error
  const next = result?.next_cursor ?? null
  return (
    <div>
      <div className="log-pagination">
        <div>
          <Button
            type="link"
            size="small"
            icon={<RefreshCw size={15} />}
            disabled={clearing}
            onClick={() => load([null])}
          >
            刷新
          </Button>
          <Popconfirm
            title={`清空${title}？`}
            description={clearDescription}
            okText="清空"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            placement="bottomLeft"
            onConfirm={clearLogs}
          >
            <Button
              type="link"
              size="small"
              danger
              icon={<Trash2 size={15} />}
              disabled={clearing || !result?.items.length}
            >
              清空
            </Button>
          </Popconfirm>
        </div>
        <div>
          <Button
            type="text"
            size="small"
            aria-label="上一页"
            icon={<ChevronLeft size={17} />}
            disabled={clearing || loading || cursors.length <= 1}
            onClick={() => load(cursors.slice(0, -1))}
          />
          <span className="muted">第 {cursors.length} 页</span>
          <Button
            type="text"
            size="small"
            aria-label="下一页"
            icon={<ChevronRight size={17} />}
            disabled={clearing || next === null}
            onClick={() => {
              if (next !== null) load([...cursors, next])
            }}
          />
        </div>
      </div>
      {loading && <Pending className="log-state">正在读取日志</Pending>}
      {error && <Alert className="log-state" type="error" showIcon title={error} />}
      {clearError && (
        <Alert className="log-state" type="error" showIcon title={`清空失败。${clearError}`} />
      )}
      {result &&
        (result.items.length ? (
          <div className="min-w-0" role="region" aria-label={title} tabIndex={0}>
            <Table<T>
              rootClassName="log-data-table"
              size="small"
              pagination={false}
              columns={columns}
              dataSource={result.items}
              rowKey={rowKey}
              components={components}
              expandable={expandable}
              scroll={{ x: 'max-content' }}
            />
          </div>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无日志" />
        ))}
    </div>
  )
}
