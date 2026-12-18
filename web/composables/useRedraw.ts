import type { AssetItem } from '~/composables/useCanvas'

export interface RedrawStats {
  projects: number
  episodes: number
  segments: number
  producing: number
  done: number
}

export interface RedrawProject {
  id: number
  name: string
  cover_url: string
  status: string
  stats: { episodes: number; segments: number; producing: number; done: number }
  created_at: string
  updated_at: string
}

export interface RedrawEpisode {
  id: number
  project_id: number
  episode_no: number
  name: string
  status: string
  extract_status: string
  source_video_asset_id: number | null
  source_video_url: string
  duration_ms: number | null
  created_at: string
  updated_at: string
}

export interface RedrawAsset {
  id: number
  project_id: number
  episode_id: number | null
  asset_type: 'character' | 'prop' | 'scene' | 'frame'
  name: string
  description: string
  image_asset_id: number | null
  image_url: string
  replace_image_asset_id: number | null
  replace_image_url: string
  voice_id: string
  status: string
  meta: Record<string, any>
  created_at: string
  updated_at: string
}

export interface RedrawVersion {
  id: number
  status: string
  video_asset_id: number | null
  video_url: string
  is_current: boolean
  created_at: string
}

export interface RedrawSegment {
  id: number
  project_id: number
  episode_id: number
  sort_order: number
  source_video_url: string
  start_ms: number | null
  end_ms: number | null
  prompt: string
  prompt_version: number
  refs: { asset_id: number; kind: string }[]
  video_settings: Record<string, any>
  use_source_video: boolean
  status: string
  current_video_url: string
  current_video_asset_id: number | null
  versions: RedrawVersion[]
  created_at: string
  updated_at: string
}

export interface RedrawStoryboard {
  episode: RedrawEpisode
  segments: RedrawSegment[]
}

export interface RedrawVoice {
  id: number | null
  name: string
  voice_id: string
  sample_url: string
  remark: string
  source: string
}

export function redrawStatusLabel(status: string): string {
  return (
    {
      draft: '草稿',
      producing: '制作中',
      done: '已完成',
      uploaded: '已上传',
      extracting: '提取中',
      extracted: '已提取',
      replaced: '已替换',
      replacing: '替换中',
      storyboard: '已分镜',
      generating: '生成中',
      pending: '待生成',
      ready: '待生成',
      failed: '失败'
    }[status] || status
  )
}

export function useRedrawApi() {
  const { request } = useApi()

  return {
    stats: () => request<RedrawStats>('/redraw-studio/stats'),
    projects: (query: Record<string, any> = {}) =>
      request<{ items: RedrawProject[]; total: number; page: number; page_size: number }>(
        '/redraw-studio/projects',
        { query }
      ),
    createProject: (body: { name: string; cover_url?: string }) =>
      request<RedrawProject>('/redraw-studio/projects', { method: 'POST', body }),
    getProject: (id: number) => request<RedrawProject & { episodes: RedrawEpisode[] }>(`/redraw-studio/projects/${id}`),
    patchProject: (id: number, body: Record<string, any>) =>
      request<RedrawProject>(`/redraw-studio/projects/${id}`, { method: 'PATCH', body }),
    deleteProject: (id: number) =>
      request<{ deleted: boolean }>(`/redraw-studio/projects/${id}`, { method: 'DELETE' }),
    preset: (id: number) => request<Record<string, any>>(`/redraw-studio/projects/${id}/preset`),

    uploadVideo: async (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return request<AssetItem>('/redraw-studio/upload/video', { method: 'POST', body: form })
    },
    episodes: (projectId: number) =>
      request<RedrawEpisode[]>(`/redraw-studio/projects/${projectId}/episodes`),
    createEpisode: (projectId: number, body: { name: string; source_video_asset_id: number }) =>
      request<RedrawEpisode>(`/redraw-studio/projects/${projectId}/episodes`, {
        method: 'POST',
        body
      }),
    deleteEpisode: (episodeId: number) =>
      request<{ deleted: boolean }>(`/redraw-studio/episodes/${episodeId}`, { method: 'DELETE' }),
    extractAssets: (episodeId: number) =>
      request<{ status: string; asset_count: number }>(
        `/redraw-studio/episodes/${episodeId}/extract-assets`,
        { method: 'POST' }
      ),
    extractStatus: (episodeId: number) =>
      request<{ status: string; asset_count: number; episode_status: string }>(
        `/redraw-studio/episodes/${episodeId}/extract-status`
      ),

    assets: (episodeId: number, params: Record<string, any> = {}) =>
      request<RedrawAsset[]>(`/redraw-studio/episodes/${episodeId}/assets`, { query: params }),
    createAsset: (episodeId: number, body: Record<string, any>) =>
      request<RedrawAsset>(`/redraw-studio/episodes/${episodeId}/assets`, {
        method: 'POST',
        body
      }),
    patchAsset: (assetId: number, body: Record<string, any>) =>
      request<RedrawAsset>(`/redraw-studio/assets/${assetId}`, { method: 'PATCH', body }),
    deleteAsset: (assetId: number) =>
      request<{ deleted: boolean }>(`/redraw-studio/assets/${assetId}`, { method: 'DELETE' }),
    replaceAsset: (assetId: number, body: { prompt?: string; image_asset_id?: number }) =>
      request<RedrawAsset>(`/redraw-studio/assets/${assetId}/replace`, { method: 'POST', body }),
    assetHistory: (assetId: number) =>
      request<{ id: number; url: string; prompt: string; status: string }[]>(
        `/redraw-studio/assets/${assetId}/generate-history`
      ),
    voices: () => request<RedrawVoice[]>('/redraw-studio/voices'),

    storyboard: (episodeId: number) =>
      request<RedrawStoryboard>(`/redraw-studio/episodes/${episodeId}/storyboard`),
    infer: (episodeId: number, body: { segment_seconds?: number; replace?: boolean } = {}) =>
      request<RedrawStoryboard>(
        `/redraw-studio/episodes/${episodeId}/storyboard/infer-segment`,
        { method: 'POST', body }
      ),
    createSegment: (episodeId: number, body: Record<string, any>) =>
      request<RedrawSegment>(`/redraw-studio/episodes/${episodeId}/storyboard/segments`, {
        method: 'POST',
        body
      }),
    patchSegment: (segmentId: number, body: Record<string, any>) =>
      request<RedrawSegment>(`/redraw-studio/segments/${segmentId}`, { method: 'PATCH', body }),
    deleteSegment: (segmentId: number) =>
      request<{ deleted: boolean }>(`/redraw-studio/segments/${segmentId}`, { method: 'DELETE' }),
    sortSegment: (segmentId: number, direction: 'up' | 'down') =>
      request<RedrawSegment>(`/redraw-studio/segments/${segmentId}/sort`, {
        method: 'POST',
        body: { direction }
      }),
    generate: (segmentId: number) =>
      request<{ task_no: string; status: string; estimated_points: number; segment_id: number }>(
        `/redraw-studio/segments/${segmentId}/generate`,
        { method: 'POST' }
      ),
    generateStatus: (segmentId: number) =>
      request<{
        segment_id: number
        status: string
        task_no: string
        task_status: string
        video_url: string
        versions: RedrawVersion[]
      }>(`/redraw-studio/segments/${segmentId}/generate/status`),
    cancelGenerate: (segmentId: number) =>
      request<RedrawSegment>(`/redraw-studio/segments/${segmentId}/generate/cancel`, {
        method: 'POST'
      }),
    subtitleErase: (segmentId: number) =>
      request<Record<string, any>>(`/redraw-studio/segments/${segmentId}/subtitle-erase`, {
        method: 'POST'
      }),
    enhance: (segmentId: number) =>
      request<Record<string, any>>(`/redraw-studio/segments/${segmentId}/enhance`, {
        method: 'POST'
      }),
    task: (taskNo: string) =>
      request<any>(`/tasks/${taskNo}`)
  }
}
