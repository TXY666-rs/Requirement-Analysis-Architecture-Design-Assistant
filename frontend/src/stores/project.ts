import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { SSEEvent, ContextBreakdown } from '@/types'

export interface ChatMessage {
  /** 稳定唯一 id（B16 修复：用作 v-for key，避免用 index 导致 DOM 复用错乱） */
  id: string
  role: 'user' | 'ai' | 'system'
  content: string
  tool_calls?: string[]
  thinking?: string
  timestamp?: string
  /** 继续对话建议（来自后端 detail.suggestions） */
  suggestions?: string[]
}

export type CompletionStatus = 'idle' | 'success' | 'error'

/**
 * 生成稳定的消息 id（B16 修复）。
 * 同毫秒内也能保证唯一性（自增计数器兜底）。
 */
let _msgSeq = 0
function nextMsgId(): string {
  _msgSeq += 1
  return `msg-${Date.now()}-${_msgSeq}`
}

/**
 * 每个 session 保留的最大事件数（B6 修复）。
 * 长会话中 thinking chunks 等事件会高频产生，无限增长会导致：
 *  - 内存随会话时长线性增长
 *  - ChatView 中遍历 events 的 computed（allArtifacts/currentToolCall 等）每次重渲染都全量扫描
 * thinking 文本已聚合到 streamingThinking 字段，裁剪历史不影响展示。
 */
const MAX_EVENTS = 500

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
  /** Agent 开始思考的 unix ms（用于前端计时） */
  agentStartedAt: number
  /** 上下文容量指标（来自后端 context_metrics 事件） */
  contextMetrics: ContextBreakdown | null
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
    agentStartedAt: 0,
    contextMetrics: null,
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
  const agentStartedAt = computed(() => activeSession.value.agentStartedAt)
  const contextMetrics = computed(() => activeSession.value.contextMetrics)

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

  /** 用临时 ID 开启会话（让 UI 立即响应），稍后用真 ID 接管 */
  function openSessionTemp(projectName = '') {
    const tempId = `temp_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    sessions.value[tempId] = createSession(tempId, projectName)
    currentProjectId.value = tempId
    return tempId
  }

  /** 把 temp session 重命名到真 project_id（保留所有状态） */
  function renameSession(oldId: string, newId: string) {
    if (oldId === newId) return
    const s = sessions.value[oldId]
    if (!s) return
    s.projectId = newId
    sessions.value[newId] = s
    delete sessions.value[oldId]
    currentProjectId.value = newId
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
      id: nextMsgId(),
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
      id: nextMsgId(),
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
      id: nextMsgId(),
      role: 'system',
      content,
      timestamp: new Date().toISOString(),
    })
  }

  /** 从历史数据恢复会话（点击已有项目时） */
  function loadHistory(projectId: string, projectName: string, history: ChatMessage[]) {
    openSession(projectId, projectName)
    // ★ B16 修复：历史消息可能没有 id（旧数据/后端回灌），补齐以保证 v-for key 稳定
    sessions.value[projectId].chatHistory = history.map((msg, idx) => ({
      ...msg,
      id: msg.id || `hist-${projectId}-${idx}`,
    }))
  }

  // === SSE 事件处理 ===

  function handleEvent(event: SSEEvent) {
    const pid = event.project_id || currentProjectId.value
    const s = sessions.value[pid]
    if (!s) return // 会话不存在，丢弃

    s.events.push(event)
    // ★ B6 修复：events 数组无限增长会导致长会话内存与 CPU 双重退化。
    // 保留最近 MAX_EVENTS 条；thinking chunks 已聚合到 streamingThinking 字段，
    // 裁剪历史不影响展示。terminal 事件之后也不再追加。
    if (s.events.length > MAX_EVENTS) {
      s.events.splice(0, s.events.length - MAX_EVENTS)
    }
    const detail = event.detail || {}

    // Agent thinking — 记录开始时间戳，供前端计算 elapsed
    if (event.event_type === 'agent_thinking') {
      s.streamingThinking = ''
      s.agentStartedAt = Date.now()
      // ★ 安全网：收到 thinking 事件说明后端确实在跑，强制进入 generating 状态
      // （修复 ask_user 回答后前端卡住：提交时可能状态不同步）
      s.isGenerating = true
      s.isWaitingUser = false
    }
    if (event.event_type === 'agent_thinking_chunk' && detail.delta) {
      s.streamingThinking += detail.delta
    }

    // Agent message（即使 message 为空但有 thinking/tool_calls 也展示）
    if (event.event_type === 'agent_message' && (detail.message || detail.thinking || detail.tool_calls)) {
      const thinkingText = s.streamingThinking || detail.thinking || ''
      s.streamingThinking = ''
      s.isWaitingUser = detail.status === 'waiting_user'
      s.agentStartedAt = 0
      s.chatHistory.push({
        id: nextMsgId(),
        role: 'ai',
        content: detail.message || '',
        tool_calls: detail.tool_calls,
        thinking: thinkingText,
        timestamp: new Date().toISOString(),
        suggestions: Array.isArray(detail.suggestions) ? detail.suggestions : undefined,
      })
    }

    // Tool call result
    if (event.event_type === 'tool_call_result') {
      const tool = detail.tool || 'unknown'
      const preview = detail.result_preview || ''
      s.chatHistory.push({
        id: nextMsgId(),
        role: 'system',
        content: `工具 ${tool} 执行完成${preview ? ': ' + String(preview).substring(0, 100) : ''}`,
        timestamp: new Date().toISOString(),
      })
    }

    // Tool call error
    if (event.event_type === 'tool_call_error') {
      s.chatHistory.push({
        id: nextMsgId(),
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
      s.agentStartedAt = 0
    }
    if (event.event_type === 'error') {
      s.isGenerating = false
      s.completionStatus = 'error'
      s.completionMessage = detail.error || '发生错误'
      s.agentStartedAt = 0
      // ★ 把错误信息直接 push 一条 system 消息，避免 chat 区完全空白看不到任何反馈
      const errMsg = detail.error || '未知错误'
      const errPhase = detail.phase || ''
      const errTb = detail.traceback || ''
      const errLog = detail.log_path || ''
      // 取 traceback 最后 6 行关键堆栈（system 消息走纯文本，太多会刷屏）
      const tbLines = errTb
        ? errTb.split('\n').filter((l: string) => l.trim()).slice(-12).join('\n')
        : ''
      const logHint = errLog ? `\n\n📄 完整 traceback: ${errLog}` : ''
      s.chatHistory.push({
        id: nextMsgId(),
        role: 'system',
        content: `❌ 出错${errPhase ? `（${errPhase}）` : ''}: ${errMsg}${tbLines ? '\n\n' + tbLines : ''}${logHint}`,
        timestamp: new Date().toISOString(),
      })
    }
    if (event.event_type === 'interrupted') {
      s.isGenerating = false
      s.completionStatus = 'error'
      s.completionMessage = detail.message || '已中断'
      s.agentStartedAt = 0
      s.chatHistory.push({
        id: nextMsgId(),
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
      s.agentStartedAt = 0
      // agent_message 已通过 display_content 包含问题文本，此处不再 push 消息避免重复
    }

    // 上下文容量指标
    if (event.event_type === 'context_metrics') {
      s.contextMetrics = detail as unknown as ContextBreakdown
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
    agentStartedAt,
    contextMetrics,
    // session management
    openSession,
    openSessionTemp,
    renameSession,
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
