<template>
  <div class="model-switcher" ref="wrapperRef">
    <button
      class="switcher-trigger"
      :class="{ active: isOpen, switching: isSwitching }"
      @click="toggleDropdown"
      :title="currentModel ? `${currentModel.name} (${currentModel.model_name})` : '未配置模型'"
    >
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 2L2 7l10 5 10-5-10-5z" />
        <path d="M2 17l10 5 10-5" />
        <path d="M2 12l10 5 10-5" />
      </svg>
      <span class="trigger-label">{{ displayName }}</span>
      <svg class="chevron" :class="{ open: isOpen }" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="6 9 12 15 18 9" />
      </svg>
    </button>

    <Transition name="dropdown-fade">
      <div v-if="isOpen" class="switcher-dropdown">
        <div class="dropdown-header">切换模型</div>
        <button
          v-for="model in modelStore.models"
          :key="model.id"
          class="dropdown-item"
          :class="{ selected: model.is_default, switching: switchingId === model.id }"
          @click="handleSelect(model)"
          :disabled="isSwitching"
        >
          <span class="item-name">{{ model.name }}</span>
          <span class="item-model">{{ model.model_name }}</span>
          <span v-if="model.is_default" class="item-badge">当前</span>
          <svg v-if="switchingId === model.id" class="item-spinner" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83" />
          </svg>
        </button>
        <div v-if="!modelStore.models.length" class="dropdown-empty">
          暂无模型，请前往模型配置添加
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useModelStore } from '@/stores/model'
import type { ModelConfig } from '@/types'

const modelStore = useModelStore()
const isOpen = ref(false)
const switchingId = ref<number | null>(null)
const wrapperRef = ref<HTMLElement | null>(null)

const isSwitching = computed(() => switchingId.value !== null)

const currentModel = computed(() => modelStore.defaultModel)

const displayName = computed(() => {
  if (isSwitching.value) return '切换中...'
  return currentModel.value?.name || '未配置模型'
})

function toggleDropdown() {
  if (isSwitching.value) return
  isOpen.value = !isOpen.value
  if (isOpen.value && !modelStore.models.length) {
    modelStore.fetchModels()
  }
}

async function handleSelect(model: ModelConfig) {
  if (model.is_default || isSwitching.value) return
  switchingId.value = model.id
  try {
    await modelStore.setDefault(model.id)
  } catch (e) {
    console.error('切换模型失败:', e)
  } finally {
    switchingId.value = null
    isOpen.value = false
  }
}

function handleClickOutside(e: MouseEvent) {
  if (wrapperRef.value && !wrapperRef.value.contains(e.target as Node)) {
    isOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  if (!modelStore.models.length) {
    modelStore.fetchModels()
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('click', handleClickOutside)
})
</script>

<style scoped>
.model-switcher {
  position: relative;
  display: inline-flex;
}

.switcher-trigger {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 8px;
  background: rgba(255,255,255,0.03);
  color: rgba(255,255,255,0.55);
  font-size: 12px;
  font-family: inherit;
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
  max-width: 180px;
}
.switcher-trigger:hover {
  background: rgba(255,255,255,0.06);
  border-color: rgba(255,255,255,0.15);
  color: rgba(255,255,255,0.8);
}
.switcher-trigger.active {
  border-color: rgba(139, 92, 246, 0.4);
  color: rgba(255,255,255,0.8);
}
.switcher-trigger.switching {
  opacity: 0.6;
  cursor: wait;
}

.trigger-label {
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 120px;
}

.chevron {
  flex-shrink: 0;
  transition: transform 0.2s;
  opacity: 0.4;
}
.chevron.open {
  transform: rotate(180deg);
}

/* Dropdown */
.switcher-dropdown {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 0;
  min-width: 220px;
  max-width: 300px;
  background: #1e1e2e;
  border: 1px solid rgba(255,255,255,0.1);
  border-radius: 10px;
  padding: 4px;
  box-shadow: 0 8px 24px rgba(0,0,0,0.4);
  z-index: 1000;
}

.dropdown-header {
  padding: 6px 10px 4px;
  font-size: 11px;
  color: rgba(255,255,255,0.3);
  font-weight: 500;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.dropdown-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: rgba(255,255,255,0.7);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  transition: background 0.1s;
  text-align: left;
}
.dropdown-item:hover:not(:disabled) {
  background: rgba(139, 92, 246, 0.1);
}
.dropdown-item.selected {
  color: #a78bfa;
}
.dropdown-item:disabled {
  cursor: wait;
  opacity: 0.5;
}
.dropdown-item.switching {
  background: rgba(139, 92, 246, 0.06);
}

.item-name {
  font-weight: 500;
  flex-shrink: 0;
}

.item-model {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  color: rgba(255,255,255,0.35);
}

.item-badge {
  flex-shrink: 0;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(139, 92, 246, 0.15);
  color: #a78bfa;
  font-size: 10px;
  font-weight: 500;
}

.item-spinner {
  flex-shrink: 0;
  animation: spin 1s linear infinite;
  color: #a78bfa;
}

.dropdown-empty {
  padding: 12px 10px;
  font-size: 12px;
  color: rgba(255,255,255,0.3);
  text-align: center;
}

/* Transitions */
.dropdown-fade-enter-active,
.dropdown-fade-leave-active {
  transition: opacity 0.15s, transform 0.15s;
}
.dropdown-fade-enter-from,
.dropdown-fade-leave-to {
  opacity: 0;
  transform: translateY(4px);
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
