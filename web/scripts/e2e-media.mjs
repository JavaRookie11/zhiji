// 「我的图片 / 我的视频」端到端闭环（CDP 驱动本机已安装的 Chrome/Edge，不装任何浏览器依赖）。
// 用法: node scripts/e2e-media.mjs [baseUrl]
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, rmSync, writeFileSync, mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const BASE = process.argv[2] || 'http://127.0.0.1:3000'
const PORT = 9334
const OUT_DIR = 'E:/project/web/.e2e'
const DL_DIR = OUT_DIR + '/downloads'
const CHROME_CANDIDATES = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'
]

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const log = (...a) => console.log('[e2e-media]', ...a)

// 参考图测试素材：512x512（合规） 与 1x1（边长不足，不合规）
const FIX_DIR = OUT_DIR + '/fixtures'
const REF_OK = FIX_DIR + '/ref-512.png'
const REF_BAD = FIX_DIR + '/ref-tiny.png'
const PNG_1x1 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='

async function prepareFixtures() {
  mkdirSync(FIX_DIR, { recursive: true })
  writeFileSync(REF_BAD, Buffer.from(PNG_1x1, 'base64'))
  const res = await fetch('http://127.0.0.1:8000/static/mock/image-1.png')
  writeFileSync(REF_OK, Buffer.from(await res.arrayBuffer()))
}

async function findBrowser() {
  for (const p of CHROME_CANDIDATES) if (existsSync(p)) return p
  throw new Error('未找到 Chrome / Edge 可执行文件')
}

class CDP {
  constructor(ws) {
    this.ws = ws
    this.seq = 0
    this.pending = new Map()
    this.handlers = new Map()
    ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data)
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id)
        this.pending.delete(msg.id)
        msg.error ? reject(new Error(msg.method + ' ' + JSON.stringify(msg.error))) : resolve(msg.result)
      } else if (msg.method) {
        const fn = this.handlers.get(msg.method)
        if (fn) fn(msg.params)
      }
    })
  }
  send(method, params = {}) {
    const id = ++this.seq
    this.ws.send(JSON.stringify({ id, method, params }))
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject })
      setTimeout(() => {
        if (this.pending.has(id)) {
          this.pending.delete(id)
          reject(new Error('CDP timeout: ' + method))
        }
      }, 30000)
    })
  }
  on(method, fn) { this.handlers.set(method, fn) }
}

async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl)
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true })
    ws.addEventListener('error', reject, { once: true })
  })
  return new CDP(ws)
}

async function main() {
  const exe = await findBrowser()
  const profile = mkdtempSync(join(tmpdir(), 'm0-media-cdp-'))
  mkdirSync(OUT_DIR, { recursive: true })
  rmSync(DL_DIR, { recursive: true, force: true })
  mkdirSync(DL_DIR, { recursive: true })
  log('browser:', exe)

  const proc = spawn(exe, [
    '--headless=new',
    '--remote-debugging-port=' + PORT,
    '--user-data-dir=' + profile,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-gpu',
    '--window-size=1600,1000',
    'about:blank'
  ], { stdio: 'ignore' })

  let wsUrl = null
  for (let i = 0; i < 60 && !wsUrl; i++) {
    await sleep(500)
    try {
      const r = await fetch('http://127.0.0.1:' + PORT + '/json/new?' + encodeURIComponent(BASE + '/register'), { method: 'PUT' })
      const t = await r.json()
      if (t.webSocketDebuggerUrl) wsUrl = t.webSocketDebuggerUrl
    } catch { /* 还没起来 */ }
  }
  if (!wsUrl) throw new Error('无法连接 Chrome 调试端口')

  const cdp = await connect(wsUrl)
  await cdp.send('Page.enable')
  await cdp.send('Runtime.enable')
  await cdp.send('Network.enable')
  const dlEvents = []
  const netResponses = []
  const netRequests = []
  cdp.on('Browser.downloadWillBegin', (p) => dlEvents.push({ method: 'Browser.downloadWillBegin', params: p }))
  cdp.on('Browser.downloadProgress', (p) => dlEvents.push({ method: 'Browser.downloadProgress', params: p }))
  cdp.on('Network.responseReceived', (p) => netResponses.push({ url: p.response.url, status: p.response.status }))
  cdp.on('Network.requestWillBeSent', (p) => netRequests.push(p.request.url))
  try {
    await cdp.send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: DL_DIR, eventsEnabled: true })
  } catch {
    try { await cdp.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: DL_DIR }) } catch { /* 忽略 */ }
  }

  const consoleErrors = []
  cdp.on('Runtime.exceptionThrown', (p) => {
    consoleErrors.push((p?.exceptionDetails?.exception?.description || p?.exceptionDetails?.text || 'exception') + '')
  })
  cdp.on('Runtime.consoleAPICalled', (p) => {
    if (p.type === 'error') consoleErrors.push((p.args || []).map((a) => a.value ?? a.description).join(' '))
  })

  async function evaluate(expression) {
    const r = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
    if (r.exceptionDetails) throw new Error('EVAL ERROR: ' + JSON.stringify(r.exceptionDetails).slice(0, 400))
    return r.result?.value
  }

  async function waitFor(expression, label, timeoutMs = 30000) {
    const start = Date.now()
    while (Date.now() - start < timeoutMs) {
      let v = null
      try { v = await evaluate(expression) } catch { v = null }
      if (v) return v
      await sleep(300)
    }
    throw new Error('TIMEOUT: ' + label)
  }

  const results = []
  const check = (name, ok, detail) => {
    results.push({ name, ok, detail })
    log((ok ? 'PASS  ' : 'FAIL  ') + name + (detail ? '  -> ' + detail : ''))
  }
  const shot = async (name) => {
    const s = await cdp.send('Page.captureScreenshot', { format: 'png' })
    writeFileSync(OUT_DIR + '/' + name, Buffer.from(s.data, 'base64'))
    log('截图 -> ' + OUT_DIR + '/' + name)
  }

  const CLICK_BY_TEXT = (txt, scope) =>
    '(() => { const root = ' + (scope ? scope : 'document') + '; const b = Array.from(root.querySelectorAll("button")).find(x => x.textContent.trim().includes(' + JSON.stringify(txt) + ')); if(!b) return false; b.click(); return true })()'

  const SET_INPUT = (idx, value) =>
    '(() => { const el = document.querySelectorAll(".field input")[' + idx + ']; if(!el) return false; const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,"value").set; s.call(el, ' + JSON.stringify(value) + '); el.dispatchEvent(new Event("input",{bubbles:true})); el.dispatchEvent(new Event("change",{bubbles:true})); return true })()'

  const SET_TEXTAREA = (value) =>
    '(() => { const t = document.querySelector(".ms-tool textarea"); if(!t) return false; const s = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,"value").set; s.call(t, ' + JSON.stringify(value) + '); t.dispatchEvent(new Event("input",{bubbles:true})); return true })()'

  const phone = '139' + String(Date.now()).slice(-8)
  const password = 'pass123456'
  const promptText = '黄昏海边，少女回头，发丝被海风吹起，电影感光影'
  await prepareFixtures()

  // 通过 CDP 给隐藏的 file input 塞文件，触发 Vue 的 change 处理
  async function uploadFile(filePath) {
    await cdp.send('DOM.enable')
    const doc = await cdp.send('DOM.getDocument', { depth: -1 })
    const q = await cdp.send('DOM.querySelector', {
      nodeId: doc.root.nodeId,
      selector: '.ms-tool input[type=file]'
    })
    if (!q.nodeId) throw new Error('未找到文件输入框')
    await cdp.send('DOM.setFileInputFiles', { nodeId: q.nodeId, files: [filePath] })
  }

  // ---------- 注册 ----------
  await waitFor('location.pathname === "/register" && !!document.querySelector(".field input")', '注册页加载')
  await waitFor('document.querySelectorAll("input[type=checkbox]").length >= 3', '协议列表加载')
  await evaluate(SET_INPUT(0, phone))
  await evaluate(SET_INPUT(1, password))
  await evaluate(SET_INPUT(2, '素材演示用户'))
  await evaluate('(() => { const cbs = document.querySelectorAll("input[type=checkbox]"); cbs.forEach(cb => { if(!cb.checked) cb.click(); }); return cbs.length })()')
  await sleep(300)
  await evaluate(CLICK_BY_TEXT('注册并登录'))
  await waitFor('location.pathname === "/"', '注册后跳转首页')
  check('注册 → 登录态进入 /', true, 'phone=' + phone)
  check('token 写入 localStorage', !!(await evaluate('localStorage.getItem("m0_access_token")')))

  // ---------- 充值 ----------
  await waitFor('document.querySelectorAll(".pack").length > 0', '积分包加载')
  await evaluate('document.querySelectorAll(".pack")[0].click()')
  // .qrcode 元素常驻，必须等它真的填上 weixin 链接，否则订单还没建好就点支付
  await waitFor('document.querySelector(".qrcode") && document.querySelector(".qrcode").textContent.includes("weixin")', '二维码生成')
  await evaluate(CLICK_BY_TEXT('模拟支付成功'))
  await waitFor('Number(document.querySelector(".balance-num").textContent) > 0', '支付后余额到账')
  const bal = await evaluate('Number(document.querySelector(".balance-num").textContent)')
  check('模拟支付 → 积分到账', bal > 0, '可用积分 ' + bal)

  // ---------- 顶部导航 ----------
  const navLabels = await evaluate('Array.from(document.querySelectorAll(".topnav-link")).map(a => a.textContent.trim())')
  check('顶栏含「我的图片」「我的视频」', navLabels.indexOf('我的图片') >= 0 && navLabels.indexOf('我的视频') >= 0, navLabels.join(' | '))

  // ---------- 我的图片 ----------
  await evaluate('(() => { const a = Array.from(document.querySelectorAll(".topnav-link")).find(x => x.textContent.trim() === "我的图片"); a.click(); return true })()')
  await waitFor('location.pathname === "/my-images" && !!document.querySelector(".ms-tool select")', '我的图片页加载')
  check('导航进入 /my-images', true, await evaluate('location.pathname'))

  const modelOpts = await evaluate('Array.from(document.querySelectorAll(".ms-tool select")[0].options).map(o => o.textContent.trim())')
  check('模型下拉来自 /image-studio/models', modelOpts.length > 0, modelOpts.join(' | '))

  await evaluate('(() => { const s = document.querySelectorAll(".ms-tool select")[0]; s.value = s.options[0].value; s.dispatchEvent(new Event("change",{bubbles:true})); return true })()')
  await sleep(900)
  const est = await evaluate('document.querySelector(".ms-tool .estimate-num").textContent.trim()')
  check('预估积分实时刷新', est !== '—' && est !== '…', '预估 ' + est + ' 积分')

  // 参考图上传 → 计入 reference_image_count → 可移除
  netRequests.length = 0
  await uploadFile(REF_OK)
  await waitFor('document.querySelectorAll(".ms-tool .up-item").length === 1', '参考图上传完成', 30000)
  check('参考图走 /image-studio/upload/image 上传', netRequests.some((u) => u.indexOf('/image-studio/upload/image') >= 0), '已发起上传')
  await waitFor('netRequests.some((u) => u.indexOf("/credits/image-points") >= 0 && u.indexOf("reference_image_count=1") >= 0)', '预估带参考图数量', 20000).catch(() => {})
  check(
    '上传后参考图数计入 reference_image_count',
    netRequests.some((u) => u.indexOf('/credits/image-points') >= 0 && u.indexOf('reference_image_count=1') >= 0),
    netRequests.filter((u) => u.indexOf('/credits/image-points') >= 0).slice(-1)[0] || '无预估请求'
  )
  await evaluate(CLICK_BY_TEXT('移除', 'document.querySelector(".ms-tool .up-item")'))
  await sleep(600)
  check('参考图可移除', (await evaluate('document.querySelectorAll(".ms-tool .up-item").length')) === 0)

  await evaluate(SET_TEXTAREA(promptText))
  await sleep(300)
  const charCount = await evaluate('document.querySelector(".ms-tool .prompt-count") ? document.querySelector(".ms-tool .prompt-count").textContent.trim() : ""')
  await evaluate(CLICK_BY_TEXT('开始生成', 'document.querySelector(".ms-tool")'))
  await waitFor('document.querySelectorAll(".masonry .rec-card").length > 0', '记录卡片出现', 60000)
  await waitFor('document.querySelector(".masonry .rec-card .rec-status") && document.querySelector(".masonry .rec-card .rec-status").textContent.trim() === "已完成"', '任务完成', 120000)
  check('提交生图 → 记录出现在右侧', true, '状态 ' + await evaluate('document.querySelector(".masonry .rec-card .rec-status").textContent.trim()'))
  check('提示词字数提示', /\d+ \/ \d+/.test(charCount || ''), charCount)

  const imgOk = await evaluate('(() => { const im = document.querySelector(".masonry .rec-card img.rec-visual"); return im ? (im.naturalWidth > 0) : false })()')
  check('记录缩略图可加载', !!imgOk, await evaluate('document.querySelector(".masonry .rec-card img.rec-visual") ? document.querySelector(".masonry .rec-card img.rec-visual").getAttribute("src") : "none"'))
  const cardMeta = await evaluate('document.querySelector(".masonry .rec-card .rec-meta").innerText.replace(/\\s+/g," ").trim()')
  check('卡片显示模型/尺寸/画质/积分', /积分/.test(await evaluate('document.querySelector(".masonry .rec-card .rec-foot").innerText')), cardMeta)

  // 下载：校验 download 接口被调用 + 浏览器确实发起下载并完整接收素材字节
  dlEvents.length = 0
  await evaluate(CLICK_BY_TEXT('下载', 'document.querySelectorAll(".masonry .rec-card")[0]'))
  for (let i = 0; i < 40; i++) {
    await sleep(500)
    if (dlEvents.some((e) => e.method === 'Browser.downloadProgress' && e.params.receivedBytes === e.params.totalBytes && e.params.totalBytes > 0)) break
  }
  const dlApi = netResponses.find((r) => r.url.indexOf('/download') >= 0)
  check(
    '下载调用 /images/{id}/download 接口',
    !!dlApi && dlApi.status === 200,
    dlApi ? dlApi.status + ' ' + dlApi.url : '未捕获到请求'
  )
  const dlBegin = dlEvents.find((e) => e.method === 'Browser.downloadWillBegin')
  const dlFull = dlEvents.find(
    (e) => e.method === 'Browser.downloadProgress' && e.params.receivedBytes === e.params.totalBytes && e.params.totalBytes > 0
  )
  check(
    '浏览器发起下载并完整接收素材字节',
    !!dlBegin && !!dlFull,
    dlBegin ? dlBegin.params.suggestedFilename + ' / ' + (dlFull ? dlFull.params.totalBytes + 'B' : '字节未收全') : '无下载事件'
  )
  const downloaded = readdirSync(DL_DIR).filter((f) => !f.endsWith('.crdownload'))
  if (downloaded.length) log('下载文件已落盘: ' + downloaded.join(','))

  // 以此图再生成 → 回填左侧
  await evaluate(CLICK_BY_TEXT('以此图再生成', 'document.querySelectorAll(".masonry .rec-card")[0]'))
  await sleep(1200)
  const backfilled = await evaluate('document.querySelector(".ms-tool textarea").value')
  check('「以此图再生成」回填提示词', (backfilled || '') === promptText, backfilled)
  const refCount = await evaluate('document.querySelectorAll(".ms-tool .up-item").length')
  check('「以此图再生成」回填参考图', refCount > 0, refCount + ' 张')

  // 搜索
  await evaluate('(() => { const el = document.querySelector(".ms-tool .search") || document.querySelector("input.search"); const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,"value").set; s.call(el, "黄昏海边"); el.dispatchEvent(new Event("input",{bubbles:true})); return true })()')
  await sleep(1200)
  const found = await evaluate('document.querySelectorAll(".masonry .rec-card").length')
  check('按提示词搜索命中', found > 0, found + ' 条')
  await evaluate('(() => { const el = document.querySelector("input.search"); const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,"value").set; s.call(el, ""); el.dispatchEvent(new Event("input",{bubbles:true})); return true })()')
  await sleep(1000)

  await shot('my-images.png')

  // 删除
  const before = await evaluate('document.querySelectorAll(".masonry .rec-card").length')
  await evaluate(CLICK_BY_TEXT('删除', 'document.querySelectorAll(".masonry .rec-card")[0]'))
  await sleep(1500)
  const after = await evaluate('document.querySelectorAll(".masonry .rec-card").length')
  check('删除记录', after === before - 1, before + ' -> ' + after)

  // ---------- 我的视频 ----------
  await evaluate('(() => { const a = Array.from(document.querySelectorAll(".topnav-link")).find(x => x.textContent.trim() === "我的视频"); a.click(); return true })()')
  await waitFor('location.pathname === "/my-videos" && !!document.querySelector(".ms-tool select")', '我的视频页加载')
  check('导航进入 /my-videos', true, await evaluate('location.pathname'))

  const vModels = await evaluate('Array.from(document.querySelectorAll(".ms-tool select")[0].options).map(o => o.textContent.trim())')
  check('视频模型下拉来自 /video-studio/models', vModels.length > 0, vModels.join(' | '))
  const vSelects = await evaluate('document.querySelectorAll(".ms-tool select").length')
  const vModes = await evaluate('Array.from(document.querySelectorAll(".ms-tool .mode")).map(b => b.textContent.trim())')
  check('生成方式可选（文本 / 首帧）', vModes.length === 2, vModes.join(' | '))
  check('参数下拉：模型+时长+分辨率+比例', vSelects >= 4, vSelects + ' 个下拉')

  await evaluate('(() => { const s = document.querySelectorAll(".ms-tool select")[0]; s.value = s.options[0].value; s.dispatchEvent(new Event("change",{bubbles:true})); return true })()')
  await sleep(900)
  const vEst = await evaluate('document.querySelector(".ms-tool .estimate-num").textContent.trim()')
  check('视频预估积分实时刷新', vEst !== '—' && vEst !== '…', '预估 ' + vEst + ' 积分')

  // 不合规素材：标红 + 禁止用于提交
  await evaluate(CLICK_BY_TEXT('首帧图生视频', 'document.querySelector(".ms-tool")'))
  await sleep(300)
  await uploadFile(REF_BAD)
  await waitFor('document.querySelectorAll(".ms-tool .up-item").length === 1', '不合规素材上传完成', 30000)
  await waitFor('!!document.querySelector(".ms-tool .up-item.bad")', '不合规素材标红', 20000).catch(() => {})
  check('不合规素材标红', !!(await evaluate('!!document.querySelector(".ms-tool .up-item.bad")')), await evaluate('document.querySelector(".ms-tool .up-item .small.up-bad") ? document.querySelector(".ms-tool .up-item .small.up-bad").innerText.trim() : "无提示"'))
  check('不合规素材禁止用于提交', await evaluate('document.querySelector(".ms-tool .btn-primary").disabled'), '提交按钮已禁用')
  await evaluate(CLICK_BY_TEXT('移除', 'document.querySelector(".ms-tool .up-item")'))
  await sleep(600)
  await evaluate(CLICK_BY_TEXT('文本生成视频', 'document.querySelector(".ms-tool")'))
  await sleep(400)

  await evaluate(SET_TEXTAREA('少女在雨夜街头回头，霓虹灯倒影在积水里，缓慢推镜'))
  await sleep(200)
  await evaluate(CLICK_BY_TEXT('开始生成', 'document.querySelector(".ms-tool")'))
  await waitFor('document.querySelectorAll(".masonry .rec-card").length > 0', '视频记录出现', 60000)
  await waitFor('document.querySelector(".masonry .rec-card .rec-status") && document.querySelector(".masonry .rec-card .rec-status").textContent.trim() === "已完成"', '视频任务完成', 120000)
  check('提交视频 → 记录出现在右侧', true, '状态 ' + await evaluate('document.querySelector(".masonry .rec-card .rec-status").textContent.trim()'))

  const hasVideo = await evaluate('!!document.querySelector(".masonry .rec-card video.rec-visual")')
  check('记录内可播放 <video>', hasVideo, String(hasVideo))
  const vMeta = await evaluate('document.querySelector(".masonry .rec-card .rec-meta").innerText.replace(/\\s+/g," ").trim()')
  check('视频卡片显示时长/分辨率/比例', /s/.test(vMeta) || /P/.test(vMeta), vMeta)

  await shot('my-videos.png')

  check('无页面 JS 运行时异常', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' || ') || 'none')

  proc.kill()
  const failed = results.filter((r) => !r.ok)
  console.log('\n===== E2E 结果: ' + (results.length - failed.length) + '/' + results.length + ' 通过 =====')
  if (failed.length) {
    console.log('失败项: ' + failed.map((f) => f.name + (f.detail ? ' (' + f.detail + ')' : '')).join(' | '))
    process.exit(1)
  }
  process.exit(0)
}

main().catch(async (e) => {
  console.error('[e2e-media] FAILED:', e.message)
  process.exit(1)
})
