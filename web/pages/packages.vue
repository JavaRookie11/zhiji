<script setup lang="ts">
import { errText } from '~/composables/useApi'
import {
  useBilling,
  yuan,
  pointsToYuanText,
  formatTime,
  featureText,
  featureIcon,
  describeOrderError,
  isNotFound,
  POINTS_PER_YUAN,
  MIN_CUSTOM_POINTS,
  type BillingCycle,
  type Order,
  type Product,
  type Subscription
} from '~/composables/useBilling'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const billing = useBilling()

const cycle = ref<BillingCycle>(String(route.query.cycle || '').toLowerCase() === 'monthly' ? 'monthly' : 'yearly')
const cycleLists = ref<Record<string, Product[]>>({ yearly: [], monthly: [] })
const packs = ref<Product[]>([])
const subscription = ref<Subscription | null>(null)
const customPoints = ref<number>(200)

const loading = ref(false)
const buying = ref(false)
const cancelling = ref(false)
const errorMsg = ref('')
const { toast } = useToast()
const payOrder = ref<Order | null>(null)

const packages = computed<Product[]>(() => cycleLists.value[cycle.value] || [])

/** 所有已知商品的查找表：当前订阅的名称可能在另一个周期里。 */
const productLookup = computed<Record<string, Product>>(() => {
  const map: Record<string, Product> = {}
  for (const key of Object.keys(cycleLists.value)) {
    for (const p of cycleLists.value[key] || []) map[p.product_code] = p
  }
  for (const p of packs.value) map[p.product_code] = p
  return map
})

const currentSubName = computed(() => {
  const s = subscription.value
  if (!s) return ''
  const p = productLookup.value[s.product_code]
  return p?.name || s.tier_key || s.product_code
})

const customAmount = computed(() => pointsToYuanText(Number(customPoints.value)))

function cycleLabel(c: string | null | undefined) {
  return c === 'monthly' ? '月付' : c === 'yearly' ? '年付' : '—'
}

/** 兼容自动化脚本用「设置 value + 派发 change」的方式切换周期。 */
function onCycleChange(e: Event) {
  const v = (e.target as HTMLButtonElement | null)?.value
  if (v === 'yearly' || v === 'monthly') cycle.value = v
}

async function loadPackages(c: BillingCycle) {
  try {
    const list = await billing.listPackages(c)
    cycleLists.value = { ...cycleLists.value, [c]: list }
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function loadPacks() {
  try {
    packs.value = await billing.listCreditPacks()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function loadSubscription() {
  try {
    subscription.value = await billing.getSubscription()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function refresh() {
  loading.value = true
  errorMsg.value = ''
  await Promise.all([loadPackages(cycle.value), loadPacks(), loadSubscription()])
  loading.value = false
}

watch(cycle, async (c) => {
  if (route.query.cycle !== c) {
    await router.replace({ query: { ...route.query, cycle: c } })
  }
  errorMsg.value = ''
  await loadPackages(c)
})

/** 下单 → 取支付二维码 → 打开支付弹窗。 */
async function createAndPay(order: Order) {
  const withQr = await billing.createQrcode(order.id, 'wechat')
  payOrder.value = withQr
}

async function buySubscription(p: Product) {
  errorMsg.value = ''
  buying.value = true
  try {
    const order = await billing.createSubscribeOrder(p.product_code)
    await createAndPay(order)
    toast('订单 ' + order.order_no + ' 已创建，请在弹窗中完成支付')
  } catch (e) {
    errorMsg.value = describeOrderError(e)
  } finally {
    buying.value = false
  }
}

async function buyPack(p: Product) {
  errorMsg.value = ''
  buying.value = true
  try {
    const order = await billing.createCreditPackOrder({ product_code: p.product_code })
    await createAndPay(order)
    toast('订单 ' + order.order_no + ' 已创建，请在弹窗中完成支付')
  } catch (e) {
    errorMsg.value = describeOrderError(e)
  } finally {
    buying.value = false
  }
}

async function buyCustom() {
  errorMsg.value = ''
  const points = Number(customPoints.value)
  if (!Number.isFinite(points) || points < MIN_CUSTOM_POINTS) {
    errorMsg.value = '自定义充值最少 ' + MIN_CUSTOM_POINTS + ' 积分（1 元）'
    return
  }
  buying.value = true
  try {
    const order = await billing.createCreditPackOrder({ points })
    await createAndPay(order)
    toast('订单 ' + order.order_no + ' 已创建，请在弹窗中完成支付')
  } catch (e) {
    errorMsg.value = describeOrderError(e)
  } finally {
    buying.value = false
  }
}

async function cancelSub() {
  errorMsg.value = ''
  cancelling.value = true
  try {
    const r = await billing.cancelSubscription()
    await loadSubscription()
    toast('已设置到期取消（' + r.product_code + '），本期权益仍然有效')
  } catch (e) {
    if (isNotFound(e)) {
      errorMsg.value = '当前没有生效中的订阅'
    } else {
      errorMsg.value = errText(e)
    }
  } finally {
    cancelling.value = false
  }
}

async function onPaid() {
  toast('支付成功，积分 / 订阅已生效')
  errorMsg.value = ''
  await loadSubscription()
}

async function onCancelled() {
  toast('订单已取消')
  errorMsg.value = ''
  await loadSubscription()
}

onMounted(async () => {
  await Promise.all([loadPackages('yearly'), loadPackages('monthly'), loadPacks(), loadSubscription()])
})
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">套餐与充值</h1>
        <div class="muted small">订阅会员套餐，或按积分充值 · 1 元 = {{ POINTS_PER_YUAN }} 积分</div>
      </div>
      <div class="head-right">
        <button class="btn btn-sm btn-ghost" :disabled="loading" @click="refresh">刷新</button>
      </div>
    </header>

    <div class="msg-wrap" data-testid="packages-msg">
      <div v-if="errorMsg" class="alert alert-error">
        <span>{{ errorMsg }}</span>
        <button class="btn btn-sm btn-ghost" type="button" @click="refresh">重试</button>
      </div>
    </div>

    <section class="card" data-testid="current-sub">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />当前订阅</h2>
        <span class="card-sub">
          {{ subscription ? (subscription.cancel_at_period_end ? '已设置到期取消' : '订阅生效中') : '暂无生效订阅' }}
        </span>
      </div>

      <div v-if="subscription" class="sub-info">
        <div class="info-item">
          <span class="muted small">档位</span>
          <b>{{ currentSubName }}</b>
        </div>
        <div class="info-item">
          <span class="muted small">周期</span>
          <b>{{ cycleLabel(subscription.billing_cycle) }}</b>
        </div>
        <div class="info-item">
          <span class="muted small">到期时间</span>
          <b>{{ formatTime(subscription.current_period_end) }}</b>
        </div>
        <div class="info-item">
          <span class="muted small">状态</span>
          <span class="pill" :class="subscription.cancel_at_period_end ? 'pill-off' : 'pill-ok'">
            {{ subscription.cancel_at_period_end ? '已设置到期取消' : '订阅生效中' }}
          </span>
        </div>
      </div>
      <div v-else class="empty">还没有生效中的订阅，购买任意档位后即可解锁对应模型与积分权益</div>

      <button class="btn btn-sm cancel-btn" data-testid="cancel-sub" :disabled="cancelling" @click="cancelSub">
        {{ cancelling ? '处理中…' : '取消订阅' }}
      </button>
    </section>

    <div class="cycle-tabs">
      <button
        class="tab"
        :class="{ on: cycle === 'yearly' }"
        data-testid="cycle-tab-yearly"
        @click="cycle = 'yearly'"
        @change="onCycleChange"
      >
        年付
      </button>
      <button
        class="tab"
        :class="{ on: cycle === 'monthly' }"
        data-testid="cycle-tab-monthly"
        @click="cycle = 'monthly'"
        @change="onCycleChange"
      >
        月付
      </button>
      <span class="mute-2 small">切换周期会同步到地址栏 ?cycle={{ cycle }}</span>
    </div>

    <SkeletonList v-if="loading" variant="cards" :count="5" />
    <EmptyState
      v-else-if="!packages.length"
      icon="▤"
      title="该周期暂无可购买的套餐"
      desc="换一个周期看看，或稍后再回来。"
    />
    <div v-else class="sub-grid">
      <div
        v-for="p in packages"
        :key="p.product_code"
        class="card sub-card"
        :class="{ hot: p.is_highlight }"
        data-testid="sub-card"
        :data-product-code="p.product_code"
      >
        <span v-if="p.is_highlight" class="pill pill-brand hot-tag">推荐</span>
        <div class="sub-name">{{ p.name }}</div>
        <div class="price">
          <span class="cur">¥</span>
          <b>{{ yuan(p.price_fen) }}</b>
          <s v-if="p.original_price_fen && p.original_price_fen > p.price_fen">¥{{ yuan(p.original_price_fen) }}</s>
        </div>
        <div class="muted small sub-cycle">{{ cycleLabel(p.billing_cycle) }}</div>
        <div class="credits">
          <span class="pill pill-brand">赠送 {{ p.credits }} 积分</span>
          <span v-if="p.credits_per_month" class="pill">每月 {{ p.credits_per_month }} 积分</span>
        </div>
        <ul class="features">
          <li v-for="(f, i) in p.features" :key="i">
            <span class="f-icon">{{ featureIcon(f) }}</span>
            <span>{{ featureText(f) }}</span>
          </li>
        </ul>
        <button
          class="btn btn-primary btn-block"
          data-testid="sub-buy"
          :data-product-code="p.product_code"
          :disabled="buying"
          @click="buySubscription(p)"
        >
          {{ buying ? '下单中…' : '立即订阅' }}
        </button>
      </div>
    </div>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />积分充值</h2>
        <span class="card-sub">1 元 = {{ POINTS_PER_YUAN }} 积分 · 自定义最低 {{ MIN_CUSTOM_POINTS }} 积分（1 元）</span>
      </div>

      <div class="pack-grid">
        <div
          v-for="p in packs"
          :key="p.product_code"
          class="pack-card"
          :class="{ hot: p.is_highlight }"
          data-testid="pack-card"
          :data-product-code="p.product_code"
        >
          <span v-if="p.is_highlight" class="pill pill-brand hot-tag">推荐</span>
          <div class="pack-name">{{ p.name }}</div>
          <div class="price">
            <span class="cur">¥</span>
            <b>{{ yuan(p.price_fen) }}</b>
            <s v-if="p.original_price_fen && p.original_price_fen > p.price_fen">¥{{ yuan(p.original_price_fen) }}</s>
          </div>
          <div class="pack-credits">{{ p.credits }} 积分</div>
          <button class="btn btn-primary btn-block" :disabled="buying" @click="buyPack(p)">
            {{ buying ? '下单中…' : '立即充值' }}
          </button>
        </div>
      </div>

      <hr class="sep">

      <div class="custom">
        <div class="field custom-field">
          <label class="label">自定义充值积分</label>
          <input
            v-model.number="customPoints"
            class="input"
            type="number"
            min="20"
            step="20"
            placeholder="例如 500"
            data-testid="custom-points"
          >
        </div>
        <div class="custom-side">
          <div class="small muted">应付金额</div>
          <div class="custom-price">¥{{ customAmount }}</div>
        </div>
        <button class="btn btn-primary" data-testid="custom-buy" :disabled="buying" @click="buyCustom">
          {{ buying ? '下单中…' : '立即充值' }}
        </button>
      </div>
    </section>

    <PaymentDialog
      v-if="payOrder"
      :order="payOrder"
      channel="wechat"
      @paid="onPaid"
      @close="payOrder = null"
      @cancelled="onCancelled"
    />
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.page-title { font-size: 18px; font-weight: 700; margin: 0; }
.head-right { display: flex; align-items: center; gap: 12px; }

.msg-wrap:empty { display: none; }

.sub-info {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 14px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
}

.cancel-btn { margin-top: 4px; }

.cycle-tabs { display: flex; align-items: center; gap: 10px; margin: 20px 0 14px; }

.tab {
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--text-dim);
  border-radius: 999px;
  padding: 6px 18px;
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  transition: border-color .15s ease, color .15s ease, background .15s ease;
}

.tab:hover { color: var(--text); }
.tab.on { background: rgba(91, 108, 255, .16); border-color: var(--brand-1); color: #dbe2ff; }

.sub-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 16px; }

.sub-card {
  position: relative;
  display: flex;
  flex-direction: column;
  padding: 18px;
}

.sub-card.hot {
  border-color: var(--brand-1);
  background: linear-gradient(160deg, rgba(91, 108, 255, .14), var(--panel));
  box-shadow: 0 10px 30px rgba(91, 108, 255, .18);
}

.hot-tag { position: absolute; top: 12px; right: 12px; }

.sub-name { font-size: 15px; font-weight: 600; }

.price { display: flex; align-items: baseline; gap: 6px; margin-top: 8px; }
.price .cur { font-size: 14px; color: var(--text-dim); }
.price b { font-size: 26px; font-weight: 700; }
.price s { font-size: 12px; color: var(--text-mute); }

.sub-cycle { margin-top: 2px; }

.credits { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }

.features { list-style: none; margin: 14px 0 16px; padding: 0; flex: 1; }
.features li { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; color: var(--text-dim); padding: 3px 0; }
.f-icon { color: var(--brand-1); width: 14px; flex: none; }

.pack-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }

.pack-card {
  position: relative;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pack-card.hot { border-color: var(--brand-1); background: linear-gradient(160deg, rgba(91, 108, 255, .14), var(--bg-soft)); }
.pack-name { font-size: 13px; color: var(--text-dim); }
.pack-credits { font-size: 13px; color: #c7d2fe; margin-bottom: 8px; }

.custom { display: flex; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.custom-field { flex: 1; min-width: 200px; margin-bottom: 0; }
.custom-side { padding-bottom: 2px; }
.custom-price { font-size: 20px; font-weight: 600; }

.pill-ok { background: rgba(52, 211, 153, .1); border-color: rgba(52, 211, 153, .32); color: #6ee7b7; }
.pill-off { color: var(--text-mute); }
</style>
