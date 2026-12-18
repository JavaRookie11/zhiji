import { errText } from '~/composables/useApi'

export interface MediaAsset {
  id: number
  url: string
  thumbnail_url: string | null
  asset_type: string
  duration_ms: number | null
}

export interface MediaRecord {
  task_no: string
  status: string
  prompt: string | null
  model_key: string | null
  model_name: string | null
  params: Record<string, any>
  estimated_points: number
  actual_points: number | null
  assets: MediaAsset[]
  error: { code: any; message: string | null } | null
  created_at: string | null
  finished_at: string | null
}

/** 生成记录列表：按提示词搜索、时间倒序、游标翻页、软删除。 */
export function useMediaRecords(kind: 'image' | 'video') {
  const { request } = useApi()
  const items = ref<MediaRecord[]>([])
  const nextCursor = ref<number | null>(null)
  const keyword = ref('')
  const loading = ref(false)
  const loadingMore = ref(false)
  const errorMsg = ref('')

  async function fetchPage(cursor: number | null): Promise<{ items: MediaRecord[]; next_cursor: number | null }> {
    const q = new URLSearchParams()
    if (keyword.value.trim()) q.set('q', keyword.value.trim())
    if (cursor) q.set('cursor', String(cursor))
    q.set('limit', '12')
    return request<any>('/' + kind + '-studio/records?' + q.toString())
  }

  async function load() {
    loading.value = true
    errorMsg.value = ''
    try {
      const data = await fetchPage(null)
      items.value = data.items || []
      nextCursor.value = data.next_cursor == null ? null : data.next_cursor
    } catch (e) {
      errorMsg.value = errText(e)
    } finally {
      loading.value = false
    }
  }

  async function loadMore() {
    if (nextCursor.value == null || loadingMore.value) return
    loadingMore.value = true
    errorMsg.value = ''
    try {
      const data = await fetchPage(nextCursor.value)
      const seen = new Set(items.value.map((i) => i.task_no))
      const more = (data.items || []).filter((i: MediaRecord) => !seen.has(i.task_no))
      items.value = items.value.concat(more)
      nextCursor.value = data.next_cursor == null ? null : data.next_cursor
    } catch (e) {
      errorMsg.value = errText(e)
    } finally {
      loadingMore.value = false
    }
  }

  async function remove(taskNo: string) {
    await request('/' + kind + '-studio/records/' + taskNo, { method: 'DELETE' })
    items.value = items.value.filter((i) => i.task_no !== taskNo)
  }

  return { items, nextCursor, keyword, loading, loadingMore, errorMsg, load, loadMore, remove }
}
