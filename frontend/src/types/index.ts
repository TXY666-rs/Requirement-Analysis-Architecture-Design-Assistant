export interface SSEEvent {
  event_type: string
  node: string
  phase: string
  detail: Record<string, any>
  timestamp: string
  project_id: string
}

export interface User {
  user_id: number
  username: string
}

export interface Project {
  project_id: string
  project_name: string
  requirement_summary?: string
  tech_stack?: Record<string, string>
  file_count?: number
  status?: string
  success: boolean
  duration_seconds?: number
  created_at?: string
  completed_at?: string
  tags?: string[]
  total_tokens?: number
}

export interface ModelConfig {
  id: number
  name: string
  provider: string
  base_url: string
  model_name: string
  max_tokens: number
  temperature: number
  is_default: boolean
  created_at: string
}

export interface RoutingRule {
  agent_name: string
  model_config_id: number
  priority: number
  model_name?: string
}

export interface CodeArtifact {
  file_path: string
  language: string
  content: string
}

export interface KnowledgeCollection {
  name: string
  source_dir: string
  document_count: number
}

export interface AgentTraceRecord {
  node: string
  display_name: string
  status: 'success' | 'error' | 'skipped'
  duration_ms: number
  model_used?: string
  tokens?: { input: number; output: number }
  output_summary?: Record<string, any>
  error?: string
  timestamp: string
}

export interface AgentLogEntry {
  id: number
  node: string
  event_type: string
  level: string
  content: string
  metadata?: Record<string, any>
  timestamp: string
}

export interface EmbeddingConfig {
  id: number
  name: string
  provider: string
  model_name: string
  base_url?: string
  dimensions?: number
  is_active: boolean
  created_at: string
}

export interface ContextBreakdown {
  total: number
  window_size: number
  usage_ratio: number
  breakdown: {
    system_prompt: number
    artifacts: number
    tools: number
    messages: number
    uploaded_docs: number
  }
  compressed: boolean
}
