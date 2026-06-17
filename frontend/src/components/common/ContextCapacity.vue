<template>
  <div class="context-capacity" @mouseenter="showPopover = true" @mouseleave="showPopover = false">
    <!-- 迷你进度条 + 百分比 -->
    <div class="capacity-trigger">
      <div class="capacity-bar-mini">
        <div
          class="capacity-fill-mini"
          :style="{ width: percentage + '%' }"
          :class="colorClass"
        ></div>
      </div>
      <span class="capacity-text" :class="colorClass">{{ percentage }}%</span>
    </div>

    <!-- 悬浮弹窗 -->
    <Transition name="popover-fade">
      <div v-if="showPopover && metrics" class="capacity-popover">
        <div class="popover-header">
          <span class="popover-title">上下文容量</span>
          <span class="popover-ratio">{{ formatTokens(metrics.total) }}/{{ formatTokens(metrics.window_size) }} ({{ percentage }}%)</span>
        </div>
        <div class="popover-bar">
          <div
            class="popover-bar-fill"
            :style="{ width: percentage + '%' }"
            :class="colorClass"
          ></div>
        </div>
        <div class="popover-breakdown">
          <div
            v-for="item in breakdownItems"
            :key="item.key"
            class="breakdown-row"
          >
            <span class="breakdown-dot" :style="{ backgroundColor: item.color }"></span>
            <span class="breakdown-label">{{ item.label }}</span>
            <span class="breakdown-value">{{ item.display }}</span>
          </div>
        </div>
        <div v-if="metrics.compressed" class="popover-compressed-hint">
          ⚡ 已自动压缩早期对话
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import type { ContextBreakdown } from '@/types'

const props = defineProps<{
  metrics: ContextBreakdown | null
}>()

const showPopover = ref(false)

const percentage = computed(() => {
  if (!props.metrics) return 0
  return Math.min(100, Math.round(props.metrics.usage_ratio * 100))
})

const colorClass = computed(() => {
  const p = percentage.value
  if (p >= 70) return 'danger'
  if (p >= 50) return 'warning'
  return 'normal'
})

const breakdownItems = computed(() => {
  if (!props.metrics) return []
  const bd = props.metrics.breakdown
  const total = props.metrics.total || 1
  return [
    {
      key: 'system_prompt',
      label: '系统提示词',
      value: bd.system_prompt,
      display: formatTokens(bd.system_prompt) + ` (${Math.round(bd.system_prompt / total * 100)}%)`,
      color: '#6366f1',
    },
    {
      key: 'tools',
      label: '工具 Schema',
      value: bd.tools,
      display: formatTokens(bd.tools) + ` (${Math.round(bd.tools / total * 100)}%)`,
      color: '#3b82f6',
    },
    {
      key: 'artifacts',
      label: '产物上下文',
      value: bd.artifacts,
      display: formatTokens(bd.artifacts) + ` (${Math.round(bd.artifacts / total * 100)}%)`,
      color: '#60a5fa',
    },
    {
      key: 'messages',
      label: '历史消息',
      value: bd.messages,
      display: formatTokens(bd.messages) + ` (${Math.round(bd.messages / total * 100)}%)`,
      color: '#1e40af',
    },
    {
      key: 'uploaded_docs',
      label: '上传文档',
      value: bd.uploaded_docs,
      display: formatTokens(bd.uploaded_docs) + ` (${Math.round(bd.uploaded_docs / total * 100)}%)`,
      color: '#334155',
    },
  ].sort((a, b) => b.value - a.value)
})

function formatTokens(n: number): string {
  if (n >= 10000) return (n / 10000).toFixed(1) + '万'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}
</script>

<style scoped>
.context-capacity {
  position: relative;
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.capacity-trigger {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: var(--radius-md, 6px);
  transition: background 0.15s ease;
}
.capacity-trigger:hover {
  background: var(--color-surface-hover, rgba(255,255,255,0.06));
}

.capacity-bar-mini {
  width: 40px;
  height: 4px;
  background: var(--color-bg-tertiary, #2a2a2a);
  border-radius: 2px;
  overflow: hidden;
}
.capacity-fill-mini {
  height: 100%;
  border-radius: 2px;
  transition: width 0.4s ease, background 0.3s ease;
}
.capacity-fill-mini.normal { background: #3b82f6; }
.capacity-fill-mini.warning { background: #f59e0b; }
.capacity-fill-mini.danger { background: #ef4444; }

.capacity-text {
  font-size: 11px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  font-family: var(--font-mono, ui-monospace, monospace);
}
.capacity-text.normal { color: #93c5fd; }
.capacity-text.warning { color: #fbbf24; }
.capacity-text.danger { color: #f87171; }

/* Popover */
.capacity-popover {
  position: absolute;
  bottom: calc(100% + 10px);
  left: 50%;
  transform: translateX(-50%);
  width: 260px;
  background: #1e1e22;
  border: 1px solid rgba(255,255,255,0.1);
  border-radius: 10px;
  padding: 14px 16px;
  box-shadow: 0 8px 30px rgba(0,0,0,0.4);
  z-index: 100;
}
.capacity-popover::after {
  content: '';
  position: absolute;
  bottom: -6px;
  left: 50%;
  transform: translateX(-50%) rotate(45deg);
  width: 10px;
  height: 10px;
  background: #1e1e22;
  border-right: 1px solid rgba(255,255,255,0.1);
  border-bottom: 1px solid rgba(255,255,255,0.1);
}

.popover-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}
.popover-title {
  font-size: 13px;
  font-weight: 600;
  color: #e5e7eb;
}
.popover-ratio {
  font-size: 11px;
  color: #9ca3af;
  font-family: var(--font-mono, ui-monospace, monospace);
}

.popover-bar {
  width: 100%;
  height: 6px;
  background: #2a2a2e;
  border-radius: 3px;
  overflow: hidden;
  margin-bottom: 14px;
}
.popover-bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.4s ease;
}
.popover-bar-fill.normal { background: #3b82f6; }
.popover-bar-fill.warning { background: #f59e0b; }
.popover-bar-fill.danger { background: #ef4444; }

.popover-breakdown {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.breakdown-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}
.breakdown-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.breakdown-label {
  flex: 1;
  color: #d1d5db;
}
.breakdown-value {
  color: #9ca3af;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.popover-compressed-hint {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid rgba(255,255,255,0.08);
  font-size: 11px;
  color: #a78bfa;
}

/* Transition */
.popover-fade-enter-active,
.popover-fade-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}
.popover-fade-enter-from,
.popover-fade-leave-to {
  opacity: 0;
  transform: translateX(-50%) translateY(4px);
}
</style>
