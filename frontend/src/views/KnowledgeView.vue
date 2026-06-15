<template>
  <div class="knowledge-page">
    <!-- Header -->
    <header class="page-header">
      <div class="header-content">
        <div>
          <h1 class="page-title">知识库</h1>
          <p class="page-subtitle">管理 RAG 知识库，提升代码生成质量</p>
        </div>
        <button class="action-btn" @click="handleReindex" :disabled="reindexing">
          <span v-if="!reindexing" class="btn-content">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
            </svg>
            重新索引
          </span>
          <span v-else class="btn-content">
            <span class="spinner"></span>
            索引中...
          </span>
        </button>
      </div>
    </header>

    <!-- Collections Grid -->
    <div class="collections-grid" v-loading="loading">
      <div
        v-for="col in collections"
        :key="col.name"
        class="collection-card"
      >
        <div class="collection-icon">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
          </svg>
        </div>
        <div class="collection-info">
          <h3 class="collection-name">{{ col.name }}</h3>
          <p class="collection-path" v-if="col.source_dir">{{ col.source_dir }}</p>
        </div>
        <div class="collection-meta">
          <span class="doc-count">{{ col.document_count ?? 0 }}</span>
          <span class="doc-label">文档</span>
        </div>
      </div>

      <!-- Empty State -->
      <div v-if="!loading && collections.length === 0" class="empty-state">
        <div class="empty-icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
          </svg>
        </div>
        <h3>暂无知识库</h3>
        <p>知识库会在代码生成过程中自动创建</p>
      </div>
    </div>

    <!-- Info Section -->
    <div class="info-section" v-if="collections.length > 0">
      <div class="info-card">
        <div class="info-icon">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="16" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12.01" y2="8" />
          </svg>
        </div>
        <div class="info-content">
          <p>知识库使用 ChromaDB 向量数据库 + BM25 关键词检索的混合 RAG 策略，通过 RRF 融合排序为 Agent 提供最相关的上下文。</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { listCollections, reindexKnowledge } from '@/api/knowledge'
import type { KnowledgeCollection } from '@/types'

const collections = ref<KnowledgeCollection[]>([])
const loading = ref(false)
const reindexing = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await listCollections()
    collections.value = data.collections || []
  } catch {} finally {
    loading.value = false
  }
})

async function handleReindex() {
  reindexing.value = true
  try {
    await reindexKnowledge()
    ElMessage.success('重新索引完成')
    const { data } = await listCollections()
    collections.value = data.collections || []
  } catch {} finally {
    reindexing.value = false
  }
}
</script>

<style scoped>
.knowledge-page {
  padding: var(--space-8);
  max-width: 1200px;
  margin: 0 auto;
}

/* Header */
.page-header {
  margin-bottom: var(--space-8);
}

.header-content {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
}

.page-title {
  font-size: var(--text-2xl);
  font-weight: var(--weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.page-subtitle {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.action-btn {
  height: 40px;
  padding: 0 var(--space-5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.action-btn:hover:not(:disabled) {
  border-color: var(--color-border-hover);
  background: var(--color-surface-hover);
}

.action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-content {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--color-text-tertiary);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

/* Collections Grid */
.collections-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--space-4);
  min-height: 200px;
}

.collection-card {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  transition: all var(--transition-base);
}

.collection-card:hover {
  border-color: var(--color-border-hover);
  transform: translateY(-1px);
}

.collection-icon {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.collection-info {
  flex: 1;
  min-width: 0;
}

.collection-name {
  font-size: var(--text-base);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-1);
}

.collection-path {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.collection-meta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: var(--space-2) var(--space-3);
  background: var(--color-bg-primary);
  border-radius: var(--radius-md);
  flex-shrink: 0;
}

.doc-count {
  font-size: var(--text-lg);
  font-weight: var(--weight-bold);
  color: var(--color-text-primary);
  font-variant-numeric: tabular-nums;
}

.doc-label {
  font-size: 10px;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

/* Empty State */
.empty-state {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-12);
  text-align: center;
}

.empty-icon {
  color: var(--color-text-tertiary);
  opacity: 0.3;
  margin-bottom: var(--space-4);
}

.empty-state h3 {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.empty-state p {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

/* Info Section */
.info-section {
  margin-top: var(--space-8);
}

.info-card {
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
}

.info-icon {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
  margin-top: 2px;
}

.info-content p {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  line-height: var(--leading-relaxed);
}

/* Responsive */
@media (max-width: 768px) {
  .knowledge-page {
    padding: var(--space-4);
  }

  .header-content {
    flex-direction: column;
    gap: var(--space-4);
  }

  .action-btn {
    width: 100%;
  }

  .collections-grid {
    grid-template-columns: 1fr;
  }
}
</style>
