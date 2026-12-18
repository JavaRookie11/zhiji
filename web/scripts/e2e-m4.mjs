// M4 一键成片验收：新建项目 → 剧本解析 → 分镜确认 → 生成镜头 → 时间线 → 导出。
// 由 scripts/e2e-m1.mjs 调用，不单独运行。
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const SCRIPT = `第1集 雪夜
雪夜，城市天台。少女站在栏杆边。远处的霓虹在雾里散开。她握紧手里的旧表。

第2集 追踪
清晨，街道空无一人。脚步声从巷口传来。她回头看见一个影子。`

export async function runM4(ctx) {
  const { evaluate, waitFor, goto, shot, api, check, log, SET_INPUT } = ctx

  log('---- 一键成片 ----')

  const stamp = String(Date.now()).slice(-8)
  const reg = await api('/auth/register', {
    method: 'POST',
    body: { phone: '132' + stamp, password: 'pass123456', display_name: 'M4 验收用户', doc_consents: [] }
  })
  const token = reg.access_token
  const order = await api('/orders/credit-pack', { method: 'POST', token, body: { points: 3000 } })
  await api('/pay/mock/' + order.order_no + '/paid', { method: 'POST', token })

  await goto('/login')
  await evaluate(
    `(() => { localStorage.setItem("m0_access_token", ${JSON.stringify(token)}); localStorage.setItem("m0_refresh_token", ${JSON.stringify(reg.refresh_token || '')}); localStorage.setItem("m0_user", ${JSON.stringify(JSON.stringify(reg.user))}); return true })()`
  )

  /* ---------- 项目列表 + 新建 ---------- */
  await goto('/my-dramas')
  await waitFor(`!!document.querySelector('[data-testid="drama-new"]')`, '一键成片项目列表')
  check('一键成片项目列表加载', true)
  await evaluate(`document.querySelector('[data-testid="drama-new"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="drama-name"]')`, '新建项目弹窗')
  await evaluate(SET_INPUT('[data-testid="drama-name"]', 0, 'M4验收短剧' + stamp))
  await evaluate(SET_INPUT('[data-testid="drama-script"]', 0, SCRIPT))
  await evaluate(`document.querySelector('[data-testid="drama-create-submit"]').click(); true`)
  await waitFor(
    `new RegExp('^/drama/[0-9]+$').test(location.pathname)`,
    '创建后进入工作台',
    30000
  )
  const projectId = Number((await evaluate('location.pathname')).split('/').pop())
  check('创建项目后进入工作台', true, 'project=' + projectId)
  await waitFor(`!!document.querySelector('[data-testid="drama-workbench"]')`, '工作台渲染')
  await waitFor(`document.querySelectorAll('.step-card').length === 4`, '四步工作台卡片')
  check('工作台四步卡片渲染', true)
  await shot('m4-workbench.png')

  /* ---------- 剧本解析 ---------- */
  await evaluate(`document.querySelector('[data-testid="tab-script"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="episode-text"]')`, '剧本设定页')
  const epCount = await evaluate(`document.querySelectorAll('.ep-item').length`)
  check('剧本导入后分集渲染', epCount === 2, epCount + ' 集')
  await evaluate(`document.querySelector('[data-testid="script-parse-current"]').click(); true`)
  await waitFor(`document.querySelectorAll('.ep-item').length === 2`, '解析后剧集仍在')
  await sleep(1200)

  /* ---------- 分镜确认 ---------- */
  await evaluate(`document.querySelector('[data-testid="tab-storyboard"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="storyboard-shot"]').length >= 1`, '分镜镜头渲染')
  const shotCount = await evaluate(`document.querySelectorAll('[data-testid="storyboard-shot"]').length`)
  check('剧本解析出分镜镜头', shotCount >= 3, shotCount + ' 镜')
  await evaluate(`document.querySelector('[data-testid="storyboard-approve"]').click(); true`)
  await sleep(1200)
  check('分镜确认提交成功', true)

  /* ---------- 生成镜头 ---------- */
  await evaluate(`document.querySelector('[data-testid="tab-production"]').click(); true`)
  await waitFor(`document.querySelectorAll('[data-testid="production-shot"]').length >= 1`, '制作剪辑镜头列表')
  await evaluate(`document.querySelector('[data-testid="shot-generate"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="shot-video"]')`, '镜头视频生成完成', 60000)
  const videoSrc = await evaluate(
    `(document.querySelector('[data-testid="shot-video"]') || {}).getAttribute?.('src') || ''`
  )
  check('镜头生成并回显视频', String(videoSrc).includes('/static/'), String(videoSrc).slice(-36))
  await shot('m4-production.png')

  /* ---------- 时间线 + 导出 ---------- */
  await evaluate(`document.querySelector('[data-testid="tab-timeline"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="timeline-build"]')`, '时间线页')
  await evaluate(`document.querySelector('[data-testid="timeline-build"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="timeline-video"]')`, '时间线组装完成', 30000)
  check('时间线组装并生成预览', true)
  await evaluate(`document.querySelector('[data-testid="timeline-export"]').click(); true`)
  await waitFor(`!!document.querySelector('[data-testid="export-link"]')`, '导出成片完成', 90000)
  const exportHref = await evaluate(
    `(document.querySelector('[data-testid="export-link"]') || {}).getAttribute?.('href') || ''`
  )
  check('导出成片并生成下载链接', String(exportHref).includes('/static/'), String(exportHref).slice(-40))
  await shot('m4-timeline.png')

  const overview = await api(`/drama/projects/${projectId}/overview`, { token })
  check(
    '后端统计：2 集 / 有镜头 / 至少 1 镜完成 / 至少 1 次导出',
    overview.project.episode_count === 2 &&
      overview.project.shot_count >= 3 &&
      overview.project.done_shot_count >= 1 &&
      overview.project.export_count >= 1,
    JSON.stringify({
      episodes: overview.project.episode_count,
      shots: overview.project.shot_count,
      done: overview.project.done_shot_count,
      exports: overview.project.export_count
    })
  )

  /* ---------- 返回列表 ---------- */
  await goto('/my-dramas')
  await waitFor(`document.querySelectorAll('[data-testid="drama-card"]').length >= 1`, '项目卡片渲染')
  const cards = await evaluate(
    `Array.from(document.querySelectorAll('[data-testid="drama-card"]')).map((e) => e.textContent)`
  )
  check('列表出现新建项目', cards.some((t) => t.includes('M4验收短剧')), cards.length + ' 张卡片')

  // 清理验收项目，避免开发库堆积
  await api(`/drama/projects/${projectId}`, { method: 'DELETE', token }).catch(() => null)
  await sleep(300)
}
