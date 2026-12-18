// M5 我的转绘验收：项目 → 上传剧集 → 提取资产 → 资产替换 → 反推分镜 → 生成重绘 → 首页统计。
// 由 scripts/e2e-m1.mjs 调用，不单独运行。
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function runM5(ctx) {
  const { evaluate, waitFor, goto, shot, api, check, log, SET_INPUT } = ctx

  log('---- 我的转绘 ----')

  const stamp = String(Date.now()).slice(-8)
  const reg = await api('/auth/register', {
    method: 'POST',
    body: { phone: '135' + stamp, password: 'pass123456', display_name: 'M5 验收用户', doc_consents: [] }
  })
  const token = reg.access_token
  const order = await api('/orders/credit-pack', { method: 'POST', token, body: { points: 3000 } })
  await api('/pay/mock/' + order.order_no + '/paid', { method: 'POST', token })

  await goto('/login')
  await evaluate(
    `(() => { localStorage.setItem("m0_access_token", ${JSON.stringify(token)}); localStorage.setItem("m0_refresh_token", ${JSON.stringify(reg.refresh_token || '')}); localStorage.setItem("m0_user", ${JSON.stringify(JSON.stringify(reg.user))}); return true })()`
  )

  /* ---------- 转绘首页 ---------- */
  await goto('/my-redraw')
  await waitFor(`!!document.querySelector('[data-testid="redraw-start"]')`, '转绘首页渲染')
  check('转绘首页 Hero / 统计条渲染', await evaluate(`!!document.querySelector('[data-testid="redraw-stats"]')`))
  await shot('m5-home.png')

  /* ---------- 新建项目 ---------- */
  await evaluate(`document.querySelector('[data-testid="redraw-new"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="redraw-name"]')`, '新建项目弹窗')
  await evaluate(SET_INPUT('[data-testid="redraw-name"]', 0, 'M5验收转绘' + stamp))
  await evaluate(`document.querySelector('[data-testid="redraw-create"]').click(); true`)
  await waitFor(`new RegExp('^/my-redraw/[0-9]+$').test(location.pathname)`, '进入转绘项目台', 30000)
  const projectId = Number((await evaluate('location.pathname')).split('/').pop())
  await waitFor(`!!document.querySelector('[data-testid="redraw-workbench"]')`, '项目台渲染')
  check('创建项目后进入项目台', true, 'project=' + projectId)
  await waitFor(`!!document.querySelector('[data-testid="episode-video"]')`, '上传控件渲染', 30000)

  /* ---------- 上传剧集 ---------- */
  await evaluate(`(async () => {
    const res = await fetch('http://127.0.0.1:8000/static/mock/video-1.mp4')
    const blob = await res.blob()
    const file = new File([blob], 'ep-m5.mp4', { type: 'video/mp4' })
    const dt = new DataTransfer()
    dt.items.add(file)
    const input = document.querySelector('[data-testid="episode-video"]')
    input.files = dt.files
    input.dispatchEvent(new Event('change', { bubbles: true }))
    return true
  })()`)
  await waitFor(`document.body.innerText.includes('ep-m5.mp4')`, '原片上传完成', 30000)
  await evaluate(`document.querySelector('[data-testid="episode-create"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="redraw-episode"]').length === 1`, '剧集创建', 30000)
  check('上传原片并创建剧集', true)
  await shot('m5-episode.png')

  /* ---------- 提取资产 ---------- */
  await evaluate(`document.querySelector('[data-testid="episode-extract"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="redraw-asset"]').length >= 1`, '提取出角色资产', 30000)
  check(
    '提取资产（角色 / 道具 / 场景）',
    true,
    (await evaluate(`document.querySelectorAll('[data-testid="redraw-asset"]').length`)) + ' 个角色资产'
  )

  /* ---------- 资产替换 ---------- */
  await evaluate(`document.querySelector('[data-testid="asset-replace"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="replace-prompt"]')`, '替换弹窗')
  await evaluate(SET_INPUT('[data-testid="replace-prompt"]', 0, '银发、白色风衣、冷峻气质'))
  await evaluate(`document.querySelector('[data-testid="replace-submit"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="replacement-img"]')`, '替换图回显', 30000)
  check('资产替换并回显替换图', true)
  await shot('m5-assets.png')

  /* ---------- 反推分镜 + 生成 ---------- */
  await evaluate(`document.querySelector('[data-testid="redraw-tab-storyboard"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="storyboard-infer"]')`, '分镜页')
  await evaluate(`document.querySelector('[data-testid="storyboard-infer"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="segment-card"]').length >= 1`, '反推出分镜', 30000)
  const segmentCount = await evaluate(`document.querySelectorAll('[data-testid="segment-card"]').length`)
  check('按原片时长反推分镜', segmentCount >= 1, segmentCount + ' 个分镜')
  const promptText = await evaluate(
    `(document.querySelector('[data-testid="segment-prompt"]') || {}).value || ''`
  )
  check('分镜自动生成提示词', String(promptText).length > 10, String(promptText).slice(0, 24))

  await evaluate(`document.querySelector('[data-testid="segment-generate"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="segment-video"]')`, '分镜重绘视频回显', 90000)
  const videoSrc = await evaluate(
    `(document.querySelector('[data-testid="segment-video"]') || {}).getAttribute?.('src') || ''`
  )
  check('生成重绘视频', String(videoSrc).includes('/static/'), String(videoSrc).slice(-36))
  await shot('m5-storyboard.png')

  /* ---------- 后端统计 ---------- */
  const stats = await api('/redraw-studio/stats', { token })
  check(
    '后端统计：项目 / 剧集 / 分镜 / 已完成',
    stats.projects >= 1 && stats.episodes >= 1 && stats.segments >= 1 && stats.done >= 1,
    JSON.stringify(stats)
  )

  const detail = await api(`/redraw-studio/projects/${projectId}`, { token })
  check(
    '项目状态推进到制作中/已完成',
    ['producing', 'done'].includes(detail.project?.status || detail.status),
    detail.project?.status || detail.status
  )

  /* ---------- 返回首页 ---------- */
  await goto('/my-redraw')
  await waitFor(`document.querySelectorAll('[data-testid="redraw-card"]').length >= 1`, '项目卡片渲染')
  const cards = await evaluate(
    `Array.from(document.querySelectorAll('[data-testid="redraw-card"]')).map((e) => e.textContent)`
  )
  check('首页出现新建项目', cards.some((t) => t.includes('M5验收转绘')), cards.length + ' 张卡片')

  await api(`/redraw-studio/projects/${projectId}`, { method: 'DELETE', token }).catch(() => null)
  await sleep(300)
}
