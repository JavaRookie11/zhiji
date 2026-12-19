<script setup lang="ts">
import { isApiError, errText } from '~/composables/useApi'
import { useStudioModels } from '~/composables/useStudioModels'
import {
  useCanvasApi,
  type AssetFolder,
  type AssetItem,
  type AssetTag,
  type CanvasEdge,
  type CanvasGraph,
  type CanvasHandle,
  type CanvasHistoryItem,
  type CanvasNode,
  type CanvasNodeType,
  type CanvasPayload,
  type CanvasProject,
  type CanvasVersion
} from '~/composables/useCanvas'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const api = useCanvasApi()
const assetUrl = useAssetUrl()

const projectId = Number(route.params.id)
const canvasId = Number(route.params.canvasId)

const imgStudio = useStudioModels('image')
const vidStudio = useStudioModels('video')

const ttsModels = ref<any[]>([])
const musicModels = ref<any[]>([])
const llmModels = ref<any[]>([])

const project = ref<CanvasProject | null>(null)
const canvas = ref<CanvasPayload | null>(null)
const nodeTypes = ref<CanvasNodeType[]>([])
const canvases = ref<CanvasPayload[]>([])

const graph = reactive<CanvasGraph>({ nodes: [], edges: [], viewport: { x: 0, y: 0, zoom: 1 } })
const version = ref(1)
const saveState = ref<'saved' | 'dirty' | 'saving' | 'error' | 'conflict'>('saved')
const loadError = ref('')
const blocked = ref('')
const toast = ref('')

const lockOwner = ref('')
const lockTimer: any = { hb: null, save: null, poll: null }

const leftTab = ref<'nodes' | 'history' | 'mine'>('nodes')
const historyItems = ref<CanvasHistoryItem[]>([])
const myAssets = ref<AssetItem[]>([])
const historyFilter = ref<'' | 'image' | 'video'>('')
const assetLoading = ref(false)

const folders = ref<AssetFolder[]>([])
const assetTags = ref<AssetTag[]>([])
const folderFilter = ref('')
const tagFilter = ref('')
const assetSelected = ref<number[]>([])
const archiveOpen = ref(false)
const archiveTarget = ref<AssetItem | null>(null)
const archiveFolderId = ref<number | null>(null)
const archiveTags = ref('')
const newFolderName = ref('')
const newFolderParent = ref<number | null>(null)
const archiveSaving = ref(false)

const selectedNodeId = ref('')
const selectedEdgeId = ref('')
const connecting = ref<{ nodeId: string; handle: string; dataType: string } | null>(null)
const showVersions = ref(false)
const versions = ref<CanvasVersion[]>([])
const versionsLoading = ref(false)
const showShortcuts = ref(false)

const processOpen = ref(false)
const processTarget = ref<CanvasNode | null>(null)
const processAssetId = ref<number | null>(null)
const processAssetUrl = ref('')
const processAssetName = ref('')

const dragState = ref<{ id: string; sx: number; sy: number; ox: number; oy: number } | null>(null)
const panState = ref<{ sx: number; sy: number; ox: number; oy: number } | null>(null)
const undoStack: string[] = []
const redoStack: string[] = []
const taskTimers = new Map<string, any>()
const nodeWidth = 248

/* ---------------- LibTV 式交互状态：拖拽连线 / 双击加节点 / 右键菜单 / 拖文件 ---------------- */

const dragConn = ref<{ nodeId: string; handle: string; dataType: string; x: number; y: number } | null>(null)
const hoverPort = ref<{ nodeId: string; handle: string } | null>(null)
const picker = reactive({
  open: false,
  x: 0,
  y: 0,
  worldX: 0,
  worldY: 0,
  query: '',
  connectFrom: null as null | { nodeId: string; handle: string; dataType: string }
})
const contextMenu = reactive({
  open: false,
  x: 0,
  y: 0,
  worldX: 0,
  worldY: 0,
  node: null as CanvasNode | null
})
const fileDropActive = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)
const clipboardNode = ref<CanvasNode | null>(null)
const mentionLibrary = ref<AssetItem[]>([])
const mentionLoading = ref(false)
const mentionOpenFor = ref('')
const mentionQuery = ref('')
const mentionTokenStart = ref(0)
let pendingUploadWorld = { x: 0, y: 0 }
let suppressClickUntil = 0
let portDrag: {
  nodeId: string
  handle: string
  dataType: string
  startX: number
  startY: number
  moved: boolean
} | null = null

const NODE_ACCEPTS: Record<string, string[]> = {
  text: ['text'],
  image: ['image_upload', 'image_gen', 'image_process', 'video_upload', 'video_gen', 'output'],
  video: ['video_upload', 'video_gen', 'output'],
  audio: ['audio_upload', 'video_gen', 'output']
}

const typeMap = computed<Record<string, CanvasNodeType>>(() => {
  const map: Record<string, CanvasNodeType> = {}
  for (const t of nodeTypes.value) map[t.type_key] = t
  return map
})

const nodeGroups = computed(() => {
  const order = ['input', 'generate', 'process', 'output']
  const names: Record<string, string> = { input: '输入', generate: '生成', process: '处理', output: '输出' }
  return order
    .map((cat) => ({
      key: cat,
      name: names[cat] || cat,
      types: nodeTypes.value.filter((t) => t.category === cat)
    }))
    .filter((g) => g.types.length)
})

const saveText = computed(() => {
  if (saveState.value === 'saving') return '保存中…'
  if (saveState.value === 'dirty') return '未保存'
  if (saveState.value === 'error') return '保存失败'
  if (saveState.value === 'conflict') return '版本冲突'
  return '已保存'
})

const worldStyle = computed(() => ({
  transform: `translate(${graph.viewport.x}px, ${graph.viewport.y}px) scale(${graph.viewport.zoom})`
}))

const dragSourceNode = computed(() => {
  if (!dragConn.value) return null
  return graph.nodes.find((n) => n.id === dragConn.value?.nodeId) || null
})

const dragPath = computed(() => {
  const node = dragSourceNode.value
  const dc = dragConn.value
  if (!node || !dc) return ''
  const sp = handleEndpoint(node, dc.handle, 'out')
  const tp = { x: dc.x, y: dc.y }
  const dx = Math.max(40, Math.abs(tp.x - sp.x) / 2)
  return `M ${sp.x} ${sp.y} C ${sp.x + dx} ${sp.y}, ${tp.x - dx} ${tp.y}, ${tp.x} ${tp.y}`
})

const pickerTypes = computed(() => {
  const cf = picker.connectFrom
  let list = cf ? nodeTypes.value.filter((t) => compatible(cf.dataType, t.type_key)) : nodeTypes.value
  const q = picker.query.trim().toLowerCase()
  if (q) {
    list = list.filter(
      (t) => t.display_name.toLowerCase().includes(q) || t.type_key.toLowerCase().includes(q)
    )
  }
  return list
})

function typeName(key: string): string {
  return typeMap.value[key]?.display_name || key
}

const NODE_HEIGHT: Record<string, number> = {
  text: 150,
  image_upload: 210,
  video_upload: 210,
  audio_upload: 150,
  image_gen: 250,
  video_gen: 250,
  voice_gen: 120,
  music_gen: 120,
  llm: 180,
  image_process: 200,
  video_enhance: 180,
  subtitle_erase: 180,
  output: 160
}

const NODE_BASE: Record<string, string> = {
  text: '文本',
  image_upload: '图片',
  image_gen: '图片',
  image_process: '图片处理',
  video_upload: '视频',
  video_gen: '视频',
  video_enhance: '视频处理',
  subtitle_erase: '视频处理',
  audio_upload: '音频',
  voice_gen: '语音',
  music_gen: '音乐',
  llm: '文本',
  output: '输出'
}

const NODE_GLYPH: Record<string, string> = {
  text: 'T',
  image_upload: '▧',
  image_gen: '▧',
  image_process: '✦',
  video_upload: '▶',
  video_gen: '▶',
  video_enhance: '✦',
  subtitle_erase: '✦',
  audio_upload: '♪',
  voice_gen: '♪',
  music_gen: '♫',
  llm: 'Ai',
  output: '↧'
}

function nodeHeight(n: CanvasNode): number {
  return NODE_HEIGHT[n.type] || 160
}

function portY(n: CanvasNode, index: number): number {
  const total = (typeMap.value[n.type]?.handles || []).length
  return nodeHeight(n) / 2 + (index - (total - 1) / 2) * 22
}

function nodeLabel(n: CanvasNode): string {
  const sameType = graph.nodes.filter((x) => x.type === n.type)
  const idx = sameType.findIndex((x) => x.id === n.id) + 1
  return `${NODE_BASE[n.type] || typeName(n.type)}节点 ${idx}`
}

function nodeMeta(n: CanvasNode): string {
  if (n.type === 'text') return `${String(n.data.text || '').length} 字`
  if (n.type === 'image_gen' || n.type === 'image_upload') {
    if (n.data.width && n.data.height) return `${n.data.width} × ${n.data.height}`
    return n.data.size || ''
  }
  if (n.type === 'video_gen' || n.type === 'video_upload') {
    return [n.data.resolution, n.data.duration ? n.data.duration + 's' : ''].filter(Boolean).join(' · ')
  }
  if (n.type === 'voice_gen' || n.type === 'music_gen') return n.data.task_status || ''
  if (n.type === 'llm') return n.data.model_key || ''
  return ''
}

function nodeGlyph(type: string): string {
  return NODE_GLYPH[type] || '•'
}

function nodeStatus(status: string): string {
  return (
    { succeeded: '已完成', running: '生成中', pending: '排队中', queued: '排队中', failed: '失败' }[
      status
    ] || status
  )
}

function selectNode(n: CanvasNode) {
  selectedNodeId.value = n.id
}

function focusTextInput(n: CanvasNode) {
  selectedNodeId.value = n.id
  nextTick(() => {
    const el = document.querySelector(
      `.canvas-node[data-node-id="${n.id}"] [data-testid="node-text-input"]`
    ) as HTMLTextAreaElement | null
    el?.focus()
  })
}

function quickAdd(from: CanvasNode, typeKey: string) {
  const type = typeMap.value[typeKey]
  if (!type) return
  addNodeAt(
    type,
    { x: from.x + nodeWidth + 80, y: from.y + 24 },
    { nodeId: from.id, handle: 'out', dataType: 'text' }
  )
}

function isTerminal(status: string | undefined) {
  return status === 'succeeded' || status === 'failed' || status === 'canceled' || status === 'timeout'
}

function toastMsg(msg: string) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2600)
}

function markDirty() {
  if (saveState.value === 'conflict') return
  saveState.value = 'dirty'
  if (lockTimer.save) clearTimeout(lockTimer.save)
  lockTimer.save = setTimeout(() => doSave(false), 1500)
}

function snapshot() {
  undoStack.push(JSON.stringify(graph))
  if (undoStack.length > 50) undoStack.shift()
  redoStack.length = 0
}

function applyGraph(g: CanvasGraph) {
  graph.nodes = (g.nodes || []).map((n) => ({ ...n, data: { ...(n.data || {}) } }))
  graph.edges = (g.edges || []).map((e) => ({ ...e }))
  graph.viewport = { ...(g.viewport || { x: 0, y: 0, zoom: 1 }) }
  markDirty()
}

function undo() {
  const s = undoStack.pop()
  if (!s) return
  redoStack.push(JSON.stringify(graph))
  const g = JSON.parse(s)
  graph.nodes = g.nodes
  graph.edges = g.edges
  markDirty()
}

function redo() {
  const s = redoStack.pop()
  if (!s) return
  undoStack.push(JSON.stringify(graph))
  const g = JSON.parse(s)
  graph.nodes = g.nodes
  graph.edges = g.edges
  markDirty()
}

function options(dim: string, caps: unknown, model: any): string[] {
  const list = Array.isArray(caps) ? (caps as string[]).slice() : []
  const table = model?.pricing?.formula?.factors?.[dim]
  const keys = table && typeof table === 'object' ? Object.keys(table) : null
  if (!keys) return list
  const inter = list.filter((v) => keys.indexOf(v) >= 0)
  return inter.length ? inter : keys
}

function modelList(kind: string) {
  if (kind === 'image') return imgStudio.models.value as any[]
  if (kind === 'video') return vidStudio.models.value as any[]
  if (kind === 'voice') return ttsModels.value
  if (kind === 'music') return musicModels.value
  if (kind === 'text') return llmModels.value
  return []
}

function currentModel(kind: string, key: string | undefined) {
  return modelList(kind).find((m) => m.model_key === key) || null
}

function imageSizeOptions(node: CanvasNode) {
  const m = currentModel('image', node.data.model_key)
  return options('size', m?.capabilities?.size_options, m)
}

function imageQualityOptions(node: CanvasNode) {
  const m = currentModel('image', node.data.model_key)
  return options('quality', m?.capabilities?.quality_options, m)
}

function videoResolutionOptions(node: CanvasNode) {
  const m = currentModel('video', node.data.model_key)
  return options('resolution', m?.capabilities?.resolution_options, m)
}

function videoAspectOptions(node: CanvasNode) {
  const m = currentModel('video', node.data.model_key)
  return options('aspect_ratio', m?.capabilities?.aspect_ratio_options, m)
}

function onImageModelChange(node: CanvasNode) {
  node.data.size = imageSizeOptions(node)[0] || ''
  node.data.quality = imageQualityOptions(node)[0] || ''
  markDirty()
}

function onVideoModelChange(node: CanvasNode) {
  node.data.resolution = videoResolutionOptions(node)[0] || ''
  node.data.aspect_ratio = videoAspectOptions(node)[0] || '16:9'
  markDirty()
}

/* ---------------------------------------------------------------- 节点 / 连线 */

function newNodeId(type: string) {
  return 'n_' + type + '_' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36)
}

function centerWorld() {
  const wrap = document.querySelector('.canvas-wrap') as HTMLElement | null
  const w = wrap?.clientWidth || 900
  const h = wrap?.clientHeight || 600
  return {
    x: Math.round((-graph.viewport.x + w / 2) / graph.viewport.zoom - nodeWidth / 2),
    y: Math.round((-graph.viewport.y + h / 2) / graph.viewport.zoom - 80)
  }
}

function defaultData(type: string): Record<string, any> {
  if (type === 'text') return { text: '' }
  if (type === 'image_gen') {
    const m = modelList('image')[0]
    return {
      prompt: '',
      model_key: m?.model_key || '',
      size: options('size', m?.capabilities?.size_options, m)[0] || '',
      quality: options('quality', m?.capabilities?.quality_options, m)[0] || '',
      max_images: 1
    }
  }
  if (type === 'video_gen') {
    const m = modelList('video')[0]
    return {
      prompt: '',
      model_key: m?.model_key || '',
      resolution: options('resolution', m?.capabilities?.resolution_options, m)[0] || '',
      aspect_ratio: options('aspect_ratio', m?.capabilities?.aspect_ratio_options, m)[0] || '16:9',
      duration: 5,
      has_audio: false,
      use_first_frame: false
    }
  }
  if (type === 'voice_gen') {
    return { prompt: '', model_key: modelList('voice')[0]?.model_key || '', voice_id: 'mock-voice' }
  }
  if (type === 'music_gen') {
    return { prompt: '', model_key: modelList('music')[0]?.model_key || '' }
  }
  if (type === 'llm') {
    return { prompt: '', model_key: modelList('text')[0]?.model_key || '', max_tokens: 800 }
  }
  if (type === 'image_upload' || type === 'video_upload' || type === 'audio_upload') return { url: '' }
  return {}
}

function nextNodePos() {
  if (!graph.nodes.length) return centerWorld()
  const maxX = Math.max(...graph.nodes.map((n) => n.x))
  const rightMost = graph.nodes.find((n) => n.x === maxX) || graph.nodes[graph.nodes.length - 1]
  return { x: maxX + nodeWidth + 72, y: rightMost.y }
}

function addNode(type: CanvasNodeType) {
  addNodeAt(type, nextNodePos())
}

function addNodeAt(
  type: CanvasNodeType,
  pos: { x: number; y: number },
  connectFrom?: { nodeId: string; handle: string; dataType: string } | null
): CanvasNode {
  snapshot()
  const node: CanvasNode = {
    id: newNodeId(type.type_key),
    type: type.type_key,
    x: Math.round(pos.x),
    y: Math.round(pos.y),
    data: defaultData(type.type_key)
  }
  graph.nodes.push(node)
  if (connectFrom) {
    const targetHandle = firstInputHandle(node, connectFrom.dataType)
    if (targetHandle) {
      addEdge(connectFrom.nodeId, connectFrom.handle, connectFrom.dataType, node, targetHandle)
    }
  }
  selectedNodeId.value = node.id
  markDirty()
  return node
}

function firstInputHandle(node: CanvasNode, dataType: string): CanvasHandle | null {
  const handles = typeMap.value[node.type]?.handles || []
  return handles.find((h) => h.direction === 'in' && compatible(dataType, node.type)) || null
}

function addEdge(
  sourceId: string,
  sourceHandle: string,
  dataType: string,
  targetNode: CanvasNode,
  targetHandle: CanvasHandle
): boolean {
  if (sourceId === targetNode.id) {
    toastMsg('不能连到节点自己')
    return false
  }
  if (!compatible(dataType, targetNode.type)) {
    toastMsg('端口类型不匹配：' + dataType + ' 不能连到' + typeName(targetNode.type))
    return false
  }
  if (
    graph.edges.some(
      (e) =>
        e.source === sourceId &&
        e.sourceHandle === sourceHandle &&
        e.target === targetNode.id &&
        e.targetHandle === targetHandle.id
    )
  ) {
    toastMsg('这条连线已存在')
    return false
  }
  snapshot()
  graph.edges.push({
    id: 'e_' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36),
    source: sourceId,
    target: targetNode.id,
    sourceHandle,
    targetHandle: targetHandle.id
  })
  markDirty()
  return true
}

function removeNode(node: CanvasNode) {
  snapshot()
  const idx = graph.nodes.findIndex((n) => n.id === node.id)
  if (idx < 0) return
  graph.nodes.splice(idx, 1)
  graph.edges = graph.edges.filter((e) => e.source !== node.id && e.target !== node.id)
  if (selectedNodeId.value === node.id) selectedNodeId.value = ''
  markDirty()
}

function handleOf(node: CanvasNode, handleId: string): CanvasHandle | undefined {
  return (typeMap.value[node.type]?.handles || []).find((h) => h.id === handleId)
}

function clickOut(node: CanvasNode, h: CanvasHandle) {
  if (Date.now() < suppressClickUntil) return
  connecting.value = { nodeId: node.id, handle: h.id, dataType: h.data_type }
}

function compatible(sourceType: string, targetType: string) {
  if (sourceType === 'text') return true
  return (NODE_ACCEPTS[sourceType] || []).includes(targetType)
}

function clickIn(node: CanvasNode, h: CanvasHandle) {
  if (Date.now() < suppressClickUntil) return
  const c = connecting.value
  if (!c) return
  addEdge(c.nodeId, c.handle, c.dataType, node, h)
  connecting.value = null
}

function removeEdge(edge: CanvasEdge) {
  snapshot()
  graph.edges = graph.edges.filter((e) => e.id !== edge.id)
  markDirty()
}

/* ---------------------------------------------------------------- LibTV 式交互 */

function closeMenus() {
  picker.open = false
  contextMenu.open = false
  mentionOpenFor.value = ''
  mentionQuery.value = ''
}

function clientToWorld(clientX: number, clientY: number) {
  const wrap = document.querySelector('.canvas-wrap') as HTMLElement | null
  const rect = wrap?.getBoundingClientRect()
  const left = rect?.left || 0
  const top = rect?.top || 0
  return {
    x: (clientX - left - graph.viewport.x) / graph.viewport.zoom,
    y: (clientY - top - graph.viewport.y) / graph.viewport.zoom
  }
}

function startPortDrag(node: CanvasNode, h: CanvasHandle, e: PointerEvent) {
  if (blocked.value || h.direction !== 'out' || e.button !== 0) return
  e.preventDefault()
  e.stopPropagation()
  closeMenus()
  connecting.value = null
  portDrag = {
    nodeId: node.id,
    handle: h.id,
    dataType: h.data_type,
    startX: e.clientX,
    startY: e.clientY,
    moved: false
  }
  window.addEventListener('pointermove', onPortDragMove)
  window.addEventListener('pointerup', onPortDragEnd, { once: true })
}

function onPortDragMove(e: PointerEvent) {
  if (!portDrag) return
  const dx = e.clientX - portDrag.startX
  const dy = e.clientY - portDrag.startY
  if (!portDrag.moved && Math.hypot(dx, dy) > 4) portDrag.moved = true
  if (!portDrag.moved) return
  const world = clientToWorld(e.clientX, e.clientY)
  dragConn.value = {
    nodeId: portDrag.nodeId,
    handle: portDrag.handle,
    dataType: portDrag.dataType,
    x: world.x,
    y: world.y
  }
  const target = resolvePortTarget(e.clientX, e.clientY, portDrag.dataType)
  hoverPort.value = target ? { nodeId: target.node.id, handle: target.handle.id } : null
}

function resolvePortTarget(
  clientX: number,
  clientY: number,
  dataType: string
): { node: CanvasNode; handle: CanvasHandle } | null {
  const el = document.elementFromPoint(clientX, clientY) as HTMLElement | null
  if (!el) return null
  const portEl = el.closest('.port-in') as HTMLElement | null
  if (portEl) {
    const node = graph.nodes.find((n) => n.id === portEl.dataset.nodeId)
    if (!node) return null
    const handle = (typeMap.value[node.type]?.handles || []).find(
      (h) => h.id === portEl.dataset.handle
    )
    if (handle && compatible(dataType, node.type)) return { node, handle }
  }
  const nodeEl = el.closest('.canvas-node') as HTMLElement | null
  if (nodeEl) {
    const node = graph.nodes.find((n) => n.id === nodeEl.dataset.nodeId)
    if (!node) return null
    const handle = firstInputHandle(node, dataType)
    if (handle) return { node, handle }
  }
  return null
}

function onPortDragEnd(e: PointerEvent) {
  window.removeEventListener('pointermove', onPortDragMove)
  const pd = portDrag
  portDrag = null
  hoverPort.value = null
  if (!pd) {
    dragConn.value = null
    return
  }
  if (pd.moved) {
    suppressClickUntil = Date.now() + 350
    const target = resolvePortTarget(e.clientX, e.clientY, pd.dataType)
    if (target) {
      addEdge(pd.nodeId, pd.handle, pd.dataType, target.node, target.handle)
    } else {
      const el = document.elementFromPoint(e.clientX, e.clientY) as HTMLElement | null
      if (el && el.closest('.canvas-wrap') && !el.closest('.canvas-node')) {
        openNodePicker(e.clientX, e.clientY, {
          nodeId: pd.nodeId,
          handle: pd.handle,
          dataType: pd.dataType
        })
      }
    }
  }
  dragConn.value = null
}

/* ---------------- 双击 / 右键添加节点 ---------------- */

function openNodePicker(
  clientX: number,
  clientY: number,
  connectFrom: { nodeId: string; handle: string; dataType: string } | null = null
) {
  const world = clientToWorld(clientX, clientY)
  picker.open = true
  picker.x = Math.max(8, Math.min(clientX, window.innerWidth - 280))
  picker.y = Math.max(60, Math.min(clientY, window.innerHeight - 360))
  picker.worldX = world.x
  picker.worldY = world.y
  picker.connectFrom = connectFrom
  picker.query = ''
  contextMenu.open = false
  connecting.value = null
}

function pickNode(type: CanvasNodeType) {
  const cf = picker.connectFrom
  addNodeAt(type, { x: picker.worldX, y: picker.worldY }, cf)
  picker.open = false
}

function onCanvasDblClick(e: MouseEvent) {
  const el = e.target as HTMLElement
  if (el.closest('.canvas-node')) return
  if (picker.open) return
  openNodePicker(e.clientX, e.clientY, null)
}

function onCanvasContextMenu(e: MouseEvent) {
  const el = e.target as HTMLElement
  if (el.closest('.canvas-node')) return
  const world = clientToWorld(e.clientX, e.clientY)
  contextMenu.open = true
  contextMenu.x = Math.max(8, Math.min(e.clientX, window.innerWidth - 200))
  contextMenu.y = Math.max(60, Math.min(e.clientY, window.innerHeight - 240))
  contextMenu.worldX = world.x
  contextMenu.worldY = world.y
  contextMenu.node = null
  picker.open = false
}

function onNodeContextMenu(node: CanvasNode, e: MouseEvent) {
  e.preventDefault()
  e.stopPropagation()
  selectedNodeId.value = node.id
  contextMenu.open = true
  contextMenu.x = Math.max(8, Math.min(e.clientX, window.innerWidth - 200))
  contextMenu.y = Math.max(60, Math.min(e.clientY, window.innerHeight - 280))
  contextMenu.worldX = node.x
  contextMenu.worldY = node.y
  contextMenu.node = node
  picker.open = false
}

function ctxAddNode() {
  const x = contextMenu.x
  const y = contextMenu.y
  contextMenu.open = false
  openNodePicker(x, y, null)
}

function ctxUpload() {
  pendingUploadWorld = { x: contextMenu.worldX, y: contextMenu.worldY }
  contextMenu.open = false
  uploadInput.value?.click()
}

function triggerUpload() {
  pendingUploadWorld = centerWorld()
  uploadInput.value?.click()
}

function ctxDuplicate() {
  if (contextMenu.node) duplicateNode(contextMenu.node, true)
  contextMenu.open = false
}

function ctxImageProcess() {
  if (contextMenu.node) openImageProcess(contextMenu.node)
  contextMenu.open = false
}

function ctxDeleteNode() {
  if (contextMenu.node) removeNode(contextMenu.node)
  contextMenu.open = false
}

/* ---------------- 节点复制 / 副本 ---------------- */

function cloneNodeData(data: Record<string, any>): Record<string, any> {
  return JSON.parse(JSON.stringify(data || {}))
}

function duplicateNode(node: CanvasNode, withEdges = true) {
  snapshot()
  const copy: CanvasNode = {
    ...node,
    id: newNodeId(node.type),
    x: node.x + 48,
    y: node.y + 48,
    data: cloneNodeData(node.data)
  }
  graph.nodes.push(copy)
  if (withEdges) {
    const incoming = graph.edges.filter((e) => e.target === node.id)
    const outgoing = graph.edges.filter((e) => e.source === node.id)
    for (const e of incoming) {
      graph.edges.push({
        ...e,
        id: 'e_' + Date.now().toString(36) + Math.floor(Math.random() * 100000).toString(36),
        target: copy.id
      })
    }
    for (const e of outgoing) {
      graph.edges.push({
        ...e,
        id: 'e_' + Date.now().toString(36) + Math.floor(Math.random() * 100000).toString(36),
        source: copy.id
      })
    }
  }
  selectedNodeId.value = copy.id
  markDirty()
  toastMsg('已创建副本')
}

function copySelected() {
  const node = graph.nodes.find((n) => n.id === selectedNodeId.value)
  if (!node) return
  clipboardNode.value = JSON.parse(JSON.stringify(node))
  toastMsg('已复制节点')
}

function pasteNode() {
  const src = clipboardNode.value
  if (!src) return
  snapshot()
  const copy: CanvasNode = {
    ...src,
    id: newNodeId(src.type),
    x: src.x + 64,
    y: src.y + 64,
    data: cloneNodeData(src.data)
  }
  graph.nodes.push(copy)
  selectedNodeId.value = copy.id
  clipboardNode.value = copy
  markDirty()
  toastMsg('已粘贴节点')
}

/* ---------------- 拖文件进画布 ---------------- */

function onDragOver(e: DragEvent) {
  if (!e.dataTransfer) return
  fileDropActive.value = true
  e.dataTransfer.dropEffect = 'copy'
}

function onDragLeave() {
  fileDropActive.value = false
}

async function onDrop(e: DragEvent) {
  fileDropActive.value = false
  const files = Array.from(e.dataTransfer?.files || [])
  if (!files.length) return
  const world = clientToWorld(e.clientX, e.clientY)
  await uploadFilesAt(files, world)
}

async function onUploadPick(e: Event) {
  const input = e.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (!files.length) return
  await uploadFilesAt(files, pendingUploadWorld)
}

async function uploadFilesAt(files: File[], world: { x: number; y: number }) {
  let offset = 0
  for (const file of files) {
    const kind: 'image' | 'video' | 'audio' = file.type.startsWith('video')
      ? 'video'
      : file.type.startsWith('audio')
        ? 'audio'
        : 'image'
    try {
      const data = await api.upload(kind, file)
      const type = typeMap.value[kind + '_upload']
      if (!type) continue
      const node = addNodeAt(type, { x: world.x + offset, y: world.y + offset })
      node.data.url = data.url
      node.data.asset_id = data.asset_id
      node.data.width = data.width
      node.data.height = data.height
      offset += 40
      markDirty()
    } catch (err) {
      toastMsg(errText(err))
    }
  }
  toastMsg('素材已加入画布')
}

/* ---------------- 小地图拖动 ---------------- */

function panByMiniMap(clientX: number, clientY: number) {
  const mini = miniMap.value
  const el = document.querySelector('[data-testid="canvas-minimap"]') as HTMLElement | null
  if (!mini || !el) return
  const rect = el.getBoundingClientRect()
  const px = Math.max(0, Math.min(180, clientX - rect.left))
  const py = Math.max(0, Math.min(116, clientY - rect.top))
  const worldX = mini.minX + px / mini.scale
  const worldY = mini.minY + py / mini.scale
  graph.viewport.x = Math.round(canvasSize.w / 2 - worldX * graph.viewport.zoom)
  graph.viewport.y = Math.round(canvasSize.h / 2 - worldY * graph.viewport.zoom)
}

function onMiniMapDown(e: PointerEvent) {
  e.preventDefault()
  e.stopPropagation()
  panByMiniMap(e.clientX, e.clientY)
  window.addEventListener('pointermove', onMiniMapMove)
  window.addEventListener('pointerup', onMiniMapUp, { once: true })
}

function onMiniMapMove(e: PointerEvent) {
  panByMiniMap(e.clientX, e.clientY)
}

function onMiniMapUp() {
  window.removeEventListener('pointermove', onMiniMapMove)
  markDirty()
}

function portPos(node: CanvasNode, index: number) {
  return { x: 0, y: node.y + portY(node, index) }
}

function handleEndpoint(node: CanvasNode, handleId: string, direction: 'in' | 'out') {
  const handles = typeMap.value[node.type]?.handles || []
  const idx = Math.max(0, handles.findIndex((h) => h.id === handleId))
  return { x: direction === 'out' ? node.x + nodeWidth : node.x, y: portPos(node, idx).y }
}

function edgePath(edge: CanvasEdge) {
  const s = graph.nodes.find((n) => n.id === edge.source)
  const t = graph.nodes.find((n) => n.id === edge.target)
  if (!s || !t) return ''
  const sp = handleEndpoint(s, edge.sourceHandle, 'out')
  const tp = handleEndpoint(t, edge.targetHandle, 'in')
  const dx = Math.max(60, Math.abs(tp.x - sp.x) / 2)
  return `M ${sp.x} ${sp.y} C ${sp.x + dx} ${sp.y}, ${tp.x - dx} ${tp.y}, ${tp.x} ${tp.y}`
}

function edgeMid(edge: CanvasEdge) {
  const s = graph.nodes.find((n) => n.id === edge.source)
  const t = graph.nodes.find((n) => n.id === edge.target)
  if (!s || !t) return { x: 0, y: 0 }
  const sp = handleEndpoint(s, edge.sourceHandle, 'out')
  const tp = handleEndpoint(t, edge.targetHandle, 'in')
  return { x: (sp.x + tp.x) / 2, y: (sp.y + tp.y) / 2 }
}

function edgeTargetPoint(edge: CanvasEdge) {
  const t = graph.nodes.find((n) => n.id === edge.target)
  if (!t) return { x: 0, y: 0 }
  return handleEndpoint(t, edge.targetHandle, 'in')
}

/* ---------------------------------------------------------------- 拖拽 / 缩放 / 平移 */

function startDrag(node: CanvasNode, e: PointerEvent) {
  if (blocked.value || e.button !== 0) return
  const el = e.target as HTMLElement
  if (el.closest('button, input, textarea, select, .port')) return
  closeMenus()
  snapshot()
  selectedNodeId.value = node.id
  selectedEdgeId.value = ''
  dragState.value = {
    id: node.id,
    sx: e.clientX,
    sy: e.clientY,
    ox: node.x,
    oy: node.y
  }
  window.addEventListener('pointermove', onDragMove)
  window.addEventListener('pointerup', onDragEnd, { once: true })
}

function onDragMove(e: PointerEvent) {
  const d = dragState.value
  if (!d) return
  const node = graph.nodes.find((n) => n.id === d.id)
  if (!node) return
  node.x = Math.round(d.ox + (e.clientX - d.sx) / graph.viewport.zoom)
  node.y = Math.round(d.oy + (e.clientY - d.sy) / graph.viewport.zoom)
}

function onDragEnd() {
  window.removeEventListener('pointermove', onDragMove)
  if (dragState.value) markDirty()
  dragState.value = null
}

function onCanvasDown(e: PointerEvent) {
  if (blocked.value || e.button !== 0) return
  const el = e.target as HTMLElement
  if (el.closest('.canvas-node')) return
  if (picker.open || contextMenu.open) {
    closeMenus()
    return
  }
  selectedNodeId.value = ''
  selectedEdgeId.value = ''
  if (connecting.value) {
    connecting.value = null
    return
  }
  panState.value = { sx: e.clientX, sy: e.clientY, ox: graph.viewport.x, oy: graph.viewport.y }
  window.addEventListener('pointermove', onPanMove)
  window.addEventListener('pointerup', onPanEnd, { once: true })
}

function onPanMove(e: PointerEvent) {
  const p = panState.value
  if (!p) return
  graph.viewport.x = Math.round(p.ox + (e.clientX - p.sx))
  graph.viewport.y = Math.round(p.oy + (e.clientY - p.sy))
}

function onPanEnd() {
  window.removeEventListener('pointermove', onPanMove)
  panState.value = null
}

function onWheel(e: WheelEvent) {
  if (blocked.value) return
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top
  const old = graph.viewport.zoom
  const next = Math.min(2.5, Math.max(0.2, old * (e.deltaY > 0 ? 0.9 : 1.1)))
  graph.viewport.x = Math.round(mx - ((mx - graph.viewport.x) / old) * next)
  graph.viewport.y = Math.round(my - ((my - graph.viewport.y) / old) * next)
  graph.viewport.zoom = Number(next.toFixed(3))
  markDirty()
}

function zoomBy(factor: number) {
  const wrap = document.querySelector('.canvas-wrap') as HTMLElement | null
  const w = wrap?.clientWidth || 900
  const h = wrap?.clientHeight || 600
  const old = graph.viewport.zoom
  const next = Math.min(2.5, Math.max(0.2, old * factor))
  graph.viewport.x = Math.round(w / 2 - ((w / 2 - graph.viewport.x) / old) * next)
  graph.viewport.y = Math.round(h / 2 - ((h / 2 - graph.viewport.y) / old) * next)
  graph.viewport.zoom = Number(next.toFixed(3))
  markDirty()
}

function fitCanvas() {
  if (!graph.nodes.length) {
    graph.viewport = { x: 0, y: 0, zoom: 1 }
  } else {
    const wrap = document.querySelector('.canvas-wrap') as HTMLElement | null
    const w = wrap?.clientWidth || 900
    const h = wrap?.clientHeight || 600
    const minX = Math.min(...graph.nodes.map((n) => n.x))
    const minY = Math.min(...graph.nodes.map((n) => n.y))
    const maxX = Math.max(...graph.nodes.map((n) => n.x + nodeWidth))
    const maxY = Math.max(...graph.nodes.map((n) => n.y + 200))
    const zoom = Math.min(1.2, Math.max(0.2, Math.min((w - 80) / (maxX - minX || 1), (h - 80) / (maxY - minY || 1))))
    graph.viewport.zoom = Number(zoom.toFixed(3))
    graph.viewport.x = Math.round((w - (maxX - minX) * zoom) / 2 - minX * zoom)
    graph.viewport.y = Math.round((h - (maxY - minY) * zoom) / 2 - minY * zoom)
  }
  markDirty()
}

/* ---------------------------------------------------------------- 节点内容 */

function incomingAssets(node: CanvasNode): Array<{ url: string; asset_id: number | null; kind: string; name: string; handle: string }> {
  const out: Array<{ url: string; asset_id: number | null; kind: string; name: string; handle: string }> = []
  for (const e of graph.edges.filter((x) => x.target === node.id)) {
    const src = graph.nodes.find((n) => n.id === e.source)
    if (!src) continue
    const url = src.data.result_url || src.data.url || ''
    const assetId = Number(src.data.asset_id) || null
    // 只要有 asset_id 就算输入素材，图片节点即使暂时没回显 URL 也能被下游引用。
    if (!url && !assetId) continue
    const kind = src.type.includes('video')
      ? 'video'
      : src.type.includes('audio') || src.type.includes('voice') || src.type.includes('music')
        ? 'audio'
        : 'image'
    out.push({
      url,
      asset_id: assetId,
      kind,
      name: nodeLabel(src),
      handle: e.targetHandle || ''
    })
  }
  return out
}

function mentionRefsOf(node: CanvasNode): Array<{ asset_id: number; url: string; name: string; mention: boolean; handle: string }> {
  const refs = Array.isArray(node.data.mention_refs) ? node.data.mention_refs : []
  return refs
    .filter((r: any) => r && (Number(r.asset_id) || r.url))
    .map((r: any) => ({
      asset_id: Number(r.asset_id) || 0,
      url: String(r.url || ''),
      name: String(r.name || '素材'),
      mention: true,
      handle: ''
    }))
}

function composerImageRefs(node: CanvasNode) {
  const seen = new Set<number | string>()
  const out: Array<{ asset_id: number; url: string; name: string; mention: boolean; handle: string }> = []
  const add = (item: { asset_id: number | null; url: string; name: string; mention: boolean; handle: string }) => {
    if (!item.asset_id && !item.url) return
    const key = item.asset_id || item.url
    if (seen.has(key)) return
    seen.add(key)
    out.push({ asset_id: item.asset_id || 0, url: item.url, name: item.name, mention: item.mention, handle: item.handle })
  }
  for (const a of incomingAssets(node).filter((x) => x.kind === 'image')) {
    add({ asset_id: a.asset_id, url: a.url, name: a.name, mention: false, handle: a.handle })
  }
  for (const a of mentionRefsOf(node)) add(a)
  return out
}

const mentionCandidates = computed(() => {
  const target = graph.nodes.find((n) => n.id === mentionOpenFor.value)
  if (!target) return []
  const seen = new Set<number>()
  const list: Array<{ asset_id: number; url: string; name: string }> = []
  const push = (asset_id: number, url: string, name: string) => {
    if (!asset_id || !url || seen.has(asset_id)) return
    seen.add(asset_id)
    list.push({ asset_id, url, name })
  }
  for (const n of graph.nodes) {
    if (!['image_upload', 'image_gen', 'image_process'].includes(n.type)) continue
    const url = String(n.data.result_url || n.data.url || '')
    push(Number(n.data.asset_id) || 0, url, nodeLabel(n))
  }
  for (const a of mentionLibrary.value) push(Number(a.id) || 0, a.url || '', a.name || '素材')
  const q = mentionQuery.value.trim().toLowerCase()
  return list
    .filter((a) => !q || a.name.toLowerCase().includes(q) || String(a.asset_id).includes(q))
    .slice(0, 12)
})

async function loadMentionLibrary() {
  if (mentionLibrary.value.length || mentionLoading.value) return
  mentionLoading.value = true
  try {
    const data = await api.assets({ asset_type: 'image' })
    mentionLibrary.value = data.items || []
  } catch {
    mentionLibrary.value = []
  } finally {
    mentionLoading.value = false
  }
}

function onPromptInput(node: CanvasNode, e: Event) {
  markDirty()
  const el = e.target as HTMLTextAreaElement
  const before = el.value.slice(0, el.selectionStart ?? el.value.length)
  const match = before.match(/@([^\s@]*)$/)
  if (match) {
    mentionOpenFor.value = node.id
    mentionQuery.value = match[1]
    mentionTokenStart.value = before.length - match[0].length
    loadMentionLibrary()
  } else if (mentionOpenFor.value === node.id) {
    mentionOpenFor.value = ''
  }
}

async function openMentionPicker(node: CanvasNode) {
  const prompt = String(node.data.prompt || '')
  if (!prompt.endsWith('@')) node.data.prompt = prompt + '@'
  mentionOpenFor.value = node.id
  mentionQuery.value = ''
  mentionTokenStart.value = String(node.data.prompt || '').length - 1
  loadMentionLibrary()
  await nextTick()
  const el = document.querySelector(
    `.canvas-node[data-node-id="${node.id}"] [data-testid="node-prompt"]`
  ) as HTMLTextAreaElement | null
  el?.focus()
}

function pickMention(node: CanvasNode, asset: { asset_id: number; url: string; name: string }) {
  const prompt = String(node.data.prompt || '')
  const start = Math.max(0, mentionTokenStart.value)
  const end = Math.min(prompt.length, start + 1 + mentionQuery.value.length)
  node.data.prompt = (prompt.slice(0, start) + '@' + asset.name + ' ' + prompt.slice(end)).trimEnd() + ' '
  const refs = Array.isArray(node.data.mention_refs) ? [...node.data.mention_refs] : []
  if (!refs.some((r: any) => Number(r.asset_id) === asset.asset_id)) {
    refs.push({ asset_id: asset.asset_id, url: asset.url, name: asset.name })
  }
  node.data.mention_refs = refs
  mentionOpenFor.value = ''
  mentionQuery.value = ''
  markDirty()
}

function removeMention(node: CanvasNode, assetId: number) {
  node.data.mention_refs = (Array.isArray(node.data.mention_refs) ? node.data.mention_refs : []).filter(
    (r: any) => Number(r.asset_id) !== assetId
  )
  markDirty()
}

function incomingText(node: CanvasNode): string {
  const parts: string[] = []
  for (const e of graph.edges.filter((x) => x.target === node.id)) {
    const src = graph.nodes.find((n) => n.id === e.source)
    if (src && src.type === 'text' && src.data.text) parts.push(String(src.data.text))
  }
  return parts.join('\n')
}

function effectivePrompt(node: CanvasNode): string {
  return String(node.data.prompt || '').trim() || incomingText(node)
}

async function uploadForNode(node: CanvasNode, e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const kind = node.type.startsWith('video') ? 'video' : node.type.startsWith('audio') ? 'audio' : 'image'
  node.data._uploading = true
  try {
    const data = await api.upload(kind as 'image' | 'video' | 'audio', file)
    node.data.url = data.url
    node.data.asset_id = data.asset_id
    node.data.width = data.width
    node.data.height = data.height
    markDirty()
    toastMsg('上传成功，已插入画布')
  } catch (err) {
    toastMsg(errText(err))
  } finally {
    node.data._uploading = false
    input.value = ''
  }
}

function kindForNode(node: CanvasNode): string {
  if (node.type === 'video_gen') return 'video'
  if (node.type === 'voice_gen') return 'voice'
  if (node.type === 'music_gen') return 'music'
  if (node.type === 'llm') return 'text'
  return 'image'
}

async function generate(node: CanvasNode) {
  const kind = kindForNode(node)
  const prompt = effectivePrompt(node)
  if (!prompt) {
    toastMsg('请先填写提示词，或连接一个文本节点')
    return
  }
  // 输入图 = 连进来的图片 + @ 引用的素材；按 asset_id 去重，避免同一张图重复算参考。
  const imgRefs: Array<{ asset_id: number; handle: string }> = []
  const seenRefs = new Set<number>()
  for (const a of incomingAssets(node).filter((x) => x.kind === 'image' && x.asset_id)) {
    const id = a.asset_id as number
    if (seenRefs.has(id)) continue
    seenRefs.add(id)
    imgRefs.push({ asset_id: id, handle: a.handle })
  }
  for (const a of mentionRefsOf(node)) {
    if (!a.asset_id || seenRefs.has(a.asset_id)) continue
    seenRefs.add(a.asset_id)
    imgRefs.push({ asset_id: a.asset_id, handle: '' })
  }
  const firstFrameFromHandle = kind === 'video' ? imgRefs.find((a) => a.handle === 'in_first_frame') : undefined
  const lastFrame = kind === 'video' ? imgRefs.find((a) => a.handle === 'in_last_frame') : undefined
  const useFirstFrame = kind === 'video' && (!!firstFrameFromHandle || (!!node.data.use_first_frame && imgRefs.length > 0))
  const firstFrame = useFirstFrame
    ? firstFrameFromHandle || imgRefs.find((a) => a.handle !== 'in_last_frame') || imgRefs[0]
    : undefined
  const referenceIds = imgRefs
    .filter((a) => a.asset_id !== firstFrame?.asset_id && a.asset_id !== lastFrame?.asset_id)
    .map((a) => a.asset_id)
  let params: Record<string, any> = {}
  if (kind === 'image') {
    params = { size: node.data.size, quality: node.data.quality, max_images: 1 }
  } else if (kind === 'video') {
    params = {
      resolution: node.data.resolution,
      aspect_ratio: node.data.aspect_ratio,
      duration: Number(node.data.duration) || 5,
      has_audio: !!node.data.has_audio
    }
  } else if (kind === 'voice') {
    params = { prompt_chars: prompt.length, voice_id: node.data.voice_id || 'mock-voice' }
  } else if (kind === 'text') {
    params = { max_tokens: Number(node.data.max_tokens) || 800 }
  }
  for (const k of Object.keys(params)) if (!params[k]) delete params[k]

  node.data._running = true
  node.data.error = ''
  try {
    const body: any = {
      canvas_id: canvasId,
      node_id: node.id,
      model_key: node.data.model_key,
      prompt,
      params,
      reference_asset_ids: kind === 'image' || kind === 'video' ? referenceIds : []
    }
    if (firstFrame) body.first_frame_asset_id = firstFrame.asset_id
    if (lastFrame) body.last_frame_asset_id = lastFrame.asset_id
    const res = await api.generate(kind, body)
    node.data.task_no = res.task_no
    node.data.task_status = res.status
    node.data.estimated_points = res.estimated_points
    node.data.started_at = Date.now()
    markDirty()
    pollTask(node)
  } catch (e) {
    node.data.error = errText(e)
    node.data._running = false
  }
}

function pollTask(node: CanvasNode) {
  if (taskTimers.has(node.id)) clearInterval(taskTimers.get(node.id))
  const timer = setInterval(async () => {
    try {
      const t = await api.task(node.data.task_no)
      node.data.task_status = t.status
      if (t.status === 'succeeded') {
        const asset = t.result?.assets?.[0]
        node.data.result_url = asset?.url || ''
        node.data.asset_id = asset?.id || null
        node.data.result_type =
          asset?.asset_type || (node.type === 'video_gen' ? 'video' : node.type === 'voice_gen' || node.type === 'music_gen' ? 'audio' : 'image')
        node.data.actual_points = t.actual_points
        node.data._running = false
        if (asset?.asset_type === 'text' && asset.url) {
          try {
            const res = await fetch(assetUrl(asset.url))
            node.data.result_text = (await res.text()).slice(0, 20000)
          } catch {
            node.data.result_text = ''
          }
        }
        stopTaskPoll(node.id)
        markDirty()
        loadHistory()
        toastMsg('生成完成')
      } else if (t.status === 'failed' || t.status === 'canceled' || t.status === 'timeout') {
        node.data.error = t.error?.message || '任务' + t.status
        node.data._running = false
        stopTaskPoll(node.id)
        markDirty()
      }
    } catch {
      // 轮询失败下一轮继续
    }
  }, 1500)
  taskTimers.set(node.id, timer)
}

function stopTaskPoll(nodeId: string) {
  const t = taskTimers.get(nodeId)
  if (t) clearInterval(t)
  taskTimers.delete(nodeId)
}

/* ---------------------------------------------------------------- 保存 / 冲突 */

function graphPayload(): CanvasGraph {
  return {
    nodes: graph.nodes.map((n) => ({
      id: n.id,
      type: n.type,
      x: n.x,
      y: n.y,
      data: Object.fromEntries(Object.entries(n.data).filter(([k]) => !k.startsWith('_')))
    })),
    edges: graph.edges.map((e) => ({ ...e })),
    viewport: { ...graph.viewport }
  }
}

async function doSave(isSnapshot: boolean) {
  if (!canvas.value || saveState.value === 'conflict' || blocked.value) return
  if (lockTimer.save) {
    clearTimeout(lockTimer.save)
    lockTimer.save = null
  }
  saveState.value = 'saving'
  try {
    const data = await api.saveCanvas(projectId, canvasId, {
      graph: graphPayload(),
      version: version.value,
      snapshot: isSnapshot
    })
    version.value = data.version
    canvas.value = { ...canvas.value, ...data }
    saveState.value = 'saved'
    if (isSnapshot) toastMsg('已保存版本 v' + data.version)
  } catch (e) {
    if (isApiError(e) && e.status === 409) {
      saveState.value = 'conflict'
      loadError.value = '画布已在别处更新（服务端 v' + (e.data?.version || '?') + '），请刷新后重试'
    } else {
      saveState.value = 'error'
      loadError.value = errText(e)
    }
  }
}

async function manualSave() {
  await doSave(true)
}

function reload() {
  location.reload()
}

/* ---------------------------------------------------------------- 版本 */

async function openVersions() {
  showVersions.value = true
  versionsLoading.value = true
  try {
    versions.value = await api.listVersions(projectId, canvasId)
  } catch (e) {
    toastMsg(errText(e))
  } finally {
    versionsLoading.value = false
  }
}

async function restore(v: CanvasVersion) {
  if (!confirm('回滚到 v' + v.version + '？当前内容会先保留为一个新版本。')) return
  try {
    const data = await api.restoreVersion(projectId, canvasId, v.id)
    version.value = data.version
    await loadCanvas()
    showVersions.value = false
    toastMsg('已回滚到 v' + v.version)
  } catch (e) {
    toastMsg(errText(e))
  }
}

/* ---------------------------------------------------------------- 资产侧栏 */

async function loadHistory() {
  assetLoading.value = true
  try {
    const data = await api.history(canvasId, historyFilter.value || undefined)
    historyItems.value = data.items || []
  } catch {
    historyItems.value = []
  } finally {
    assetLoading.value = false
  }
}

async function loadMine() {
  assetLoading.value = true
  try {
    const params: any = {}
    if (folderFilter.value === 'unfiled') params.unfiled = true
    else if (folderFilter.value) params.folder_id = Number(folderFilter.value)
    if (tagFilter.value) params.tag = tagFilter.value
    const data = await api.assets(params)
    myAssets.value = data.items || []
  } catch {
    myAssets.value = []
  } finally {
    assetLoading.value = false
  }
}

async function loadLibrary() {
  try {
    const [f, t] = await Promise.all([api.listFolders(), api.listTags()])
    folders.value = f || []
    assetTags.value = t || []
  } catch {
    folders.value = []
    assetTags.value = []
  }
}

function openArchive(asset: AssetItem | null) {
  archiveTarget.value = asset
  archiveFolderId.value = asset?.folder_id ?? null
  archiveTags.value = (asset?.tags || []).join(', ')
  newFolderName.value = ''
  newFolderParent.value = null
  archiveOpen.value = true
}

async function createFolderInline() {
  const name = newFolderName.value.trim()
  if (!name) {
    toastMsg('请输入文件夹名称')
    return
  }
  try {
    const folder = await api.createFolder(name, newFolderParent.value)
    await loadLibrary()
    archiveFolderId.value = folder.id
    newFolderName.value = ''
    toastMsg('文件夹已创建')
  } catch (e) {
    toastMsg(errText(e))
  }
}

async function saveArchive() {
  const ids = archiveTarget.value ? [archiveTarget.value.id] : assetSelected.value.slice()
  if (!ids.length) {
    toastMsg('请先选择素材')
    return
  }
  const tags = archiveTags.value
    .split(/[,，]/)
    .map((x) => x.trim())
    .filter(Boolean)
  archiveSaving.value = true
  try {
    await api.batchSaveAssets({ asset_ids: ids, folder_id: archiveFolderId.value, tags })
    archiveOpen.value = false
    archiveTarget.value = null
    assetSelected.value = []
    await Promise.all([loadMine(), loadLibrary()])
    toastMsg('已归档到资产库')
  } catch (e) {
    toastMsg(errText(e))
  } finally {
    archiveSaving.value = false
  }
}

function folderOptions(): AssetFolder[] {
  return folders.value.slice().sort((a, b) => a.path.localeCompare(b.path))
}

function insertAsset(asset: { url: string; asset_type?: string; asset_id?: number }) {
  if (asset.asset_type === 'text') {
    toastMsg('文本素材暂不能直接加入画布，请用 AI 文本节点生成')
    return
  }
  const kind = asset.asset_type === 'video' ? 'video_upload' : asset.asset_type === 'audio' ? 'audio_upload' : 'image_upload'
  const type = typeMap.value[kind]
  if (!type) {
    toastMsg('节点类型未加载')
    return
  }
  snapshot()
  const pos = nextNodePos()
  graph.nodes.push({
    id: newNodeId(type.type_key),
    type: type.type_key,
    x: pos.x,
    y: pos.y,
    data: { url: asset.url, asset_id: asset.asset_id }
  })
  markDirty()
}

function insertHistory(item: CanvasHistoryItem) {
  const asset = item.result?.assets?.[0]
  if (!asset) return
  insertAsset({ url: asset.url, asset_type: asset.asset_type, asset_id: asset.id })
}

/* ---------------------------------------------------------------- 工具集：图像处理 / 视频后处理 */

function openImageProcess(node: CanvasNode) {
  if (!node.data.asset_id) {
    toastMsg('当前节点还没有可处理的图片，请先生成或上传')
    return
  }
  processTarget.value = node
  processAssetId.value = Number(node.data.asset_id)
  processAssetUrl.value = assetUrl(node.data.result_url || node.data.url)
  processAssetName.value = typeName(node.type)
  processOpen.value = true
}

function openImageProcessFromIncoming(node: CanvasNode) {
  const asset = incomingAssets(node).find((a) => a.asset_id)
  if (!asset) {
    toastMsg('上游还没有图片')
    return
  }
  processTarget.value = node
  processAssetId.value = Number(asset.asset_id)
  processAssetUrl.value = assetUrl(asset.url)
  processAssetName.value = typeName(node.type)
  processOpen.value = true
}

function applyProcessed(asset: AssetItem) {
  const node = processTarget.value
  if (!node) return
  node.data.result_url = asset.url
  node.data.asset_id = asset.id
  node.data.result_type = 'image'
  node.data.processed = true
  markDirty()
  loadMine()
  toastMsg('已把处理结果应用到节点')
}

async function runVideoProcess(node: CanvasNode, operation: 'enhance' | 'subtitle-erase' | 'remake') {
  if (!node.data.asset_id) {
    toastMsg('当前节点还没有可处理的视频')
    return
  }
  node.data._processing = operation
  node.data.error = ''
  try {
    const data = await api.processVideo(operation, Number(node.data.asset_id), {})
    const asset = data.assets?.[0]
    if (asset) {
      node.data.result_url = asset.url
      node.data.asset_id = asset.id
      node.data.result_type = 'video'
      node.data.processed = true
      markDirty()
      loadMine()
      toastMsg('视频处理完成')
    }
  } catch (e) {
    node.data.error = errText(e)
  } finally {
    node.data._processing = ''
  }
}

/* ---------------------------------------------------------------- 小地图 / 自动布局 */

const canvasSize = reactive({ w: 1000, h: 700 })

function updateCanvasSize() {
  const el = document.querySelector('.canvas-wrap') as HTMLElement | null
  if (el) {
    canvasSize.w = el.clientWidth
    canvasSize.h = el.clientHeight
  }
}

const miniMap = computed(() => {
  const nodes = graph.nodes
  if (!nodes.length) return null
  const visible = {
    x: -graph.viewport.x / graph.viewport.zoom,
    y: -graph.viewport.y / graph.viewport.zoom,
    w: canvasSize.w / graph.viewport.zoom,
    h: canvasSize.h / graph.viewport.zoom
  }
  const minX = Math.min(...nodes.map((n) => n.x), visible.x)
  const minY = Math.min(...nodes.map((n) => n.y), visible.y)
  const maxX = Math.max(...nodes.map((n) => n.x + nodeWidth), visible.x + visible.w)
  const maxY = Math.max(...nodes.map((n) => n.y + 200), visible.y + visible.h)
  const scale = Math.min(168 / Math.max(1, maxX - minX), 104 / Math.max(1, maxY - minY))
  return {
    scale,
    minX,
    minY,
    nodes: nodes.map((n) => ({
      id: n.id,
      x: (n.x - minX) * scale,
      y: (n.y - minY) * scale,
      w: nodeWidth * scale,
      h: 150 * scale,
      type: n.type
    })),
    visible: {
      x: (visible.x - minX) * scale,
      y: (visible.y - minY) * scale,
      w: visible.w * scale,
      h: visible.h * scale
    }
  }
})

function autoLayout() {
  if (!graph.nodes.length) return
  snapshot()
  const depth = new Map<string, number>()
  for (const n of graph.nodes) depth.set(n.id, 0)
  for (let pass = 0; pass < graph.nodes.length; pass++) {
    for (const e of graph.edges) {
      const next = (depth.get(e.source) || 0) + 1
      if (next > (depth.get(e.target) || 0) && next < graph.nodes.length) {
        depth.set(e.target, next)
      }
    }
  }
  const columns = new Map<number, CanvasNode[]>()
  for (const n of graph.nodes) {
    const d = depth.get(n.id) || 0
    const list = columns.get(d) || []
    list.push(n)
    columns.set(d, list)
  }
  for (const [d, list] of columns) {
    list.forEach((n, i) => {
      n.x = 80 + d * 340
      n.y = 80 + i * 280
    })
  }
  markDirty()
  setTimeout(fitCanvas, 30)
  toastMsg('已整理画布')
}

function onResize() {
  updateCanvasSize()
}

/* ---------------------------------------------------------------- 启动 / 锁 */

function ownerId() {
  const key = 'canvas-lock-' + projectId + '-' + canvasId
  let v = sessionStorage.getItem(key)
  if (!v) {
    v = 'tab-' + (crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36))
    sessionStorage.setItem(key, v)
  }
  return v
}

async function loadCanvas() {
  const data = await api.getCanvas(projectId, canvasId)
  canvas.value = data
  version.value = data.version
  applyGraph(data.graph || { nodes: [], edges: [], viewport: { x: 0, y: 0, zoom: 1 } })
  if (lockTimer.save) {
    clearTimeout(lockTimer.save)
    lockTimer.save = null
  }
  saveState.value = 'saved'
  undoStack.length = 0
  redoStack.length = 0
}

async function switchCanvas(e: Event) {
  const id = Number((e.target as HTMLSelectElement).value)
  if (!id || id === canvasId) return
  // 动态路由复用同一个组件实例，直接整页跳转确保重新取图与重新获取编辑锁
  window.location.href = `/my-canvas/${projectId}/canvas/${id}`
}

async function boot() {
  if (!projectId || !canvasId) {
    loadError.value = '画布地址不正确'
    return
  }
  lockOwner.value = ownerId()
  try {
    project.value = await api.getProject(projectId)
    canvases.value = await api.listCanvases(projectId)
    try {
      await api.acquireLock(projectId, canvasId, lockOwner.value)
    } catch (e) {
      if (isApiError(e) && e.status === 409) {
        blocked.value = e.message || '画布已在其他标签页打开'
        return
      }
      throw e
    }
    await Promise.all([
      imgStudio.load(),
      vidStudio.load(),
      api.nodeTypes().then((t) => (nodeTypes.value = t)),
      api.modelsByCapability('tts').then((m) => (ttsModels.value = m as any[])),
      api.modelsByCapability('music').then((m) => (musicModels.value = m as any[])),
      api.modelsByCapability('llm').then((m) => (llmModels.value = m as any[]))
    ])
    await loadLibrary()
    await loadCanvas()
    await loadHistory()
    lockTimer.hb = setInterval(() => {
      api.acquireLock(projectId, canvasId, lockOwner.value).catch(() => {})
    }, 60000)
  } catch (e) {
    loadError.value = errText(e)
  }
}

function releaseLock() {
  if (!lockOwner.value) return
  api.releaseLock(projectId, canvasId, lockOwner.value).catch(() => {})
}

function onKey(e: KeyboardEvent) {
  const tag = (e.target as HTMLElement)?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
    if (e.key === 'Escape') closeMenus()
    return
  }
  if (e.key === 'Escape') {
    connecting.value = null
    dragConn.value = null
    portDrag = null
    closeMenus()
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
    e.preventDefault()
    if (e.shiftKey) redo()
    else undo()
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd') {
    e.preventDefault()
    const node = graph.nodes.find((n) => n.id === selectedNodeId.value)
    if (node) duplicateNode(node, true)
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
    e.preventDefault()
    copySelected()
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') {
    e.preventDefault()
    pasteNode()
  }
  if (e.key === 'Tab') {
    // LibTV 习惯：Tab 在视口中心打开节点选择器
    e.preventDefault()
    const wrap = document.querySelector('.canvas-wrap') as HTMLElement | null
    const rect = wrap?.getBoundingClientRect()
    openNodePicker(
      (rect?.left || 0) + (rect?.width || 900) / 2,
      (rect?.top || 0) + (rect?.height || 600) / 2,
      null
    )
  }
  if (e.key === 'Delete' || e.key === 'Backspace') {
    const node = graph.nodes.find((n) => n.id === selectedNodeId.value)
    if (node) {
      e.preventDefault()
      removeNode(node)
    }
  }
  if (e.key.toLowerCase() === 's' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault()
    manualSave()
  }
}

onMounted(async () => {
  await boot()
  updateCanvasSize()
  window.addEventListener('resize', onResize)
  window.addEventListener('keydown', onKey)
  window.addEventListener('beforeunload', releaseLock)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('beforeunload', releaseLock)
  window.removeEventListener('resize', onResize)
  window.removeEventListener('pointermove', onDragMove)
  window.removeEventListener('pointermove', onPanMove)
  window.removeEventListener('pointermove', onPortDragMove)
  window.removeEventListener('pointermove', onMiniMapMove)
  if (lockTimer.hb) clearInterval(lockTimer.hb)
  if (lockTimer.save) clearTimeout(lockTimer.save)
  for (const [, t] of taskTimers) clearInterval(t)
  taskTimers.clear()
  releaseLock()
})
</script>

<template>
  <div class="editor" data-testid="canvas-editor">
    <header class="ed-top">
      <NuxtLink to="/my-canvas" class="btn btn-sm btn-ghost" data-testid="canvas-back">← 返回</NuxtLink>
      <div class="crumb">
        <b>{{ project?.name || '画布项目' }}</b>
        <span class="sep">/</span>
        <select v-if="canvases.length" class="select canvas-select" :value="canvasId" @change="switchCanvas">
          <option v-for="c in canvases" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </div>
      <span class="save-state" :class="'s-' + saveState" data-testid="canvas-save-status">{{ saveText }}</span>
      <div class="ed-actions">
        <button class="btn btn-sm" data-testid="canvas-undo" title="撤销 Ctrl+Z" @click="undo">撤销</button>
        <button class="btn btn-sm" data-testid="canvas-redo" title="重做 Ctrl+Shift+Z" @click="redo">重做</button>
        <button class="btn btn-sm" data-testid="canvas-auto-layout" @click="autoLayout">整理</button>
        <button class="btn btn-sm" data-testid="canvas-save" :disabled="saveState === 'saving'" @click="manualSave">保存</button>
        <button class="btn btn-sm btn-ghost" data-testid="canvas-versions" @click="openVersions">版本</button>
        <button class="btn btn-sm btn-ghost" data-testid="canvas-shortcuts" title="快捷键" @click="showShortcuts = true">?</button>
      </div>
    </header>

    <div v-if="loadError" class="banner error" data-testid="canvas-error">
      {{ loadError }}
      <button class="btn btn-sm" @click="reload">刷新页面</button>
    </div>
    <div v-if="toast" class="toast">{{ toast }}</div>

    <div v-if="blocked" class="blocked" data-testid="canvas-blocked">
      <div class="blocked-card">
        <h3>画布正在其他窗口编辑</h3>
        <p class="muted small">{{ blocked }}</p>
        <button class="btn btn-primary" @click="reload">刷新页面以继续编辑</button>
      </div>
    </div>

    <div class="ed-body">
      <aside class="panel-left">
        <div class="side-tabs">
          <button :class="{ on: leftTab === 'nodes' }" data-testid="tab-nodes" @click="leftTab = 'nodes'">节点</button>
          <button
            :class="{ on: leftTab === 'history' }"
            data-testid="tab-history"
            @click="leftTab = 'history'; loadHistory()"
          >
            历史资产
          </button>
          <button :class="{ on: leftTab === 'mine' }" data-testid="tab-mine" @click="leftTab = 'mine'; loadMine()">
            我的资产
          </button>
        </div>

        <div v-if="leftTab === 'nodes'" class="palette">
          <div v-for="g in nodeGroups" :key="g.key" class="pal-group">
            <div class="pal-title">{{ g.name }}</div>
            <button
              v-for="t in g.types"
              :key="t.type_key"
              class="pal-btn"
              :data-testid="'palette-' + t.type_key"
              @click="addNode(t)"
            >
              <span class="pal-name">{{ t.display_name }}</span>
              <span class="pal-desc">{{ t.description }}</span>
            </button>
          </div>
        </div>

        <div v-else-if="leftTab === 'history'" class="side-list">
          <div class="side-filter">
            <button :class="{ on: historyFilter === '' }" @click="historyFilter = ''; loadHistory()">全部</button>
            <button :class="{ on: historyFilter === 'image' }" @click="historyFilter = 'image'; loadHistory()">图片</button>
            <button :class="{ on: historyFilter === 'video' }" @click="historyFilter = 'video'; loadHistory()">视频</button>
          </div>
          <div v-if="assetLoading" class="empty small">加载中…</div>
          <div v-else-if="!historyItems.length" class="empty small">画布内还没有生成记录</div>
          <div v-for="h in historyItems" :key="h.task_no" class="asset-row" data-testid="canvas-history-item">
            <img
              v-if="h.result?.assets?.[0] && h.result.assets[0].asset_type === 'image'"
              :src="assetUrl(h.result.assets[0].url)"
              alt=""
            >
            <div v-else class="asset-fallback">
              {{ h.biz_type === 'video' ? '视频' : h.biz_type === 'audio' ? '音频' : h.biz_type === 'llm' ? '文本' : '记录' }}
            </div>
            <div class="asset-meta">
              <div class="asset-name">{{ h.prompt || h.task_no }}</div>
              <div class="muted small">{{ h.status }} · {{ h.node_id || '—' }}</div>
            </div>
            <button
              v-if="h.result?.assets?.length && h.result.assets[0].asset_type !== 'text'"
              class="btn btn-xs"
              data-testid="canvas-history-add"
              @click="insertHistory(h)"
            >
              加入画布
            </button>
          </div>
        </div>

        <div v-else class="side-list">
          <div class="asset-tools">
            <select v-model="folderFilter" class="select" data-testid="asset-folder-filter" @change="loadMine">
              <option value="">全部文件夹</option>
              <option value="unfiled">未归档</option>
              <option v-for="f in folderOptions()" :key="f.id" :value="String(f.id)">
                {{ '·'.repeat(Math.max(0, f.level - 1)) }}{{ f.name }}
              </option>
            </select>
            <select v-model="tagFilter" class="select" data-testid="asset-tag-filter" @change="loadMine">
              <option value="">全部标签</option>
              <option v-for="t in assetTags" :key="t.id" :value="t.name">{{ t.name }}</option>
            </select>
          </div>
          <div v-if="assetSelected.length" class="batch-bar">
            已选 {{ assetSelected.length }} 个
            <button class="btn btn-xs btn-primary" data-testid="asset-batch-archive" @click="openArchive(null)">批量入库</button>
          </div>

          <div v-if="assetLoading" class="empty small">加载中…</div>
          <div v-else-if="!myAssets.length" class="empty small">还没有资产，先生成或上传</div>
          <div v-for="a in myAssets" :key="a.id" class="asset-row" data-testid="canvas-asset-item">
            <input v-model="assetSelected" type="checkbox" :value="a.id" class="asset-check" >
            <img v-if="a.asset_type === 'image'" :src="assetUrl(a.thumbnail_url || a.url)" alt="" >
            <div v-else class="asset-fallback">{{ a.asset_type === 'video' ? '视频' : a.asset_type === 'audio' ? '音频' : a.asset_type }}</div>
            <div class="asset-meta">
              <div class="asset-name">{{ a.name || a.url.split('/').pop() }}</div>
              <div class="muted small">{{ a.asset_type }} · {{ a.source }}</div>
              <div v-if="a.tags && a.tags.length" class="asset-tags">
                <span v-for="t in a.tags" :key="t" class="tag-pill">{{ t }}</span>
              </div>
            </div>
            <div class="asset-actions">
              <button class="btn btn-xs" data-testid="canvas-asset-add" @click="insertAsset(a)">加入画布</button>
              <button class="btn btn-xs" data-testid="canvas-asset-archive" @click="openArchive(a)">归档</button>
            </div>
          </div>
        </div>
      </aside>

      <main
        class="canvas-wrap"
        :class="{ 'drop-active': fileDropActive }"
        @pointerdown="onCanvasDown"
        @wheel.prevent="onWheel"
        @dblclick="onCanvasDblClick"
        @contextmenu.prevent="onCanvasContextMenu"
        @dragover.prevent="onDragOver"
        @dragleave="onDragLeave"
        @drop.prevent="onDrop"
      >
        <div class="world" :style="worldStyle">
          <svg class="edge-layer">
            <path v-if="dragConn" :d="dragPath" class="edge edge-drag" />
            <circle v-if="dragConn" :cx="dragConn.x" :cy="dragConn.y" r="5" class="drag-dot" />
            <g v-for="(e, edgeIndex) in graph.edges" :key="e.id" :data-edge-id="e.id">
              <path :d="edgePath(e)" class="edge" :class="{ sel: selectedEdgeId === e.id }" @click.stop="selectedEdgeId = e.id" />
              <path
                :d="edgePath(e)"
                class="edge-flow"
                :style="{ animationDelay: '-' + ((edgeIndex * 0.37) % 2.2) + 's' }"
              />
              <circle :cx="edgeTargetPoint(e).x" :cy="edgeTargetPoint(e).y" r="3" class="edge-flow-dot" />
              <text
                class="edge-del"
                :x="edgeMid(e).x"
                :y="edgeMid(e).y"
                data-testid="canvas-edge-del"
                @click.stop="removeEdge(e)"
              >×</text>
            </g>
          </svg>

          <div
            v-for="n in graph.nodes"
            :key="n.id"
            class="canvas-node"
            :class="{ sel: selectedNodeId === n.id, 'has-composer': selectedNodeId === n.id }"
            :style="{ left: n.x + 'px', top: n.y + 'px' }"
            :data-node-id="n.id"
            :data-testid="'node-' + n.type"
            @pointerdown="startDrag(n, $event)"
            @contextmenu.prevent.stop="onNodeContextMenu(n, $event)"
          >
            <div class="node-title-out">
              <span class="node-ico">{{ nodeGlyph(n.type) }}</span>
              <span class="node-label">{{ nodeLabel(n) }}</span>
              <span class="node-meta">{{ nodeMeta(n) }}</span>
              <button class="node-del" data-testid="node-delete" @click.stop="removeNode(n)">×</button>
            </div>

            <div class="node-card" :style="{ height: nodeHeight(n) + 'px' }">
              <span v-if="n.data.task_status" class="node-status">{{ nodeStatus(n.data.task_status) }}</span>

              <template v-if="n.type === 'text'">
                <textarea
                  v-model="n.data.text"
                  class="node-text-card"
                  maxlength="20000"
                  data-testid="node-text-input"
                  @input="markDirty"
                />
                <div v-if="!String(n.data.text || '').trim()" class="node-try">
                  <div class="try-title">尝试：</div>
                  <button @click.stop="focusTextInput(n)">✎ 自己编写内容</button>
                  <button @click.stop="quickAdd(n, 'video_gen')">▷ 文生视频</button>
                  <button @click.stop="quickAdd(n, 'llm')">Ai 提示词扩写</button>
                  <button @click.stop="quickAdd(n, 'music_gen')">♪ 文字生音乐</button>
                </div>
              </template>

              <template v-else-if="n.type === 'image_upload' || n.type === 'video_upload' || n.type === 'audio_upload'">
                <img v-if="n.data.url && n.type === 'image_upload'" :src="assetUrl(n.data.url)" class="node-media" alt="">
                <video v-else-if="n.data.url && n.type === 'video_upload'" :src="assetUrl(n.data.url)" class="node-media" controls />
                <audio v-else-if="n.data.url && n.type === 'audio_upload'" :src="assetUrl(n.data.url)" class="node-audio-wide" controls />
                <div v-else class="node-empty">
                  <span class="node-empty-icon">{{ nodeGlyph(n.type) }}</span>
                  <p>上传{{ n.type === 'image_upload' ? '图片' : n.type === 'video_upload' ? '视频' : '音频' }}</p>
                </div>
                <input type="file" class="node-file" :disabled="n.data._uploading" @change="uploadForNode(n, $event)">
                <div v-if="n.data.asset_id" class="node-footer-actions">
                  <button v-if="n.type === 'image_upload'" class="mini-btn" data-testid="node-upload-process" @click.stop="openImageProcess(n)">图像处理</button>
                  <template v-if="n.type === 'video_upload'">
                    <button class="mini-btn" data-testid="node-upload-enhance" :disabled="!!n.data._processing" @click.stop="runVideoProcess(n, 'enhance')">增强</button>
                    <button class="mini-btn" :disabled="!!n.data._processing" @click.stop="runVideoProcess(n, 'subtitle-erase')">去字幕</button>
                    <button class="mini-btn" :disabled="!!n.data._processing" @click.stop="runVideoProcess(n, 'remake')">重拍</button>
                  </template>
                </div>
              </template>

              <template v-else-if="n.type === 'image_gen' || n.type === 'video_gen'">
                <img
                  v-if="n.data.result_url && n.data.result_type !== 'video'"
                  :src="assetUrl(n.data.result_url)"
                  class="node-media"
                  alt=""
                  data-testid="node-result"
                >
                <video
                  v-else-if="n.data.result_url"
                  :src="assetUrl(n.data.result_url)"
                  class="node-media"
                  controls
                  data-testid="node-result"
                />
                <div v-else class="node-empty">
                  <span class="node-empty-icon">{{ nodeGlyph(n.type) }}</span>
                  <p>{{ n.type === 'image_gen' ? '图片生成结果会出现在这里' : '视频生成结果会出现在这里' }}</p>
                  <button v-if="n.type === 'image_gen'" class="node-empty-action" @click.stop="selectNode(n)">图生图</button>
                </div>
                <div v-if="n.data.asset_id" class="node-footer-actions">
                  <button v-if="n.type === 'image_gen'" class="mini-btn" data-testid="node-image-process" @click.stop="openImageProcess(n)">图像处理</button>
                  <template v-if="n.type === 'video_gen' && n.data.result_type === 'video'">
                    <button class="mini-btn" data-testid="node-video-enhance" :disabled="!!n.data._processing" @click.stop="runVideoProcess(n, 'enhance')">增强</button>
                    <button class="mini-btn" data-testid="node-subtitle-erase" :disabled="!!n.data._processing" @click.stop="runVideoProcess(n, 'subtitle-erase')">去字幕</button>
                    <button class="mini-btn" data-testid="node-video-remake" :disabled="!!n.data._processing" @click.stop="runVideoProcess(n, 'remake')">重拍</button>
                  </template>
                </div>
              </template>

              <template v-else-if="n.type === 'image_process'">
                <img v-if="incomingAssets(n).length" :src="assetUrl(incomingAssets(n)[0].url)" class="node-media" alt="">
                <div v-else class="node-empty">
                  <span class="node-empty-icon">✦</span>
                  <p>连接一张图片后处理</p>
                </div>
                <div class="node-footer-actions">
                  <button class="mini-btn" data-testid="node-incoming-process" @click.stop="openImageProcessFromIncoming(n)">处理上游图片</button>
                </div>
              </template>

              <template v-else-if="n.type === 'voice_gen' || n.type === 'music_gen'">
                <audio
                  v-if="n.data.result_url && n.data.result_type === 'audio'"
                  :src="assetUrl(n.data.result_url)"
                  class="node-audio-wide"
                  controls
                  data-testid="node-audio-result"
                />
                <div v-else class="node-empty node-empty-audio">
                  <span class="node-empty-icon">{{ nodeGlyph(n.type) }}</span>
                  <div class="wave">
                    <i v-for="i in 12" :key="i" :style="{ height: 8 + ((i * 7) % 24) + 'px' }" />
                  </div>
                </div>
              </template>

              <template v-else-if="n.type === 'llm'">
                <pre v-if="n.data.result_text" class="llm-card" data-testid="node-text-result">{{ n.data.result_text }}</pre>
                <div v-else class="node-empty">
                  <span class="node-empty-icon">Ai</span>
                  <p>生成文本会出现在这里</p>
                </div>
              </template>

              <template v-else-if="n.type === 'output'">
                <div class="node-empty">
                  <span class="node-empty-icon">↧</span>
                  <p>已接入 {{ incomingAssets(n).length }} 个素材</p>
                </div>
                <div class="out-thumbs">
                  <img
                    v-for="(a, i) in incomingAssets(n).filter((x) => x.kind === 'image').slice(0, 4)"
                    :key="i"
                    :src="assetUrl(a.url)"
                    alt=""
                  >
                </div>
              </template>

              <template v-else>
                <div class="node-empty">
                  <span class="node-empty-icon">{{ nodeGlyph(n.type) }}</span>
                  <p>{{ typeName(n.type) }} 暂未接入</p>
                </div>
              </template>
            </div>

            <div class="ports-in">
              <template v-for="(h, i) in typeMap[n.type]?.handles || []" :key="'in-' + h.id">
                <div
                  v-if="h.direction === 'in'"
                  class="port port-in"
                  :class="{
                    compatible: dragConn && h.direction === 'in' && compatible(dragConn.dataType, n.type),
                    hovered: hoverPort && hoverPort.nodeId === n.id && hoverPort.handle === h.id
                  }"
                  :data-node-id="n.id"
                  :data-port="'in'"
                  :data-handle="h.id"
                  :style="{ top: portY(n, i) + 'px' }"
                  :title="h.label || h.data_type"
                  @click.stop="clickIn(n, h)"
                >
                  +
                </div>
              </template>
            </div>
            <div class="ports-out">
              <template v-for="(h, i) in typeMap[n.type]?.handles || []" :key="'out-' + h.id">
                <div
                  v-if="h.direction === 'out'"
                  class="port port-out"
                  :data-node-id="n.id"
                  :data-port="'out'"
                  :data-handle="h.id"
                  :style="{ top: portY(n, i) + 'px' }"
                  :title="h.label || h.data_type"
                  @pointerdown.stop="startPortDrag(n, h, $event)"
                  @click.stop="clickOut(n, h)"
                >
                  +
                </div>
              </template>
            </div>

            <div
              v-if="selectedNodeId === n.id && ['image_gen', 'video_gen', 'voice_gen', 'music_gen', 'llm'].includes(n.type) && !blocked"
              class="node-composer"
              :style="{ top: nodeHeight(n) + 18 + 'px' }"
              data-testid="node-composer"
              @pointerdown.stop
              @dblclick.stop
            >
              <div class="composer-head">
                <button class="composer-chip" data-testid="composer-reference" @click.stop="toastMsg('把上游节点连到本节点即可作为参考')">＋ 参考</button>
                <button class="composer-chip" data-testid="composer-mention" @click.stop="openMentionPicker(n)">@ 引用</button>
                <span class="composer-ref">{{ composerImageRefs(n).length ? composerImageRefs(n).length + ' 张输入图' : '' }}</span>
              </div>
              <textarea
                v-model="n.data.prompt"
                class="composer-prompt"
                rows="3"
                :placeholder="n.type === 'image_gen' ? '可直接文字生图，或上传图片输入文字指令对图片进行编辑，如：将背景改为雪夜；@ 可引用素材' : n.type === 'video_gen' ? '描述镜头：主体、动作、镜头运动、光影；留空则使用上游文本；@ 可引用素材' : n.type === 'llm' ? '写下你想扩写的故事、分镜或提示词；@ 可引用素材' : '写下台词 / BGM 描述，留空则使用上游文本；@ 可引用素材'"
                data-testid="node-prompt"
                @input="onPromptInput(n, $event)"
              />
              <div v-if="composerImageRefs(n).length" class="composer-refs" data-testid="composer-refs">
                <div
                  v-for="r in composerImageRefs(n).slice(0, 6)"
                  :key="r.asset_id || r.url"
                  class="composer-ref-item"
                  :class="{ mention: r.mention }"
                  :title="r.name"
                >
                  <img v-if="r.url" :src="assetUrl(r.url)" alt="">
                  <span>{{ r.name }}</span>
                  <button v-if="r.mention" type="button" @click.stop="removeMention(n, r.asset_id)">×</button>
                </div>
              </div>
              <div v-if="mentionOpenFor === n.id" class="mention-picker" data-testid="mention-picker" @pointerdown.stop>
                <div class="mention-title">引用图片素材（继续输入可筛选）</div>
                <button
                  v-for="a in mentionCandidates"
                  :key="a.asset_id"
                  type="button"
                  class="mention-item"
                  data-testid="mention-item"
                  @click.stop="pickMention(n, a)"
                >
                  <img :src="assetUrl(a.url)" alt="">
                  <span>{{ a.name }}</span>
                  <span class="mention-id">#{{ a.asset_id }}</span>
                </button>
                <div v-if="!mentionCandidates.length" class="mention-empty">
                  {{ mentionLoading ? '加载素材中…' : '没有可用的图片素材，先上传或生成一张' }}
                </div>
              </div>
              <div v-if="n.data.error" class="composer-error">{{ n.data.error }}</div>
              <div class="composer-bar">
                <select
                  v-model="n.data.model_key"
                  class="composer-select"
                  data-testid="node-model"
                  @change="n.type === 'image_gen' ? onImageModelChange(n) : n.type === 'video_gen' ? onVideoModelChange(n) : markDirty()"
                >
                  <option
                    v-for="m in modelList(n.type === 'image_gen' ? 'image' : n.type === 'video_gen' ? 'video' : n.type === 'voice_gen' ? 'voice' : n.type === 'music_gen' ? 'music' : 'text')"
                    :key="m.model_key"
                    :value="m.model_key"
                  >
                    {{ m.display_name }}
                  </option>
                </select>
                <template v-if="n.type === 'image_gen'">
                  <select v-model="n.data.size" class="composer-select" data-testid="node-size" @change="markDirty">
                    <option v-for="s in imageSizeOptions(n)" :key="s" :value="s">{{ s }}</option>
                  </select>
                  <select v-model="n.data.quality" class="composer-select" @change="markDirty">
                    <option v-for="q in imageQualityOptions(n)" :key="q" :value="q">{{ q }}</option>
                  </select>
                </template>
                <template v-else-if="n.type === 'video_gen'">
                  <select v-model="n.data.resolution" class="composer-select" @change="markDirty">
                    <option v-for="r in videoResolutionOptions(n)" :key="r" :value="r">{{ r }}</option>
                  </select>
                  <select v-model="n.data.aspect_ratio" class="composer-select" @change="markDirty">
                    <option v-for="a in videoAspectOptions(n)" :key="a" :value="a">{{ a }}</option>
                  </select>
                  <input v-model.number="n.data.duration" class="composer-num" type="number" min="1" max="60" @input="markDirty">
                  <label class="composer-check"><input v-model="n.data.use_first_frame" type="checkbox" @change="markDirty">首帧</label>
                </template>
                <template v-else-if="n.type === 'llm'">
                  <input v-model.number="n.data.max_tokens" class="composer-num" type="number" min="100" max="4000" step="100" title="max_tokens" @input="markDirty">
                </template>
                <span class="composer-cost">{{ n.data.estimated_points ? '约 ' + n.data.estimated_points : '' }}</span>
                <button
                  class="composer-send"
                  data-testid="node-generate"
                  :disabled="n.data._running"
                  :title="n.data._running ? '生成中' : '生成'"
                  @click.stop="generate(n)"
                >
                  {{ n.data._running ? '…' : '↑' }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div v-if="connecting" class="connect-hint" data-testid="canvas-connect-hint">
          正在连线：{{ connecting.dataType }} → 点击目标节点的输入端口（Esc 取消）
        </div>

        <div class="zoom-bar">
          <button class="btn btn-sm" data-testid="canvas-zoom-out" @click="zoomBy(0.9)">−</button>
          <span class="zoom-text" data-testid="canvas-zoom">{{ Math.round(graph.viewport.zoom * 100) }}%</span>
          <button class="btn btn-sm" data-testid="canvas-zoom-in" @click="zoomBy(1.1)">+</button>
          <button class="btn btn-sm btn-ghost" data-testid="canvas-fit" @click="fitCanvas">适应画布</button>
        </div>

        <div v-if="miniMap" class="minimap" data-testid="canvas-minimap" @pointerdown="onMiniMapDown">
          <svg width="180" height="116">
            <rect x="0" y="0" width="180" height="116" fill="rgba(6,8,14,.6)" rx="6" />
            <rect
              v-for="n in miniMap.nodes"
              :key="n.id"
              :x="n.x"
              :y="n.y"
              :width="n.w"
              :height="n.h"
              rx="2"
              class="mini-node"
              :class="'mini-' + n.type.split('_')[0]"
            />
            <rect
              :x="miniMap.visible.x"
              :y="miniMap.visible.y"
              :width="miniMap.visible.w"
              :height="miniMap.visible.h"
              class="mini-vp"
            />
          </svg>
        </div>
      </main>
    </div>

    <input ref="uploadInput" type="file" accept="image/*,video/*,audio/*" multiple class="hidden-upload" @change="onUploadPick">

    <div
      v-if="picker.open"
      class="floating node-picker"
      :style="{ left: picker.x + 'px', top: picker.y + 'px' }"
      data-testid="node-picker"
      @pointerdown.stop
      @dblclick.stop
    >
      <div class="floating-head">
        {{ picker.connectFrom ? '松开连线：选择要新建的节点（自动连线）' : '添加节点（双击画布也可以）' }}
      </div>
      <input v-model="picker.query" class="input picker-search" placeholder="搜索节点…" data-testid="node-picker-search" >
      <div class="picker-list">
        <button
          v-for="t in pickerTypes"
          :key="t.type_key"
          class="picker-item"
          :data-testid="'node-picker-' + t.type_key"
          @click="pickNode(t)"
        >
          <span class="picker-name">{{ t.display_name }}</span>
          <span class="picker-desc">{{ t.description }}</span>
        </button>
        <div v-if="!pickerTypes.length" class="empty small">没有可连接的节点类型</div>
      </div>
    </div>

    <div
      v-if="contextMenu.open"
      class="floating ctx-menu"
      :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
      data-testid="canvas-context-menu"
      @pointerdown.stop
    >
      <template v-if="contextMenu.node">
        <button class="ctx-item" data-testid="ctx-duplicate" @click="ctxDuplicate">创建副本（含连线）</button>
        <button class="ctx-item" @click="copySelected(); contextMenu.open = false">复制</button>
        <button
          v-if="['image_gen', 'image_upload'].includes(contextMenu.node.type) && contextMenu.node.data.asset_id"
          class="ctx-item"
          data-testid="ctx-image-process"
          @click="ctxImageProcess"
        >
          图像处理
        </button>
        <button class="ctx-item danger" data-testid="ctx-delete" @click="ctxDeleteNode">删除节点</button>
      </template>
      <template v-else>
        <button class="ctx-item" data-testid="ctx-add-node" @click="ctxAddNode">添加节点…</button>
        <button class="ctx-item" data-testid="ctx-upload" @click="ctxUpload">上传素材…</button>
        <button class="ctx-item" @click="autoLayout(); contextMenu.open = false">整理画布</button>
        <button class="ctx-item" @click="fitCanvas(); contextMenu.open = false">适应画布</button>
      </template>
    </div>

    <div v-if="showVersions" class="mask" data-testid="canvas-versions-panel">
      <div class="panel">
        <h3 class="panel-title">版本快照（最近 30 个）</h3>
        <div v-if="versionsLoading" class="empty small">加载中…</div>
        <div v-else-if="!versions.length" class="empty small">还没有版本，点「保存」会生成快照</div>
        <div v-for="v in versions" :key="v.id" class="version-row">
          <div>
            <b>v{{ v.version }}</b>
            <span class="muted small"> · {{ v.node_count }} 节点 / {{ v.edge_count }} 连线</span>
          </div>
          <button class="btn btn-sm" :data-testid="'canvas-restore-' + v.version" @click="restore(v)">回滚</button>
        </div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="showVersions = false">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="showShortcuts" class="mask" data-testid="canvas-shortcuts-panel">
      <div class="panel">
        <h3 class="panel-title">快捷键</h3>
        <div class="shortcut-row"><b>拖拽端口</b><span>拉线连到另一个节点；松在空白处选节点自动连线</span></div>
        <div class="shortcut-row"><b>双击空白</b><span>在指针位置添加节点</span></div>
        <div class="shortcut-row"><b>右键空白 / 节点</b><span>添加节点 / 上传素材 / 副本 / 删除</span></div>
        <div class="shortcut-row"><b>拖入文件</b><span>图片 / 视频 / 音频 直接落到画布</span></div>
        <div class="shortcut-row"><b>Ctrl / ⌘ + D</b><span>创建副本（含连线）</span></div>
        <div class="shortcut-row"><b>Ctrl / ⌘ + C / V</b><span>复制 / 粘贴节点</span></div>
        <div class="shortcut-row"><b>Tab</b><span>在视口中心打开节点选择器</span></div>
        <div class="shortcut-row"><b>Ctrl / ⌘ + Z</b><span>撤销</span></div>
        <div class="shortcut-row"><b>Ctrl / ⌘ + Shift + Z</b><span>重做</span></div>
        <div class="shortcut-row"><b>Ctrl / ⌘ + S</b><span>保存并生成版本快照</span></div>
        <div class="shortcut-row"><b>Delete / Backspace</b><span>删除选中节点</span></div>
        <div class="shortcut-row"><b>Esc</b><span>取消连线 / 关闭菜单</span></div>
        <div class="shortcut-row"><b>滚轮</b><span>以指针为中心缩放</span></div>
        <div class="shortcut-row"><b>拖拽空白</b><span>平移画布</span></div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="showShortcuts = false">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="archiveOpen" class="mask" data-testid="asset-archive-modal">
      <div class="panel">
        <h3 class="panel-title">归档到资产库</h3>
        <div class="field">
          <label class="label">目标文件夹</label>
          <select v-model="archiveFolderId" class="select" data-testid="archive-folder">
            <option :value="null">未归档</option>
            <option v-for="f in folderOptions()" :key="f.id" :value="f.id">
              {{ '·'.repeat(Math.max(0, f.level - 1)) }}{{ f.name }}
            </option>
          </select>
        </div>
        <div class="field">
          <label class="label">新建文件夹（最多 3 级）</label>
          <div class="archive-new-row">
            <select v-model="newFolderParent" class="select">
              <option :value="null">根目录</option>
              <option v-for="f in folderOptions()" :key="f.id" :value="f.id">{{ f.path }}</option>
            </select>
            <input v-model="newFolderName" class="input" maxlength="64" placeholder="文件夹名" data-testid="archive-new-folder-name">
            <button class="btn btn-sm" data-testid="archive-create-folder" @click="createFolderInline">新建</button>
          </div>
        </div>
        <div class="field">
          <label class="label">标签（逗号分隔，最多 5 个）</label>
          <input v-model="archiveTags" class="input" placeholder="封面, 雪夜" data-testid="archive-tags">
        </div>
        <p class="muted small">
          将归档 {{ archiveTarget ? 1 : assetSelected.length }} 个素材
        </p>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="archiveOpen = false">取消</button>
          <button class="btn btn-sm btn-primary" :disabled="archiveSaving" data-testid="archive-save" @click="saveArchive">
            {{ archiveSaving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>

    <ImageProcessDialog
      :open="processOpen"
      :asset-id="processAssetId"
      :asset-url="processAssetUrl"
      :asset-name="processAssetName"
      @close="processOpen = false"
      @apply="applyProcessed"
    />
  </div>
</template>

<style scoped>
.editor { height: calc(100vh - 57px); display: flex; flex-direction: column; background: var(--bg); }
.ed-top {
  display: flex; align-items: center; gap: 14px;
  padding: 8px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--panel);
  flex: 0 0 auto;
}
.crumb { display: flex; align-items: center; gap: 8px; font-size: 14px; min-width: 0; }
.crumb b { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 260px; }
.sep { color: var(--text-mute); }
.canvas-select { width: 130px; padding: 5px 8px; font-size: 12px; }
.save-state { font-size: 12px; color: var(--text-dim); padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border); }
.save-state.s-saved { color: #6ee7b7; border-color: rgba(52, 211, 153, .35); }
.save-state.s-dirty { color: #fbbf24; border-color: rgba(251, 191, 36, .35); }
.save-state.s-saving { color: #93c5fd; border-color: rgba(147, 197, 253, .35); }
.save-state.s-error, .save-state.s-conflict { color: #fca5a5; border-color: rgba(248, 113, 113, .4); }
.ed-actions { display: flex; gap: 8px; margin-left: auto; }

.banner { padding: 8px 16px; font-size: 13px; display: flex; align-items: center; gap: 12px; }
.banner.error { background: rgba(248, 113, 113, .12); color: #fca5a5; border-bottom: 1px solid rgba(248, 113, 113, .3); }
.toast {
  position: fixed; top: 72px; left: 50%; transform: translateX(-50%);
  z-index: 300; background: var(--panel-2); border: 1px solid var(--border);
  padding: 8px 16px; border-radius: 999px; font-size: 13px; box-shadow: 0 10px 30px rgba(0,0,0,.4);
}

.blocked {
  position: fixed; inset: 0; z-index: 400; background: rgba(6, 8, 14, .8);
  display: flex; align-items: center; justify-content: center;
}
.blocked-card { background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius); padding: 26px; width: 420px; text-align: center; }
.blocked-card h3 { margin: 0 0 8px; }

.ed-body { flex: 1; display: flex; min-height: 0; }

.panel-left {
  width: 292px; flex: 0 0 292px;
  border-right: 1px solid var(--border);
  background: var(--panel);
  display: flex; flex-direction: column; min-height: 0;
}
.side-tabs { display: flex; border-bottom: 1px solid var(--border); flex: 0 0 auto; }
.side-tabs button {
  flex: 1; background: transparent; border: 0; color: var(--text-dim);
  padding: 10px 6px; font-size: 12px; cursor: pointer; font-family: inherit;
  border-bottom: 2px solid transparent;
}
.side-tabs button.on { color: var(--text); border-bottom-color: var(--brand-1); }
.palette, .side-list { overflow-y: auto; padding: 12px; flex: 1; }
.pal-group { margin-bottom: 14px; }
.pal-title { font-size: 11px; color: var(--text-mute); margin-bottom: 6px; letter-spacing: .08em; }
.pal-btn {
  width: 100%; text-align: left; display: flex; flex-direction: column; gap: 2px;
  background: var(--bg-soft); border: 1px solid var(--border); border-radius: 9px;
  color: var(--text); padding: 8px 10px; margin-bottom: 6px; cursor: pointer; font-family: inherit;
}
.pal-btn:hover { border-color: var(--brand-1); }
.pal-name { font-size: 13px; }
.pal-desc { font-size: 11px; color: var(--text-mute); }

.side-filter { display: flex; gap: 6px; margin-bottom: 10px; }
.side-filter button {
  flex: 1; padding: 5px; font-size: 12px; border-radius: 7px; cursor: pointer;
  background: var(--bg-soft); border: 1px solid var(--border); color: var(--text-dim); font-family: inherit;
}
.side-filter button.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.14); }

.asset-tools { display: flex; gap: 6px; margin-bottom: 8px; }
.asset-tools .select { font-size: 11px; padding: 5px 6px; min-width: 0; }
.batch-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  margin-bottom: 8px; padding: 6px 8px; border-radius: 8px;
  background: rgba(91,108,255,.12); border: 1px solid rgba(91,108,255,.3); font-size: 12px;
}
.asset-check { accent-color: #5b6cff; flex: 0 0 auto; }
.asset-actions { display: flex; flex-direction: column; gap: 4px; }
.asset-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 3px; }
.tag-pill {
  font-size: 10px; color: #c7d2fe; background: rgba(91,108,255,.16);
  border: 1px solid rgba(91,108,255,.3); border-radius: 999px; padding: 1px 6px;
}
.archive-new-row { display: flex; gap: 6px; }
.archive-new-row .select { width: 130px; flex: 0 0 130px; }
.archive-new-row .input { flex: 1; min-width: 0; }

.asset-row { display: flex; align-items: center; gap: 8px; padding: 7px 0; border-bottom: 1px solid var(--border-soft); }
.asset-row img { width: 44px; height: 44px; object-fit: cover; border-radius: 7px; flex: 0 0 auto; }
.asset-fallback {
  width: 44px; height: 44px; border-radius: 7px; flex: 0 0 auto;
  display: flex; align-items: center; justify-content: center;
  background: var(--bg-soft); font-size: 11px; color: var(--text-mute);
}
.asset-meta { flex: 1; min-width: 0; }
.asset-name { font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.btn-xs { padding: 3px 8px; font-size: 11px; border-radius: 6px; }

.canvas-wrap {
  flex: 1; position: relative; overflow: hidden;
  background-color: var(--bg);
  background-image: radial-gradient(rgba(148, 163, 184, .14) 1px, transparent 1px);
  background-size: 22px 22px;
  touch-action: none;
}
.world { position: absolute; inset: 0; transform-origin: 0 0; }
.edge-layer { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
.edge-layer g { pointer-events: auto; }
.edge-flow {
  fill: none;
  stroke: #93a4ff;
  stroke-width: 2.4;
  stroke-linecap: round;
  stroke-dasharray: 18 86;
  pointer-events: none;
  filter: drop-shadow(0 0 4px rgba(126, 148, 255, .85));
  animation: edgeFlow 1.9s linear infinite;
}
.edge-flow-dot {
  fill: #aab6ff;
  pointer-events: none;
  filter: drop-shadow(0 0 4px rgba(126, 148, 255, .9));
}
@keyframes edgeFlow {
  from { stroke-dashoffset: 0; }
  to { stroke-dashoffset: -104; }
}
.edge-drag { stroke: rgba(91, 108, 255, .95); stroke-width: 2.4; stroke-dasharray: 6 5; pointer-events: none; }
.drag-dot { fill: #5b6cff; stroke: #fff; stroke-width: 1.5; pointer-events: none; }
.canvas-wrap.drop-active {
  outline: 2px dashed rgba(91, 108, 255, .75);
  outline-offset: -8px;
  background-color: rgba(91, 108, 255, .06);
}
.edge { fill: none; stroke: rgba(148, 163, 184, .55); stroke-width: 2; cursor: pointer; }
.edge:hover, .edge.sel { stroke: var(--brand-1); stroke-width: 2.6; }
.edge-del {
  fill: #94a3b8; font-size: 14px; cursor: pointer; text-anchor: middle;
  paint-order: stroke; stroke: #0b0d14; stroke-width: 3px;
}
.edge-del:hover { fill: #fca5a5; }

.canvas-node {
  position: absolute; width: 248px;
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 12px; box-shadow: 0 8px 24px rgba(0,0,0,.32);
  user-select: none;
}
.canvas-node.sel { border-color: var(--brand-1); box-shadow: 0 10px 30px rgba(91,108,255,.28); }
.node-head {
  display: flex; align-items: center; gap: 6px;
  padding: 9px 10px; border-bottom: 1px solid var(--border-soft); cursor: grab;
}
.node-title { font-size: 12px; font-weight: 600; flex: 1; }
.node-badge { font-size: 10px; color: var(--text-mute); border: 1px solid var(--border); border-radius: 999px; padding: 1px 6px; }
.node-del {
  background: transparent; border: 0; color: var(--text-mute); cursor: pointer;
  font-size: 15px; line-height: 1; padding: 0 2px;
}
.node-del:hover { color: #fca5a5; }
.node-body { padding: 10px; display: flex; flex-direction: column; gap: 8px; }
.node-textarea { font-size: 12px; min-height: 54px; resize: vertical; }
.node-row { display: flex; gap: 6px; align-items: center; }
.node-row .select, .node-row .input { font-size: 11px; padding: 5px 6px; min-width: 0; }
.duration { width: 64px; flex: 0 0 64px; }
.node-actions { display: flex; align-items: center; gap: 8px; }
.node-media { width: 100%; border-radius: 8px; display: block; max-height: 220px; object-fit: cover; background: #000; }
.node-placeholder { font-size: 12px; color: var(--text-mute); padding: 8px 0; text-align: center; }
.file-input { font-size: 11px; color: var(--text-dim); }
.check-row { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--text-dim); }
.out-thumbs { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.out-thumbs img { width: 100%; height: 64px; object-fit: cover; border-radius: 6px; }

.ports-in, .ports-out { position: absolute; top: 0; bottom: 0; width: 0; }
.ports-in { left: 0; }
.ports-out { right: 0; }
.port {
  position: absolute; display: flex; align-items: center; gap: 5px;
  font-size: 10px; color: var(--text-mute); cursor: crosshair; white-space: nowrap;
}
.port-in { left: -7px; transform: translateY(-50%); }
.port-in .port-dot { order: -1; }
.port-out { right: -7px; transform: translateY(-50%); flex-direction: row; }
.port-dot {
  width: 10px; height: 10px; border-radius: 50%;
  background: var(--bg); border: 2px solid rgba(148, 163, 184, .7);
  display: inline-block;
  transition: transform .12s, border-color .12s, background .12s;
}
.port:hover .port-dot { border-color: var(--brand-1); background: var(--brand-1); }
.port.compatible { color: #6ee7b7; }
.port.compatible .port-dot {
  border-color: #6ee7b7;
  box-shadow: 0 0 0 3px rgba(110, 231, 183, .16);
}
.port.hovered .port-dot {
  background: #5b6cff;
  border-color: #fff;
  transform: scale(1.3);
}
.port { transition: color .15s; }
.minimap { cursor: crosshair; }

.hidden-upload { display: none; }
.floating {
  position: fixed;
  z-index: 600;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 12px;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .55);
  width: 270px;
  max-height: 360px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.floating-head {
  padding: 10px 12px;
  font-size: 12px;
  color: var(--text-dim);
  border-bottom: 1px solid var(--border-soft);
}
.picker-search { margin: 8px; width: auto; }
.picker-list { overflow-y: auto; padding: 0 8px 8px; }
.picker-item {
  width: 100%;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border-radius: 8px;
  border: 0;
  background: transparent;
  color: var(--text);
  cursor: pointer;
  font-family: inherit;
}
.picker-item:hover { background: var(--bg-soft); }
.picker-name { font-size: 13px; }
.picker-desc { font-size: 11px; color: var(--text-mute); }
.ctx-menu { width: 210px; padding: 6px; }
.ctx-item {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border: 0;
  background: transparent;
  color: var(--text);
  border-radius: 7px;
  cursor: pointer;
  font-family: inherit;
  font-size: 13px;
}
.ctx-item:hover { background: var(--bg-soft); }
.ctx-item.danger { color: #fca5a5; }
.port-in span:not(.port-dot) { margin-right: 4px; }

.connect-hint {
  position: absolute; top: 12px; left: 50%; transform: translateX(-50%);
  background: rgba(91,108,255,.18); border: 1px solid rgba(91,108,255,.5); color: #dbe2ff;
  padding: 7px 14px; border-radius: 999px; font-size: 12px; z-index: 30;
}
.zoom-bar {
  position: absolute; right: 14px; bottom: 14px;
  display: flex; align-items: center; gap: 6px;
  background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 6px 8px;
}
.zoom-text { font-size: 12px; color: var(--text-dim); min-width: 42px; text-align: center; }

.minimap {
  position: absolute;
  right: 14px;
  bottom: 64px;
  width: 180px;
  height: 116px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(6, 8, 14, .6);
  overflow: hidden;
  z-index: 20;
}
.mini-node { fill: rgba(148, 163, 184, .45); }
.mini-text { fill: rgba(147, 197, 253, .55); }
.mini-image { fill: rgba(52, 211, 153, .55); }
.mini-video { fill: rgba(251, 191, 36, .55); }
.mini-voice, .mini-music { fill: rgba(244, 114, 182, .55); }
.mini-llm { fill: rgba(196, 181, 253, .55); }
.mini-vp { fill: rgba(91, 108, 255, .12); stroke: rgba(91, 108, 255, .75); stroke-width: 1; }

.node-audio { width: 100%; height: 32px; }
.llm-text {
  margin: 0;
  padding: 8px;
  max-height: 180px;
  overflow: auto;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 11px;
  line-height: 1.55;
  white-space: pre-wrap;
  color: var(--text-dim);
  font-family: inherit;
}
.shortcut-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 8px 0;
  border-bottom: 1px solid var(--border-soft);
  font-size: 13px;
}
.shortcut-row b { font-weight: 500; color: #c7d2fe; }
.shortcut-row span { color: var(--text-dim); }

.mask { position: fixed; inset: 0; z-index: 200; background: rgba(6,8,14,.72); display: flex; align-items: center; justify-content: center; padding: 20px; }
.panel { width: 460px; max-width: 100%; background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px; max-height: 80vh; overflow-y: auto; }
.panel-title { margin: 0 0 14px; font-size: 15px; }
.panel-foot { display: flex; justify-content: flex-end; margin-top: 14px; }
.version-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--border-soft); }

/* ================= LibTV 风格：节点卡片 + 悬浮输入条 ================= */
.canvas-node {
  width: 248px;
  background: none;
  border: 0;
  border-radius: 0;
  box-shadow: none;
  user-select: none;
}
.canvas-node.sel { border-color: transparent; box-shadow: none; }

.node-title-out {
  position: absolute;
  left: 2px;
  right: 0;
  top: -24px;
  display: flex;
  align-items: center;
  gap: 6px;
  color: #8b8b93;
  font-size: 12px;
  white-space: nowrap;
}
.node-ico {
  width: 16px; height: 16px; border-radius: 4px;
  border: 1px solid #3a3a40; color: #b4b4bd;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 9px; flex: 0 0 16px;
}
.node-label { font-weight: 500; color: #a7a7b0; }
.node-meta { margin-left: auto; color: #5f5f68; font-size: 10px; max-width: 110px; overflow: hidden; text-overflow: ellipsis; }
.node-del {
  width: 18px; height: 18px; border: 0; background: transparent;
  color: #6b6b74; font-size: 14px; line-height: 1; cursor: pointer;
  opacity: 0; padding: 0;
}
.canvas-node:hover .node-del { opacity: 1; }
.node-del:hover { color: #fca5a5; }

.node-card {
  position: relative;
  width: 100%;
  background: #171718;
  border: 1px solid #2a2a2e;
  border-radius: 10px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.canvas-node.sel .node-card {
  border-color: #4b5cff;
  box-shadow: 0 0 0 1px rgba(75, 92, 255, .25);
}
.node-status {
  position: absolute; top: 8px; right: 8px; z-index: 2;
  font-size: 9px; color: #8b8b93; background: rgba(0, 0, 0, .45);
  border: 1px solid #333; border-radius: 999px; padding: 1px 6px;
}
.node-empty {
  flex: 1; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 8px;
  color: #5f5f68; pointer-events: none;
}
.node-empty-icon { font-size: 34px; color: #4a4a52; line-height: 1; }
.node-empty p { margin: 0; font-size: 11px; }
.node-empty-action {
  pointer-events: auto; margin-top: 4px; background: transparent;
  border: 0; color: #9ca3af; font-size: 11px; cursor: pointer;
  text-decoration: underline; font-family: inherit;
}
.node-empty-audio { gap: 12px; }
.wave { display: flex; align-items: center; gap: 3px; height: 28px; }
.wave i { width: 3px; background: #4b4b55; border-radius: 2px; display: block; }
.node-text-card {
  flex: 1; width: 100%; background: transparent; border: 0; resize: none;
  color: #d7d7de; font-size: 12px; line-height: 1.7; padding: 12px;
  outline: none; font-family: inherit;
}
.node-text-card::placeholder { color: #5a5a63; }
.node-try {
  position: absolute; left: 12px; right: 12px; bottom: 12px;
  display: flex; flex-direction: column; gap: 4px;
  background: linear-gradient(180deg, transparent, rgba(23, 23, 24, .94) 30%);
  padding-top: 20px; pointer-events: auto;
}
.try-title { font-size: 10px; color: #5f5f68; margin-bottom: 2px; }
.node-try button {
  text-align: left; background: transparent; border: 0; color: #9ca3af;
  font-size: 11px; cursor: pointer; padding: 2px 0; font-family: inherit;
}
.node-try button:hover { color: #e5e7eb; }
.node-media { width: 100%; height: 100%; object-fit: cover; display: block; }
.node-file {
  position: absolute; right: 8px; bottom: 8px; width: 120px;
  font-size: 10px; color: #7c7c86; opacity: .8; z-index: 3;
}
.node-footer-actions {
  position: absolute; left: 8px; right: 8px; bottom: 8px;
  display: flex; gap: 5px; flex-wrap: wrap; z-index: 3;
}
.mini-btn {
  font-size: 10px; color: #c7c7d0; background: rgba(20, 20, 21, .82);
  border: 1px solid #35353b; border-radius: 6px; padding: 3px 7px;
  cursor: pointer; font-family: inherit;
}
.mini-btn:hover { border-color: #5b6cff; }
.node-audio-wide { width: calc(100% - 20px); margin: auto 10px; height: 32px; }
.llm-card {
  margin: 0; padding: 12px; color: #c4c4cc; font-size: 11px;
  line-height: 1.65; white-space: pre-wrap; overflow: auto; flex: 1;
  font-family: inherit;
}
.out-thumbs {
  position: absolute; inset: 44px 10px 10px;
  display: grid; grid-template-columns: 1fr 1fr; gap: 6px;
}
.out-thumbs img { width: 100%; height: 100%; object-fit: cover; border-radius: 6px; }

/* 端口：LibTV 式圆形加号 */
.port {
  width: 18px; height: 18px;
  border-radius: 50%;
  background: #1f1f22;
  border: 1px solid #3a3a40;
  color: #8b8b93;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; line-height: 1; padding: 0;
  transition: transform .12s, border-color .12s, color .12s, background .12s;
}
.port-in { left: -9px; }
.port-out { right: -9px; }
.port:hover { border-color: #5b6cff; color: #fff; }
.port.compatible {
  color: #6ee7b7; border-color: #6ee7b7;
  box-shadow: 0 0 0 3px rgba(110, 231, 183, .18);
}
.port.hovered {
  background: #5b6cff; color: #fff; border-color: #fff;
  transform: translateY(-50%) scale(1.15);
}

/* 节点下方悬浮输入条 */
.node-composer {
  position: absolute;
  left: -36px;
  width: 320px;
  z-index: 40;
  background: #141415;
  border: 1px solid #2e2e33;
  border-radius: 14px;
  padding: 10px 12px;
  box-shadow: 0 18px 46px rgba(0, 0, 0, .55);
}
.composer-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.composer-chip {
  background: #1d1d20; border: 1px solid #34343a; color: #a7a7b0;
  border-radius: 8px; font-size: 10px; padding: 3px 8px; cursor: pointer;
  font-family: inherit;
}
.composer-ref { font-size: 10px; color: #5f5f68; }
.composer-prompt {
  width: 100%; min-height: 64px; background: transparent; border: 0;
  resize: vertical; color: #d7d7de; font-size: 12px; line-height: 1.6;
  outline: none; font-family: inherit;
}
.composer-prompt::placeholder { color: #55555e; }
.composer-refs { display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0 4px; }
.composer-ref-item {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 3px 6px; border: 1px solid #2e2e33; border-radius: 6px;
  background: #1b1b1e; color: #b4b4bd; font-size: 10px; max-width: 150px;
}
.composer-ref-item.mention { border-color: #4b5cff; color: #dbe2ff; }
.composer-ref-item img { width: 22px; height: 22px; object-fit: cover; border-radius: 3px; flex: 0 0 22px; }
.composer-ref-item span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.composer-ref-item button {
  border: 0; background: transparent; color: #8b8b93; cursor: pointer;
  padding: 0 2px; font-size: 13px; line-height: 1;
}
.composer-ref-item button:hover { color: #fff; }
.mention-picker {
  margin-top: 4px; padding: 6px; max-height: 190px; overflow-y: auto;
  background: #1a1a1d; border: 1px solid #34343a; border-radius: 10px;
}
.mention-title { padding: 2px 4px 6px; font-size: 10px; color: #777782; }
.mention-item {
  display: flex; align-items: center; gap: 8px; width: 100%;
  padding: 5px 6px; border: 0; border-radius: 7px; background: transparent;
  color: #d7d7de; text-align: left; cursor: pointer; font-family: inherit; font-size: 11px;
}
.mention-item:hover { background: #26262b; }
.mention-item img { width: 32px; height: 32px; object-fit: cover; border-radius: 4px; flex: 0 0 32px; }
.mention-item span:first-of-type { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mention-id { color: #5f5f68; font-size: 9px; }
.mention-empty { padding: 10px 6px; color: #6b6b74; font-size: 11px; }
.composer-bar { display: flex; align-items: center; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
.composer-select {
  background: #1b1b1e; border: 1px solid #2e2e33; color: #b4b4bd;
  font-size: 10px; border-radius: 7px; padding: 4px 6px; max-width: 120px;
  font-family: inherit;
}
.composer-num {
  width: 52px; background: #1b1b1e; border: 1px solid #2e2e33;
  color: #b4b4bd; font-size: 10px; border-radius: 7px; padding: 4px 6px;
}
.composer-check { font-size: 10px; color: #8b8b93; display: flex; align-items: center; gap: 3px; }
.composer-cost { margin-left: auto; font-size: 10px; color: #5f5f68; }
.composer-send {
  width: 32px; height: 32px; border-radius: 50%;
  border: 1px solid #3a3a40; background: #26262b; color: #fff;
  font-size: 16px; cursor: pointer; flex: 0 0 32px;
}
.composer-send:hover:not(:disabled) { background: #5b6cff; border-color: #5b6cff; }
.composer-send:disabled { opacity: .5; cursor: not-allowed; }
.composer-error { font-size: 10px; color: #fca5a5; margin: 4px 0; }

/* 画布/连线 */
.canvas-wrap {
  background-color: #0b0b0c;
  background-image: radial-gradient(rgba(255, 255, 255, .055) 1px, transparent 1px);
  background-size: 18px 18px;
}
.edge { stroke: #3f3f46; stroke-width: 1.4; }
.edge:hover, .edge.sel { stroke: #6b7cff; stroke-width: 1.8; }
.edge-del { fill: #6b6b74; opacity: 0; }
.edge-layer g:hover .edge-del { opacity: 1; font-size: 12px; }
</style>
