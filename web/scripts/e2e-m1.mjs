// M1 前端验收（CDP 驱动本机 Chrome/Edge，不装任何浏览器依赖）。
// 用法:
//   node scripts/e2e-m1.mjs admin            # 只测运营后台
//   node scripts/e2e-m1.mjs media            # 只测我的图片 / 我的视频
//   node scripts/e2e-m1.mjs all              # 全量
//   node scripts/e2e-m1.mjs m2               # 只测 M2（套餐 / 订单 / 积分 / 个人中心）
//   node scripts/e2e-m1.mjs m3               # 只测 M3（我的画布：项目 / 编辑器 / 生成 / 版本）
//   node scripts/e2e-m1.mjs landing          # 只测公开落地页（不强制登录）
//   node scripts/e2e-m1.mjs m4               # 只测 M4（一键成片）
//   node scripts/e2e-m1.mjs m5               # 只测 M5（我的转绘）
// 环境变量:
//   E2E_BASE（默认 http://127.0.0.1:3000）、E2E_API（默认 http://127.0.0.1:8000/api/v1）
//   E2E_ADMIN_USER（默认 admin）、E2E_ADMIN_PWD（必填，后台口令；见本地 .env 的 ADMIN_DEV_PASSWORD）
import { spawn } from 'node:child_process'
import { mkdtempSync, existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

/** 后台口令：优先环境变量，其次读仓库根目录 .env 的 ADMIN_DEV_PASSWORD（线上 / CI 只给环境变量）。 */
function envPassword() {
  if (process.env.E2E_ADMIN_PWD) return process.env.E2E_ADMIN_PWD
  try {
    const text = readFileSync(new URL('../../.env', import.meta.url), 'utf8')
    const m = text.match(/^ADMIN_DEV_PASSWORD=(.*)$/m)
    return m ? m[1].trim() : ''
  } catch {
    return ''
  }
}

const BASE = process.env.E2E_BASE || 'http://127.0.0.1:3000'
const API = process.env.E2E_API || 'http://127.0.0.1:8000/api/v1'
const ADMIN_USER = process.env.E2E_ADMIN_USER || 'admin'
const ADMIN_PWD = envPassword()
const WHICH = process.argv[2] || 'all'
const PORT = 9335
const SHOT_DIR = 'E:/project/web/.e2e'
const CHROME_CANDIDATES = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe'
]

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const log = (...a) => console.log('[m1]', ...a)

function findBrowser() {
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

/** 直接调后端（用于准备数据与断言，不经过页面） */
async function api(path, { method = 'GET', body, token } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers['Authorization'] = 'Bearer ' + token
  const res = await fetch(API + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  const json = await res.json().catch(() => null)
  if (!res.ok || (json && typeof json.code === 'number' && json.code !== 0)) {
    throw new Error('API ' + method + ' ' + path + ' -> ' + res.status + ' ' + (json && json.message))
  }
  return json ? json.data : null
}

const results = []
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail })
  log((ok ? 'PASS  ' : 'FAIL  ') + name + (detail ? '  -> ' + detail : ''))
}

async function main() {
  if (!ADMIN_PWD && (WHICH === 'admin' || WHICH === 'all')) {
    throw new Error('请设置 E2E_ADMIN_PWD（后台口令）')
  }
  const exe = findBrowser()
  const profile = mkdtempSync(join(tmpdir(), 'm1-cdp-'))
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
      const r = await fetch('http://127.0.0.1:' + PORT + '/json/new?about:blank', { method: 'PUT' })
      const t = await r.json()
      if (t.webSocketDebuggerUrl) wsUrl = t.webSocketDebuggerUrl
    } catch { /* 还没起来 */ }
  }
  if (!wsUrl) throw new Error('无法连接 Chrome 调试端口')

  const cdp = await connect(wsUrl)
  await cdp.send('Page.enable')
  await cdp.send('Runtime.enable')
  await cdp.send('DOM.enable')
  const consoleErrors = []
  cdp.on('Runtime.exceptionThrown', (p) => {
    consoleErrors.push(p?.exceptionDetails?.exception?.description || p?.exceptionDetails?.text || 'exception')
  })
  cdp.on('Runtime.consoleAPICalled', (p) => {
    if (p.type === 'error') consoleErrors.push((p.args || []).map((a) => a.value ?? a.description).join(' '))
  })

  async function evaluate(expression) {
    const r = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
    if (r.exceptionDetails) throw new Error('EVAL ERROR: ' + JSON.stringify(r.exceptionDetails).slice(0, 400))
    return r.result?.value
  }
  async function diag() {
    try {
      return await evaluate(
        'JSON.stringify({ url: location.href, path: location.pathname, alerts: Array.from(document.querySelectorAll(".alert")).map(e => e.textContent.trim()), recCards: document.querySelectorAll(".rec-card").length, empty: (document.querySelector(".empty") || {}).textContent || "", estimate: (document.querySelector(".estimate-num") || {}).textContent || "", prompt: (document.querySelector(".textarea") || {}).value || "", genBtn: (() => { const b = Array.from(document.querySelectorAll("button")).find(x => x.textContent.includes("开始生成")); return b ? b.textContent.trim() + "/disabled=" + b.disabled : "none" })(), testIds: Array.from(document.querySelectorAll("[data-testid]")).map(e => e.getAttribute("data-testid")).slice(0, 40), bodyText: (document.body.innerText || "").slice(0, 600), token: (() => { try { return !!localStorage.getItem("m0_access_token") } catch (e) { return "no-origin" } })() })'
      )
    } catch (err) {
      return 'diag 失败: ' + err.message
    }
  }
  async function clickText(txt, scope) {
    for (let i = 0; i < 20; i++) {
      let ok = false
      try { ok = await evaluate(CLICK_BY_TEXT(txt, scope)) } catch { ok = false }
      if (ok) return true
      await sleep(300)
    }
    throw new Error('CLICK FAILED: ' + txt + ' | ' + (await diag()))
  }
  async function waitFor(expression, label, timeoutMs = 30000) {
    const start = Date.now()
    while (Date.now() - start < timeoutMs) {
      let v = null
      try { v = await evaluate(expression) } catch { v = null }
      if (v) return v
      await sleep(300)
    }
    throw new Error('TIMEOUT: ' + label + ' | ' + (await diag()))
  }
  async function goto(path) {
    await cdp.send('Page.navigate', { url: BASE + path })
    await sleep(600)
  }
  async function shot(name) {
    const s = await cdp.send('Page.captureScreenshot', { format: 'png' })
    mkdirSync(SHOT_DIR, { recursive: true })
    writeFileSync(SHOT_DIR + '/' + name, Buffer.from(s.data, 'base64'))
    log('截图 ' + SHOT_DIR + '/' + name)
  }

  const CLICK_BY_TEXT = (txt, scope) =>
    '(() => { const root = ' + (scope || 'document') + '; const b = Array.from(root.querySelectorAll("button")).find(x => x.textContent.trim().includes(' + JSON.stringify(txt) + ') && !x.disabled); if(!b) return false; b.click(); return true })()'

  const SET_INPUT = (selector, idx, value) =>
    '(() => { const el = document.querySelectorAll(' + JSON.stringify(selector) + ')[' + idx + ']; if(!el) return false; const proto = el.tagName === "TEXTAREA" ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype; const s = Object.getOwnPropertyDescriptor(proto, "value").set; s.call(el, ' + JSON.stringify(value) + '); el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true })); return true })()'

  // 供应商既可能是下拉（新增 /admin/providers 后）也可能是数字输入，两种都兼容
  const SET_PROVIDER = (scope) =>
    '(() => { const root = ' + (scope || 'document') + '; const fields = Array.from(root.querySelectorAll(".field")); const f = fields.find(x => { const l = x.querySelector(".label"); return l && (l.textContent.includes("provider_id") || l.textContent.includes("供应商")); }); if (!f) return "no-field"; const sel = f.querySelector("select"); if (sel && sel.options.length) { sel.value = sel.options[0].value; sel.dispatchEvent(new Event("change", { bubbles: true })); return "select:" + sel.value; } const inp = f.querySelector("input"); if (inp) { const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set; s.call(inp, "1"); inp.dispatchEvent(new Event("input", { bubbles: true })); return "input:1"; } return "none"; })()'

  const SET_SELECT = (selector, idx, value) =>
    '(() => { const el = document.querySelectorAll(' + JSON.stringify(selector) + ')[' + idx + ']; if(!el) return false; el.value = ' + JSON.stringify(value) + '; el.dispatchEvent(new Event("change", { bubbles: true })); return true })()'

  /* ============================== 运营后台 ============================== */
  async function runAdmin() {
    log('---- 运营后台 ----')
    const modelKey = 'e2e-m1-' + Date.now()

    // 未登录访问后台 → 跳登录页
    await goto('/admin/models')
    await waitFor('location.pathname === "/admin/login"', '未登录跳后台登录页')
    check('未登录访问 /admin/models 被守卫拦到 /admin/login', true)

    // 错误口令
    await evaluate(SET_INPUT('input[autocomplete="username"]', 0, ADMIN_USER))
    await evaluate(SET_INPUT('input[autocomplete="current-password"]', 0, 'wrong-password'))
    await clickText('进入后台')
    await waitFor('!!document.querySelector(".alert-error")', '错误口令提示')
    check('错误口令给出后端 401 文案', true, await evaluate('document.querySelector(".alert-error").textContent.trim()'))

    // 正确口令
    await evaluate(SET_INPUT('input[autocomplete="current-password"]', 0, ADMIN_PWD))
    await clickText('进入后台')
    await waitFor('location.pathname === "/admin/models"', '登录后跳模型管理')
    await waitFor('document.querySelectorAll(".tbl tbody tr").length > 0', '模型列表渲染')
    check('后台登录成功并进入模型管理', true, 'token=' + String(await evaluate('localStorage.getItem("m1_admin_token")')).slice(0, 8) + '…')
    check('顶部展示管理员与角色', (await evaluate('document.body.innerText')).includes('超级管理员'))

    const rowCount = await evaluate('document.querySelectorAll(".tbl tbody tr").length')
    check('模型列表渲染', rowCount > 0, rowCount + ' 行')
    const caps = await evaluate('Array.from(document.querySelectorAll(".filters select option")).map(o => o.textContent.trim())')
    check('能力筛选项来自真实数据', caps.length > 1, caps.join(' | '))
    await shot('admin-models.png')

    // 展开通道
    await clickText('展开')
    await waitFor('!!document.querySelector(".channel-box")', '通道面板')
    await sleep(800)
    const chRows = await evaluate('document.querySelectorAll(".channel-box .tbl tbody tr").length')
    check('展开模型可看通道列表', chRows > 0, chRows + ' 条通道')

    // 新建模型
    await clickText('新建模型')
    await waitFor('!!document.querySelector(".mask .panel")', '新建模型弹窗')
    await evaluate(SET_INPUT('.mask .panel input.mono[type="text"]', 0, modelKey))
    const providerSet = await evaluate(SET_PROVIDER('document.querySelector(".mask .panel")'))
    check('新建模型弹窗可选择供应商', providerSet.startsWith('select:') || providerSet === 'input:1', providerSet)
    await evaluate(SET_INPUT('.mask .panel input[list="capability-options"]', 0, 'image'))
    await evaluate(SET_INPUT('.mask .panel input[placeholder*="展示给用户"]', 0, 'E2E 验收模型'))
    await clickText('保存', 'document.querySelector(".mask .panel")')
    // 提示条会先于列表刷新出现，这里必须等表格行里真的出现该 model_key，否则下一步找不到「编辑」
    await waitFor('Array.from(document.querySelectorAll(".tbl tbody tr")).some(r => r.textContent.includes(' + JSON.stringify(modelKey) + '))', '新模型出现在列表')
    check('POST /admin/models 新建模型成功', true, modelKey)

    // 编辑模型（PATCH）
    const editOk = await evaluate(
      '(() => { const rows = Array.from(document.querySelectorAll(".tbl tbody tr")); const tr = rows.find(r => r.textContent.includes(' + JSON.stringify(modelKey) + ')); if(!tr) return false; const b = Array.from(tr.querySelectorAll("button")).find(x => x.textContent.trim() === "编辑"); if(!b) return false; b.click(); return true })()'
    )
    if (!editOk) throw new Error('未找到新模型的编辑按钮')
    await waitFor('!!document.querySelector(".mask .panel")', '编辑模型弹窗')
    await evaluate(SET_INPUT('.mask .panel input[placeholder*="展示给用户"]', 0, 'E2E 验收模型（已改）'))
    await clickText('保存', 'document.querySelector(".mask .panel")')
    await waitFor('document.body.innerText.includes("E2E 验收模型（已改）")', '编辑生效')
    check('PATCH /admin/models/{id} 编辑生效', true)

    // 下线模型（二次确认）
    const offOk = await evaluate(
      '(() => { const rows = Array.from(document.querySelectorAll(".tbl tbody tr")); const tr = rows.find(r => r.textContent.includes(' + JSON.stringify(modelKey) + ')); if(!tr) return false; const b = Array.from(tr.querySelectorAll("button")).find(x => x.textContent.trim() === "下线"); if(!b) return false; b.click(); return true })()'
    )
    if (!offOk) throw new Error('未找到下线按钮')
    await waitFor('!!document.querySelector(".mask .panel .msg")', '下线二次确认')
    const confirmText = await evaluate('document.querySelector(".mask .panel .msg").textContent')
    check('下线有二次确认并说明不是物理删除', confirmText.includes('不是物理删除'), confirmText.replace(/\s+/g, ' ').slice(0, 60))
    await shot('admin-offline-confirm.png')
    await clickText('确认下线', 'document.querySelector(".mask .panel")')
    await waitFor('document.body.innerText.includes("模型已下线：' + modelKey + '")', '下线成功提示')
    check('DELETE /admin/models/{id} 下线成功', true)

    // 计价管理
    await goto('/admin/pricing')
    await waitFor('location.pathname === "/admin/pricing" && document.querySelectorAll(".tbl tbody tr").length > 0', '计价列表')
    const priceRows = await evaluate('document.querySelectorAll(".tbl tbody tr").length')
    check('计价列表渲染', priceRows > 0, priceRows + ' 条')
    await shot('admin-pricing.png')

    // 给刚建的模型新建计价（不改动 seed 计价）
    await clickText('新建计价')
    await waitFor('!!document.querySelector(".mask .panel")', '新建计价弹窗')
    const modelOptValue = await evaluate(
      '(() => { const sel = document.querySelector(".mask .panel select"); const opt = Array.from(sel.options).find(o => o.textContent.includes(' + JSON.stringify(modelKey) + ')); return opt ? opt.value : "" })()'
    )
    if (!modelOptValue) throw new Error('计价弹窗里找不到刚建的模型')
    await evaluate(SET_SELECT('.mask .panel select', 0, modelOptValue))
    await evaluate(SET_INPUT('.mask .panel input[type="number"]', 0, '7'))
    await evaluate(SET_INPUT('.mask .panel textarea[placeholder*="必填"]', 0, 'E2E 验收：新建计价'))
    await clickText('创建', 'document.querySelector(".mask .panel")')
    await waitFor('document.body.innerText.includes("计价规则已创建")', '新建计价成功')
    check('POST /admin/model-pricing 新建计价成功（reason 必填）', true, 'model_id=' + modelOptValue)

    // 改价（PATCH + reason）
    const editPriceOk = await evaluate(
      '(() => { const rows = Array.from(document.querySelectorAll(".tbl tbody tr")); const tr = rows.find(r => r.textContent.includes("#' + modelOptValue + '")); if(!tr) return false; const b = Array.from(tr.querySelectorAll("button")).find(x => x.textContent.trim() === "改价"); if(!b) return false; b.click(); return true })()'
    )
    if (!editPriceOk) throw new Error('未找到改价按钮')
    await waitFor('!!document.querySelector(".mask .panel")', '改价弹窗')
    await evaluate(SET_INPUT('.mask .panel input[type="number"]', 0, '9'))
    await evaluate(SET_INPUT('.mask .panel textarea[placeholder*="必填"]', 0, 'E2E 验收：调价'))
    await clickText('确认改价', 'document.querySelector(".mask .panel")')
    await waitFor('document.body.innerText.includes("计价规则已更新")', '改价成功')
    check('PATCH /admin/model-pricing/{id} 改价成功', true)

    // 变更历史
    const histOk = await evaluate(
      '(() => { const rows = Array.from(document.querySelectorAll(".tbl tbody tr")); const tr = rows.find(r => r.textContent.includes("#' + modelOptValue + '")); if(!tr) return false; const b = Array.from(tr.querySelectorAll("button")).find(x => x.textContent.trim() === "变更历史"); if(!b) return false; b.click(); return true })()'
    )
    if (!histOk) throw new Error('未找到变更历史按钮')
    await waitFor('!!document.querySelector(".history-item")', '变更历史弹窗')
    const histCount = await evaluate('document.querySelectorAll(".history-item").length')
    const diffText = await evaluate('document.querySelector(".history-list").innerText')
    check('变更历史留痕（新建 + 改价）', histCount >= 2, histCount + ' 条')
    check('历史里能看到 7 → 9 的字段差异与原因', diffText.includes('7') && diffText.includes('9') && diffText.includes('E2E 验收：调价'), diffText.replace(/\s+/g, ' ').slice(0, 120))
    await shot('admin-pricing-history.png')

    // 后端侧核对留痕
    const adminToken = await api('/admin/auth/login', { method: 'POST', body: { username: ADMIN_USER, password: ADMIN_PWD } }).then((d) => d.token)
    const models = await api('/admin/models', { token: adminToken })
    const created = models.find((m) => m.model_key === modelKey)
    check('后端确认模型已下线（status=0 且不可见）', created && created.status === 0 && created.is_visible === false, JSON.stringify({ status: created?.status, is_visible: created?.is_visible }))
    const pricing = created ? created.pricing[0] : null
    const history = pricing ? await api('/admin/model-pricing/' + pricing.id + '/history', { token: adminToken }) : []
    check('后端 model_pricing_history 有 2 条留痕', history.length === 2, history.map((h) => h.reason).join(' / '))

    // 退出登录
    await goto('/admin/models')
    await waitFor('document.querySelectorAll(".tbl tbody tr").length > 0', '重新进入模型页')
    await clickText('退出')
    await waitFor('location.pathname === "/admin/login"', '退出后回登录页')
    check('退出登录清 token 并回登录页', !(await evaluate('localStorage.getItem("m1_admin_token")')))
  }

  try {
    if (WHICH === 'landing' || WHICH === 'all') {
      const mod = await import('./e2e-landing.mjs')
      await mod.runLanding({ cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API })
    }
    if (WHICH === 'admin' || WHICH === 'all') await runAdmin()
    if (WHICH === 'media' || WHICH === 'all') {
      const mod = await import('./e2e-m1-media.mjs')
      await mod.runMedia({ cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API })
    }
    if (WHICH === 'm2' || WHICH === 'all') {
      const mod = await import('./e2e-m2.mjs')
      await mod.runM2({ cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API })
    }
    if (WHICH === 'm3' || WHICH === 'all') {
      const mod = await import('./e2e-m3.mjs')
      await mod.runM3({ cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API })
    }
    if (WHICH === 'm4' || WHICH === 'all') {
      const mod = await import('./e2e-m4.mjs')
      await mod.runM4({ cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API })
    }
    if (WHICH === 'm5' || WHICH === 'all') {
      const mod = await import('./e2e-m5.mjs')
      await mod.runM5({ cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE, API })
    }
  } finally {
    check('无页面 JS 运行时异常', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' || ') || 'none')
    proc.kill()
  }

  const failed = results.filter((r) => !r.ok)
  console.log('\n===== E2E: ' + (results.length - failed.length) + '/' + results.length + ' 通过 =====')
  if (failed.length) {
    console.log('失败项: ' + failed.map((f) => f.name).join(', '))
    process.exit(1)
  }
  process.exit(0)
}

main().catch((e) => {
  console.error('[m1] FAILED:', e.message)
  process.exit(1)
})
