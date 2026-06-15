import api from './index'

export interface GeneratePayload {
  requirement: string
  project_name: string
  tech_stack?: Record<string, string>
}

export function generateProject(payload: GeneratePayload) {
  return api.post('/api/v2/generate', payload)
}

export function sendMessage(projectId: string, message: string) {
  return api.post(`/api/v2/projects/${projectId}/message`, { message })
}

export function listProjects(params?: {
  page?: number
  page_size?: number
  status?: string
  search?: string
  sort_by?: string
  sort_order?: string
}) {
  return api.get('/api/v2/projects', { params })
}

export function getProject(projectId: string) {
  return api.get(`/api/v2/projects/${projectId}`)
}

export function downloadProject(projectId: string) {
  return api.get(`/api/v2/projects/${projectId}/download`, { responseType: 'blob' })
}

export function getProjectTrace(projectId: string) {
  return api.get(`/api/v2/projects/${projectId}/trace`)
}

export function archiveProject(projectId: string) {
  return api.delete(`/api/v2/projects/${projectId}`)
}

export function confirmAction(projectId: string, action: 'approve' | 'revise' | 'skip', feedback?: string) {
  return api.post(`/api/v2/projects/${projectId}/confirm`, { action, feedback })
}

export function interruptProject(projectId: string) {
  return api.post(`/api/v2/projects/${projectId}/interrupt`)
}

export function getProjectLogs(projectId: string, params?: {
  node?: string
  level?: string
  limit?: number
  offset?: number
}) {
  return api.get(`/api/v2/projects/${projectId}/logs`, { params })
}

export function getProjectLive(projectId: string) {
  return api.get(`/api/v2/projects/${projectId}/live`)
}

export function getAgentOutputs(projectId: string, node?: string) {
  return api.get(`/api/v2/projects/${projectId}/agent-outputs`, {
    params: node ? { node } : undefined,
  })
}

export function saveChatHistory(projectId: string, chatHistory: any[]) {
  return api.post(`/api/v2/projects/${projectId}/chat-history`, { chat_history: chatHistory })
}

export function getChatHistory(projectId: string) {
  return api.get(`/api/v2/projects/${projectId}/chat-history`)
}

export function uploadDocument(projectId: string, file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return api.post(`/api/v2/projects/${projectId}/upload`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000,
  })
}
