import { Tabs } from 'antd'
import { Cpu, Server } from 'lucide-react'
import type { Navigate } from '../admin/AdminShell'
import { AgentLogTable } from './agent/AgentLogTable'
import { SystemLogTable } from './system/SystemLogTable'
import './logs.css'

export default function LogsPage({ onNavigate }: { onNavigate: Navigate }) {
  return (
    <>
      <div className="page-heading">
        <h1>运行日志</h1>
      </div>
      <section className="panel logs-panel" aria-label="运行日志">
        <Tabs
          items={[
            {
              key: 'system',
              label: '系统日志',
              icon: <Server size={16} />,
              children: <SystemLogTable />,
            },
            {
              key: 'agent',
              label: 'Agent 执行日志',
              icon: <Cpu size={16} />,
              children: <AgentLogTable onNavigate={onNavigate} />,
            },
          ]}
        />
      </section>
    </>
  )
}
