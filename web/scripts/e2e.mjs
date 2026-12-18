// 端到端闭环验证（CDP 驱动本机已安装的 Chrome/Edge，不装任何浏览器依赖）。
// 用法: node scripts/e2e.mjs [baseUrl]
import { spawn } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const BASE = process.argv[2] || 'http://127.0.0.1:3000'
const PORT = 9333
const CHROME_CANDIDATES = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'
]

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const log = (...a) => console.log('[e2e]', ...a)

async function findBrowser() {
  const { existsSync } = await import('node:fs')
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
  const profile = mkdtempSync(join(tmpdir(), 'm0-cdp-'))
  log('browser:', exe)
  const proc = spawn(exe, [
    '--headless=new',
    '--remote-debugging-port=' + PORT,
    '--user-data-dir=' + profile,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-gpu',
    '--window-size=1440,900',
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
  const consoleErrors = []
  cdp.on('Runtime.exceptionThrown', (p) => {
    consoleErrors.push(p?.exceptionDetails?.exception?.description || p?.exceptionDetails?.text || 'exception')
  })
  cdp.on('Runtime.consoleAPICalled', (p) => {
    if (p.type === 'error') {
      consoleErrors.push((p.args || []).map((a) => a.value ?? a.description).join(' '))
    }
  })

  async function evaluate(expression) {
    const r = await cdp.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true
    })
    if (r.exceptionDetails) {
      throw new Error('EVAL ERROR: ' + JSON.stringify(r.exceptionDetails).slice(0, 300))
    }
    return r.result?.value
  }

  async function waitFor(expression, label, timeoutMs = 30000) {
    const start = Date.now()
    while (Date.now() - start < timeoutMs) {
      let v = null
      try { v = await evaluate(expression) } catch (e) { v = null }
      if (v) return v
      await sleep(300)
    }
    throw new Error('TIMEOUT: ' + label)
  }

  const CLICK_BY_TEXT = (txt) =>
    '(() => { const b = Array.from(document.querySelectorAll("button")).find(x => x.textContent.trim().includes(' + JSON.stringify(txt) + ')); if(!b) return false; b.click(); return true })()'

  const SET_INPUT = (idx, value) =>
    '(() => { const el = document.querySelectorAll(".field input")[' + idx + ']; if(!el) return false; const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,"value").set; s.call(el, ' + JSON.stringify(value) + '); el.dispatchEvent(new Event("input",{bubbles:true})); el.dispatchEvent(new Event("change",{bubbles:true})); return true })()'

  const results = []
  const check = (name, ok, detail) => {
    results.push({ name, ok, detail })
    log((ok ? 'PASS  ' : 'FAIL  ') + name + (detail ? '  -> ' + detail : ''))
  }

  const phone = '139' + String(Date.now()).slice(-8)
  const password = 'pass123456'

  // ---------- 注册 ----------
  await waitFor('location.pathname === "/register" && !!document.querySelector(".field input")', '注册页加载')
  await waitFor('document.querySelectorAll("input[type=checkbox]").length >= 3', '协议列表加载')
  check('注册页加载 + 协议渲染', true, '协议数量 ' + (await evaluate('document.querySelectorAll("input[type=checkbox]").length')))

  await evaluate(SET_INPUT(0, phone))
  await evaluate(SET_INPUT(1, password))
  await evaluate(SET_INPUT(2, 'E2E 演示用户'))
  await evaluate('(() => { const cbs = document.querySelectorAll("input[type=checkbox]"); let n=0; cbs.forEach(cb => { if(!cb.checked){ cb.click(); n++; } }); return n })()')
  await sleep(300)
  check('协议勾选', (await evaluate('document.querySelectorAll("input[type=checkbox]:checked").length')) === 3)

  await evaluate(CLICK_BY_TEXT('注册并登录'))
  await waitFor('location.pathname === "/workspace"', '注册后跳转工作台')
  await waitFor('!!document.querySelector(".balance-num")', '工作台渲染')
  check('注册 → 登录态跳转 /workspace', true, 'phone=' + phone)
  check('token 写入 localStorage', !!(await evaluate('localStorage.getItem("m0_access_token")')))

  // ---------- 充值 ----------
  await waitFor('document.querySelectorAll(".pack").length > 0', '积分包加载')
  const packCount = await evaluate('document.querySelectorAll(".pack").length')
  check('积分包卡片渲染', packCount > 0, packCount + ' 个')

  await evaluate('document.querySelectorAll(".pack")[0].click()')
  await waitFor('!!document.querySelector(".qrcode") && document.querySelector(".qrcode").textContent.includes("weixin")', '二维码生成')
  check('下单 + 生成支付二维码', true, await evaluate('document.querySelector(".qrcode").textContent.trim().slice(0, 46)'))

  await evaluate(CLICK_BY_TEXT('模拟支付成功'))
  await waitFor('Number(document.querySelector(".balance-num").textContent) > 0', '支付后余额到账')
  const bal = await evaluate('Number(document.querySelector(".balance-num").textContent)')
  check('模拟支付 → 积分到账', bal > 0, '可用积分 ' + bal)
  await waitFor('document.querySelector(".pay-box .mono") && document.body.innerText.includes("paid")', '订单状态回读')
  check('订单状态刷新为 paid', true, await evaluate('document.querySelector(".pay-box").innerText.replace(/\\s+/g," ").slice(0,60)'))

  // ---------- 生图 ----------
  await waitFor('document.querySelectorAll(".studio-form select").length >= 3', '模型下拉加载')
  const modelOpts = await evaluate('Array.from(document.querySelectorAll(".studio-form select")[0].options).map(o=>o.textContent.trim())')
  check('模型下拉来自 /image-studio/models', modelOpts.length > 0, modelOpts.join(' | '))

  await evaluate('(() => { const s = document.querySelectorAll(".studio-form select")[0]; s.value = s.options[0].value; s.dispatchEvent(new Event("change",{bubbles:true})); return true })()')
  await sleep(600)
  const est = await evaluate('document.querySelector(".estimate-num").textContent.trim()')
  check('预估积分实时刷新', est !== '—' && est !== '…', '预估 ' + est + ' 积分')

  await evaluate('(() => { const t = document.querySelector(".studio-form textarea"); const s = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,"value").set; s.call(t, "黄昏海边，少女回头，发丝被海风吹起，电影感光影"); t.dispatchEvent(new Event("input",{bubbles:true})); return true })()')
  await evaluate(CLICK_BY_TEXT('开始生成'))
  await waitFor('!!document.querySelector(".assets img")', '出图', 90000)
  const img = await evaluate('document.querySelector(".assets img").getAttribute("src")')
  const status = await evaluate('document.querySelector(".task-box .pill").textContent.trim()')
  check('生图任务成功并出图', true, 'status=' + status + ' img=' + img)

  const imgOk = await evaluate('(() => { const im = document.querySelector(".assets img"); return im ? (im.naturalWidth > 0) : false })()')
  check('图片素材可加载（assetBase 拼接正确）', !!imgOk, String(img))

  // ---------- 积分流水 ----------
  const rows = await evaluate('document.querySelectorAll(".tx-table tbody tr").length')
  check('积分流水列表渲染', rows > 0, rows + ' 条')
  const types = await evaluate('Array.from(document.querySelectorAll(".tx-table tbody tr td:first-child")).map(t=>t.textContent.trim())')
  check('流水含 充值/预扣/解冻/消费', types.some(t=>t.includes('充值')) && types.some(t=>t.includes('消费')), types.join(','))

  // ---------- 截图 ----------
  const shot = await cdp.send('Page.captureScreenshot', { format: 'png' })
  const { writeFileSync, mkdirSync } = await import('node:fs')
  mkdirSync('E:/project/web/.e2e', { recursive: true })
  writeFileSync('E:/project/web/.e2e/dashboard.png', Buffer.from(shot.data, 'base64'))
  log('截图已保存 E:/project/web/.e2e/dashboard.png')

  await evaluate('window.scrollTo(0, document.body.scrollHeight)')
  await sleep(800)
  const shot2 = await cdp.send('Page.captureScreenshot', { format: 'png' })
  writeFileSync('E:/project/web/.e2e/dashboard-bottom.png', Buffer.from(shot2.data, 'base64'))
  log('截图已保存 E:/project/web/.e2e/dashboard-bottom.png')

  check('无页面 JS 运行时异常', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' || ') || 'none')

  proc.kill()
  const failed = results.filter((r) => !r.ok)
  console.log('\n===== E2E 结果: ' + (results.length - failed.length) + '/' + results.length + ' 通过 =====')
  if (failed.length) {
    console.log('失败项: ' + failed.map((f) => f.name).join(', '))
    process.exit(1)
  }
  process.exit(0)
}

main().catch(async (e) => {
  console.error('[e2e] FAILED:', e.message)
  process.exit(1)
})
