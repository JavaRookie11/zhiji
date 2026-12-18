// 一键成片（M4）：项目 / 剧本 / 资产 / 分镜 / 镜头 / 时间线 / 导出 / 流水线。
import { useApi } from '~/composables/useApi'

export interface DramaCounts {
  episode_count: number
  shot_count: number
  done_shot_count: number
  export_count: number
}

export interface DramaProject extends Partial<DramaCounts> {
  id: number
  name: string
  style: string
  style_label: string
  aspect_ratio: string
  duration_mode: string
  duration_value: number | null
  max_shot_seconds: number
  default_video_model_id: number | null
  default_resolution: string
  script_source: string
  episode_range: string | null
  world_name: string | null
  world_desc: string | null
  style_ref: string | null
  cover_url: string | null
  status: string
  created_at: string | null
  updated_at: string | null
}

export interface DramaEpisode {
  id: number
  episode_no: number
  title: string | null
  script_text: string | null
  word_count: number
  review_status: string
  parse_status: string
  storyboard_status: string
}

export interface DramaAsset {
  id: number
  asset_type: string
  type_label: string
  name: string
  description: string | null
  prompt: string | null
  background: string | null
  main_image_asset_id: number | null
  main_image_url: string | null
  episode_ids: number[]
  review_status: string
  status: string
}

export interface DramaVersion {
  id: number
  shot_id: number
  task_id: number | null
  video_asset_id: number | null
  video_url: string | null
  tag: string
  is_selected: boolean
  source: string
}

export interface DramaShot {
  id: number
  scene_id: number | null
  shot_no: number
  sort_order: number
  script_text: string | null
  prompt: string | null
  video_model_id: number | null
  resolution: string | null
  duration_sec: number | null
  mode: string | null
  refs: Array<{ asset_id: number; type?: string }>
  confirm_status: string
  status: string
  versions?: DramaVersion[]
}

export interface DramaScene {
  id: number
  scene_no: number
  name: string | null
  script_text: string | null
  confirm_status: string
  shots: DramaShot[]
}

export interface DramaOverviewStep {
  key: string
  name: string
  status: string
  stats: Record<string, number | boolean>
  hint: string
}

export interface DramaOverview {
  project: DramaProject
  steps: DramaOverviewStep[]
  episodes: DramaEpisode[]
}

export interface DramaStoryboardEpisode extends DramaEpisode {
  scenes: DramaScene[]
}

export interface DramaTimelineItem {
  shot_id: number
  shot_no: number
  version_id: number
  video_asset_id: number
  url: string
  duration_ms: number
}

export interface DramaExport {
  id: number
  project_id: number
  episode_id: number | null
  url: string | null
  duration_ms: number | null
  size_bytes: number | null
  status: string
  created_at: string | null
}

export interface DramaModel {
  id: number
  model_key: string
  display_name: string
  capability: string
  capabilities: Record<string, any>
}

export function useDramaApi() {
  const { request } = useApi()

  const listProjects = (keyword?: string) => {
    const q = new URLSearchParams({ page: '1', page_size: '60' })
    if (keyword) q.set('keyword', keyword)
    return request<{ items: DramaProject[]; total: number }>('/drama/projects?' + q.toString())
  }

  const createProject = (body: Record<string, any>) =>
    request<DramaProject>('/drama/projects', { method: 'POST', body })

  const getProject = (id: number) => request<DramaProject>('/drama/projects/' + id)

  const patchProject = (id: number, body: Record<string, any>) =>
    request<DramaProject>('/drama/projects/' + id, { method: 'PATCH', body })

  const deleteProject = (id: number) =>
    request('/drama/projects/' + id, { method: 'DELETE' })

  const overview = (id: number) => request<DramaOverview>('/drama/projects/' + id + '/overview')

  const estimate = (id: number) =>
    request<{ shots: number; per_shot_points: number; min_points: number; max_points: number; balance: number }>(
      '/drama/projects/' + id + '/estimate',
      { method: 'POST' }
    )

  const episodes = (id: number) => request<DramaEpisode[]>('/drama/projects/' + id + '/episodes')

  const importScript = (id: number, text: string, reset = true) =>
    request<DramaEpisode[]>('/drama/projects/' + id + '/script/import', {
      method: 'POST',
      body: { text, reset }
    })

  const parseScript = (id: number, episodeId?: number | null) =>
    request<{ episodes: number; scenes: number; shots: number }>('/drama/projects/' + id + '/script/parse', {
      method: 'POST',
      body: { episode_id: episodeId ?? null }
    })

  const patchEpisode = (id: number, episodeId: number, body: Record<string, any>) =>
    request<DramaEpisode>('/drama/projects/' + id + '/episodes/' + episodeId, {
      method: 'PATCH',
      body
    })

  const approveEpisode = (id: number, episodeId: number, approved = true) =>
    request<DramaEpisode>('/drama/projects/' + id + '/episodes/' + episodeId + '/approve', {
      method: 'POST',
      body: { approved }
    })

  const storyboard = (id: number, episodeId?: number | null) => {
    const q = new URLSearchParams()
    if (episodeId) q.set('episode_id', String(episodeId))
    return request<{ episodes: DramaStoryboardEpisode[] }>(
      '/drama/projects/' + id + '/storyboard?' + q.toString()
    )
  }

  const approveStoryboard = (id: number, episodeId: number) =>
    request<{ shots: number }>(
      '/drama/projects/' + id + '/episodes/' + episodeId + '/storyboard/approve',
      { method: 'POST' }
    )

  const assets = (id: number) => request<DramaAsset[]>('/drama/projects/' + id + '/assets')

  const createAsset = (id: number, body: Record<string, any>) =>
    request<DramaAsset>('/drama/projects/' + id + '/assets', { method: 'POST', body })

  const patchAsset = (id: number, assetId: number, body: Record<string, any>) =>
    request<DramaAsset>('/drama/projects/' + id + '/assets/' + assetId, {
      method: 'PATCH',
      body
    })

  const deleteAsset = (id: number, assetId: number) =>
    request('/drama/projects/' + id + '/assets/' + assetId, { method: 'DELETE' })

  const patchShot = (id: number, shotId: number, body: Record<string, any>) =>
    request<DramaShot>('/drama/projects/' + id + '/shots/' + shotId, { method: 'PATCH', body })

  const addShot = (id: number, body: Record<string, any>) =>
    request<DramaShot>('/drama/projects/' + id + '/shots', { method: 'POST', body })

  const deleteShot = (id: number, shotId: number) =>
    request('/drama/projects/' + id + '/shots/' + shotId, { method: 'DELETE' })

  const generateShot = (id: number, shotId: number) =>
    request<{ task_no: string; status: string; estimated_points: number; shot_id: number }>(
      '/drama/projects/' + id + '/shots/' + shotId + '/generate',
      { method: 'POST' }
    )

  const generatePending = (id: number, limit = 5, episodeId?: number | null) =>
    request<{
      submitted: Array<{ task_no: string; shot_id: number; estimated_points: number }>
      errors: Array<{ shot_id: number; message: string }>
    }>('/drama/projects/' + id + '/shots/generate-pending', {
      method: 'POST',
      body: { limit, episode_id: episodeId ?? null }
    })

  const shotVersions = (id: number, shotId: number) =>
    request<DramaVersion[]>('/drama/projects/' + id + '/shots/' + shotId + '/versions')

  const selectVersion = (id: number, shotId: number, versionId: number) =>
    request('/drama/projects/' + id + '/shots/' + shotId + '/versions/' + versionId + '/select', {
      method: 'POST'
    })

  const buildTimeline = (id: number, episodeId: number) =>
    request<{ items: DramaTimelineItem[]; duration_ms: number }>(
      '/drama/projects/' + id + '/episodes/' + episodeId + '/timeline/build',
      { method: 'POST' }
    )

  const getTimeline = (id: number, episodeId: number) =>
    request<{ items: DramaTimelineItem[]; duration_ms: number; status: string }>(
      '/drama/projects/' + id + '/episodes/' + episodeId + '/timeline'
    )

  const exportEpisode = (id: number, episodeId: number) =>
    request<DramaExport>('/drama/projects/' + id + '/episodes/' + episodeId + '/export', {
      method: 'POST'
    })

  const exports = (id: number) => request<DramaExport[]>('/drama/projects/' + id + '/exports')

  const pipeline = (id: number) =>
    request<{ run: any; steps: any[]; overview: DramaOverview }>('/drama/projects/' + id + '/pipeline')

  const startPipeline = (id: number, mode = 'auto_gate') =>
    request<any>('/drama/projects/' + id + '/pipeline/start', { method: 'POST', body: { mode } })

  const approvePipelineStep = (id: number, stepKey: string) =>
    request<any>('/drama/projects/' + id + '/pipeline/steps/' + stepKey + '/approve', {
      method: 'POST'
    })

  const cancelPipeline = (id: number) =>
    request<any>('/drama/projects/' + id + '/pipeline/cancel', { method: 'POST' })

  const task = (taskNo: string) => request<any>('/tasks/' + taskNo)

  const videoModels = () => request<DramaModel[]>('/models?capability=text_to_video')

  const uploadImage = async (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<{ url: string; asset_id: number; width?: number; height?: number }>(
      '/canvas-studio/upload/image',
      { method: 'POST', body: fd }
    )
  }

  return {
    listProjects,
    createProject,
    getProject,
    patchProject,
    deleteProject,
    overview,
    estimate,
    episodes,
    importScript,
    parseScript,
    patchEpisode,
    approveEpisode,
    storyboard,
    approveStoryboard,
    assets,
    createAsset,
    patchAsset,
    deleteAsset,
    patchShot,
    addShot,
    deleteShot,
    generateShot,
    generatePending,
    shotVersions,
    selectVersion,
    buildTimeline,
    getTimeline,
    exportEpisode,
    exports,
    pipeline,
    startPipeline,
    approvePipelineStep,
    cancelPipeline,
    task,
    videoModels,
    uploadImage
  }
}

export function statusLabel(status: string | undefined): string {
  const map: Record<string, string> = {
    draft: '草稿',
    review: '待审阅',
    producing: '制作中',
    done: '已完成',
    pending: '未开始',
    running: '进行中',
    awaiting_review: '待审阅',
    succeeded: '已完成',
    failed: '失败',
    canceled: '已取消',
    generating: '生成中',
    confirmed: '已确认'
  }
  return map[status || ''] || status || '—'
}
