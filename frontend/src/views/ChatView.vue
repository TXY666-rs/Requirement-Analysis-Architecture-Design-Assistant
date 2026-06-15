<template>
  <div class="chat-page">
    <!-- Header -->
    <header class="chat-header">
      <div class="header-left">
        <button class="icon-btn" @click="router.push('/')">
          <el-icon :size="18"><ArrowLeft /></el-icon>
        </button>
        <div class="header-info">
          <h1 class="header-title">{{ projectStore.projectName || 'AI 架构助手' }}</h1>
          <span class="header-status" :class="statusClass">{{ statusLabel }}</span>
        </div>
      </div>
      <div class="header-actions">
        <button class="panel-btn" :class="{ active: rightPanel === 'tools' }" @click="togglePanel('tools')">
          <el-icon><Tools /></el-icon> 工具
          <span v-if="toolCallList.length" class="badge">{{ toolCallList.length }}</span>
        </button>
        <button v-if="isGenerating" class="interrupt-btn" @click="handleInterrupt">
          <el-icon><VideoPause /></el-icon> 中断
        </button>
        <button v-if="projectStore.currentProjectId" class="panel-btn" @click="handleDownload">
          <el-icon><Download /></el-icon> 下载
        </button>
      </div>
    </header>

    <!-- Main Area -->
    <div class="main-area">
      <div class="messages-container" ref="messagesContainer">
        <!-- Welcome -->
        <div v-if="messages.length === 0 && !loadingHistory" class="welcome-section">
          <div class="welcome-icon">
            <el-icon :size="40"><Operation /></el-icon>
          </div>
          <h2 class="welcome-title">AI 架构助手</h2>
          <p class="welcome-desc">描述你的项目需求，我来帮你分析需求、设计架构、生成文档</p>
          <div class="welcome-examples">
            <button class="example-btn" v-for="ex in examples" :key="ex.label" @click="useExample(ex.text)">
              {{ ex.label }}
            </button>
          </div>
        </div>

        <div v-if="loadingHistory" class="welcome-section">
          <div class="loading-spinner"></div>
          <p class="welcome-desc">加载对话历史...</p>
        </div>

        <!-- Messages -->
        <div v-for="(msg, idx) in messages" :key="idx" class="message-wrapper" :class="`message-${msg.role}`">
          <div v-if="msg.role === 'user'" class="message user-message">
            <div class="message-avatar user-avatar">
              <el-icon :size="18"><User /></el-icon>
            </div>
            <div class="message-content user-bubble">{{ msg.content }}</div>
          </div>

          <div v-else-if="msg.role === 'ai'" class="message ai-message">
            <div class="message-avatar ai-avatar">
              <el-icon :size="18"><Operation /></el-icon>
            </div>
            <div class="message-content ai-bubble">
              <div v-if="msg.thinking" class="thinking-collapse">
                <div class="thinking-toggle" @click="toggleThinking(idx)">
                  <el-icon :size="12" class="thinking-arrow" :class="{ expanded: expandedThinking.has(idx) }"><ArrowRight /></el-icon>
                  <span class="thinking-toggle-label">思考过程</span>
                </div>
                <div v-if="expandedThinking.has(idx)" class="thinking-body">{{ msg.thinking }}</div>
              </div>
              <div v-if="msg.tool_calls && msg.tool_calls.length" class="tool-call-inline">
                <el-icon><Tools /></el-icon>
                <span>{{ msg.tool_calls.join(', ') }}</span>
              </div>
              <MarkdownRenderer v-if="msg.content" :content="msg.content" />
            </div>
          </div>

          <div v-else-if="msg.role === 'system'" class="message system-message">
            <div class="system-bubble">
              <el-icon><InfoFilled /></el-icon>
              <span>{{ msg.content }}</span>
            </div>
          </div>
        </div>

        <!-- Streaming Thinking (visible during both main agent and sub-agent execution) -->
        <div v-if="isGenerating && streamingText && !isWaitingUser" class="message-wrapper message-ai">
          <div class="message ai-message">
            <div class="message-avatar ai-avatar">
              <el-icon :size="18"><Operation /></el-icon>
            </div>
            <div class="message-content ai-bubble thinking-bubble">
              <div class="streaming-text">{{ streamingText }}<span class="cursor-blink">▋</span></div>
            </div>
          </div>
        </div>

        <!-- Thinking spinner (before first token, only when not running a tool) -->
        <div v-else-if="isThinking && !streamingText" class="message-wrapper message-ai">
          <div class="message ai-message">
            <div class="message-avatar ai-avatar">
              <el-icon :size="18"><Operation /></el-icon>
            </div>
            <div class="message-content ai-bubble thinking-bubble">
              <div class="thinking-header">
                <div class="thinking-dots"><span></span><span></span><span></span></div>
                <span class="thinking-label">正在思考...</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Tool Execution -->
        <div v-if="currentToolCall" class="message-wrapper message-ai">
          <div class="message ai-message">
            <div class="message-avatar ai-avatar">
              <el-icon :size="18"><Tools /></el-icon>
            </div>
            <div class="message-content ai-bubble">
              <div class="tool-executing">
                <div class="tool-spinner"></div>
                <span>正在执行: <strong>{{ currentToolCall }}</strong></span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Right Panel: Tool Calls -->
      <div v-if="rightPanel === 'tools'" class="right-panel">
        <div class="panel-header">
          <h3>工具调用</h3>
          <button class="panel-close" @click="rightPanel = ''">
            <el-icon><Close /></el-icon>
          </button>
        </div>
        <div class="panel-content">
          <div v-if="toolCallList.length" class="tool-list">
            <div v-for="(tc, i) in toolCallList" :key="i" class="tool-card" :class="`tool-${tc.status}`">
              <div class="tool-card-header">
                <el-icon class="tool-icon"><Tools /></el-icon>
                <span class="tool-name">{{ tc.name }}</span>
                <span class="tool-status" :class="`status-${tc.status}`">{{ tc.statusLabel }}</span>
              </div>
              <div v-if="tc.duration" class="tool-duration">{{ tc.duration }}ms</div>
              <div v-if="tc.error" class="tool-error">{{ tc.error }}</div>
            </div>
          </div>
          <div v-else class="empty-panel">
            <el-icon :size="32" color="var(--color-text-tertiary)"><Tools /></el-icon>
            <p>暂无工具调用</p>
            <p class="empty-hint">Agent 执行任务时调用的工具会显示在这里</p>
          </div>
        </div>
      </div>
    </div>

    <!-- Input -->
    <div class="input-area">
      <!-- Uploaded files chips -->
      <div v-if="uploadedFiles.length" class="uploaded-chips">
        <div v-for="(f, i) in uploadedFiles" :key="i" class="upload-chip">
          <el-icon :size="12"><Document /></el-icon>
          <span class="chip-name">{{ f.name }}</span>
          <span class="chip-meta">{{ f.chars }} 字</span>
          <button class="chip-remove" @click="uploadedFiles.splice(i, 1)">
            <el-icon :size="10"><Close /></el-icon>
          </button>
        </div>
      </div>
      <div class="input-wrapper">
        <!-- Upload button -->
        <button class="upload-btn" :disabled="!projectStore.currentProjectId || uploading" @click="triggerUpload" :title="projectStore.currentProjectId ? '上传文档' : '请先发送一条消息创建项目'">
          <el-icon :size="18">
            <Loading v-if="uploading" />
            <Paperclip v-else />
          </el-icon>
        </button>
        <input ref="fileInputRef" type="file" class="file-input-hidden" accept=".pdf,.docx,.doc,.md,.txt,.csv,.json,.html,.htm,.log,.py,.js,.ts,.java,.go,.rs,.sql,.yaml,.yml,.xml" @change="handleFileSelect" />
        <textarea
          v-model="inputMessage"
          class="message-input"
          :placeholder="inputPlaceholder"
          :disabled="isGenerating && !isPaused"
          @keydown="handleKeydown"
          rows="1"
          ref="inputRef"
        ></textarea>
        <button class="send-btn" :disabled="(!inputMessage.trim() && uploadedFiles.length === 0) || (isGenerating && !isPaused)" @click="handleSend">
          <el-icon :size="18"><Promotion /></el-icon>
        </button>
      </div>
      <div class="input-hint">
        <span v-if="uploading">正在解析文档...</span>
        <span v-else-if="isGenerating && !isPaused">Agent 正在处理中...</span>
        <span v-else-if="isPaused">等待您的输入，按 Enter 发送</span>
        <span v-else>按 Enter 发送，Shift+Enter 换行 · 支持上传 PDF/Word/Markdown 等文档</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useProjectStore } from '@/stores/project'
import { useAuthStore } from '@/stores/auth'
import { useSSE } from '@/composables/useSSE'
import {
  generateProject, sendMessage, downloadProject,
  saveChatHistory, interruptProject, getChatHistory, uploadDocument,
} from '@/api/project'
import MarkdownRenderer from '@/components/common/MarkdownRenderer.vue'

const router = useRouter()
const route = useRoute()
const projectStore = useProjectStore()
const authStore = useAuthStore()
const { startSSE, stopSSE } = useSSE()

const messagesContainer = ref<HTMLElement | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)

const inputMessage = ref('')
const rightPanel = ref<'tools' | ''>('')
const expandedThinking = ref(new Set<number>())
const loadingHistory = ref(false)

// 文档上传
interface UploadedFile {
  name: string
  chars: number
  preview: string
}
const uploadedFiles = ref<UploadedFile[]>([])
const uploading = ref(false)

const examples = [
  { label: '在线教育平台', text: '做一个在线教育平台，支持课程管理、学生注册、在线考试' },
  { label: '电商系统', text: '设计一个电商系统，包含商品管理、订单处理、支付集成' },
  { label: '团队协作工具', text: '做一个团队协作工具，支持任务管理、文档共享、实时聊天' },
]

// 工具调用条目（从 events 推导，切换会话时自动恢复）
interface ToolCallEntry {
  name: string
  status: 'running' | 'success' | 'error'
  statusLabel: string
  duration?: number
  error?: string
}

const messages = computed(() => {
  return projectStore.chatHistory.map(msg => ({
    role: msg.role || 'user',
    content: msg.content || '',
    tool_calls: msg.tool_calls || undefined,
    thinking: msg.thinking || '',
  }))
})

// 当前正在执行的工具（从 tool_call_start 到 tool_call_result/error 期间持续显示）
const currentToolCall = computed(() => {
  const evts = projectStore.events
  for (let i = evts.length - 1; i >= 0; i--) {
    const type = evts[i].event_type
    if (type === 'tool_call_result' || type === 'tool_call_error') return null
    if (type === 'tool_call_start') return evts[i].detail?.tool || null
  }
  return null
})

// 从 events 动态推导工具调用列表
const toolCallList = computed<ToolCallEntry[]>(() => {
  const list: ToolCallEntry[] = []
  for (const e of projectStore.events) {
    if (e.event_type === 'tool_call_start') {
      list.push({ name: e.detail?.tool || 'unknown', status: 'running', statusLabel: '执行中' })
    } else if (e.event_type === 'tool_call_result') {
      const r = [...list].reverse().find(t => t.status === 'running')
      if (r) { r.status = 'success'; r.statusLabel = '完成'; r.duration = e.detail?.duration_ms }
    } else if (e.event_type === 'tool_call_error') {
      const r = [...list].reverse().find(t => t.status === 'running')
      if (r) { r.status = 'error'; r.statusLabel = '失败'; r.error = e.detail?.error }
    }
  }
  return list
})

const isGenerating = computed(() => projectStore.isGenerating)
const isPaused = computed(() => projectStore.isWaitingUser)
const isWaitingUser = computed(() => projectStore.isWaitingUser)
const isThinking = computed(() =>
  isGenerating.value && !currentToolCall.value && !isWaitingUser.value
)
const streamingText = computed(() => projectStore.streamingThinking)

const statusClass = computed(() => {
  if (isGenerating.value && !isPaused.value) return 'status-running'
  if (isPaused.value) return 'status-paused'
  if (projectStore.completionStatus === 'success') return 'status-done'
  if (projectStore.completionStatus === 'error') return 'status-error'
  return 'status-idle'
})

const statusLabel = computed(() => {
  if (isGenerating.value && !isPaused.value) return '处理中...'
  if (isPaused.value) return '等待输入'
  if (projectStore.completionStatus === 'success') return '已完成'
  if (projectStore.completionStatus === 'error') return '出错'
  return '就绪'
})

const inputPlaceholder = computed(() => {
  if (isGenerating.value && !isPaused.value) return 'Agent 正在处理中...'
  if (isPaused.value) return '请输入您的回复...'
  return '描述你的项目需求...'
})

// 工具有新调用时自动展开右侧面板
watch(() => toolCallList.value.length, (n, old) => {
  if (n > (old || 0)) rightPanel.value = 'tools'
})

// Auto scroll
watch([messages, streamingText], () => {
  nextTick(() => {
    if (messagesContainer.value) {
      messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
    }
  })
}, { deep: true })

watch(() => projectStore.chatHistory.length, async () => {
  const pid = projectStore.currentProjectId
  if (pid && projectStore.chatHistory.length > 0) {
    try {
      await saveChatHistory(pid, projectStore.chatHistory)
    } catch {}
  }
})

// Methods
function togglePanel(panel: 'tools') {
  rightPanel.value = rightPanel.value === panel ? '' : panel
}

function toggleThinking(idx: number) {
  expandedThinking.value.has(idx) ? expandedThinking.value.delete(idx) : expandedThinking.value.add(idx)
}

function useExample(text: string) {
  inputMessage.value = text
  inputRef.value?.focus()
}

// === 文档上传 ===
function triggerUpload() {
  fileInputRef.value?.click()
}

async function handleFileSelect(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  // 清空 input 以支持重复选择同一文件
  target.value = ''

  const pid = projectStore.currentProjectId
  if (!pid) {
    ElMessage.warning('请先发送一条消息创建项目，再上传文档')
    return
  }

  uploading.value = true
  try {
    const { data } = await uploadDocument(pid, file)
    uploadedFiles.value.push({
      name: data.filename,
      chars: data.char_count,
      preview: data.preview,
    })
    ElMessage.success(`已解析 ${data.filename}（${data.char_count} 字符）`)
  } catch (e: any) {
    const msg = e.response?.data?.detail || '上传失败'
    ElMessage.error(msg)
  } finally {
    uploading.value = false
  }
}

async function handleSend() {
  const msg = inputMessage.value.trim()
  if (!msg) return
  if (isGenerating.value && !isPaused.value) return
  inputMessage.value = ''

  if (!projectStore.currentProjectId) {
    // 新建项目：创建会话 + 提交 + 启动 SSE
    try {
      const name = msg.length > 20 ? msg.substring(0, 20) + '...' : msg
      const { data } = await generateProject({ requirement: msg, project_name: name })
      // 在 store 中创建会话
      projectStore.openSession(data.project_id, name)
      // 补充用户消息（openSession 不含初始用户消息）
      projectStore.addUserMessage(msg)
      startSSE(data.project_id)
    } catch (e) {
      console.error('Failed to create project:', e)
    }
  } else {
    // 已有会话：重置询问状态 + 发送消息
    projectStore.isWaitingUser = false
    try {
      projectStore.addUserMessage(msg)
      await sendMessage(projectStore.currentProjectId, msg)
    } catch (e) {
      console.error('Failed to send message:', e)
    }
  }
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    handleSend()
  }
}

async function handleInterrupt() {
  const pid = projectStore.currentProjectId
  if (!pid) return
  try {
    await ElMessageBox.confirm('确定要中断当前执行吗？已生成的内容会保留。', '中断确认', {
      type: 'warning',
      confirmButtonText: '中断',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await interruptProject(pid)
    projectStore.closeSSE(pid)
    const s = projectStore.sessions[pid]
    if (s) s.isGenerating = false
    ElMessage.success('已中断执行')
  } catch (e) {
    console.error('Interrupt failed:', e)
    projectStore.closeSSE(pid)
    const s = projectStore.sessions[pid]
    if (s) s.isGenerating = false
  }
}

async function handleDownload() {
  if (!projectStore.currentProjectId) return
  try {
    const response = await downloadProject(projectStore.currentProjectId)
    const url = window.URL.createObjectURL(new Blob([response.data]))
    const a = document.createElement('a')
    a.href = url
    a.download = `${projectStore.currentProjectId}.zip`
    a.click()
    window.URL.revokeObjectURL(url)
  } catch (e) {
    console.error('Download failed:', e)
  }
}

/**
 * 切换到已有项目 — 如果 store 中已有该会话（切走再切回来），直接恢复；
 * 否则从后端加载历史。
 */
async function switchToProject(pid: string) {
  // 已在内存中（切走再回来）：直接切换，不重新加载
  if (projectStore.sessions[pid]) {
    projectStore.currentProjectId = pid
    return
  }
  // 首次打开：从后端加载历史
  loadingHistory.value = true
  try {
    const { data } = await getChatHistory(pid)
    projectStore.loadHistory(pid, data.project_name || '未命名项目', data.chat_history || [])
  } catch (e) {
    console.error('Failed to load project history:', e)
    projectStore.openSession(pid)
  } finally {
    loadingHistory.value = false
  }
}

onMounted(async () => {
  const pid = route.params.id as string
  if (pid) {
    await switchToProject(pid)
    // 如果会话还在进行中，重新订阅 SSE（获取后续事件）
    const s = projectStore.sessions[pid]
    if (s && (s.isGenerating || s.completionStatus === 'idle') && !s.eventSource) {
      startSSE(pid)
    }
  } else {
    // 新建项目页面
    projectStore.openNewSession()
  }
})

// 路由参数变化时（如在 /chat 和 /chat/:id 间切换）
watch(() => route.params.id, async (newId) => {
  expandedThinking.value.clear()
  if (newId) {
    await switchToProject(newId as string)
    const s = projectStore.sessions[newId as string]
    if (s && (s.isGenerating || s.completionStatus === 'idle') && !s.eventSource) {
      startSSE(newId as string)
    }
  } else {
    projectStore.openNewSession()
  }
})

onUnmounted(() => {
  // 组件卸载时只暂停当前 SSE（会话状态保留在 store 中）
  stopSSE()
})
</script>

<style scoped>
.chat-page { display: flex; flex-direction: column; height: 100vh; background: var(--color-bg-primary); }
.chat-header { display: flex; align-items: center; justify-content: space-between; padding: var(--space-3) var(--space-4); background: var(--color-surface); border-bottom: 1px solid var(--color-border); flex-shrink: 0; gap: var(--space-3); }
.header-left { display: flex; align-items: center; gap: var(--space-3); min-width: 0; }
.icon-btn { width: 32px; height: 32px; display: flex; align-items: center; justify-content: center; background: none; border: none; color: var(--color-text-secondary); cursor: pointer; border-radius: var(--radius-md); transition: all 0.15s ease; }
.icon-btn:hover { background: var(--color-surface-hover); color: var(--color-text-primary); }
.header-info { display: flex; align-items: center; gap: var(--space-3); min-width: 0; }
.header-title { font-size: var(--text-base); font-weight: var(--weight-semibold); color: var(--color-text-primary); margin: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.header-status { font-size: var(--text-xs); font-weight: var(--weight-medium); padding: 2px 8px; border-radius: var(--radius-full); flex-shrink: 0; }
.status-running { background: var(--color-accent-subtle); color: var(--color-accent); }
.status-paused { background: rgba(245, 158, 11, 0.1); color: var(--color-warning); }
.status-done { background: rgba(16, 185, 129, 0.1); color: var(--color-success); }
.status-error { background: rgba(239, 68, 68, 0.1); color: var(--color-error); }
.status-idle { background: var(--color-surface-hover); color: var(--color-text-tertiary); }
.header-actions { display: flex; gap: var(--space-2); align-items: center; flex-shrink: 0; }
.panel-btn, .interrupt-btn { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-3); font-size: var(--text-sm); font-weight: var(--weight-medium); border-radius: var(--radius-md); cursor: pointer; transition: all 0.15s ease; border: 1px solid var(--color-border); position: relative; }
.panel-btn { background: var(--color-surface); color: var(--color-text-secondary); }
.panel-btn:hover { background: var(--color-surface-hover); color: var(--color-text-primary); }
.panel-btn.active { background: var(--color-accent-subtle); color: var(--color-accent); border-color: var(--color-accent); }
.interrupt-btn { background: rgba(239, 68, 68, 0.1); color: var(--color-error); border-color: rgba(239, 68, 68, 0.3); }
.interrupt-btn:hover { background: rgba(239, 68, 68, 0.2); }
.badge { position: absolute; top: -4px; right: -4px; min-width: 16px; height: 16px; padding: 0 4px; font-size: 10px; line-height: 16px; text-align: center; background: var(--color-accent); color: white; border-radius: var(--radius-full); }
.main-area { display: flex; flex: 1; overflow: hidden; }
.messages-container { flex: 1; overflow-y: auto; padding: var(--space-4); scroll-behavior: smooth; }
.welcome-section { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: var(--space-8) var(--space-4); text-align: center; min-height: 60%; }
.welcome-icon { width: 80px; height: 80px; border-radius: var(--radius-xl); background: var(--gradient-accent); color: white; display: flex; align-items: center; justify-content: center; margin-bottom: var(--space-4); }
.welcome-title { font-size: var(--text-2xl); font-weight: var(--weight-bold); color: var(--color-text-primary); margin: 0 0 var(--space-2) 0; }
.welcome-desc { font-size: var(--text-base); color: var(--color-text-secondary); margin: 0 0 var(--space-6) 0; max-width: 400px; }
.welcome-examples { display: flex; flex-wrap: wrap; gap: var(--space-2); justify-content: center; }
.example-btn { padding: var(--space-2) var(--space-4); font-size: var(--text-sm); color: var(--color-text-secondary); background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-full); cursor: pointer; transition: all 0.15s ease; }
.example-btn:hover { background: var(--color-surface-hover); color: var(--color-text-primary); border-color: var(--color-accent); }
.loading-spinner { width: 32px; height: 32px; border: 3px solid var(--color-border); border-top-color: var(--color-accent); border-radius: 50%; animation: spin 0.8s linear infinite; margin-bottom: var(--space-4); }
@keyframes spin { to { transform: rotate(360deg); } }
.message-wrapper { margin-bottom: var(--space-4); max-width: 800px; margin-left: auto; margin-right: auto; width: 100%; }
.message { display: flex; gap: var(--space-3); }
.message-avatar { width: 32px; height: 32px; border-radius: var(--radius-full); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.user-avatar { background: var(--color-accent); color: white; }
.ai-avatar { background: var(--gradient-accent); color: white; }
.message-content { flex: 1; min-width: 0; }
.user-bubble { background: var(--color-accent-subtle); border-radius: var(--radius-lg) var(--radius-lg) 0 var(--radius-lg); padding: var(--space-3) var(--space-4); font-size: var(--text-sm); color: var(--color-text-primary); line-height: var(--leading-relaxed); white-space: pre-wrap; }
.ai-bubble { background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-lg) var(--radius-lg) var(--radius-lg) 0; padding: var(--space-3) var(--space-4); }
.tool-call-inline { display: inline-flex; align-items: center; gap: 4px; font-size: var(--text-xs); padding: 2px 8px; margin-bottom: var(--space-2); background: var(--color-accent-subtle); color: var(--color-accent); border-radius: var(--radius-full); font-family: var(--font-mono); }
/* Streaming text */
.thinking-bubble { border-style: dashed; }
.thinking-header { display: flex; align-items: center; gap: var(--space-2); }
.thinking-dots { display: flex; gap: 4px; }
.thinking-dots span { width: 6px; height: 6px; border-radius: 50%; background: var(--color-accent); animation: thinking-pulse 1.4s infinite ease-in-out both; }
.thinking-dots span:nth-child(1) { animation-delay: -0.32s; }
.thinking-dots span:nth-child(2) { animation-delay: -0.16s; }
@keyframes thinking-pulse { 0%, 80%, 100% { transform: scale(0.6); opacity: 0.4; } 40% { transform: scale(1); opacity: 1; } }
.thinking-label { font-size: var(--text-xs); color: var(--color-text-tertiary); font-weight: var(--weight-medium); }
.streaming-text { font-size: var(--text-sm); color: var(--color-text-secondary); line-height: var(--leading-relaxed); white-space: pre-wrap; word-break: break-word; }
.cursor-blink { color: var(--color-accent); animation: blink 1s infinite; }
@keyframes blink { 0%, 50% { opacity: 1; } 51%, 100% { opacity: 0; } }
/* Collapsible thinking */
.thinking-collapse { margin-bottom: var(--space-2); border: 1px solid var(--color-border); border-radius: var(--radius-md); overflow: hidden; background: var(--color-bg-primary); }
.thinking-toggle { display: flex; align-items: center; gap: var(--space-1); padding: var(--space-1) var(--space-3); cursor: pointer; font-size: var(--text-xs); color: var(--color-text-tertiary); font-weight: 500; user-select: none; transition: background 0.15s; }
.thinking-toggle:hover { background: var(--color-surface-hover); }
.thinking-arrow { transition: transform 0.2s ease; }
.thinking-arrow.expanded { transform: rotate(90deg); }
.thinking-toggle-label { letter-spacing: 0.3px; }
.thinking-body { padding: var(--space-2) var(--space-3); font-size: var(--text-xs); color: var(--color-text-tertiary); line-height: 1.6; white-space: pre-wrap; word-break: break-word; border-top: 1px solid var(--color-border); max-height: 300px; overflow-y: auto; }
/* Waiting for user */
.waiting-bubble { display: flex; align-items: center; gap: var(--space-2); }
.waiting-icon { color: var(--color-warning); animation: waiting-pulse 2s infinite ease-in-out; }
@keyframes waiting-pulse { 0%, 100% { opacity: 0.6; } 50% { opacity: 1; } }
.waiting-label { font-size: var(--text-sm); color: var(--color-warning); font-weight: 500; }
.tool-executing { display: flex; align-items: center; gap: var(--space-3); font-size: var(--text-sm); color: var(--color-text-secondary); }
.tool-spinner { width: 16px; height: 16px; border: 2px solid var(--color-border); border-top-color: var(--color-accent); border-radius: 50%; animation: spin 0.8s linear infinite; }
.system-message { justify-content: center; }
.system-bubble { display: inline-flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-3); background: var(--color-surface-hover); border-radius: var(--radius-md); font-size: var(--text-xs); color: var(--color-text-tertiary); }
/* Right Panel */
.right-panel { width: 320px; border-left: 1px solid var(--color-border); background: var(--color-surface); display: flex; flex-direction: column; flex-shrink: 0; overflow: hidden; }
.panel-header { display: flex; align-items: center; justify-content: space-between; padding: var(--space-3) var(--space-4); border-bottom: 1px solid var(--color-border); }
.panel-header h3 { margin: 0; font-size: var(--text-sm); font-weight: var(--weight-semibold); color: var(--color-text-primary); }
.panel-close { background: none; border: none; color: var(--color-text-tertiary); cursor: pointer; padding: 4px; border-radius: var(--radius-sm); display: flex; align-items: center; }
.panel-close:hover { color: var(--color-text-primary); background: var(--color-surface-hover); }
.panel-content { flex: 1; overflow-y: auto; padding: var(--space-3); }
.empty-panel { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: var(--space-8); color: var(--color-text-tertiary); text-align: center; }
.empty-panel p { margin: var(--space-2) 0 0 0; font-size: var(--text-sm); }
.empty-hint { font-size: var(--text-xs) !important; }
/* Tool cards */
.tool-list { display: flex; flex-direction: column; gap: var(--space-2); }
.tool-card { padding: var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-bg-primary); }
.tool-card.tool-running { border-color: var(--color-accent); }
.tool-card.tool-success { border-color: rgba(16, 185, 129, 0.3); }
.tool-card.tool-error { border-color: rgba(239, 68, 68, 0.3); }
.tool-card-header { display: flex; align-items: center; gap: var(--space-2); }
.tool-icon { color: var(--color-accent); }
.tool-name { font-size: var(--text-sm); font-weight: var(--weight-medium); color: var(--color-text-primary); font-family: var(--font-mono); flex: 1; }
.tool-status { font-size: var(--text-xs); padding: 2px 8px; border-radius: var(--radius-full); font-weight: 500; }
.status-running { background: var(--color-accent-subtle); color: var(--color-accent); }
.status-success { background: rgba(16, 185, 129, 0.1); color: var(--color-success); }
.status-error { background: rgba(239, 68, 68, 0.1); color: var(--color-error); }
.tool-duration { font-size: var(--text-xs); color: var(--color-text-tertiary); margin-top: var(--space-1); font-family: var(--font-mono); }
.tool-error { font-size: var(--text-xs); color: var(--color-error); margin-top: var(--space-1); word-break: break-word; }
/* Input */
.input-area { padding: var(--space-4); background: var(--color-surface); border-top: 1px solid var(--color-border); flex-shrink: 0; }
/* Uploaded files chips */
.uploaded-chips { max-width: 800px; margin: 0 auto var(--space-2); display: flex; flex-wrap: wrap; gap: var(--space-2); }
.upload-chip { display: flex; align-items: center; gap: 4px; padding: 4px 8px; background: var(--color-accent-subtle); border: 1px solid var(--color-accent); border-radius: var(--radius-md); font-size: var(--text-xs); color: var(--color-accent); }
.chip-name { font-weight: 500; max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip-meta { opacity: 0.7; }
.chip-remove { background: none; border: none; color: inherit; cursor: pointer; padding: 0; display: flex; align-items: center; opacity: 0.6; }
.chip-remove:hover { opacity: 1; }
.input-wrapper { display: flex; gap: var(--space-2); max-width: 800px; margin: 0 auto; align-items: flex-end; }
.upload-btn { width: 44px; height: 44px; display: flex; align-items: center; justify-content: center; background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-lg); color: var(--color-text-secondary); cursor: pointer; transition: all 0.15s ease; flex-shrink: 0; }
.upload-btn:hover:not(:disabled) { background: var(--color-surface-hover); color: var(--color-accent); border-color: var(--color-accent); }
.upload-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.file-input-hidden { display: none; }
.message-input { flex: 1; min-height: 44px; max-height: 120px; padding: var(--space-3) var(--space-4); background: var(--color-bg-primary); border: 1px solid var(--color-border); border-radius: var(--radius-lg); color: var(--color-text-primary); font-size: var(--text-sm); font-family: var(--font-sans); line-height: var(--leading-relaxed); resize: none; outline: none; transition: border-color 0.15s ease; }
.message-input:focus { border-color: var(--color-accent); }
.message-input:disabled { opacity: 0.6; cursor: not-allowed; }
.message-input::placeholder { color: var(--color-text-tertiary); }
.send-btn { width: 44px; height: 44px; display: flex; align-items: center; justify-content: center; background: var(--gradient-accent); border: none; border-radius: var(--radius-lg); color: white; cursor: pointer; transition: all 0.15s ease; flex-shrink: 0; }
.send-btn:hover:not(:disabled) { opacity: 0.9; transform: translateY(-1px); }
.send-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.input-hint { text-align: center; font-size: var(--text-xs); color: var(--color-text-tertiary); margin-top: var(--space-2); }
@media (max-width: 768px) {
  .messages-container { padding: var(--space-3); }
  .welcome-section { padding: var(--space-4) var(--space-2); }
  .welcome-examples { flex-direction: column; align-items: center; }
  .input-area { padding: var(--space-3); }
  .right-panel { width: 100%; position: absolute; right: 0; top: 0; bottom: 0; z-index: 10; }
}
</style>
