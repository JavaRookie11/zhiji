// 媒体相关纯工具：文件扩展名、图片尺寸、远端素材大小、时间与状态文案。

export interface UploadedAsset {
  asset_id: number
  url: string
  size_bytes: number
  file_name: string
  format: string
  width: number | null
  height: number | null
  /** 来自历史记录（不是本次上传）的素材 */
  from_record?: boolean
}

export function fileExt(name: string): string {
  const s = String(name || '')
  const i = s.lastIndexOf('.')
  return i >= 0 ? s.slice(i + 1).toLowerCase() : ''
}

/** 读取本地图片文件的像素尺寸。 */
export async function readImageMeta(file: File): Promise<{ width: number | null; height: number | null }> {
  try {
    if (typeof createImageBitmap === 'function') {
      const bmp = await createImageBitmap(file)
      const width = bmp.width
      const height = bmp.height
      if (typeof bmp.close === 'function') bmp.close()
      return { width, height }
    }
  } catch {
    // 退回 <img> 方案
  }
  try {
    const url = URL.createObjectURL(file)
    const dim = await readImageMetaFromUrl(url)
    URL.revokeObjectURL(url)
    return dim
  } catch {
    return { width: null, height: null }
  }
}

/** 读取可访问图片 URL 的像素尺寸（跨域可用，只要不设置 crossOrigin）。 */
export function readImageMetaFromUrl(url: string): Promise<{ width: number | null; height: number | null }> {
  return new Promise((resolve) => {
    if (!url) {
      resolve({ width: null, height: null })
      return
    }
    const img = new Image()
    img.onload = () => resolve({ width: img.naturalWidth || null, height: img.naturalHeight || null })
    img.onerror = () => resolve({ width: null, height: null })
    img.src = url
  })
}

/** 取远端素材的字节数（需要后端 CORS 放行）。 */
export async function remoteSize(url: string): Promise<number | null> {
  try {
    const res = await fetch(url)
    if (!res.ok) return null
    const buf = await res.arrayBuffer()
    return buf.byteLength
  } catch {
    return null
  }
}

export function fmtTime(v: string | null | undefined): string {
  if (!v) return ''
  return String(v).replace('T', ' ').slice(0, 19)
}

export const STATUS_LABEL: Record<string, string> = {
  pending: '排队中',
  running: '生成中',
  succeeded: '已完成',
  failed: '失败',
  canceled: '已取消',
  timeout: '超时'
}
