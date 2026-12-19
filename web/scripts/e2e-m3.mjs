// M3 我的画布验收：创建项目 → 编辑器 → 节点 → 连线 → 生成 → 保存 → 刷新还原 → 版本 → 搜索/删除。
// 由 scripts/e2e-m1.mjs 调用，不单独运行。
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function runM3(ctx) {
  const { evaluate, waitFor, goto, shot, api, check, log, SET_INPUT, SET_SELECT } = ctx

  log('---- 我的画布 ----')

  const stamp = String(Date.now()).slice(-8)
  const phone = '137' + stamp
  const reg = await api('/auth/register', {
    method: 'POST',
    body: { phone, password: 'pass123456', display_name: 'M3 验收用户', doc_consents: [] }
  })
  const token = reg.access_token
  const order = await api('/orders/credit-pack', { method: 'POST', token, body: { points: 2000 } })
  await api('/pay/mock/' + order.order_no + '/paid', { method: 'POST', token })

  await goto('/login')
  await evaluate(
    `(() => { localStorage.setItem("m0_access_token", ${JSON.stringify(token)}); localStorage.setItem("m0_refresh_token", ${JSON.stringify(reg.refresh_token || '')}); localStorage.setItem("m0_user", ${JSON.stringify(JSON.stringify(reg.user))}); return true })()`
  )

  /* ---------- 项目列表 + 新建 ---------- */
  await goto('/my-canvas')
  await waitFor(`!!document.querySelector('[data-testid="canvas-new"]')`, '画布项目列表')
  check('画布项目列表加载', true)

  await evaluate(`document.querySelector('[data-testid="canvas-new"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="canvas-create-name"]')`, '新建项目弹窗')
  const name = 'M3画布' + stamp
  await evaluate(SET_INPUT('[data-testid="canvas-create-name"]', 0, name))
  await evaluate(SET_INPUT('[data-testid="canvas-create-desc"]', 0, 'E2E：文本 → 图片生成'))
  await evaluate(`document.querySelector('[data-testid="canvas-create-submit"]').click(); true`)
  await waitFor(
    `new RegExp('^/my-canvas/[0-9]+/canvas/[0-9]+$').test(location.pathname)`,
    '创建后直接进入编辑器',
    30000
  )
  check('创建项目后跳转画布编辑器', true, await evaluate('location.pathname'))
  const ids = (await evaluate('location.pathname')).match(/^\/my-canvas\/([0-9]+)\/canvas\/([0-9]+)$/)
  const projectId = Number(ids[1])
  const canvasId = Number(ids[2])

  await waitFor(`!!document.querySelector('[data-testid="canvas-editor"]')`, '编辑器渲染')
  await waitFor(
    `document.querySelectorAll('[data-testid^="palette-"]').length >= 5`,
    '节点类型由后端下发并渲染'
  )
  check('节点库来自 /canvas-studio/node-types', true)
  await shot('m3-canvas-empty.png')

  /* ---------- 添加节点 + 连线 ---------- */
  await evaluate(`document.querySelector('[data-testid="palette-text"]').click(); true`)
  await waitFor(`document.querySelectorAll('.canvas-node').length === 1`, '文本节点出现')
  await shot('m3-canvas-empty-text.png')
  await evaluate(SET_INPUT('[data-testid="node-text-input"]', 0, '一只柴犬在雪夜里奔跑，电影感'))
  await waitFor(
    `document.querySelector('[data-testid="canvas-save-status"]').textContent.trim() === '已保存'`,
    '文本节点自动保存'
  )
  check('添加文本节点并自动保存', true)
  await shot('m3-canvas-text-node.png')

  await evaluate(`document.querySelector('[data-testid="palette-image_gen"]').click(); true`)
  await waitFor(`document.querySelectorAll('.canvas-node').length === 2`, '图片生成节点出现')

  // 从文本节点的 out 端口拖拽到图片节点的「提示词」in 端口
  await evaluate(`(() => {
    const src = document.querySelector('.canvas-node[data-testid="node-text"] [data-port="out"]')
    const dst = document.querySelector('.canvas-node[data-testid="node-image_gen"] [data-port="in"][data-handle="in_text"]')
    if (!src || !dst) return false
    const a = src.getBoundingClientRect()
    const b = dst.getBoundingClientRect()
    const sx = a.left + a.width / 2, sy = a.top + a.height / 2
    const ex = b.left + b.width / 2, ey = b.top + b.height / 2
    src.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: sx, clientY: sy, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: (sx + ex) / 2, clientY: (sy + ey) / 2, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    return true
  })()`)
  await waitFor(`document.querySelectorAll('[data-edge-id]').length === 1`, '拖拽端口生成连线')
  check('拖拽端口连线成功（文本 → 图片节点）', true)

  // 不填提示词，验证生成时使用上游文本
  await evaluate(`document.querySelector('[data-testid="node-image_gen"] [data-testid="node-generate"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="node-result"]')`, '画布内图片生成完成', 45000)
  check('画布内生成图片（提示词取上游文本节点）', true)
  await shot('m3-canvas-result.png')

  /* ---------- 手动保存 + 版本 ---------- */
  await waitFor(
    `document.querySelector('[data-testid="canvas-save-status"]').textContent.trim() === '已保存'`,
    '生成结果自动保存'
  )
  await evaluate(`document.querySelector('[data-testid="canvas-save"]').click(); true`)
  await sleep(1200)
  const saveState = await evaluate(`document.querySelector('[data-testid="canvas-save-status"]').textContent.trim()`)
  check('手动保存状态为「已保存」', saveState === '已保存', saveState)

  const canvas = await api(`/canvas-studio/projects/${projectId}/canvases/${canvasId}`, { token })
  check(
    '后端画布图已落库（2 节点 / 1 连线）',
    canvas.graph.nodes.length === 2 && canvas.graph.edges.length === 1,
    `${canvas.graph.nodes.length} 节点 / ${canvas.graph.edges.length} 连线 · v${canvas.version}`
  )
  check(
    '生成结果写回节点（asset 可追溯）',
    canvas.graph.nodes.some((n) => n.type === 'image_gen' && n.data.result_url && n.data.asset_id),
    'result_url + asset_id'
  )

  const versions = await api(`/canvas-studio/projects/${projectId}/canvases/${canvasId}/versions`, { token })
  check('手动保存生成版本快照', versions.length >= 1, versions.map((v) => 'v' + v.version).join(' / '))

  // 历史资产侧栏
  await evaluate(`document.querySelector('[data-testid="tab-history"]').click(); true`)
  await waitFor(
    `document.querySelectorAll('[data-testid="canvas-history-item"]').length >= 1`,
    '历史资产出现画布生成记录'
  )
  check('历史资产按画布聚合生成记录', true)

  await evaluate(`document.querySelector('[data-testid="canvas-versions"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="canvas-versions-panel"]')`, '版本面板出现')
  await waitFor(
    `document.querySelectorAll('[data-testid^="canvas-restore-"]').length >= 1`,
    '版本快照列表加载'
  )
  const restoreBtns = await evaluate(
    `document.querySelectorAll('[data-testid^="canvas-restore-"]').length`
  )
  check('版本面板列出版本快照', restoreBtns >= 1, restoreBtns + ' 个版本')
  await evaluate(`document.querySelector('[data-testid="canvas-versions-panel"] .panel-foot .btn').click(); true`)

  /* ---------- 刷新还原 ---------- */
  await goto(`/my-canvas/${projectId}/canvas/${canvasId}`)
  await waitFor(`!!document.querySelector('[data-testid="canvas-editor"]')`, '刷新后编辑器加载')
  await waitFor(`document.querySelectorAll('.canvas-node').length === 2`, '刷新后节点还原')
  const textVal = await evaluate(`document.querySelector('[data-testid="node-text-input"]').value`)
  check('刷新后文本节点内容还原', String(textVal).includes('柴犬'), String(textVal).slice(0, 30))
  await waitFor(`!!document.querySelector('[data-testid="node-result"]')`, '刷新后生成结果还原')
  check('刷新后生成结果从画布 JSON 还原', true)

  // 图片节点的输出端口也能拖到空白并弹出选择器
  await evaluate(`(() => {
    const src = document.querySelector('.canvas-node[data-testid="node-image_gen"] [data-port="out"]')
    if (!src) return false
    const wrap = document.querySelector('.canvas-wrap')
    const r = wrap.getBoundingClientRect()
    const a = src.getBoundingClientRect()
    const sx = a.left + a.width / 2, sy = a.top + a.height / 2
    const ex = r.left + 420, ey = r.top + 700
    src.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: sx, clientY: sy, pointerId: 1, pointerType: 'mouse', button: 0 }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: (sx + ex) / 2, clientY: (sy + ey) / 2, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse', button: 0 }))
    return true
  })()`)
  await waitFor(`!!document.querySelector('[data-testid="node-picker"]')`, '图片端口拖线到空白弹出选择器', 15000)
  check('图片节点输出端口支持拖线到空白', true)
  await evaluate(`window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); true`)
  await sleep(300)

  /* ---------- 图像处理工具集 ---------- */
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-image_gen"] [data-testid="node-image-process"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="image-process-modal"]')`, '图像处理弹窗出现')
  await evaluate(`document.querySelector('[data-testid="image-op-upscale"]').click(); true`)
  await evaluate(`document.querySelector('[data-testid="image-process-run"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="image-result-item"]').length >= 1`, '图像处理结果返回', 30000)
  check('图像处理返回结果', true)
  await evaluate(`document.querySelector('[data-testid^="image-result-apply-"]').click(); true`)
  await waitFor(`!document.querySelector('[data-testid="image-process-modal"]')`, '图像处理结果应用')
  await waitFor(`document.querySelector('[data-testid="canvas-save-status"]').textContent.trim() === '已保存'`, '处理结果保存')
  const afterProcess = await api(`/canvas-studio/projects/${projectId}/canvases/${canvasId}`, { token })
  check(
    '处理结果写回图片节点（derived 素材）',
    afterProcess.graph.nodes.some((n) => n.type === 'image_gen' && String(n.data.result_url || '').includes('/derived/')),
    'result_url 指向 /static/uploads/derived/'
  )
  await shot('m3-image-process.png')

  /* ---------- 视频生成 + 增强 ---------- */
  await evaluate(`document.querySelector('[data-testid="palette-video_gen"]').click(); true`)
  await waitFor(`document.querySelectorAll('.canvas-node').length === 3`, '视频节点出现')

  // 图片节点输出 → 视频节点的“参考图”输入：视频节点 composer 应读到这张输入图
  await evaluate(`(() => {
    const src = document.querySelector('.canvas-node[data-testid="node-image_gen"] [data-port="out"]')
    const dst = document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-port="in"][data-handle="in_ref"]')
    if (!src || !dst) return false
    const a = src.getBoundingClientRect()
    const b = dst.getBoundingClientRect()
    const sx = a.left + a.width / 2, sy = a.top + a.height / 2
    const ex = b.left + b.width / 2, ey = b.top + b.height / 2
    src.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: sx, clientY: sy, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: (sx + ex) / 2, clientY: (sy + ey) / 2, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    return true
  })()`)
  await waitFor(`document.querySelectorAll('[data-edge-id]').length >= 2`, '图片接入视频参考图')
  await waitFor(`!!document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="composer-refs"]')`, '视频节点读取输入图片')
  check('视频节点读取输入图片', true)

  await evaluate(SET_INPUT('.canvas-node[data-testid="node-video_gen"] [data-testid="node-prompt"]', 0, '雪夜里奔跑的柴犬，慢镜头'))
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="composer-mention"]').click(); true`)
  await waitFor(`!!document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="mention-item"]')`, '打开 @ 素材选择器')
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="mention-item"]').click(); true`)
  await sleep(300)
  const mentionPrompt = await evaluate(`document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="node-prompt"]').value`)
  check('@ 引用导入素材写入提示词', String(mentionPrompt).includes('@图片节点'), String(mentionPrompt))
  await shot('m3-mention.png')
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="node-generate"]').click(); true`)
  await waitFor(
    `!!document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="node-result"]')`,
    '视频生成完成',
    45000
  )
  check('画布内视频生成', true)
  await waitFor(`!!document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="node-video-enhance"]')`, '视频增强按钮出现')
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="node-video-enhance"]').click(); true`)
  await waitFor(
    `String((document.querySelector('.canvas-node[data-testid="node-video_gen"] [data-testid="node-result"]') || {}).getAttribute?.('src') || '').includes('/derived/')`,
    '视频增强结果写回节点',
    60000
  )
  check('视频增强返回 derived 视频', true)
  await shot('m3-video-enhance.png')

  /* ---------- AI 文本 / 语音节点 ---------- */
  await evaluate(`document.querySelector('[data-testid="palette-llm"]').click(); true`)
  await waitFor(`document.querySelectorAll('.canvas-node').length === 4`, 'AI 文本节点出现')
  await evaluate(SET_INPUT('.canvas-node[data-testid="node-llm"] [data-testid="node-prompt"]', 0, '写一个雪夜天台的三镜头分镜'))
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-llm"] [data-testid="node-generate"]').click(); true`)
  await waitFor(
    `!!document.querySelector('.canvas-node[data-testid="node-llm"] [data-testid="node-text-result"]')`,
    'AI 文本结果返回',
    45000
  )
  const llmText = await evaluate(`document.querySelector('.canvas-node[data-testid="node-llm"] [data-testid="node-text-result"]').textContent`)
  check('AI 文本节点返回文本', String(llmText).includes('mock LLM'), String(llmText).slice(0, 18))

  await evaluate(`document.querySelector('[data-testid="palette-voice_gen"]').click(); true`)
  await waitFor(`document.querySelectorAll('.canvas-node').length === 5`, '语音节点出现')
  await evaluate(SET_INPUT('.canvas-node[data-testid="node-voice_gen"] [data-testid="node-prompt"]', 0, '你好，这里是画布语音验收'))
  await evaluate(`document.querySelector('.canvas-node[data-testid="node-voice_gen"] [data-testid="node-generate"]').click(); true`)
  await waitFor(
    `!!document.querySelector('.canvas-node[data-testid="node-voice_gen"] [data-testid="node-audio-result"]')`,
    '语音生成完成',
    45000
  )
  check('语音节点生成音频', true)
  await shot('m3-tools.png')

  /* ---------- LibTV 式交互：双击加节点 / 右键菜单 / 拖线到空白 ---------- */
  const countBefore = await evaluate(`document.querySelectorAll('.canvas-node').length`)
  await evaluate(`(() => {
    const wrap = document.querySelector('.canvas-wrap')
    const r = wrap.getBoundingClientRect()
    wrap.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, clientX: r.left + 300, clientY: r.top + 520 }))
    return true
  })()`)
  await waitFor(`!!document.querySelector('[data-testid="node-picker"]')`, '双击画布弹出节点选择器')
  const pickerOptions = await evaluate(
    `document.querySelectorAll('[data-testid^="node-picker-"]').length`
  )
  check('双击空白打开节点选择器', pickerOptions >= 5, pickerOptions + ' 个节点类型')
  await evaluate(`document.querySelector('[data-testid="node-picker-text"]').click(); true`)
  await waitFor(
    `document.querySelectorAll('.canvas-node').length === ${countBefore + 1}`,
    '选择后添加节点'
  )
  check('节点选择器可直接添加节点', true)

  await evaluate(`(() => {
    const wrap = document.querySelector('.canvas-wrap')
    const r = wrap.getBoundingClientRect()
    wrap.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: r.left + 420, clientY: r.top + 560 }))
    return true
  })()`)
  await waitFor(`!!document.querySelector('[data-testid="canvas-context-menu"]')`, '右键菜单出现')
  check(
    '右键空白出现画布菜单',
    await evaluate(`document.querySelector('[data-testid="ctx-add-node"]') !== null`)
  )
  await evaluate(`window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); true`)
  await sleep(300)

  // 从图片节点的 out 端口拉到空白：应弹出「选节点并自动连线」
  await evaluate(`(() => {
    const src = document.querySelector('.canvas-node[data-testid="node-text"] [data-port="out"]')
    if (!src) return false
    const wrap = document.querySelector('.canvas-wrap')
    const r = wrap.getBoundingClientRect()
    const a = src.getBoundingClientRect()
    const sx = a.left + a.width / 2, sy = a.top + a.height / 2
    const ex = r.left + 320, ey = r.top + 720
    src.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: sx, clientY: sy, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: (sx + ex) / 2, clientY: (sy + ey) / 2, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: ex, clientY: ey, pointerId: 1, pointerType: 'mouse' }))
    return true
  })()`)
  await waitFor(`!!document.querySelector('[data-testid="node-picker"]')`, '拖线到空白弹出节点选择器')
  check(
    '拖线到空白：按端口类型过滤可新建节点',
    (await evaluate(`document.querySelector('[data-testid="node-picker-video_gen"]') !== null`)) &&
      (await evaluate(`document.body.innerText.includes('自动连线')`)),
    '包含 video_gen / 自动连线提示'
  )
  await evaluate(`window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); true`)
  await sleep(300)

  // 拖文件进画布 → 自动上传并落成素材节点
  const dropBefore = await evaluate(`document.querySelectorAll('.canvas-node').length`)
  await evaluate(`(() => {
    const b64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
    const file = new File([bytes], 'drop.png', { type: 'image/png' })
    const dt = new DataTransfer()
    dt.items.add(file)
    const wrap = document.querySelector('.canvas-wrap')
    const r = wrap.getBoundingClientRect()
    wrap.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, clientX: r.left + 620, clientY: r.top + 660, dataTransfer: dt }))
    return true
  })()`)
  await waitFor(
    `document.querySelectorAll('.canvas-node').length === ${dropBefore + 1}`,
    '拖入图片自动建节点',
    15000
  )
  check('拖入图片自动上传并落成节点', true)

  /* ---------- 小地图 / 整理 / 快捷键 ---------- */
  await waitFor(`!!document.querySelector('[data-testid="canvas-minimap"]')`, '小地图出现')
  check('画布小地图渲染', true)
  const beforeX = await evaluate(`document.querySelector('.canvas-node').style.left`)
  await evaluate(`document.querySelector('[data-testid="canvas-auto-layout"]').click(); true`)
  await sleep(900)
  const afterX = await evaluate(`document.querySelector('.canvas-node').style.left`)
  check('整理画布改变节点布局', beforeX !== afterX, beforeX + ' → ' + afterX)
  await evaluate(`document.querySelector('[data-testid="canvas-shortcuts"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="canvas-shortcuts-panel"]')`, '快捷键面板')
  check(
    '快捷键面板打开',
    await evaluate(`document.querySelector('[data-testid="canvas-shortcuts-panel"]').innerText.includes('Ctrl')`)
  )
  await evaluate(`document.querySelector('[data-testid="canvas-shortcuts-panel"] .panel-foot .btn').click(); true`)

  /* ---------- 资产库：归档 / 标签 / 批量入库 ---------- */
  await evaluate(`document.querySelector('[data-testid="tab-mine"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="canvas-asset-item"]').length >= 1`, '我的资产列表')
  await evaluate(`document.querySelector('[data-testid="canvas-asset-archive"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="asset-archive-modal"]')`, '归档弹窗')
  await evaluate(SET_INPUT('[data-testid="archive-new-folder-name"]', 0, 'E2E素材'))
  await evaluate(`document.querySelector('[data-testid="archive-create-folder"]').click(); true`)
  await sleep(600)
  await evaluate(SET_INPUT('[data-testid="archive-tags"]', 0, '验收, 雪夜'))
  await evaluate(`document.querySelector('[data-testid="archive-save"]').click(); true`)
  await waitFor(`!document.querySelector('[data-testid="asset-archive-modal"]')`, '归档保存')
  await waitFor(`document.querySelectorAll('.tag-pill').length >= 1`, '素材显示标签')
  check('素材归档并打标签', true)

  await evaluate(SET_SELECT('[data-testid="asset-tag-filter"]', 0, '验收'))
  await sleep(800)
  const tagged = await evaluate(`document.querySelectorAll('[data-testid="canvas-asset-item"]').length`)
  check('按标签筛选资产', tagged >= 1, tagged + ' 个')

  const foldersApi = await api('/canvas-studio/folders', { token })
  const tagsApi = await api('/canvas-studio/tags', { token })
  check(
    '资产库文件夹 / 标签已落库',
    foldersApi.some((f) => f.name === 'E2E素材') && tagsApi.some((t) => t.name === '验收'),
    foldersApi.map((f) => f.name).join(' / ')
  )

  await evaluate(SET_SELECT('[data-testid="asset-tag-filter"]', 0, ''))
  await sleep(600)
  await evaluate(`document.querySelectorAll('.asset-check')[0].click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="asset-batch-archive"]')`, '批量入库按钮')
  await evaluate(`document.querySelector('[data-testid="asset-batch-archive"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="asset-archive-modal"]')`, '批量归档弹窗')
  await evaluate(SET_SELECT('[data-testid="archive-folder"]', 0, String(foldersApi[0].id)))
  await evaluate(`document.querySelector('[data-testid="archive-save"]').click(); true`)
  await waitFor(`!document.querySelector('[data-testid="asset-archive-modal"]')`, '批量归档保存')
  check('批量入库（选中素材归档到文件夹）', true)
  await shot('m3-assets.png')

  /* ---------- 列表搜索 + 删除 ---------- */
  await goto('/my-canvas')
  await waitFor(`document.querySelectorAll('[data-testid="canvas-card"]').length >= 1`, '项目卡片渲染')
  await evaluate(SET_INPUT('[data-testid="canvas-search"]', 0, name))
  await sleep(1200)
  const cards = await evaluate(
    `Array.from(document.querySelectorAll('[data-testid="canvas-card"]')).map((e) => e.textContent)`
  )
  check('按项目名搜索命中', cards.some((t) => t.includes(name)), cards.length + ' 张卡片')

  await evaluate(`document.querySelector('[data-testid="canvas-card"] [data-testid="canvas-delete"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="canvas-delete-confirm"]')`, '删除确认弹窗')
  await evaluate(`document.querySelector('[data-testid="canvas-delete-confirm"]').click(); true`)
  await sleep(1000)
  const left = await evaluate(`document.body.innerText.includes(${JSON.stringify(name)})`)
  check('删除项目后列表不再显示', !left)
  await shot('m3-canvas-list.png')
}
