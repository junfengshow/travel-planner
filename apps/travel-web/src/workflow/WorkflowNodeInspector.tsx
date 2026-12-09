import { Pending } from '../ui/Pending'
import { Alert, Button, Collapse } from 'antd'
import { RefreshCw } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../api'
import { FormSelect } from '../forms/FormSelect'
import type { WorkflowNode } from './WorkflowCanvas'

type WorkflowTool = {
  name: string
  entrypoint: string
  input: string
  output: string
  provider: string | null
}

type WorkflowNodeInfo = {
  label: string
  mode: 'rules' | 'model' | 'workflow'
  rules: string[]
  questions: string[]
  tools: WorkflowTool[]
}

const modeLabels: Record<WorkflowNodeInfo['mode'], string> = {
  rules: '本地规则',
  model: 'LLM 与本地回退',
  workflow: '流程控制',
}
const providerLabels: Record<string, string> = {
  demo: '内置供应商',
  http: 'HTTP 网关',
  osrm: 'OSRM',
}

function ToolDetails({ tool }: { tool: WorkflowTool }) {
  return (
    <dl className="m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-[13px]">
      <dt className="text-muted">调用</dt>
      <dd className="m-0 wrap-anywhere">
        <code>{tool.entrypoint}</code>
      </dd>
      <dt className="text-muted">输入</dt>
      <dd className="m-0">{tool.input}</dd>
      <dt className="text-muted">输出</dt>
      <dd className="m-0">{tool.output}</dd>
    </dl>
  )
}

export function WorkflowNodeInspector({
  nodes,
  selected,
  onSelect,
  children,
}: {
  nodes: WorkflowNode[]
  selected: string
  onSelect: (id: string) => void
  children: ReactNode
}) {
  const [catalogue, setCatalogue] = useState<Record<string, WorkflowNodeInfo>>()
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const node = catalogue?.[selected]

  useEffect(() => {
    let active = true
    api<Record<string, WorkflowNodeInfo>>('/workflow/nodes')
      .then((result) => {
        if (active) setCatalogue(result)
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message)
      })
    return () => {
      active = false
    }
  }, [attempt])

  return (
    <section className="panel sidebar-panel grid gap-4" aria-labelledby="workflow-inspector-title">
      <h2 id="workflow-inspector-title">节点详情</h2>
      <FormSelect
        label="查看节点"
        value={selected}
        options={nodes.map((item) => ({
          value: item.id,
          label: catalogue?.[item.id]?.label ?? item.data.label,
        }))}
        onChange={(value) => {
          if (value) onSelect(value)
        }}
      />
      {children}
      {!catalogue && !error && <Pending>正在读取节点详情</Pending>}
      {error && (
        <Alert
          type="error"
          title={error}
          showIcon
          action={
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
          }
        />
      )}
      {node && (
        <>
          <section className="grid gap-2" aria-labelledby="workflow-node-rules">
            <div className="section-line">
              <h3 id="workflow-node-rules">执行规则</h3>
              <span className="muted">{modeLabels[node.mode]}</span>
            </div>
            <ul className="m-0 grid gap-1.5 pl-5 text-[13px] leading-[1.55]">
              {node.rules.map((rule) => (
                <li key={rule}>{rule}</li>
              ))}
            </ul>
          </section>
          {node.questions.length > 0 && (
            <section className="grid gap-2" aria-labelledby="workflow-node-questions">
              <h3 id="workflow-node-questions">需求补充提示</h3>
              <ul className="m-0 grid gap-1.5 rounded-lg border border-line bg-surface px-3 py-2 text-[13px] list-none">
                {node.questions.map((question) => (
                  <li key={question}>{question}</li>
                ))}
              </ul>
            </section>
          )}
          <section className="grid gap-2" aria-labelledby="workflow-node-tools">
            <h3 id="workflow-node-tools">工具</h3>
            {node.tools.length ? (
              <Collapse
                key={selected}
                size="small"
                expandIconPlacement="end"
                defaultActiveKey={node.tools.map((tool) => tool.entrypoint)}
                items={node.tools.map((tool) => ({
                  key: tool.entrypoint,
                  label: <strong>{tool.name}</strong>,
                  extra: tool.provider && (
                    <span className="muted">{providerLabels[tool.provider] ?? tool.provider}</span>
                  ),
                  children: <ToolDetails tool={tool} />,
                }))}
              />
            ) : (
              <p className="muted">由代码直接执行。</p>
            )}
          </section>
        </>
      )}
    </section>
  )
}
