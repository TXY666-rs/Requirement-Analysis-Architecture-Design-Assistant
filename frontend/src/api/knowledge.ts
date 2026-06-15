import api from './index'

export function listCollections() {
  return api.get('/api/v2/knowledge/collections')
}

export function addDocument(collection: string, content: string, source: string) {
  return api.post(`/api/v2/knowledge/${collection}/documents`, { content, source })
}

export function deleteDocument(collection: string, filename: string) {
  return api.delete(`/api/v2/knowledge/${collection}/documents/${filename}`)
}

export function searchKnowledge(query: string, collection?: string, top_k?: number) {
  return api.post('/api/v2/knowledge/search', { query, collection, top_k })
}

export function reindexKnowledge() {
  return api.post('/api/v2/knowledge/reindex')
}
