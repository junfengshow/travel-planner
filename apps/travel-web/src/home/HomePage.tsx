import { ArrowRight, Compass, MessagesSquare, Route } from 'lucide-react'
import type { AppNavigate } from '../routes'
import { PageLink } from '../ui/PageLink'
import './home.css'

export function HomePage({ onNavigate }: { onNavigate: AppNavigate }) {
  return (
    <main className="agent-home">
      <div className="agent-home-inner">
        <header className="agent-home-cover">
          <div className="agent-home-brand">
            <Compass size={20} aria-hidden="true" /> 行间
          </div>
          <h1>旅行规划</h1>
        </header>

        <nav className="agent-home-entries" aria-label="选择旅行 Agent">
          <PageLink
            page={{ name: 'create' }}
            onNavigate={onNavigate}
            className="agent-entry agent-entry--planner"
            aria-labelledby="planner-entry-title"
            aria-describedby="planner-entry-description"
          >
            <span className="agent-entry-icon">
              <Route size={24} aria-hidden="true" />
            </span>
            <div>
              <h2 id="planner-entry-title">行程</h2>
              <p id="planner-entry-description">
                用 LangGraph 工作流协调多个 Agent，分步查询交通、住宿和景点，生成可调整的行程。
              </p>
            </div>
            <ArrowRight className="agent-entry-arrow" size={22} aria-hidden="true" />
          </PageLink>
          <PageLink
            page={{ name: 'travel-agent' }}
            onNavigate={onNavigate}
            className="agent-entry agent-entry--assistant"
            aria-labelledby="assistant-entry-title"
            aria-describedby="assistant-entry-description"
          >
            <span className="agent-entry-icon">
              <MessagesSquare size={24} aria-hidden="true" />
            </span>
            <div>
              <h2 id="assistant-entry-title">旅行助手</h2>
              <p id="assistant-entry-description">
                和单个 Agent 对话规划旅行，按需查询交通、景点和美食，流式回复并支持继续调整。
              </p>
            </div>
            <ArrowRight className="agent-entry-arrow" size={22} aria-hidden="true" />
          </PageLink>
        </nav>
      </div>
    </main>
  )
}
