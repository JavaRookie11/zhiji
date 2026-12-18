// M1 验收：我的图片 / 我的视频（由 scripts/e2e-m1.mjs 调用，不单独运行）。
// 依赖：后端在 E2E_API、dev server 在 E2E_BASE；参考图由 E2E_REF_OK / E2E_REF_BAD 指定。
import { writeFileSync, existsSync, mkdirSync } from 'node:fs'
import { readFile } from 'node:fs/promises'

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function runMedia(ctx) {
  const { cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API } = ctx
  const REF_OK = process.env.E2E_REF_OK || 'E:/tools/tmp-verify/e2e-ref-640.png'
  const REF_BAD = process.env.E2E_REF_BAD || 'E:/tools/tmp-verify/e2e-ref-1x1.png'

  log('---- 我的图片 / 我的视频 ----')

  /* ---------- 数据准备：注册 + 充值（走 API，不经过页面） ---------- */
  const phone = '138' + String(Date.now()).slice(-8)
  const password = 'pass123456'
  let reg = null
  try {
    reg = await api('/auth/register', {
      method: 'POST',
      body: { phone, password, display_name: 'M1 验收用户', doc_consents: [] }
    })
  } catch (e) {
    // 协议必填时按当前生效文档重试
    const docs = await api('/site-documents/current')
    const types = (Array.isArray(docs) ? docs : docs.items || []).map((d) => d.doc_type).filter(Boolean)
    reg = await api('/auth/register', {
      method: 'POST',
      body: { phone, password, display_name: 'M1 验收用户', doc_consents: types }
    })
  }
  const token = reg.access_token
  check('API 注册用户', !!token, 'phone=' + phone)

  const order = await api('/orders/credit-pack', { method: 'POST', token, body: { points: 3000 } })
  await api('/pay/mock/' + order.order_no + '/paid', { method: 'POST', token })
  const bal = await api('/credits/balance', { token })
  check('API 充值到账', bal.available_points > 0, '可用积分 ' + bal.available_points)

  // 上传接口回传宽高与格式（后端文件头解析）
  const fd = new FormData()
  fd.append('file', new Blob([await readFile(REF_OK)], { type: 'image/png' }), 'e2e-ref-640.png')
  const upRes = await fetch(API + '/image-studio/upload/image', {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + token },
    body: fd
  })
  const upJson = await upRes.json()
  check(
    '上传接口回传宽高与格式',
    upJson?.data?.width === 640 && upJson?.data?.height === 640 && upJson?.data?.format === 'png',
    JSON.stringify({ w: upJson?.data?.width, h: upJson?.data?.height, f: upJson?.data?.format })
  )

  /* ---------- 注入登录态 ---------- */
  await goto('/login')
  await evaluate(
    '(() => { localStorage.setItem("m0_access_token", ' + JSON.stringify(token) + '); localStorage.setItem("m0_refresh_token", ' + JSON.stringify(reg.refresh_token || '') + '); localStorage.setItem("m0_user", ' + JSON.stringify(JSON.stringify(reg.user)) + '); return true })()'
  )

  /* ============================== 我的图片 ============================== */
  await goto('/my-images')
  await waitFor('location.pathname === "/my-images" && document.querySelectorAll(".card select option").length > 0', '图片页模型下拉')
  const imgModels = await evaluate('Array.from(document.querySelectorAll(".card select")[0].options).map(o => o.textContent.trim())')
  check('图片页模型来自 /image-studio/models', imgModels.length > 0, imgModels.join(' | '))

  await waitFor('document.querySelector(".estimate-num").textContent.trim() !== "—" && document.querySelector(".estimate-num").textContent.trim() !== "…"', '预估积分')
  const est1 = await evaluate('document.querySelector(".estimate-num").textContent.trim()')
  check('图片预估积分实时计算', Number(est1) > 0, est1 + ' 积分')

  const promptText = 'M1验收·黄昏海边少女回头 ' + Date.now()
  await evaluate(SET_INPUT('.textarea', 0, promptText))
  await clickText('开始生成')
  await waitFor('!!document.querySelector(".rec-card img.rec-visual")', '出图并进入记录', 120000)
  await sleep(1200)
  const imgOk = await evaluate('(() => { const im = document.querySelector(".rec-card img.rec-visual"); return im ? im.naturalWidth > 0 : false })()')
  check('生图成功且素材可加载（assetBase 拼接正确）', imgOk, await evaluate('document.querySelector(".rec-card img.rec-visual").getAttribute("src")'))
  check('记录卡片显示状态与积分', (await evaluate('document.querySelector(".rec-card .rec-status").textContent.trim()')) === '已完成', await evaluate('document.querySelector(".rec-card .rec-points").textContent.trim()'))
  await shot('my-images.png')

  // 搜索
  await evaluate(SET_INPUT('input.search', 0, 'M1验收·黄昏海边'))
  await sleep(1500)
  const searched = await evaluate('Array.from(document.querySelectorAll(".rec-card .rec-prompt")).map(e => e.textContent)')
  check('按提示词搜索命中', searched.length === 1 && searched[0].includes('M1验收·黄昏海边'), searched.join(' / ').slice(0, 60))
  await evaluate(SET_INPUT('input.search', 0, '不存在的关键词xyz'))
  await sleep(1500)
  check('搜索无结果时显示空态', (await evaluate('!!document.querySelector(".empty")')), await evaluate('document.querySelector(".empty") ? document.querySelector(".empty").textContent.trim() : ""'))
  await evaluate(SET_INPUT('input.search', 0, ''))
  await sleep(1200)

  // 下载（接口层核对 + 页面点击不报错）
  const records = await api('/image-studio/records?limit=5', { token })
  const first = records.items[0]
  const dl = await api('/images/' + first.assets[0].id + '/download', { token })
  check('GET /images/{id}/download 返回可用地址', !!dl.url && /^https?:\/\//.test(BASE) === true, dl.url + ' / filename=' + dl.filename)
  await clickText('下载', 'document.querySelector(".rec-card")')
  await sleep(2500)
  check('点击下载不产生错误提示', !(await evaluate('!!document.querySelector(".alert-error")')))

  // 以此图再生成（回填）
  await clickText('以此图再生成', 'document.querySelector(".rec-card")')
  await sleep(1500)
  check('「以此图再生成」回填提示词与参考图', (await evaluate('document.querySelector(".textarea").value')).includes('M1验收·黄昏海边'), '参考图 ' + (await evaluate('document.querySelectorAll(".up-item").length')) + ' 张')

  // 删除
  const before = await evaluate('document.querySelectorAll(".rec-card").length')
  await clickText('删除', 'document.querySelector(".rec-card")')
  await waitFor('document.querySelectorAll(".rec-card").length < ' + before, '记录从列表消失')
  await sleep(800)
  const after = await api('/image-studio/records?limit=5', { token })
  check('删除记录为软删除（列表与接口都不再返回）', !after.items.some((i) => i.task_no === first.task_no), '剩余 ' + after.items.length + ' 条')

  /* ============================== 我的视频 ============================== */
  await goto('/my-videos')
  await waitFor('location.pathname === "/my-videos" && document.querySelectorAll(".card select option").length > 0', '视频页模型下拉')
  const vidModels = await evaluate('Array.from(document.querySelectorAll(".card select")[0].options).map(o => o.textContent.trim())')
  check('视频页模型来自 /video-studio/models', vidModels.length > 0, vidModels.join(' | '))
  await waitFor('document.querySelector(".estimate-num").textContent.trim() !== "—" && document.querySelector(".estimate-num").textContent.trim() !== "…"', '视频预估')
  check('视频预估积分实时计算', Number(await evaluate('document.querySelector(".estimate-num").textContent.trim()')) > 0, (await evaluate('document.querySelector(".estimate-num").textContent.trim()')) + ' 积分')

  // 上传不合规参考图（1x1）→ 应标红并禁用提交
  await setFileInput(cdp, REF_BAD)
  await waitFor('!!document.querySelector(".up-item.bad")', '不合规素材标红', 20000)
  const badText = await evaluate('document.querySelector(".up-item.bad .up-bad") ? document.querySelector(".up-item.bad .up-bad").textContent.trim() : ""')
  const submitDisabled = await evaluate('(() => { const b = Array.from(document.querySelectorAll("button")).find(x => x.textContent.trim() === "开始生成"); return b ? b.disabled : null })()')
  check('不合规参考图被 Seedance 校验拦截并禁用提交', badText.length > 0 && submitDisabled === true, badText.slice(0, 60))
  await shot('my-videos-compliance-bad.png')
  await clickText('移除', 'document.querySelector(".up-item")')
  await sleep(600)

  // 上传合规参考图（640x640）→ 应通过
  await setFileInput(cdp, REF_OK)
  await waitFor('!!document.querySelector(".up-item .up-ok")', '合规素材通过', 20000)
  check('合规参考图通过校验', true, await evaluate('document.querySelector(".up-item .up-ok").textContent.trim()'))
  const estAfterRef = await evaluate('document.querySelector(".estimate-num").textContent.trim()')
  check('参考图数量计入预估', Number(estAfterRef) > 0, estAfterRef + ' 积分')

  // 文生视频
  const vPrompt = 'M1验收·雨夜街头霓虹倒影 ' + Date.now()
  await evaluate(SET_INPUT('.textarea', 0, vPrompt))
  await clickText('开始生成')
  await waitFor('!!document.querySelector(".rec-card")', '视频任务完成并进入记录', 180000)
  await sleep(1500)
  const vStatus = await evaluate('document.querySelector(".rec-card .rec-status").textContent.trim()')
  check('视频生成成功并进入记录', vStatus === '已完成', vStatus + ' / ' + (await evaluate('document.querySelector(".rec-card .rec-points").textContent.trim()')))
  const hasVideo = await evaluate('!!document.querySelector(".rec-card video.rec-visual")')
  check('视频记录渲染 <video> 播放器', hasVideo, await evaluate('document.querySelector(".rec-card .rec-visual") ? document.querySelector(".rec-card .rec-visual").getAttribute("src") : ""'))
  await shot('my-videos.png')

  // 生成参数里真的带上了参考素材
  const vrec = await api('/video-studio/records?limit=3', { token })
  const newest = vrec.items[0]
  const refAssets = (newest.params || {}).reference_assets || []
  check(
    '生成参数带上了参考素材（reference_assets）',
    refAssets.length === 1 && String(refAssets[0].url).startsWith('/static/'),
    JSON.stringify(refAssets).slice(0, 120)
  )

  // 余额已结算
  const bal2 = await api('/credits/balance', { token })
  check('生成后积分已结算（余额减少、冻结为 0）', bal2.available_points < bal.available_points && bal2.frozen_points === 0, '可用 ' + bal.available_points + ' → ' + bal2.available_points + '，冻结 ' + bal2.frozen_points)
}

async function setFileInput(cdp, filePath) {
  if (!existsSync(filePath)) throw new Error('参考图不存在：' + filePath)
  const { root } = await cdp.send('DOM.getDocument', { depth: -1 })
  const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type=file]' })
  if (!nodeId) throw new Error('页面里没有文件上传控件')
  await cdp.send('DOM.setFileInputFiles', { files: [filePath], nodeId })
}
