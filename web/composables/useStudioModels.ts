import { errText } from '~/composables/useApi'

export interface StudioModel {
  id: number
  model_key: string
  capability: string
  display_name: string
  description: string
  capabilities: Record<string, any>
  pricing?: {
    billing_mode: string
    unit_points: number
    min_points?: number
    max_points?: number
    formula?: { factors?: Record<string, Record<string, number>> }
  }
}

/**
 * 模型列表 + 选项裁剪。
 * 后端计价引擎对「维度传了但取值不在系数表里」会直接报 44002，
 * 所以前端必须先取「能力集 ∩ 计价系数」的交集再提交。
 */
export function useStudioModels(kind: 'image' | 'video') {
  const { request } = useApi()
  const models = ref<StudioModel[]>([])
  const modelKey = ref('')
  const loading = ref(false)
  const errorMsg = ref('')

  const current = computed<StudioModel | null>(
    () => models.value.filter((m) => m.model_key === modelKey.value)[0] || null
  )

  function factorKeys(dim: string): string[] | null {
    const m = current.value
    const f = m && m.pricing && m.pricing.formula && m.pricing.formula.factors
    const table = f ? f[dim] : null
    if (!table || typeof table !== 'object') return null
    return Object.keys(table)
  }

  function options(dim: string, caps: unknown): string[] {
    const list = Array.isArray(caps) ? (caps as string[]).slice() : []
    const keys = factorKeys(dim)
    if (!keys) return list
    const inter = list.filter((v) => keys.indexOf(v) >= 0)
    return inter.length ? inter : keys
  }

  async function load() {
    loading.value = true
    errorMsg.value = ''
    try {
      const list = await request<StudioModel[]>('/' + kind + '-studio/models')
      models.value = list || []
      if (models.value.length && !models.value.some((m) => m.model_key === modelKey.value)) {
        modelKey.value = models.value[0].model_key
      }
      return models.value
    } catch (e) {
      errorMsg.value = errText(e)
      throw e
    } finally {
      loading.value = false
    }
  }

  return { models, modelKey, current, loading, errorMsg, load, options, factorKeys }
}
