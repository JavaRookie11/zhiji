// 公开落地页验收：未登录先看首页、不被强制登录；登录统一走 /login（密码登录），不再弹短信弹窗。
// 由 scripts/e2e-m1.mjs 调用，不单独运行。
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function runLanding(ctx) {
  const { evaluate, waitFor, goto, shot, api, check, log, SET_INPUT } = ctx

  log('---- 公开落地页 ----')

  const stamp = String(Date.now()).slice(-8)
  const phone = '139' + stamp
  const password = 'pass123456'
  const reg = await api('/auth/register', {
    method: 'POST',
    body: { phone, password, display_name: '落地页验收', doc_consents: [] }
  })

  await goto('/')
  await waitFor(`!!document.querySelector('[data-testid="landing-headline"]')`, '落地页渲染', 30000)
  await evaluate(
    `(() => { localStorage.removeItem('m0_access_token'); localStorage.removeItem('m0_refresh_token'); localStorage.removeItem('m0_user'); return true })()`
  )
  await goto('/')
  await waitFor(`!!document.querySelector('[data-testid="landing-headline"]')`, '未登录落地页渲染')
  check('未登录访问 / 不被强制登录', true, await evaluate('location.pathname'))
  check(
    '标题与文案与参考站一致',
    (await evaluate('document.querySelector(\'[data-testid="landing-headline"]\').textContent.trim()')) === '知 几 其 神 乎' &&
      (await evaluate('document.querySelector(\'[data-testid="landing-tagline"]\').textContent.includes("万般创意")')),
    '知 几 其 神 乎'
  )
  const navCount = await evaluate(`document.querySelectorAll('.landing-header__nav-link').length`)
  check('顶部导航 6 项', navCount === 6, navCount + ' 项')
  check(
    '右上角为「登录 / 注册」',
    (await evaluate(`document.querySelector('[data-testid="landing-auth"]').textContent.trim()`)).includes('登录'),
    await evaluate(`document.querySelector('[data-testid="landing-auth"]').textContent.trim()`)
  )
  await shot('landing-home.png')

  /* ---------- 未登录点导航：直接去密码登录页（不再弹短信弹窗） ---------- */
  await evaluate(`document.querySelector('[data-testid="landing-nav-my-canvas"]').click(); true`)
  await waitFor(`location.pathname === '/login'`, '未登录点「我的画布」进入登录页')
  check(
    '点「我的画布」走密码登录页并记住来源',
    decodeURIComponent(await evaluate('location.search')).includes('/my-canvas'),
    decodeURIComponent(await evaluate('location.search'))
  )
  check(
    '登录页是密码登录（不是短信弹窗）',
    (await evaluate(`!!document.querySelector('[data-testid="login-password"]')`)) &&
      !(await evaluate(`!!document.querySelector('[data-testid="auth-modal"]')`)),
    'password input + no auth modal'
  )

  /* ---------- 登录页密码登录 ---------- */
  await evaluate(SET_INPUT('[data-testid="login-phone"]', 0, phone))
  await evaluate(SET_INPUT('[data-testid="login-password"]', 0, password))
  await evaluate(`document.querySelector('[data-testid="login-submit"]').click(); true`)
  await waitFor(`location.pathname === '/my-canvas'`, '登录后回到来源页', 20000)
  check('密码登录成功并回到来源页', true, await evaluate('location.pathname'))
  check('登录后本地有 token', await evaluate(`!!localStorage.getItem('m0_access_token')`))

  /* ---------- 登录态：首页 CTA 与导航 ---------- */
  await goto('/')
  await waitFor(
    `document.querySelector('[data-testid="landing-auth"]').textContent.includes('进入工作台')`,
    '登录后首页显示进入工作台'
  )
  check('登录后首页显示「进入工作台」', true)
  await evaluate(`document.querySelector('[data-testid="landing-nav-my-canvas"]').click(); true`)
  await waitFor(`location.pathname === '/my-canvas'`, '登录后点我的画布直达')
  check('登录后点「我的画布」直达，不再登录', true)

  /* ---------- 开始创作 / 受保护页 ---------- */
  await evaluate(
    `(() => { localStorage.removeItem('m0_access_token'); localStorage.removeItem('m0_refresh_token'); localStorage.removeItem('m0_user'); return true })()`
  )
  await goto('/')
  await waitFor(`!!document.querySelector('[data-testid="landing-start"]')`, '回到落地页')
  await evaluate(`document.querySelector('[data-testid="landing-start"]').click(); true`)
  await waitFor(`location.pathname === '/login'`, '开始创作进入登录页')
  check(
    '开始创作带 redirect 进入密码登录页',
    decodeURIComponent(await evaluate('location.search')).includes('/workspace'),
    decodeURIComponent(await evaluate('location.search'))
  )

  await goto('/my-images')
  await waitFor(`location.pathname === '/login'`, '未登录访问受保护页跳登录')
  check(
    '受保护页跳登录并记住来源',
    (await evaluate('location.search')).includes('/my-images'),
    decodeURIComponent(await evaluate('location.search'))
  )
  await sleep(300)
}
