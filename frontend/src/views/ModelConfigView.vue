<template>
  <div class="model-config-page">
    <!-- Header -->
    <header class="page-header">
      <div class="header-content">
        <div>
          <h1 class="page-title">模型配置</h1>
          <p class="page-subtitle">管理 LLM 模型、向量模型和 Agent 路由规则</p>
        </div>
        <button class="action-btn primary" @click="activeTab === 'llm' ? showAddDialog = true : showEmbeddingDialog = true">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="12" y1="5" x2="12" y2="19" />
            <line x1="5" y1="12" x2="19" y2="12" />
          </svg>
          {{ activeTab === 'llm' ? '新增模型' : '新增向量模型' }}
        </button>
      </div>
    </header>

    <!-- Tabs -->
    <div class="tabs">
      <button class="tab" :class="{ active: activeTab === 'llm' }" @click="activeTab = 'llm'">
        LLM 模型
      </button>
      <button class="tab" :class="{ active: activeTab === 'embedding' }" @click="activeTab = 'embedding'">
        向量模型
      </button>
    </div>

    <!-- LLM Tab -->
    <div v-if="activeTab === 'llm'" class="config-layout">
      <!-- Model List -->
      <section class="models-section">
        <div class="section-label">模型列表</div>
        <div class="model-list">
          <div
            v-for="model in modelStore.models"
            :key="model.id"
            class="model-card"
            :class="{ default: model.is_default }"
          >
            <div class="model-header">
              <div class="model-info">
                <div class="model-name">
                  {{ model.name }}
                  <span v-if="model.is_default" class="default-badge">默认</span>
                </div>
                <div class="model-detail">
                  <span class="provider-tag">{{ model.provider }}</span>
                  <span class="model-id">{{ model.model_name }}</span>
                </div>
              </div>
              <div class="model-actions">
                <button
                  v-if="!model.is_default"
                  class="icon-btn set-default-btn"
                  @click="handleSetDefault(model)"
                  title="设为默认模型"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
                  </svg>
                </button>
                <button class="icon-btn" @click="handleTest(model)" title="测试连通性">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
                  </svg>
                </button>
                <button class="icon-btn danger" @click="handleDelete(model)" title="删除">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <polyline points="3 6 5 6 21 6" />
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                  </svg>
                </button>
              </div>
            </div>
          </div>

          <!-- Empty State -->
          <div v-if="!modelStore.models.length" class="empty-state">
            <div class="empty-icon">
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                <rect x="2" y="2" width="20" height="8" rx="2" ry="2" />
                <rect x="2" y="14" width="20" height="8" rx="2" ry="2" />
                <line x1="6" y1="6" x2="6.01" y2="6" />
                <line x1="6" y1="18" x2="6.01" y2="18" />
              </svg>
            </div>
            <h3>暂无模型配置</h3>
            <p>点击「新增模型」添加你的第一个 LLM</p>
          </div>
        </div>
      </section>

      <!-- Routing Rules -->
      <section class="routing-section">
        <div class="section-label">Agent 路由</div>
        <div class="routing-card">
          <div
            v-for="rule in modelStore.routingRules"
            :key="rule.agent_name"
            class="routing-row"
          >
            <span class="agent-name">{{ rule.agent_name }}</span>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="arrow-icon">
              <line x1="5" y1="12" x2="19" y2="12" />
              <polyline points="12 5 19 12 12 19" />
            </svg>
            <span class="model-name">{{ rule.model_name || '默认模型' }}</span>
          </div>
          <div v-if="!modelStore.routingRules.length" class="routing-empty">
            <span>暂无路由规则</span>
          </div>
        </div>

        <!-- Info -->
        <div class="routing-info">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="16" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12.01" y2="8" />
          </svg>
          <span>路由规则决定每个 Agent 使用哪个模型。未配置的 Agent 将使用默认模型。</span>
        </div>
      </section>
    </div>

    <!-- Embedding Tab -->
    <div v-if="activeTab === 'embedding'" class="config-layout">
      <section class="models-section">
        <div class="section-label">向量模型列表</div>
        <div class="model-list">
          <div
            v-for="config in embeddings"
            :key="config.id"
            class="model-card"
            :class="{ default: config.is_active }"
          >
            <div class="model-header">
              <div class="model-info">
                <div class="model-name">
                  {{ config.name }}
                  <span v-if="config.is_active" class="default-badge">激活</span>
                </div>
                <div class="model-detail">
                  <span class="provider-tag">{{ config.provider }}</span>
                  <span class="model-id">{{ config.model_name }}</span>
                  <span v-if="config.dimensions" class="model-id">{{ config.dimensions }}d</span>
                </div>
              </div>
              <div class="model-actions">
                <button class="icon-btn" @click="handleTestEmbedding(config)" title="测试连通性">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
                  </svg>
                </button>
                <button class="icon-btn" @click="handleActivateEmbedding(config)" title="激活" :disabled="config.is_active">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
                    <polyline points="22 4 12 14.01 9 11.01" />
                  </svg>
                </button>
                <button class="icon-btn danger" @click="handleDeleteEmbedding(config)" title="删除">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <polyline points="3 6 5 6 21 6" />
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                  </svg>
                </button>
              </div>
            </div>
          </div>

          <!-- Empty State -->
          <div v-if="!embeddings.length" class="empty-state">
            <div class="empty-icon">
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="10" />
                <path d="M8 12h8" />
                <path d="M12 8v8" />
              </svg>
            </div>
            <h3>暂无向量模型配置</h3>
            <p>点击「新增向量模型」添加 Embedding 模型用于知识库检索</p>
          </div>
        </div>
      </section>

      <section class="routing-section">
        <div class="section-label">说明</div>
        <div class="routing-info">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="16" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12.01" y2="8" />
          </svg>
          <span>向量模型用于将文本转换为向量，支持知识库的语义检索。激活的模型将用于所有新上传文档的向量化。</span>
        </div>
      </section>
    </div>

    <!-- Add Model Dialog -->
    <Teleport to="body">
      <div v-if="showAddDialog" class="dialog-overlay" @click.self="showAddDialog = false">
        <div class="dialog">
          <div class="dialog-header">
            <h2>新增模型</h2>
            <button class="close-btn" @click="showAddDialog = false">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>

          <div class="dialog-body">
            <div class="form-group">
              <label class="form-label">名称</label>
              <input v-model="newModel.name" class="form-input" placeholder="My GPT-4" />
            </div>
            <div class="form-group">
              <label class="form-label">Provider</label>
              <div class="select-wrapper">
                <select v-model="newModel.provider" class="form-select">
                  <option value="openai">OpenAI</option>
                  <option value="anthropic">Anthropic</option>
                  <option value="ollama">Ollama</option>
                  <option value="custom">自定义</option>
                </select>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label">Base URL</label>
              <input v-model="newModel.base_url" class="form-input" placeholder="https://api.openai.com/v1" />
            </div>
            <div class="form-group">
              <label class="form-label">API Key</label>
              <input v-model="newModel.api_key" type="password" class="form-input" placeholder="sk-..." />
            </div>
            <div class="form-group">
              <label class="form-label">模型名</label>
              <input v-model="newModel.model_name" class="form-input" placeholder="gpt-4o" />
            </div>
            <div class="form-group form-row">
              <label class="form-label">设为默认</label>
              <button
                class="toggle"
                :class="{ active: newModel.is_default }"
                @click="newModel.is_default = !newModel.is_default"
              >
                <span class="toggle-knob"></span>
              </button>
            </div>
          </div>

          <div class="dialog-footer">
            <button class="dialog-btn" @click="showAddDialog = false">取消</button>
            <button class="dialog-btn" @click="handleTestNew">测试连通性</button>
            <button class="dialog-btn primary" @click="handleCreate">保存</button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Add Embedding Dialog -->
    <Teleport to="body">
      <div v-if="showEmbeddingDialog" class="dialog-overlay" @click.self="showEmbeddingDialog = false">
        <div class="dialog">
          <div class="dialog-header">
            <h2>新增向量模型</h2>
            <button class="close-btn" @click="showEmbeddingDialog = false">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>

          <div class="dialog-body">
            <div class="form-group">
              <label class="form-label">名称</label>
              <input v-model="newEmbedding.name" class="form-input" placeholder="My Embedding" />
            </div>
            <div class="form-group">
              <label class="form-label">Provider</label>
              <div class="select-wrapper">
                <select v-model="newEmbedding.provider" class="form-select">
                  <option value="openai">OpenAI</option>
                  <option value="huggingface">HuggingFace</option>
                  <option value="local">Ollama (本地)</option>
                </select>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label">模型名</label>
              <input v-model="newEmbedding.model_name" class="form-input" placeholder="text-embedding-3-small" />
            </div>
            <div class="form-group" v-if="newEmbedding.provider !== 'huggingface'">
              <label class="form-label">API Key</label>
              <input v-model="newEmbedding.api_key" type="password" class="form-input" placeholder="sk-..." />
            </div>
            <div class="form-group" v-if="newEmbedding.provider === 'local'">
              <label class="form-label">Base URL</label>
              <input v-model="newEmbedding.base_url" class="form-input" placeholder="http://localhost:11434" />
            </div>
            <div class="form-group">
              <label class="form-label">维度（可选）</label>
              <input v-model.number="newEmbedding.dimensions" type="number" class="form-input" placeholder="1536" />
            </div>
          </div>

          <div class="dialog-footer">
            <button class="dialog-btn" @click="showEmbeddingDialog = false">取消</button>
            <button class="dialog-btn" @click="handleTestNewEmbedding">测试连通性</button>
            <button class="dialog-btn primary" @click="handleCreateEmbedding">保存</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useModelStore } from '@/stores/model'
import {
  createModel, deleteModel, testModelDirect, testModelById,
  listEmbeddings, createEmbedding, deleteEmbedding, activateEmbedding, testEmbedding,
} from '@/api/model'
import type { ModelConfig, EmbeddingConfig } from '@/types'

const modelStore = useModelStore()
const activeTab = ref<'llm' | 'embedding'>('llm')
const showAddDialog = ref(false)
const showEmbeddingDialog = ref(false)
const embeddings = ref<EmbeddingConfig[]>([])

const newModel = reactive({
  name: '',
  provider: 'openai',
  base_url: '',
  api_key: '',
  model_name: '',
  max_tokens: 8192,
  temperature: 0.1,
  is_default: false,
})

const newEmbedding = reactive({
  name: '',
  provider: 'openai',
  model_name: 'text-embedding-3-small',
  api_key: '',
  base_url: '',
  dimensions: undefined as number | undefined,
})

onMounted(() => {
  modelStore.fetchModels()
  modelStore.fetchRouting()
  fetchEmbeddings()
})

async function fetchEmbeddings() {
  try {
    const { data } = await listEmbeddings()
    embeddings.value = data.configs || []
  } catch {}
}

async function handleCreate() {
  try {
    await createModel(newModel)
    ElMessage.success('创建成功')
    showAddDialog.value = false
    // ★ B31 修复：关闭对话框后重置表单，避免再次打开看到上次输入
    Object.assign(newModel, {
      name: '', provider: 'openai', base_url: '', api_key: '',
      model_name: '', max_tokens: 8192, temperature: 0.1, is_default: false,
    })
    modelStore.fetchModels()
  } catch {}
}

async function handleDelete(row: ModelConfig) {
  // ★ B17 修复：删除是不可逆操作，加二次确认避免误点（尤其可能删到默认/激活态模型）
  try {
    await ElMessageBox.confirm(
      `确定删除模型「${row.model_name}」吗？此操作不可恢复。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch {
    return // 用户取消
  }
  try {
    await deleteModel(row.id)
    ElMessage.success('删除成功')
    modelStore.fetchModels()
  } catch {}
}

async function handleTest(row: ModelConfig) {
  try {
    const { data } = await testModelById(row.id)
    if (data.success) {
      ElMessage.success(`连通成功 (${data.latency_ms}ms)`)
    } else {
      ElMessage.error(`连通失败: ${data.error}`)
    }
  } catch {}
}

async function handleSetDefault(row: ModelConfig) {
  try {
    await modelStore.setDefault(row.id)
    ElMessage.success(`已切换默认模型为「${row.name}」(${row.model_name})`)
  } catch (e) {
    ElMessage.error('切换失败')
  }
}

async function handleTestNew() {
  try {
    const { data } = await testModelDirect(newModel.base_url, newModel.api_key, newModel.model_name)
    if (data.success) {
      ElMessage.success(`连通成功 (${data.latency_ms}ms)`)
    } else {
      ElMessage.error(`连通失败: ${data.error}`)
    }
  } catch {}
}

async function handleCreateEmbedding() {
  try {
    await createEmbedding(newEmbedding)
    ElMessage.success('创建成功')
    showEmbeddingDialog.value = false
    // ★ B31 修复：重置 embedding 表单
    Object.assign(newEmbedding, {
      name: '', provider: 'openai', model_name: 'text-embedding-3-small',
      api_key: '', base_url: '', dimensions: undefined,
    })
    fetchEmbeddings()
  } catch {}
}

async function handleDeleteEmbedding(config: EmbeddingConfig) {
  // ★ B17 修复：embedding 删除同样加二次确认
  try {
    await ElMessageBox.confirm(
      `确定删除 embedding 配置「${config.model_name}」吗？此操作不可恢复。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await deleteEmbedding(config.id)
    ElMessage.success('删除成功')
    fetchEmbeddings()
  } catch {}
}

async function handleActivateEmbedding(config: EmbeddingConfig) {
  try {
    await activateEmbedding(config.id)
    ElMessage.success('已激活')
    fetchEmbeddings()
  } catch {}
}

async function handleTestEmbedding(config: EmbeddingConfig) {
  try {
    const { data } = await testEmbedding({
      name: config.name || 'test',
      provider: config.provider,
      model_name: config.model_name,
    })
    if (data.success) {
      ElMessage.success(`连通成功 (${data.dimensions}d)`)
    } else {
      ElMessage.error(`连通失败: ${data.error}`)
    }
  } catch {}
}

async function handleTestNewEmbedding() {
  try {
    const { data } = await testEmbedding(newEmbedding)
    if (data.success) {
      ElMessage.success(`连通成功 (${data.dimensions}d)`)
    } else {
      ElMessage.error(`连通失败: ${data.error}`)
    }
  } catch {}
}
</script>

<style scoped>
.model-config-page {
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
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.action-btn:hover {
  border-color: var(--color-border-hover);
  background: var(--color-surface-hover);
}

.action-btn.primary {
  background: var(--gradient-accent);
  border: none;
  color: white;
}

.action-btn.primary:hover {
  opacity: 0.9;
}

/* Tabs */
.tabs {
  display: flex;
  gap: var(--space-1);
  margin-bottom: var(--space-6);
  border-bottom: 1px solid var(--color-border);
  padding-bottom: var(--space-1);
}

.tab {
  padding: var(--space-2) var(--space-4);
  border: none;
  background: none;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  cursor: pointer;
  border-radius: var(--radius-md) var(--radius-md) 0 0;
  transition: all var(--transition-fast);
  position: relative;
}

.tab:hover {
  color: var(--color-text-primary);
  background: var(--color-surface-hover);
}

.tab.active {
  color: var(--color-accent);
  background: var(--color-accent-subtle);
}

.tab.active::after {
  content: '';
  position: absolute;
  bottom: -1px;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--color-accent);
}

/* Layout */
.config-layout {
  display: grid;
  grid-template-columns: 1fr 340px;
  gap: var(--space-6);
  align-items: start;
}

.section-label {
  font-size: var(--text-sm);
  font-weight: var(--weight-semibold);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: var(--space-4);
}

/* Model List */
.model-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.model-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-4) var(--space-5);
  transition: all var(--transition-base);
}

.model-card:hover {
  border-color: var(--color-border-hover);
}

.model-card.default {
  border-color: var(--color-accent);
  background: var(--color-accent-subtle);
}

.model-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.model-info {
  flex: 1;
  min-width: 0;
}

.model-name {
  font-size: var(--text-base);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-1);
}

.default-badge {
  font-size: 10px;
  font-weight: var(--weight-bold);
  padding: 1px var(--space-2);
  border-radius: var(--radius-full);
  background: var(--color-accent);
  color: white;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.model-detail {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.provider-tag {
  font-size: var(--text-xs);
  font-weight: var(--weight-semibold);
  padding: 1px var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--color-bg-primary);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.model-id {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
}

.model-actions {
  display: flex;
  gap: var(--space-2);
}

.icon-btn {
  width: 32px;
  height: 32px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg-primary);
  color: var(--color-text-secondary);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all var(--transition-fast);
}

.icon-btn:hover {
  border-color: var(--color-border-hover);
  color: var(--color-text-primary);
  background: var(--color-surface-hover);
}

.icon-btn.danger:hover {
  border-color: var(--color-error);
  color: var(--color-error);
  background: rgba(239, 68, 68, 0.05);
}

.icon-btn.set-default-btn:hover {
  border-color: #a78bfa;
  color: #a78bfa;
  background: rgba(139, 92, 246, 0.08);
}

/* Empty State */
.empty-state {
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
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

/* Routing Section */
.routing-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.routing-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--color-border);
  transition: background var(--transition-fast);
}

.routing-row:last-child {
  border-bottom: none;
}

.routing-row:hover {
  background: var(--color-surface-hover);
}

.agent-name {
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  color: var(--color-text-primary);
  flex: 1;
  font-family: var(--font-mono);
}

.arrow-icon {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.model-name {
  font-size: var(--text-sm);
  color: var(--color-accent);
  font-weight: var(--weight-medium);
}

.routing-empty {
  padding: var(--space-8);
  text-align: center;
  color: var(--color-text-tertiary);
  font-size: var(--text-sm);
}

.routing-info {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin-top: var(--space-4);
  padding: var(--space-3) var(--space-4);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  line-height: var(--leading-relaxed);
}

.routing-info svg {
  flex-shrink: 0;
  margin-top: 1px;
}

/* Dialog */
.dialog-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-modal);
  animation: fade-in 0.15s ease-out;
}

@keyframes fade-in {
  from { opacity: 0; }
  to { opacity: 1; }
}

.dialog {
  width: 480px;
  max-width: 90vw;
  max-height: 85vh;
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-xl);
  display: flex;
  flex-direction: column;
  animation: slide-up 0.2s ease-out;
}

@keyframes slide-up {
  from { opacity: 0; transform: translateY(8px) scale(0.98); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.dialog-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-5) var(--space-6);
  border-bottom: 1px solid var(--color-border);
}

.dialog-header h2 {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
}

.close-btn {
  width: 32px;
  height: 32px;
  border: none;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--color-text-tertiary);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all var(--transition-fast);
}

.close-btn:hover {
  background: var(--color-surface-hover);
  color: var(--color-text-primary);
}

.dialog-body {
  padding: var(--space-6);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  overflow-y: auto;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.form-group.form-row {
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
}

.form-label {
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  color: var(--color-text-secondary);
}

.form-input {
  width: 100%;
  background: var(--color-bg-primary);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-4);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  transition: border-color var(--transition-fast);
  outline: none;
  box-sizing: border-box;
}

.form-input:focus {
  border-color: var(--color-accent);
}

.form-input::placeholder {
  color: var(--color-text-tertiary);
}

.select-wrapper {
  position: relative;
}

.form-select {
  width: 100%;
  background: var(--color-bg-primary);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-4);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  outline: none;
  appearance: none;
  cursor: pointer;
  box-sizing: border-box;
}

.form-select:focus {
  border-color: var(--color-accent);
}

/* Toggle */
.toggle {
  width: 44px;
  height: 24px;
  border-radius: var(--radius-full);
  background: var(--color-border);
  border: none;
  cursor: pointer;
  position: relative;
  transition: background var(--transition-fast);
  flex-shrink: 0;
}

.toggle.active {
  background: var(--color-accent);
}

.toggle-knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: white;
  transition: transform var(--transition-fast);
}

.toggle.active .toggle-knob {
  transform: translateX(20px);
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-6);
  border-top: 1px solid var(--color-border);
}

.dialog-btn {
  height: 36px;
  padding: 0 var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.dialog-btn:hover {
  border-color: var(--color-border-hover);
  background: var(--color-surface-hover);
}

.dialog-btn.primary {
  background: var(--gradient-accent);
  border: none;
  color: white;
}

.dialog-btn.primary:hover {
  opacity: 0.9;
}

/* Responsive */
@media (max-width: 1024px) {
  .config-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .model-config-page {
    padding: var(--space-4);
  }

  .header-content {
    flex-direction: column;
    gap: var(--space-4);
  }

  .action-btn {
    width: 100%;
    justify-content: center;
  }
}
</style>
