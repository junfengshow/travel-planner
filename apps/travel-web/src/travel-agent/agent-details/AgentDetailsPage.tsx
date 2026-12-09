import { Database, Network } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../../api'
import { AgentPromptEditor } from './AgentPromptEditor'
import { AgentRelationship, agentNode, fallbackNode } from './AgentRelationship'
import { agentEndpoint, type AgentDetails } from './types'
import './agent-details.css'

export default function AgentDetailsPage() {
  const [details, setDetails] = useState<AgentDetails | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [selected, setSelected] = useState(agentNode)

  useEffect(() => {
    let active = true
    api<AgentDetails>(agentEndpoint)
      .then((result) => {
        if (active) setDetails(result)
      })
      .catch(() => {
        if (active) setError('暂时无法读取 Agent 信息。')
      })
    return () => {
      active = false
    }
  }, [attempt])

  function selectNode(id: string) {
    setSelected(id)
    if (id === agentNode) document.getElementById('agent-prompt-heading')?.focus()
    else document.getElementById(`agent-resource-${id}`)?.scrollIntoView({ block: 'nearest' })
  }

  return (
    <section className="travel-agent-page assistant-settings" aria-labelledby="agent-details-title">
      <header className="chat-header">
        <span className="chat-avatar" aria-hidden="true">
          <Network />
        </span>
        <h1 id="agent-details-title">Agent 详情</h1>
      </header>
      <div className="assistant-settings-content agent-details-content">
        {error && (
          <div>
            <p className="assistant-settings-error" role="alert">
              {error}
            </p>
            <button
              type="button"
              className="assistant-settings-secondary"
              onClick={() => {
                setError('')
                setAttempt((previous) => previous + 1)
              }}
            >
              重试
            </button>
          </div>
        )}
        {!details && !error && <p role="status">正在读取 Agent 信息</p>}
        {details && (
          <>
            <section className="agent-details-panel" aria-labelledby="agent-map-heading">
              <div className="agent-map-heading">
                <h2 id="agent-map-heading">Agent 关系图</h2>
                <span>
                  {details.model
                    ? `模型 ${details.model} · 最多 ${details.max_turns} 轮`
                    : '本地规划'}
                </span>
              </div>
              <AgentRelationship
                name={details.name}
                tools={details.tools}
                selected={selected}
                onSelect={selectNode}
              />
            </section>
            <section className="agent-details-panel" aria-labelledby="agent-tools-heading">
              <h2 id="agent-tools-heading">工具与回退</h2>
              <ul className="agent-tools">
                {details.tools.map((tool) => (
                  <li
                    key={tool.id}
                    id={`agent-resource-${tool.id}`}
                    data-selected={selected === tool.id}
                  >
                    <details
                      open={selected === tool.id}
                      onToggle={(event) => {
                        const open = event.currentTarget.open
                        setSelected((current) =>
                          open ? tool.id : current === tool.id ? agentNode : current,
                        )
                      }}
                    >
                      <summary>
                        <strong>{tool.name}</strong> <code>{tool.id}</code>
                      </summary>
                      <pre aria-label={`${tool.name}参数定义`}>
                        {JSON.stringify(tool.parameters, null, 2)}
                      </pre>
                    </details>
                    <p>{tool.description}</p>
                  </li>
                ))}
              </ul>
              <div
                id={`agent-resource-${fallbackNode}`}
                className="agent-local-fallback"
                data-selected={selected === fallbackNode}
              >
                <Database aria-hidden="true" />
                <div>
                  <h3>本地规划回退</h3>
                  <p>
                    模型未启用或不可用时，使用{details.local_destinations.join('、')}的本地资料。
                  </p>
                </div>
              </div>
            </section>
            <AgentPromptEditor
              initialPrompts={details.prompts}
              modelEnabled={details.model !== null}
            />
          </>
        )}
      </div>
    </section>
  )
}
