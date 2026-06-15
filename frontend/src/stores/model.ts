import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { ModelConfig, RoutingRule } from '@/types'
import { listModels, getRouting } from '@/api/model'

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

  return { models, routingRules, fetchModels, fetchRouting }
})
