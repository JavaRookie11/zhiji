// M2 验收：套餐 / 订单 / 积分明细 / 个人中心（由 scripts/e2e-m1.mjs 调用，不单独运行）。
// 断言以 API 侧结果为准，页面只校验关键元素与无报错，避免与文案耦合。
import { existsSync } from 'node:fs'

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const AVATAR_FILE = 'E:/project/api/app/static/mock/image-1.png'

export async function runM2(ctx) {
  const { cdp, evaluate, waitFor, goto, shot, api, check, log, clickText, SET_INPUT, SET_SELECT, BASE } = ctx

  log('---- 套餐 / 订单 / 积分 / 个人中心 ----')

  /* ---------- 数据准备：注册 + 充值（走 API） ---------- */
  const stamp = String(Date.now()).slice(-8)
  const phone = '139' + stamp
  const newPhone = '136' + stamp
  const password = 'pass123456'
  let reg = null
  try {
    reg = await api('/auth/register', {
      method: 'POST',
      body: { phone, password, display_name: 'M2 验收用户', doc_consents: [] }
    })
  } catch (e) {
    const docs = await api('/site-documents/current')
    const types = (Array.isArray(docs) ? docs : docs.items || []).map((d) => d.doc_type).filter(Boolean)
    reg = await api('/auth/register', {
      method: 'POST',
      body: { phone, password, display_name: 'M2 验收用户', doc_consents: types }
    })
  }
  const token = reg.access_token
  check('API 注册用户', !!token, 'phone=' + phone)

  const packOrder = await api('/orders/credit-pack', { method: 'POST', token, body: { points: 2000 } })
  await api('/pay/mock/' + packOrder.order_no + '/paid', { method: 'POST', token })
  const bal = await api('/credits/balance', { token })
  check('API 充值到账（用于积分页断言）', bal.available_points > 0, '可用积分 ' + bal.available_points)

  /* ---------- 注入登录态 ---------- */
  await goto('/login')
  await evaluate(
    '(() => { localStorage.setItem("m0_access_token", ' + JSON.stringify(token) + '); localStorage.setItem("m0_refresh_token", ' + JSON.stringify(reg.refresh_token || '') + '); localStorage.setItem("m0_user", ' + JSON.stringify(JSON.stringify(reg.user)) + '); return true })()'
  )

  /* ============================== 套餐页 ============================== */
  await goto('/packages')
  await waitFor('document.querySelectorAll("[data-testid=\\"sub-card\\"]").length >= 5', '套餐页年付订阅档位')
  const subCount = await evaluate('document.querySelectorAll("[data-testid=\\"sub-card\\"]").length')
  check('套餐页渲染订阅档位', subCount >= 5, subCount + ' 档')

  const yearlyCodes = await evaluate(
    'Array.from(document.querySelectorAll("[data-testid=\\"sub-card\\"]")).map(e => e.getAttribute("data-product-code") || "")'
  )
  check('年付档位含 5 个订阅 product_code', yearlyCodes.filter(Boolean).length >= 5, yearlyCodes.join(' / '))

  await clickText('月付', 'document.body')
  await sleep(1500)
  const monthlyCodes = await evaluate(
    'Array.from(document.querySelectorAll("[data-testid=\\"sub-card\\"]")).map(e => e.getAttribute("data-product-code") || "")'
  )
  check(
    '切换月付后档位变化',
    monthlyCodes.length >= 5 && monthlyCodes.join() !== yearlyCodes.join(),
    monthlyCodes.slice(0, 2).join(' / ')
  )

  const packCount = await evaluate('document.querySelectorAll("[data-testid=\\"pack-card\\"]").length')
  check('积分包区域渲染', packCount >= 1, packCount + ' 个积分包')

  // 下单订阅 → 支付弹窗（周期切换是按钮，不是下拉）
  await evaluate('(() => { const b = document.querySelector("[data-testid=\\"cycle-tab-monthly\\"]"); if (!b) return false; b.click(); return true })()')
  await sleep(800)
  const buyOk = await evaluate(
    '(() => { const b = document.querySelector("[data-testid=\\"sub-buy\\"]"); if (!b) return false; b.click(); return true })()'
  )
  check('点「立即订阅」触发下单', buyOk)
  await waitFor('!!document.querySelector("[data-testid=\\"pay-dialog\\"]")', '支付弹窗出现', 30000)
  check('订阅下单后弹出支付弹窗', true)

  const qrText = await evaluate(
    '(document.querySelector("[data-testid=\\"pay-qrcode\\"]") || {}).textContent || ""'
  )
  check('支付弹窗展示支付信息', qrText.trim().length > 0, qrText.trim().slice(0, 60))
  await shot('m2-packages-pay.png')

  await evaluate(
    '(() => { const b = document.querySelector("[data-testid=\\"pay-mock\\"]"); if (!b) return false; b.click(); return true })()'
  )
  let sub = null
  for (let i = 0; i < 40; i++) {
    await sleep(500)
    sub = await api('/packages/subscription', { token }).catch(() => null)
    if (sub) break
  }
  check('mock 支付后订阅生效', !!sub, sub ? sub.product_code + ' / ' + sub.billing_cycle : '未查到订阅')

  /* ============================== 订单页 ============================== */
  await goto('/orders')
  await waitFor('document.querySelectorAll("[data-testid=\\"order-row\\"]").length >= 1', '订单列表渲染')
  const rowCount = await evaluate('document.querySelectorAll("[data-testid=\\"order-row\\"]").length')
  check('订单页渲染订单行', rowCount >= 2, rowCount + ' 行')

  const orderList = await api('/orders/list?page=1&page_size=20', { token })
  const paidOrders = orderList.items.filter((o) => o.status === 'paid')
  check('接口侧订单已支付', paidOrders.length >= 2, orderList.items.map((o) => o.order_type + ':' + o.status).join(' / '))
  await shot('m2-orders.png')

  /* ============================== 积分页 ============================== */
  await goto('/credits')
  await waitFor('!!document.querySelector("[data-testid=\\"balance-available\\"]")', '积分余额块')
  const available = Number(await evaluate('(document.querySelector("[data-testid=\\"balance-available\\"]") || {}).textContent?.replace(/[^0-9]/g, "") || 0'))
  check('积分页展示可用余额', available > 0, available + ' 积分')

  const sourceKeys = await evaluate(
    '["source-gift","source-subscribe","source-purchase"].map(k => { const e = document.querySelector("[data-testid=\\"" + k + "\\"]"); return e ? e.textContent.trim() : null })'
  )
  check('积分来源分布（赠送/订阅/充值）三项齐全', sourceKeys.every((v) => v !== null), sourceKeys.join(' / '))

  await waitFor('document.querySelectorAll("[data-testid=\\"tx-row\\"]").length >= 1', '积分流水行')
  const txCount = await evaluate('document.querySelectorAll("[data-testid=\\"tx-row\\"]").length')
  check('积分流水渲染', txCount >= 1, txCount + ' 条')

  await evaluate(SET_SELECT('[data-testid="tx-filter"]', 0, 'grant'))
  await sleep(1500)
  const filtered = await evaluate('Array.from(document.querySelectorAll("[data-testid=\\"tx-row\\"]")).map(e => e.textContent)')
  check(
    '流水类型筛选生效（只留到账流水）',
    filtered.length >= 1 && filtered.every((t) => t.includes('到账') && !t.includes('预扣') && !t.includes('任务消耗')),
    filtered.length + ' 行'
  )
  await shot('m2-credits.png')

  /* ============================== 个人中心 ============================== */
  await goto('/account')
  await waitFor('!!document.querySelector("[data-testid=\\"acct-nickname\\"]")', '个人中心昵称输入框')

  const nick = 'M2昵称' + stamp.slice(-4)
  await evaluate(SET_INPUT('[data-testid="acct-nickname"]', 0, nick))
  await evaluate('(() => { const b = document.querySelector("[data-testid=\\"acct-nickname-save\\"]"); if (!b) return false; b.click(); return true })()')
  let me = null
  for (let i = 0; i < 20; i++) {
    await sleep(400)
    me = await api('/me', { token }).catch(() => null)
    if (me && me.user.nickname === nick) break
  }
  check('修改昵称生效', !!me && me.user.nickname === nick, me ? me.user.nickname : '接口未返回')

  // 头像上传
  await setFileInput(cdp, AVATAR_FILE)
  let avatar = null
  for (let i = 0; i < 25; i++) {
    await sleep(400)
    me = await api('/me', { token }).catch(() => null)
    if (me && me.user.avatar_url) { avatar = me.user.avatar_url; break }
  }
  check('头像上传生效', !!avatar, avatar || '未拿到 avatar_url')
  const avatarSrc = await evaluate(
    '(document.querySelector("[data-testid=\\"acct-avatar\\"]") || {}).getAttribute?.("src") || ""'
  )
  check('页面展示新头像', String(avatarSrc).includes('/static/uploads/avatar/'), String(avatarSrc).slice(-40))

  // 换绑手机号（mock 通道直接把验证码显示在页面上）
  await evaluate(SET_INPUT('[data-testid="acct-new-phone"]', 0, newPhone))
  await evaluate('(() => { const b = document.querySelector("[data-testid=\\"acct-sms-send\\"]"); if (!b) return false; b.click(); return true })()')
  let code = ''
  for (let i = 0; i < 25; i++) {
    await sleep(400)
    code = await evaluate(
      '((document.querySelector("[data-testid=\\"acct-sms-code-hint\\"]") || {}).textContent || "").match(/\\d{6}/)?.[0] || ""'
    )
    if (code) break
  }
  const smsDiag = await evaluate(
    'JSON.stringify({ hint: (document.querySelector("[data-testid=\\"acct-sms-code-hint\\"]") || {}).textContent, msg: (document.querySelector("[data-testid=\\"acct-phone-msg\\"]") || {}).textContent, phoneVal: (document.querySelector("[data-testid=\\"acct-new-phone\\"]") || {}).value, btn: (document.querySelector("[data-testid=\\"acct-sms-send\\"]") || {}).textContent })'
  )
  check('获取换绑验证码', !!code, code || '页面未显示验证码 | ' + smsDiag)

  await evaluate(SET_INPUT('[data-testid="acct-sms-code"]', 0, code))
  await evaluate('(() => { const b = document.querySelector("[data-testid=\\"acct-phone-submit\\"]"); if (!b) return false; b.click(); return true })()')
  for (let i = 0; i < 25; i++) {
    await sleep(400)
    me = await api('/me', { token }).catch(() => null)
    if (me && me.user.phone === newPhone) break
  }
  check('换绑手机号生效', !!me && me.user.phone === newPhone, me ? me.user.phone : '接口未返回')
  await shot('m2-account.png')

  // 退出登录
  await evaluate('(() => { const b = document.querySelector("[data-testid=\\"acct-logout\\"]"); if (!b) return false; b.click(); return true })()')
  await waitFor('location.pathname === "/login"', '退出后回登录页', 15000)
  check('退出登录清 token 并回登录页', !(await evaluate('localStorage.getItem("m0_access_token")')))
}

async function setFileInput(cdp, filePath) {
  if (!existsSync(filePath)) throw new Error('头像文件不存在：' + filePath)
  const { root } = await cdp.send('DOM.getDocument', { depth: -1 })
  const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: 'input[type=file]' })
  if (!nodeId) throw new Error('页面里没有文件上传控件')
  await cdp.send('DOM.setFileInputFiles', { files: [filePath], nodeId })
}
