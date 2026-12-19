// 我的画布（M3）：项目 / 画布图 / 版本 / 编辑锁 / 画布内生成 / 资产。
import { useApi } from '~/composables/useApi'

export interface CanvasProject {
  id: number
  name: string
  description: string
  cover_url: string | null
  canvas_count: number
  last_canvas_id: number | null
  last_edited_at: string | null
  created_at: string | null
}

export interface CanvasNode {
  id: string
  type: string
  x: number
  y: number
  data: Record<string, any>
}

export interface CanvasEdge {
  id: string
  source: string
  target: string
  sourceHandle: string
  targetHandle: string
}

export interface CanvasViewport {
  x: number
  y: number
  zoom: number
}

export interface CanvasGraph {
  nodes: CanvasNode[]
  edges: CanvasEdge[]
  viewport: CanvasViewport
}

export interface CanvasPayload {
  id: number
  project_id: number
  name: string
  cover_url: string | null
  sort_order: number
  version: number
  node_count: number
  edge_count: number
  updated_at: string | null
  created_at: string | null
  locked: boolean
  lock_owner: string | null
  graph?: CanvasGraph
}

export interface CanvasHandle {
  id: string
  direction: 'in' | 'out'
  data_type: string
  label?: string
}

export interface CanvasNodeType {
  type_key: string
  category: string
  display_name: string
  icon: string | null
  description: string | null
  capability: string | null
  input_schema: any
  output_schema: any
  handles: CanvasHandle[]
  pricing_api: string | null
  sort_order: number
}

export interface CanvasVersion {
  id: number
  version: number
  node_count: number
  edge_count: number
  created_at: string | null
}

export interface CanvasHistoryItem {
  task_no: string
  status: string
  biz_type: string
  estimated_points: number
  actual_points: number | null
  result: { assets?: Array<{ id: number; url: string; asset_type: string }> } | null
  created_at: string | null
  node_id: string | null
  prompt: string | null
}

export interface AssetItem {
  id: number
  asset_type: string
  source: string
  name: string
  url: string
  thumbnail_url: string | null
  width: number | null
  height: number | null
  duration_ms: number | null
  folder_id?: number | null
  tags?: string[]
  created_at: string | null
}

export interface AssetFolder {
  id: number
  parent_id: number | null
  name: string
  level: number
  path: string
}

export interface AssetTag {
  id: number
  name: string
}

export interface StudioModel {
  id: number
  model_key: string
  display_name: string
  capability: string
  capabilities?: Record<string, any> | null
  pricing?: Record<string, any> | null
}

export function useCanvasApi() {
  const { request } = useApi()

  const listProjects = (params: { keyword?: string; sort?: string; order?: string; page?: number; page_size?: number } = {}) => {
    const q = new URLSearchParams()
    if (params.keyword) q.set('keyword', params.keyword)
    q.set('sort', params.sort || 'last_edited')
    q.set('order', params.order || 'desc')
    q.set('page', String(params.page || 1))
    q.set('page_size', String(params.page_size || 20))
    return request<{ items: CanvasProject[]; page: number; page_size: number; total: number }>(
      '/canvas-studio/projects?' + q.toString()
    )
  }

  const createProject = (body: { name: string; description?: string }) =>
    request<{ project: CanvasProject; canvas: CanvasPayload }>('/canvas-studio/projects', {
      method: 'POST',
      body
    })

  const getProject = (id: number) =>
    request<CanvasProject>('/canvas-studio/projects/' + id)

  const patchProject = (id: number, body: { name?: string; description?: string; cover_url?: string }) =>
    request<CanvasProject>('/canvas-studio/projects/' + id, { method: 'PATCH', body })

  const deleteProject = (id: number) =>
    request('/canvas-studio/projects/' + id, { method: 'DELETE' })

  const listCanvases = (projectId: number) =>
    request<CanvasPayload[]>('/canvas-studio/projects/' + projectId + '/canvases')

  const createCanvas = (projectId: number, name?: string) =>
    request<CanvasPayload>('/canvas-studio/projects/' + projectId + '/canvases', {
      method: 'POST',
      body: { name }
    })

  const getCanvas = (projectId: number, canvasId: number) =>
    request<CanvasPayload>('/canvas-studio/projects/' + projectId + '/canvases/' + canvasId)

  const saveCanvas = (
    projectId: number,
    canvasId: number,
    body: { graph: CanvasGraph; version: number; snapshot?: boolean }
  ) =>
    request<CanvasPayload>('/canvas-studio/projects/' + projectId + '/canvases/' + canvasId, {
      method: 'PUT',
      body
    })

  const listVersions = (projectId: number, canvasId: number) =>
    request<CanvasVersion[]>(
      '/canvas-studio/projects/' + projectId + '/canvases/' + canvasId + '/versions'
    )

  const restoreVersion = (projectId: number, canvasId: number, versionId: number) =>
    request<CanvasPayload>(
      '/canvas-studio/projects/' + projectId + '/canvases/' + canvasId + '/versions/' + versionId + '/restore',
      { method: 'POST' }
    )

  const acquireLock = (projectId: number, canvasId: number, owner: string) =>
    request<CanvasPayload>('/canvas-studio/projects/' + projectId + '/canvases/' + canvasId + '/lock', {
      method: 'POST',
      body: { owner }
    })

  const releaseLock = (projectId: number, canvasId: number, owner: string) =>
    request<CanvasPayload>(
      '/canvas-studio/projects/' + projectId + '/canvases/' + canvasId + '/lock?owner=' + encodeURIComponent(owner),
      { method: 'DELETE' }
    )

  const nodeTypes = () => request<CanvasNodeType[]>('/canvas-studio/node-types')

  const imageModels = () => request<StudioModel[]>('/image-studio/models')
  const videoModels = () => request<StudioModel[]>('/video-studio/models')

  const generate = (
    kind: string,
    body: {
      canvas_id: number
      node_id: string
      model_key: string
      prompt: string
      params?: Record<string, any>
      reference_asset_ids?: number[]
      first_frame_asset_id?: number | null
      last_frame_asset_id?: number | null
    }
  ) =>
    request<{ task_no: string; status: string; estimated_points: number; node_id: string }>(
      '/canvas-studio/generate/' + kind,
      { method: 'POST', body }
    )

  const task = (taskNo: string) => request<any>('/tasks/' + taskNo)

  const history = (canvasId: number, type?: string) => {
    const q = new URLSearchParams({ canvas_id: String(canvasId) })
    if (type) q.set('type', type)
    return request<{ items: CanvasHistoryItem[] }>('/canvas-studio/history?' + q.toString())
  }

  const assets = (params: {
    asset_type?: string
    folder_id?: number
    unfiled?: boolean
    tag?: string
    keyword?: string
  } = {}) => {
    const q = new URLSearchParams()
    if (params.asset_type) q.set('asset_type', params.asset_type)
    if (params.folder_id) q.set('folder_id', String(params.folder_id))
    if (params.unfiled) q.set('unfiled', 'true')
    if (params.tag) q.set('tag', params.tag)
    if (params.keyword) q.set('keyword', params.keyword)
    return request<{ items: AssetItem[] }>('/canvas-studio/assets?' + q.toString())
  }

  const listFolders = () => request<AssetFolder[]>('/canvas-studio/folders')

  const createFolder = (name: string, parentId?: number | null) =>
    request<AssetFolder>('/canvas-studio/folders', {
      method: 'POST',
      body: { name, parent_id: parentId ?? null }
    })

  const deleteFolder = (id: number) =>
    request('/canvas-studio/folders/' + id, { method: 'DELETE' })

  const listTags = () => request<AssetTag[]>('/canvas-studio/tags')

  const createTag = (name: string) =>
    request<AssetTag>('/canvas-studio/tags', { method: 'POST', body: { name } })

  const updateAsset = (
    id: number,
    body: { name?: string; folder_id?: number | null; tags?: string[] }
  ) =>
    request<{ id: number; name: string; folder_id: number | null; tags: string[] }>(
      '/canvas-studio/assets/' + id,
      { method: 'PATCH', body }
    )

  const batchSaveAssets = (body: { asset_ids: number[]; folder_id?: number | null; tags?: string[] }) =>
    request<Array<{ id: number; name: string; folder_id: number | null; tags: string[] }>>(
      '/canvas-studio/assets/batch-save',
      { method: 'POST', body }
    )

  const upload = async (kind: 'image' | 'video' | 'audio', file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<{ url: string; width?: number; height?: number; asset_id: number; format?: string }>(
      '/canvas-studio/upload/' + kind,
      { method: 'POST', body: fd }
    )
  }

  /** 图像处理工具集（裁剪 / 宫格 / 标注 / 放大 / 扩图 / 抠图 / 擦除 / 重绘 / 全景）。 */
  const processImage = (assetId: number, operation: string, params: Record<string, any> = {}) =>
    request<{ operation: string; assets: AssetItem[] }>('/canvas-studio/image/process', {
      method: 'POST',
      body: { asset_id: assetId, operation, params }
    })

  /** 视频后处理（enhance / subtitle-erase / remake）。 */
  const processVideo = (operation: string, assetId: number, params: Record<string, any> = {}) =>
    request<{ operation: string; assets: AssetItem[] }>('/canvas-studio/video/' + operation, {
      method: 'POST',
      body: { asset_id: assetId, params }
    })

  /** 按能力拉模型（tts / music / llm / text_to_image ...）。 */
  const modelsByCapability = (capability: string) =>
    request<StudioModel[]>('/models?capability=' + encodeURIComponent(capability))

  return {
    listProjects,
    createProject,
    getProject,
    patchProject,
    deleteProject,
    listCanvases,
    createCanvas,
    getCanvas,
    saveCanvas,
    listVersions,
    restoreVersion,
    acquireLock,
    releaseLock,
    nodeTypes,
    imageModels,
    videoModels,
    modelsByCapability,
    generate,
    task,
    history,
    assets,
    listFolders,
    createFolder,
    deleteFolder,
    listTags,
    createTag,
    updateAsset,
    batchSaveAssets,
    upload,
    processImage,
    processVideo
  }
}

/** 相对时间：刚刚 / 3 分钟前 / 2 小时前 / 3 天前。 */
export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return '—'
  const diff = Date.now() - t
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return Math.floor(diff / 60_000) + ' 分钟前'
  if (diff < 86_400_000) return Math.floor(diff / 3_600_000) + ' 小时前'
  return Math.floor(diff / 86_400_000) + ' 天前'
}
