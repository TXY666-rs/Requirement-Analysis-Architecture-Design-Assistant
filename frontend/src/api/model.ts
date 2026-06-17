import api from './index'

export interface ModelConfigCreate {
  name: string
  provider: string
  base_url: string
  api_key: string
  model_name: string
  max_tokens?: number
  temperature?: number
  is_default?: boolean
}

export function listModels() {
  return api.get('/api/v2/models')
}

export function createModel(payload: ModelConfigCreate) {
  return api.post('/api/v2/models', payload)
}

export function updateModel(id: number, payload: Partial<ModelConfigCreate>) {
  return api.put(`/api/v2/models/${id}`, payload)
}

export function deleteModel(id: number) {
  return api.delete(`/api/v2/models/${id}`)
}

export function testModelDirect(base_url: string, api_key: string, model_name: string) {
  return api.post('/api/v2/models/test', { base_url, api_key, model_name })
}

export function testModelById(id: number) {
  return api.post(`/api/v2/models/${id}/test`)
}

export function setDefaultModel(id: number) {
  return api.put(`/api/v2/models/${id}/set-default`)
}

export function getRouting() {
  return api.get('/api/v2/models/routing')
}

export function updateRouting(rules: Array<{ agent_name: string; model_config_id: number; priority: number }>) {
  return api.put('/api/v2/models/routing', { rules })
}

// Embedding 配置
export interface EmbeddingConfigCreate {
  name: string
  provider: string
  model_name: string
  api_key?: string
  base_url?: string
  dimensions?: number
}

export function listEmbeddings() {
  return api.get('/api/v2/embeddings')
}

export function createEmbedding(payload: EmbeddingConfigCreate) {
  return api.post('/api/v2/embeddings', payload)
}

export function updateEmbedding(id: number, payload: Partial<EmbeddingConfigCreate>) {
  return api.put(`/api/v2/embeddings/${id}`, payload)
}

export function deleteEmbedding(id: number) {
  return api.delete(`/api/v2/embeddings/${id}`)
}

export function activateEmbedding(id: number) {
  return api.post(`/api/v2/embeddings/${id}/activate`)
}

export function testEmbedding(payload: EmbeddingConfigCreate) {
  return api.post('/api/v2/embeddings/test', payload)
}
