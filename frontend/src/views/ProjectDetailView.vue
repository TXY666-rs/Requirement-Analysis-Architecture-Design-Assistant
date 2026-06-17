<template>
  <div class="project-detail" v-loading="loading">
    <!-- Header -->
    <header class="detail-header">
      <div class="header-left">
        <button class="back-btn" @click="router.push('/')">
          <el-icon><ArrowLeft /></el-icon>
        </button>
        <div>
          <h1 class="project-title">{{ projectData?.project_name || projectId }}</h1>
          <p class="project-desc">{{ projectData?.requirement || '暂无描述' }}</p>
        </div>
      </div>
      <div class="header-actions">
        <el-button @click="handleDownload" :loading="downloading">
          <el-icon><Download /></el-icon> 下载
        </el-button>
      </div>
    </header>

    <!-- Main Layout -->
    <div class="detail-layout">
      <!-- File Tree Sidebar -->
      <aside class="file-sidebar">
        <div class="sidebar-header">
          <span class="sidebar-title">文件</span>
          <span class="file-count">{{ allFiles.length }}</span>
        </div>
        <div class="file-tree" v-if="fileTree.length">
          <template v-for="node in fileTree" :key="node.name">
            <FileTreeNode :node="node" :depth="0" @select="handleFileSelect" :active-file="activeFile" />
          </template>
        </div>
        <div v-else class="empty-files">
          <el-icon :size="32"><FolderOpened /></el-icon>
          <span>暂无文件</span>
        </div>
      </aside>

      <!-- Content Area -->
      <main class="content-area">
        <el-tabs v-model="activeTab" class="content-tabs">
          <!-- Code Preview Tab -->
          <el-tab-pane name="code">
            <template #label>
              <span class="tab-label">
                <el-icon><Document /></el-icon> 代码
              </span>
            </template>
            <div v-if="activeFile" class="code-viewer">
              <div class="code-toolbar">
                <span class="file-path">{{ activeFile }}</span>
                <div class="toolbar-actions">
                  <el-button size="small" text @click="handleCopy">
                    <el-icon><CopyDocument /></el-icon> 复制
                  </el-button>
                </div>
              </div>
              <div class="code-content" v-html="highlightedCode"></div>
            </div>
            <div v-else class="empty-code">
              <el-icon :size="48"><Document /></el-icon>
              <h3>选择文件查看代码</h3>
              <p>从左侧文件树中选择一个文件</p>
            </div>
          </el-tab-pane>

          <!-- Requirements Tab -->
          <el-tab-pane name="requirements">
            <template #label>
              <span class="tab-label">
                <el-icon><List /></el-icon> 需求
              </span>
            </template>
            <div class="doc-content" v-if="strategyOutput">
              <div class="output-meta">
                <el-tag size="small" type="success">{{ strategyOutput.status }}</el-tag>
                <span v-if="strategyOutput.duration_ms">{{ strategyOutput.duration_ms }} ms</span>
                <span v-if="strategyOutput.model_used">{{ strategyOutput.model_used }}</span>
              </div>
              <div v-if="strategyOutput.summary" class="output-summary">{{ strategyOutput.summary }}</div>
              <pre class="json-preview">{{ JSON.stringify(strategyOutput.content, null, 2) }}</pre>
            </div>
            <div class="doc-content" v-else-if="projectData?.requirements_spec">
              <pre class="json-preview">{{ JSON.stringify(projectData.requirements_spec, null, 2) }}</pre>
            </div>
            <div v-else class="empty-doc">
              <el-icon :size="48"><List /></el-icon>
              <h3>暂无需求规格</h3>
            </div>
          </el-tab-pane>

          <!-- Architecture Tab -->
          <el-tab-pane name="architecture">
            <template #label>
              <span class="tab-label">
                <el-icon><Share /></el-icon> 架构
              </span>
            </template>
            <div class="doc-content" v-if="architectureOutput">
              <div class="output-meta">
                <el-tag size="small" type="success">{{ architectureOutput.status }}</el-tag>
                <span v-if="architectureOutput.duration_ms">{{ architectureOutput.duration_ms }} ms</span>
                <span v-if="architectureOutput.model_used">{{ architectureOutput.model_used }}</span>
              </div>
              <div v-if="architectureOutput.summary" class="output-summary">{{ architectureOutput.summary }}</div>
              <pre class="json-preview">{{ JSON.stringify(architectureOutput.content, null, 2) }}</pre>
            </div>
            <div class="doc-content" v-else-if="projectData?.architecture_doc">
              <pre class="json-preview">{{ JSON.stringify(projectData.architecture_doc, null, 2) }}</pre>
            </div>
            <div v-else class="empty-doc">
              <el-icon :size="48"><Share /></el-icon>
              <h3>暂无架构文档</h3>
            </div>
          </el-tab-pane>

          <!-- Review Tab -->
          <el-tab-pane name="review">
            <template #label>
              <span class="tab-label">
                <el-icon><Checked /></el-icon> 审查
              </span>
            </template>
            <div class="doc-content" v-if="reviewOutput">
              <div class="output-meta">
                <el-tag size="small" :type="reviewOutput.content?.review?.passed ? 'success' : 'warning'">
                  {{ reviewOutput.content?.review?.passed ? '通过' : '未通过' }}
                </el-tag>
                <span v-if="reviewOutput.content?.review?.score">评分: {{ reviewOutput.content.review.score }}</span>
                <span v-if="reviewOutput.duration_ms">{{ reviewOutput.duration_ms }} ms</span>
              </div>
              <div v-if="reviewOutput.summary" class="output-summary">{{ reviewOutput.summary }}</div>
              <pre class="json-preview">{{ JSON.stringify(reviewOutput.content, null, 2) }}</pre>
            </div>
            <div class="doc-content" v-else-if="projectData?.code_review">
              <pre class="json-preview">{{ JSON.stringify(projectData.code_review, null, 2) }}</pre>
            </div>
            <div v-else class="empty-doc">
              <el-icon :size="48"><Checked /></el-icon>
              <h3>暂无审查报告</h3>
            </div>
          </el-tab-pane>

          <!-- Agents Tab -->
          <el-tab-pane name="agents">
            <template #label>
              <span class="tab-label">
                <el-icon><Cpu /></el-icon> Agents
              </span>
            </template>
            <div class="agents-section" v-loading="loadingTrace">
              <div class="agents-toolbar">
                <div class="trace-meta">
                  <span>节点 {{ agentTrace.length }}</span>
                  <span v-if="traceMeta.total_llm_calls != null">· LLM 调用 {{ traceMeta.total_llm_calls }}</span>
                  <span v-if="traceMeta.total_tokens != null">· Tokens {{ traceMeta.total_tokens }}</span>
                  <span v-if="traceMeta.review_rounds != null">· 审查轮次 {{ traceMeta.review_rounds }}</span>
                </div>
                <el-button size="small" text @click="loadTrace">
                  <el-icon><Refresh /></el-icon> 刷新
                </el-button>
              </div>
              <div v-if="agentTrace.length" class="agent-list">
                <div v-for="(rec, i) in agentTrace" :key="i" class="agent-card" :class="{ 'has-error': rec.error }">
                  <div class="agent-card-head">
                    <span class="agent-name">{{ rec.display_name || rec.node }}</span>
                    <el-tag :type="statusType(rec.status)" size="small">{{ rec.status }}</el-tag>
                    <span class="agent-dur" v-if="rec.duration_ms != null">{{ rec.duration_ms }} ms</span>
                    <span class="agent-model" v-if="rec.model_used">{{ rec.model_used }}</span>
                    <span class="agent-tokens" v-if="rec.tokens">{{ rec.tokens }} tok</span>
                  </div>
                  <pre v-if="rec.output_summary && Object.keys(rec.output_summary).length" class="agent-summary">{{ JSON.stringify(rec.output_summary, null, 2) }}</pre>
                  <div v-if="rec.error" class="agent-error">{{ rec.error }}</div>
                </div>
              </div>
              <div v-else class="empty-doc">
                <el-icon :size="48"><Cpu /></el-icon>
                <h3>暂无 Agent 轨迹</h3>
              </div>
            </div>
          </el-tab-pane>

          <!-- Logs Tab -->
          <el-tab-pane name="logs">
            <template #label>
              <span class="tab-label">
                <el-icon><Tickets /></el-icon> 日志
              </span>
            </template>
            <div class="logs-section" v-loading="loadingLogs">
              <div class="logs-toolbar">
                <el-input v-model="logNodeFilter" placeholder="按节点过滤" size="small" clearable class="log-filter" @keyup.enter="loadLogs" @clear="loadLogs" />
                <el-select v-model="logLevelFilter" placeholder="级别" size="small" clearable class="log-filter-sel" @change="loadLogs">
                  <el-option label="info" value="info" />
                  <el-option label="warning" value="warning" />
                  <el-option label="error" value="error" />
                  <el-option label="debug" value="debug" />
                </el-select>
                <el-button size="small" @click="loadLogs">
                  <el-icon><Refresh /></el-icon> 查询
                </el-button>
                <span class="logs-count">{{ logsTotal }} 条</span>
              </div>
              <div v-if="logs.length" class="log-list">
                <div v-for="(log, i) in logs" :key="log.id ?? i" class="log-row" :class="'level-' + (log.level || 'info')">
                  <span class="log-time">{{ (log.timestamp || '').replace('T', ' ').slice(0, 19) }}</span>
                  <el-tag :type="LEVEL_TYPE[log.level || 'info']" size="small" class="log-level">{{ log.level || 'info' }}</el-tag>
                  <span class="log-node">{{ log.node || '-' }}</span>
                  <span class="log-event" v-if="log.event_type">{{ log.event_type }}</span>
                  <span class="log-content">{{ log.content }}</span>
                </div>
              </div>
              <div v-else class="empty-doc">
                <el-icon :size="48"><Tickets /></el-icon>
                <h3>暂无日志</h3>
              </div>
            </div>
          </el-tab-pane>
        </el-tabs>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, h, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getProject, downloadProject, getProjectTrace, getProjectLogs, getAgentOutputs } from '@/api/project'
import hljs from 'highlight.js/lib/core'
import javascript from 'highlight.js/lib/languages/javascript'
import typescript from 'highlight.js/lib/languages/typescript'
import java from 'highlight.js/lib/languages/java'
import python from 'highlight.js/lib/languages/python'
import xml from 'highlight.js/lib/languages/xml'
import json_lang from 'highlight.js/lib/languages/json'
import css from 'highlight.js/lib/languages/css'
import sql from 'highlight.js/lib/languages/sql'
import bash from 'highlight.js/lib/languages/bash'

// 确保语言已注册（MarkdownRenderer 通常已注册，此处为独立访问 DetailView 时兜底）
if (!hljs.getLanguage('javascript')) {
  hljs.registerLanguage('javascript', javascript)
  hljs.registerLanguage('typescript', typescript)
  hljs.registerLanguage('java', java)
  hljs.registerLanguage('python', python)
  hljs.registerLanguage('xml', xml)
  hljs.registerLanguage('json', json_lang)
  hljs.registerLanguage('css', css)
  hljs.registerLanguage('sql', sql)
  hljs.registerLanguage('bash', bash)
}

const router = useRouter()
const route = useRoute()

// ★ B5 修复：projectId 改为 computed，路由参数变化时（如 /projects/A → /projects/B）响应式更新
// 旧代码 `const projectId = route.params.id as string` 是一次性赋值，
// router 未设 :key 时 Vue 复用同一组件实例，projectId 不会更新 → 显示脏数据
const projectId = computed(() => route.params.id as string)
const loading = ref(false)
const downloading = ref(false)
const activeTab = ref('code')
const activeFile = ref('')
const activeContent = ref('')
const activeLanguage = ref('')
const projectData = ref<any>(null)

interface FileItem {
  file_path: string
  content: string
  language: string
}

const allFiles = ref<FileItem[]>([])

// Agents trace
interface TraceRecord {
  node: string
  display_name?: string
  status: string
  duration_ms?: number
  timestamp?: string
  output_summary?: Record<string, any>
  error?: string
  model_used?: string
  tokens?: number
}
const agentTrace = ref<TraceRecord[]>([])
const traceMeta = ref<{ total_tokens?: number; total_llm_calls?: number; review_rounds?: number }>({})
const loadingTrace = ref(false)

// Logs
interface LogEntry {
  id?: number
  node?: string
  event_type?: string
  level?: string
  content?: string
  metadata?: any
  timestamp?: string
}
const logs = ref<LogEntry[]>([])
const logsTotal = ref(0)
const loadingLogs = ref(false)
const logNodeFilter = ref('')
const logLevelFilter = ref('')

// Agent outputs (persistent intermediate products)
interface AgentOutputRecord {
  id?: number
  node: string
  output_type: string
  content: Record<string, any>
  summary?: string
  status?: string
  duration_ms?: number
  model_used?: string
  tokens_used?: number
  created_at?: string
}
const agentOutputs = ref<AgentOutputRecord[]>([])
const loadingOutputs = ref(false)

const strategyOutput = computed(() => agentOutputs.value.find(o => o.output_type === 'strategy'))
const architectureOutput = computed(() => agentOutputs.value.find(o => o.output_type === 'architecture'))
const reviewOutput = computed(() => agentOutputs.value.find(o => o.output_type === 'code_review'))

const STATUS_TYPE: Record<string, string> = {
  success: 'success', completed: 'success', running: 'warning',
  error: 'danger', failed: 'danger', skipped: 'info',
}
const LEVEL_TYPE: Record<string, string> = {
  info: 'info', warning: 'warning', error: 'danger', debug: '',
}

function statusType(s: string) {
  return STATUS_TYPE[s?.toLowerCase()] || 'info'
}

async function loadTrace() {
  loadingTrace.value = true
  try {
    const { data } = await getProjectTrace(projectId.value)
    agentTrace.value = data.agent_trace || []
    traceMeta.value = {
      total_tokens: data.total_tokens,
      total_llm_calls: data.total_llm_calls,
      review_rounds: data.review_rounds,
    }
  } catch {} finally {
    loadingTrace.value = false
  }
}

async function loadLogs() {
  loadingLogs.value = true
  try {
    const { data } = await getProjectLogs(projectId.value, {
      node: logNodeFilter.value || undefined,
      level: logLevelFilter.value || undefined,
      limit: 500,
    })
    logs.value = data.logs || []
    logsTotal.value = data.total || logs.value.length
  } catch {} finally {
    loadingLogs.value = false
  }
}

async function loadAgentOutputs() {
  loadingOutputs.value = true
  try {
    const { data } = await getAgentOutputs(projectId.value)
    agentOutputs.value = data.outputs || []
  } catch {} finally {
    loadingOutputs.value = false
  }
}

// File Tree
interface TreeNode {
  name: string
  path?: string
  children?: TreeNode[]
  isDir: boolean
}

function buildFileTree(files: FileItem[]): TreeNode[] {
  const root: TreeNode[] = []
  for (const file of files) {
    const parts = file.file_path.split('/')
    let current = root
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i]
      const existing = current.find(n => n.name === part)
      if (i === parts.length - 1) {
        current.push({ name: part, path: file.file_path, isDir: false })
      } else {
        if (existing) {
          current = existing.children!
        } else {
          const dir: TreeNode = { name: part, children: [], isDir: true }
          current.push(dir)
          current = dir.children!
        }
      }
    }
  }
  return root
}

const fileTree = computed(() => buildFileTree(allFiles.value))

const highlightedCode = computed(() => {
  if (!activeContent.value) return ''
  try {
    const result = hljs.highlight(activeContent.value, { language: activeLanguage.value || 'plaintext' })
    return result.value
  } catch {
    return activeContent.value.replace(/</g, '&lt;').replace(/>/g, '&gt;')
  }
})

const LANG_MAP: Record<string, string> = {
  '.js': 'javascript', '.jsx': 'javascript', '.ts': 'typescript', '.tsx': 'typescript',
  '.java': 'java', '.py': 'python', '.vue': 'xml', '.html': 'xml', '.xml': 'xml',
  '.json': 'json', '.css': 'css', '.scss': 'css', '.sql': 'sql', '.sh': 'bash',
}

function detectLang(filePath: string): string {
  const ext = '.' + filePath.split('.').pop()
  return LANG_MAP[ext] || 'plaintext'
}

function handleFileSelect(filePath: string) {
  const file = allFiles.value.find(f => f.file_path === filePath)
  if (file) {
    activeFile.value = filePath
    activeContent.value = file.content
    activeLanguage.value = detectLang(filePath)
  }
}

async function handleCopy() {
  try {
    await navigator.clipboard.writeText(activeContent.value)
    ElMessage.success('已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败')
  }
}

async function handleDownload() {
  downloading.value = true
  try {
    const pid = projectId.value
    const response = await downloadProject(pid)
    const blob = new Blob([response.data], { type: 'application/zip' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${pid}.zip`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('下载成功')
  } catch {
    ElMessage.error('下载失败')
  } finally {
    downloading.value = false
  }
}

onMounted(() => {
  loadAll()
})

// ★ B5 修复：路由参数变化（项目间跳转）时重新加载全部数据
watch(projectId, (newId, oldId) => {
  if (newId && newId !== oldId) {
    // 重置上次项目的派生状态，避免新旧数据混显
    projectData.value = null
    allFiles.value = []
    agentTrace.value = []
    agentOutputs.value = []
    activeFile.value = ''
    activeContent.value = ''
    loadAll()
  }
})

async function loadAll() {
  loading.value = true
  // 文件可能不存在（失败的运行），但 trace/logs 仍需独立加载
  const loadFiles = (async () => {
    try {
      const { data } = await getProject(projectId.value)
      projectData.value = data
      allFiles.value = data.files || []
      if (allFiles.value.length > 0) {
        handleFileSelect(allFiles.value[0].file_path)
      }
    } catch {}
  })()
  await Promise.allSettled([loadFiles, loadTrace(), loadLogs(), loadAgentOutputs()])
  // 没有文件时（如失败运行）默认切到 Agents 视图，方便排查
  if (allFiles.value.length === 0 && agentTrace.value.length > 0) {
    activeTab.value = 'agents'
  }
  loading.value = false
}
</script>

<script lang="ts">
import { defineComponent } from 'vue'

const FileTreeNode = defineComponent({
  name: 'FileTreeNode',
  props: {
    node: { type: Object, required: true },
    depth: { type: Number, default: 0 },
    activeFile: { type: String, default: '' },
  },
  emits: ['select'],
  setup(props, { emit }) {
    const expanded = ref(props.depth < 2)
    return { expanded }
  },
  template: `
    <div class="tree-node-wrapper">
      <div
        class="tree-node"
        :class="{ active: !node.isDir && activeFile === node.path, 'is-dir': node.isDir }"
        :style="{ paddingLeft: (depth * 16 + 12) + 'px' }"
        @click="node.isDir ? (expanded = !expanded) : $emit('select', node.path)"
      >
        <span v-if="node.isDir" class="node-icon">
          <el-icon :size="14"><Folder v-if="!expanded" /><FolderOpened v-else /></el-icon>
        </span>
        <span v-else class="node-icon">
          <el-icon :size="14"><Document /></el-icon>
        </span>
        <span class="node-name">{{ node.name }}</span>
      </div>
      <div v-if="node.isDir && expanded && node.children" class="tree-children">
        <FileTreeNode
          v-for="child in node.children"
          :key="child.name"
          :node="child"
          :depth="depth + 1"
          :active-file="activeFile"
          @select="$emit('select', $event)"
        />
      </div>
    </div>
  `,
})

export default { components: { FileTreeNode } }
</script>

<style scoped>
.project-detail {
  height: 100%;
  display: flex;
  flex-direction: column;
}

/* Header */
.detail-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-4) var(--space-6);
  border-bottom: 1px solid var(--color-border);
  background: var(--color-bg-secondary);
}

.header-left {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.back-btn {
  width: 36px;
  height: 36px;
  border-radius: var(--radius-md);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all var(--transition-fast);
}

.back-btn:hover {
  background: var(--color-surface-hover);
  color: var(--color-text-primary);
}

.project-title {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
}

.project-desc {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  margin-top: var(--space-1);
}

.header-actions {
  display: flex;
  gap: var(--space-2);
}

/* Layout */
.detail-layout {
  flex: 1;
  display: flex;
  overflow: hidden;
}

/* File Sidebar */
.file-sidebar {
  width: 260px;
  border-right: 1px solid var(--color-border);
  background: var(--color-bg-secondary);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.sidebar-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--color-border);
}

.sidebar-title {
  font-size: var(--text-sm);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
}

.file-count {
  font-size: var(--text-xs);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-full);
  background: var(--color-accent-subtle);
  color: var(--color-accent);
}

.file-tree {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-2) 0;
}

.empty-files {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--color-text-tertiary);
}

.empty-files span {
  font-size: var(--text-sm);
}

/* Tree Node Styles (global for recursive component) */
:deep(.tree-node) {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  cursor: pointer;
  transition: background var(--transition-fast);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

:deep(.tree-node:hover) {
  background: var(--color-surface-hover);
}

:deep(.tree-node.active) {
  background: var(--color-accent-subtle);
  color: var(--color-accent);
}

:deep(.tree-node.is-dir) {
  font-weight: var(--weight-medium);
}

:deep(.node-icon) {
  flex-shrink: 0;
  display: flex;
  align-items: center;
}

:deep(.node-name) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Content Area */
.content-area {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.content-tabs {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.content-tabs :deep(.el-tabs__header) {
  margin: 0;
  padding: 0 var(--space-4);
  background: var(--color-bg-secondary);
  border-bottom: 1px solid var(--color-border);
}

.content-tabs :deep(.el-tabs__content) {
  flex: 1;
  overflow: hidden;
}

.content-tabs :deep(.el-tab-pane) {
  height: 100%;
  overflow-y: auto;
}

.tab-label {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

/* Code Viewer */
.code-viewer {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.code-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  background: var(--color-bg-tertiary);
  border-bottom: 1px solid var(--color-border);
}

.file-path {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.toolbar-actions {
  display: flex;
  gap: var(--space-2);
}

.code-content {
  flex: 1;
  padding: var(--space-4);
  background: var(--color-bg-primary);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  line-height: var(--leading-relaxed);
  overflow: auto;
  white-space: pre;
  color: var(--color-text-primary);
}

/* Empty States */
.empty-code,
.empty-doc,
.empty-preview {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  color: var(--color-text-tertiary);
  padding: var(--space-8);
}

.empty-code h3,
.empty-doc h3,
.empty-preview h3 {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
}

.empty-code p,
.empty-doc p,
.empty-preview p {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

/* JSON Preview */
.json-preview {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  line-height: var(--leading-relaxed);
  color: var(--color-text-primary);
  padding: var(--space-4);
  background: var(--color-bg-primary);
  border-radius: var(--radius-md);
  overflow: auto;
  white-space: pre;
}

/* Agent Output Metadata */
.output-meta {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-3);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.output-summary {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  background: var(--color-bg-secondary);
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  margin-bottom: var(--space-3);
  white-space: pre-wrap;
}

/* Agents Section */
.agents-section,
.logs-section {
  padding: var(--space-4) var(--space-6);
}

.agents-toolbar,
.logs-toolbar {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.trace-meta {
  display: flex;
  gap: var(--space-2);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  flex: 1;
}

.agent-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.agent-card {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-4);
  background: var(--color-bg-secondary);
}

.agent-card.has-error {
  border-color: var(--color-danger, #f56c6c);
}

.agent-card-head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.agent-name {
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
}

.agent-dur,
.agent-model,
.agent-tokens {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
}

.agent-summary {
  margin-top: var(--space-2);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  line-height: var(--leading-relaxed);
  color: var(--color-text-secondary);
  background: var(--color-bg-primary);
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  overflow: auto;
  white-space: pre;
}

.agent-error {
  margin-top: var(--space-2);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--color-danger, #f56c6c);
  background: var(--color-danger-subtle, rgba(245, 108, 108, 0.08));
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  white-space: pre-wrap;
  word-break: break-word;
}

/* Logs Section */
.log-filter {
  width: 180px;
}

.log-filter-sel {
  width: 120px;
}

.logs-count {
  margin-left: auto;
  font-size: var(--text-sm);
  color: var(--color-text-tertiary);
}

.log-list {
  display: flex;
  flex-direction: column;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.log-row {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-2);
  border-bottom: 1px solid var(--color-border);
  line-height: var(--leading-relaxed);
}

.log-row.level-error {
  background: var(--color-danger-subtle, rgba(245, 108, 108, 0.06));
}

.log-time {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.log-level {
  flex-shrink: 0;
}

.log-node {
  color: var(--color-accent);
  flex-shrink: 0;
  min-width: 90px;
}

.log-event {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.log-content {
  color: var(--color-text-primary);
  word-break: break-word;
}

/* Iterate Section */
.iterate-section {
  padding: var(--space-6);
  max-width: 640px;
}

.iterate-intro {
  margin-bottom: var(--space-4);
}

.iterate-intro h3 {
  font-size: var(--text-lg);
  font-weight: var(--weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.iterate-intro p {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.iterate-input {
  margin-bottom: var(--space-4);
}

.iterate-actions {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.iterate-result {
  font-size: var(--text-sm);
  color: var(--color-success);
}

/* Preview Section */
.preview-section {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.preview-controls {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-4);
  border-bottom: 1px solid var(--color-border);
}

.preview-tag {
  margin-left: var(--space-2);
}

.preview-frame {
  flex: 1;
  padding: var(--space-4);
}

.preview-frame iframe {
  width: 100%;
  height: 100%;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
}

/* Responsive */
@media (max-width: 768px) {
  .detail-layout {
    flex-direction: column;
  }

  .file-sidebar {
    width: 100%;
    height: 200px;
    border-right: none;
    border-bottom: 1px solid var(--color-border);
  }
}
</style>
