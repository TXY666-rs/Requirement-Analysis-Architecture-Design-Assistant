import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { ModelConfig, RoutingRule } from '@/types'
import { listModels, getRouting, setDefaultModel } from '@/api/model'

export const useModelStore = defineStore('model', () => {
  const models = ref<ModelConfig[]>([])
  const routingRules = ref<RoutingRule[]>([])

  async function fetchModels() {
    const { data } = await listModels()
    models.value = data.models || []
  }

  async function fetchRouting() {
    const { data } = await getRouting()
    routingRules.value = data.rules || []
  }

  async function setDefault(id: number) {
    await setDefaultModel(id)
    await fetchModels()
  }

  const defaultModel = computed(() => models.value.find(m => m.is_default) || null)

  return { models, routingRules, fetchModels, fetchRouting, setDefault, defaultModel }
})
