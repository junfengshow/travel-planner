export interface AgentTool {
  id: string
  name: string
  description: string
  parameters: Record<string, unknown>
}

export interface AgentPrompt {
  id: 'planning' | 'conversation'
  name: string
  content: string
  default_content: string
  customized: boolean
}

export interface AgentDetails {
  name: string
  model: string | null
  max_turns: number
  tools: AgentTool[]
  prompts: AgentPrompt[]
  local_destinations: string[]
}

export const agentEndpoint = '/travel-agent/agent'
