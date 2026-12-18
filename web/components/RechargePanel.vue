<script setup lang="ts">
import { errText, isApiError } from '~/composables/useApi'

interface PackItem {
  product_code: string
  name: string
  price_fen: number
  original_price_fen: number | null
  credits: number
  is_highlight: boolean
}

interface OrderItem {
  id: number
  order_no: string
  amount_fen: number
  status: string
  qrcode_url: string | null
  expires_at: string | null
}

const emit = defineEmits<{ (e: 'paid'): void }>()

const { request } = useApi()

const packs = ref<PackItem[]>([])
const customPoints = ref<number | null>(200)
const order = ref<OrderItem | null>(null)
const qrcode = ref<string | null>(null)
const pendingOrders = ref<OrderItem[]>([])
const busy = ref(false)
const errorMsg = ref('')
const okMsg = ref('')

async function loadPacks() {
  try {
    packs.value = await request<PackItem[]>('/packages/credit-packs')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function loadPending() {
  try {
    pendingOrders.value = await request<OrderItem[]>('/orders/pending')
  } catch {
    pendingOrders.value = []
  }
}

async function createOrder(productCode?: string) {
  errorMsg.value = ''
  okMsg.value = ''
  qrcode.value = null
  order.value = null
  const body: Record<string, any> = productCode
    ? { product_code: productCode }
    : { points: Number(customPoints.value) }
  if (!productCode && (!body.points || body.points <= 0)) {
    errorMsg.value = '请输入要充值的积分数量'
    return
  }
  busy.value = true
  try {
    const created = await request<OrderItem>('/orders/subscribe', { method: 'POST', body })
    order.value = created
    const qr = await request<OrderItem>('/orders/' + created.id + '/wechat/qrcode', { method: 'POST' })
    order.value = qr
    qrcode.value = qr.qrcode_url
    okMsg.value = '订单已创建，请在 15 分钟内完成支付'
    await loadPending()
  } catch (e) {
    errorMsg.value = errText(e)
    if (isApiError(e) && e.code === 43004) {
      await loadPending()
      errorMsg.value = '你有一笔订单尚未完成支付，请先支付或取消（' + errText(e) + '）'
    }
  } finally {
    busy.value = false
  }
}

async function mockPay() {
  if (!order.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    await request('/pay/mock/' + order.value.order_no + '/paid', { method: 'POST' })
    // 回读订单真实状态，避免面板停留在 pending
    const fresh = await request<OrderItem>('/orders/' + order.value.id)
    order.value = fresh
    qrcode.value = fresh.qrcode_url
    okMsg.value = '支付成功，积分已到账'
    await loadPending()
    emit('paid')
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

async function cancelOrder(id: number) {
  busy.value = true
  errorMsg.value = ''
  try {
    await request('/orders/' + id + '/cancel', { method: 'POST' })
    okMsg.value = '订单已取消'
    if (order.value && order.value.id === id) {
      order.value = null
      qrcode.value = null
    }
    await loadPending()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

function yuan(fen: number) {
  return (fen / 100).toFixed(2)
}

onMounted(async () => {
  await loadPacks()
  await loadPending()
})
</script>

<template>
  <section class="card">
    <div class="card-head">
      <h2 class="card-title"><span class="dot" />充值</h2>
      <span class="card-sub">1 元 = 20 积分 · 最低 1 元</span>
    </div>

    <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
    <div v-if="okMsg" class="alert alert-ok">{{ okMsg }}</div>

    <div class="packs">
      <button
        v-for="p in packs"
        :key="p.product_code"
        class="pack"
        :class="{ hot: p.is_highlight }"
        :disabled="busy"
        @click="createOrder(p.product_code)"
      >
        <div class="pack-name">{{ p.name }}</div>
        <div class="pack-price">
          <b>¥{{ yuan(p.price_fen) }}</b>
          <s v-if="p.original_price_fen" class="mute-2">¥{{ yuan(p.original_price_fen) }}</s>
        </div>
        <div class="pack-credits">{{ p.credits }} 积分</div>
        <span v-if="p.is_highlight" class="pill pill-brand hot-tag">推荐</span>
      </button>
    </div>

    <hr class="sep">

    <div class="custom">
      <div class="field" style="flex: 1; margin-bottom: 0">
        <label class="label">自定义充值积分</label>
        <input v-model.number="customPoints" class="input" type="number" min="20" step="20" placeholder="例如 500">
      </div>
      <div class="custom-side">
        <div class="small muted">应付金额</div>
        <div class="custom-price">¥{{ customPoints && customPoints > 0 ? (customPoints / 20).toFixed(2) : '0.00' }}</div>
      </div>
      <button class="btn btn-primary" :disabled="busy" @click="createOrder()">下单</button>
    </div>

    <div v-if="order" class="pay-box">
      <div class="row" style="align-items: flex-start">
        <div>
          <div class="small muted">订单号</div>
          <div class="mono small">{{ order.order_no }}</div>
          <div class="small muted" style="margin-top: 6px">应付金额</div>
          <div class="mono">¥{{ yuan(order.amount_fen) }}</div>
          <div class="small mute-2" style="margin-top: 6px">状态：{{ order.status }}</div>
        </div>
        <div style="flex: 2">
          <div class="small muted">支付二维码（mock 通道返回的是唤起链接，不是图片）</div>
          <div class="qrcode mono small" style="word-break: break-all">{{ qrcode || '未生成' }}</div>
          <div class="tag-grid" style="margin-top: 12px">
            <button class="btn btn-primary btn-sm" :disabled="busy || !qrcode" @click="mockPay">模拟支付成功</button>
            <button class="btn btn-sm" :disabled="busy" @click="cancelOrder(order.id)">取消订单</button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="pendingOrders.length" class="pending">
      <div class="small muted" style="margin-bottom: 6px">待支付订单</div>
      <div v-for="o in pendingOrders" :key="o.id" class="pending-row">
        <span class="mono small">{{ o.order_no }}</span>
        <span class="muted small">¥{{ yuan(o.amount_fen) }}</span>
        <button class="btn btn-sm btn-ghost" :disabled="busy" @click="cancelOrder(o.id)">取消</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.packs { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
.pack {
  position: relative;
  text-align: left;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 14px;
  color: var(--text);
  cursor: pointer;
  font-family: inherit;
  transition: border-color .15s ease, transform .12s ease;
}
.pack:hover:not(:disabled) { border-color: var(--brand-1); transform: translateY(-2px); }
.pack.hot { border-color: var(--brand-1); background: linear-gradient(160deg, rgba(91,108,255,.14), var(--bg-soft)); }
.pack-name { font-size: 13px; color: var(--text-dim); }
.pack-price { display: flex; align-items: baseline; gap: 8px; margin-top: 6px; }
.pack-price b { font-size: 22px; }
.pack-price s { font-size: 12px; }
.pack-credits { margin-top: 4px; font-size: 13px; color: #c7d2fe; }
.hot-tag { position: absolute; top: 10px; right: 10px; }
.custom { display: flex; align-items: flex-end; gap: 16px; }
.custom-side { padding-bottom: 2px; }
.custom-price { font-size: 20px; font-weight: 600; }
.pay-box {
  margin-top: 16px;
  padding: 16px;
  border: 1px dashed var(--border);
  border-radius: var(--radius);
  background: var(--bg-soft);
}
.qrcode { margin-top: 6px; color: #c7d2fe; }
.pending { margin-top: 14px; }
.pending-row { display: flex; align-items: center; gap: 12px; padding: 6px 0; border-bottom: 1px solid var(--border-soft); }
</style>
