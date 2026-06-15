import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { SSEEvent } from '@/types'

export interface ChatMessage {
  role: 'user' | 'ai' | 'system'
  content: string
  tool_calls?: string[]
  thinking?: string
  timestamp?: string
}

export type CompletionStatus = 'idle' | 'success' | 'error'

/** 单个会话的独立状态 */
interface SessionState {
  projectId: string
  projectName: string
  chatHistory: ChatMessage[]
  events: SSEEvent[]
  streamingThinking: string
  isGenerating: boolean
  isWaitingUser: boolean
  completionStatus: CompletionStatus
  completionMessage: string
  /** SSE 连接（不参与序列化，仅内存） */
  eventSource: EventSource | null
}

function createSession(projectId: string, projectName = ''): SessionState {
  return {
    projectId,
    projectName,
    chatHistory: [],
    events: [],
    streamingThinking: '',
    isGenerating: false,
    isWaitingUser: false,
    completionStatus: 'idle',
    completionMessage: '',
    eventSource: null,
  }
}

export const useProjectStore = defineStore('project', () => {
  /** 所有会话（按 projectId 索引） */
  const sessions = ref<Record<string, SessionState>>({})
  /** 当前激活的会话 ID */
  const currentProjectId = ref('')

  /** 当前激活的会话对象（始终存在，避免 null 检查） */
  const activeSession = computed<SessionState>(() => {
    return sessions.value[currentProjectId.value] || createSession('')
  })

  // === 便捷 computed（透传 activeSession） ===
  const chatHistory = computed({
    get: () => activeSession.value.chatHistory,
    set: (v) => { activeSession.value.chatHistory = v },
  })
  const events = computed(() => activeSession.value.events)
  const streamingThinking = computed({
    get: () => activeSession.value.streamingThinking,
    set: (v) => { activeSession.value.streamingThinking = v },
  })
  const isGenerating = computed({
    get: () => activeSession.value.isGenerating,
    set: (v) => { activeSession.value.isGenerating = v },
  })
  const isWaitingUser = computed({
    get: () => activeSession.value.isWaitingUser,
    set: (v) => { activeSession.value.isWaitingUser = v },
  })
  const completionStatus = computed(() => activeSession.value.completionStatus)
  const completionMessage = computed(() => activeSession.value.completionMessage)
  const projectName = computed(() => activeSession.value.projectName)

  /** 所有会话列表（用于侧边栏展示） */
  const sessionList = computed(() => Object.values(sessions.value))

  // === 会话管理 ===

  /** 创建或切换到一个会话 */
  function openSession(projectId: string, projectName = '') {
    if (!sessions.value[projectId]) {
      sessions.value[projectId] = createSession(projectId, projectName)
    } else if (projectName) {
      sessions.value[projectId].projectName = projectName
    }
    currentProjectId.value = projectId
  }

  /** 新建空白会话（临时 ID，提交后替换） */
  function openNewSession() {
    currentProjectId.value = ''
  }

  /** 删除会话（清理 SSE） */
  function removeSession(projectId: string) {
    const s = sessions.value[projectId]
    if (s?.eventSource) {
      s.eventSource.close()
    }
    delete sessions.value[projectId]
    if (currentProjectId.value === projectId) {
      currentProjectId.value = ''
    }
  }

  // === 消息操作（作用于 activeSession） ===

  function addUserMessage(content: string) {
    const s = activeSession.value
    s.chatHistory.push({
      role: 'user',
      content,
      timestamp: new Date().toISOString(),
    })
  }

  function addAiMessage(
    content: string,
    toolCalls?: string[],
    thinking?: string,
  ) {
    const s = activeSession.value
    s.chatHistory.push({
      role: 'ai',
      content,
      tool_calls: toolCalls,
      thinking,
      timestamp: new Date().toISOString(),
    })
  }

  function addSystemMessage(content: string) {
    const s = activeSession.value
    s.chatHistory.push({
      role: 'system',
      content,
      timestamp: new Date().toISOString(),
    })
  }

  /** 从历史数据恢复会话（点击已有项目时） */
  function loadHistory(projectId: string, projectName: string, history: ChatMessage[]) {
    openSession(projectId, projectName)
    sessions.value[projectId].chatHistory = history
  }

  // === SSE 事件处理 ===

  function handleEvent(event: SSEEvent) {
    const pid = event.project_id || currentProjectId.value
    const s = sessions.value[pid]
    if (!s) return // 会话不存在，丢弃

    s.events.push(event)
    const detail = event.detail || {}

    // Agent thinking
    if (event.event_type === 'agent_thinking') {
      s.streamingThinking = ''
    }
    if (event.event_type === 'agent_thinking_chunk' && detail.delta) {
      s.streamingThinking += detail.delta
    }

    // Agent message（即使 message 为空但有 thinking/tool_calls 也展示）
    if (event.event_type === 'agent_message' && (detail.message || detail.thinking || detail.tool_calls)) {
      const thinkingText = s.streamingThinking || detail.thinking || ''
      s.streamingThinking = ''
      s.isWaitingUser = detail.status === 'waiting_user'
      s.chatHistory.push({
        role: 'ai',
        content: detail.message || '',
        tool_calls: detail.tool_calls,
        thinking: thinkingText,
        timestamp: new Date().toISOString(),
      })
    }

    // Tool call result
    if (event.event_type === 'tool_call_result') {
      const tool = detail.tool || 'unknown'
      const preview = detail.result_preview || ''
      s.chatHistory.push({
        role: 'system',
        content: `工具 ${tool} 执行完成${preview ? ': ' + String(preview).substring(0, 100) : ''}`,
        timestamp: new Date().toISOString(),
      })
    }

    // Tool call error
    if (event.event_type === 'tool_call_error') {
      s.chatHistory.push({
        role: 'system',
        content: `工具调用失败: ${detail.error || '未知错误'}`,
        timestamp: new Date().toISOString(),
      })
    }

    // Completion
    if (event.event_type === 'completed') {
      s.isGenerating = false
      s.completionStatus = 'success'
      s.completionMessage = detail.summary || '任务完成'
    }
    if (event.event_type === 'error') {
      s.isGenerating = false
      s.completionStatus = 'error'
      s.completionMessage = detail.error || '发生错误'
    }
    if (event.event_type === 'interrupted') {
      s.isGenerating = false
      s.completionStatus = 'error'
      s.completionMessage = detail.message || '已中断'
      s.chatHistory.push({
        role: 'system',
        content: detail.message || '执行已中断',
        timestamp: new Date().toISOString(),
      })
    }

    // Graph paused
    if (event.event_type === 'graph_paused') {
      s.streamingThinking = ''
      s.isWaitingUser = true
    }
    if (event.event_type === 'user_input_required') {
      s.streamingThinking = ''
      s.isWaitingUser = true
      const question = detail.question || detail.message || '等待您的输入...'
      s.chatHistory.push({
        role: 'ai',
        content: question,
        timestamp: new Date().toISOString(),
      })
    }
  }

  // === SSE 连接管理 ===

  function setEventSource(projectId: string, source: EventSource | null) {
    const s = sessions.value[projectId]
    if (s) s.eventSource = source
  }

  /** 关闭当前会话的 SSE（切走时调用，但保留状态） */
  function pauseCurrentSSE() {
    const s = sessions.value[currentProjectId.value]
    if (s?.eventSource) {
      s.eventSource.close()
      s.eventSource = null
    }
  }

  /** 关闭指定会话的 SSE */
  function closeSSE(projectId?: string) {
    const pid = projectId || currentProjectId.value
    const s = sessions.value[pid]
    if (s?.eventSource) {
      s.eventSource.close()
      s.eventSource = null
    }
  }

  return {
    // state
    sessions,
    currentProjectId,
    // computed
    activeSession,
    chatHistory,
    events,
    streamingThinking,
    isGenerating,
    isWaitingUser,
    completionStatus,
    completionMessage,
    projectName,
    sessionList,
    // session management
    openSession,
    openNewSession,
    removeSession,
    loadHistory,
    // messages
    addUserMessage,
    addAiMessage,
    addSystemMessage,
    // events
    handleEvent,
    setEventSource,
    pauseCurrentSSE,
    closeSSE,
  }
})
