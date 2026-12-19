<script setup lang="ts">
import { errText } from '~/composables/useApi'
import {
  useBilling,
  yuan,
  formatTime,
  orderTypeLabel,
  statusLabel,
  statusPill,
  productName,
  describeOrderError,
  type Order
} from '~/composables/useBilling'

definePageMeta({ middleware: 'auth' })

const billing = useBilling()

const orders = ref<Order[]>([])
const pending = ref<Order[]>([])
const page = ref(1)
const pageSize = 20
const hasMore = ref(true)
const loading = ref(false)
const busy = ref(false)
const errorMsg = ref('')
const { toast } = useToast()
const payOrder = ref<Order | null>(null)

const pendingNos = computed(() => pending.value.map((o) => o.order_no).join('、'))

async function loadFirst() {
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await billing.listOrders(1, pageSize)
    orders.value = data.items || []
    page.value = 1
    hasMore.value = (data.items || []).length >= pageSize
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

async function loadMore() {
  if (loading.value || !hasMore.value) return
  loading.value = true
  try {
    const next = page.value + 1
    const data = await billing.listOrders(next, pageSize)
    orders.value = orders.value.concat(data.items || [])
    page.value = next
    hasMore.value = (data.items || []).length >= pageSize
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

async function loadPending() {
  try {
    pending.value = await billing.pendingOrders()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function refresh() {
  await Promise.all([loadFirst(), loadPending()])
}

/** 取订单 → 取支付二维码 → 打开支付弹窗。 */
async function pay(o: Order) {
  errorMsg.value = ''
  busy.value = true
  try {
    const fresh = await billing.getOrder(o.id)
    const withQr = await billing.createQrcode(fresh.id, 'wechat')
    payOrder.value = withQr
  } catch (e) {
    errorMsg.value = describeOrderError(e)
  } finally {
    busy.value = false
  }
}

async function cancel(o: Order) {
  errorMsg.value = ''
  busy.value = true
  try {
    await billing.cancelOrder(o.id)
    toast('订单 ' + o.order_no + ' 已取消')
    await refresh()
  } catch (e) {
    errorMsg.value = describeOrderError(e)
  } finally {
    busy.value = false
  }
}

async function onPaid() {
  toast('支付成功，积分 / 订阅已生效')
  errorMsg.value = ''
  await refresh()
}

async function onCancelled() {
  toast('订单已取消')
  errorMsg.value = ''
  await refresh()
}

onMounted(async () => {
  await refresh()
})
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">我的订单</h1>
        <div class="muted small">查看订阅与充值订单，待支付订单可继续支付或取消</div>
      </div>
      <div class="head-right">
        <button class="btn btn-sm btn-ghost" :disabled="loading" @click="refresh">刷新</button>
      </div>
    </header>

    <div class="msg-wrap" data-testid="orders-msg">
      <div v-if="errorMsg" class="alert alert-error">
        <span>{{ errorMsg }}</span>
        <button v-if="!orders.length" class="btn btn-sm btn-ghost" type="button" @click="refresh">重试</button>
      </div>
    </div>

    <div v-if="pending.length" class="pending-hint" data-testid="pending-hint">
      <div class="pending-text">
        <b>待支付订单</b>
        <span class="mono small">{{ pendingNos }}</span>
        <span class="mute-2 small">（未支付且未过期，请尽快完成支付）</span>
      </div>
      <button class="btn btn-sm btn-primary" data-testid="pending-pay" :disabled="busy" @click="pay(pending[0])">
        去支付
      </button>
    </div>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />订单列表</h2>
        <span class="card-sub">共 {{ orders.length }} 条</span>
      </div>

      <SkeletonList v-if="loading && !orders.length" variant="rows" :count="4" />
      <EmptyState
        v-else-if="!orders.length"
        icon="▤"
        title="还没有订单"
        desc="去「套餐」页订阅会员或按积分充值，订单会出现在这里。"
      >
        <NuxtLink to="/packages" class="btn btn-sm btn-primary">去选购套餐</NuxtLink>
      </EmptyState>
      <div v-else class="table-wrap">
        <table class="tbl">
          <thead>
            <tr>
              <th>订单号</th>
              <th>类型</th>
              <th>商品</th>
              <th>金额</th>
              <th>支付方式</th>
              <th>状态</th>
              <th>创建时间</th>
              <th>支付时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="o in orders" :key="o.id" data-testid="order-row" :data-order-no="o.order_no">
              <td class="mono small">{{ o.order_no }}</td>
              <td>{{ orderTypeLabel(o.order_type) }}</td>
              <td>{{ productName(o) }}</td>
              <td class="mono">¥{{ yuan(o.amount_fen) }}</td>
              <td class="small muted">{{ o.pay_channel === 'wechat' ? '微信' : o.pay_channel === 'alipay' ? '支付宝' : '—' }}</td>
              <td><span class="pill" :class="statusPill(o.status)">{{ statusLabel(o.status) }}</span></td>
              <td class="small muted">{{ formatTime(o.created_at) }}</td>
              <td class="small muted">{{ formatTime(o.paid_at) }}</td>
              <td>
                <div class="row-actions">
                  <button
                    v-if="o.status === 'pending'"
                    class="btn btn-sm btn-primary"
                    data-testid="order-pay"
                    :data-order-no="o.order_no"
                    :disabled="busy"
                    @click="pay(o)"
                  >
                    支付
                  </button>
                  <button
                    v-if="o.status === 'pending'"
                    class="btn btn-sm"
                    data-testid="order-cancel"
                    :data-order-no="o.order_no"
                    :disabled="busy"
                    @click="cancel(o)"
                  >
                    取消
                  </button>
                  <span v-if="o.status !== 'pending'" class="mute-2 small">—</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="more">
        <button v-if="hasMore" class="btn btn-sm" :disabled="loading" @click="loadMore">
          {{ loading ? '加载中…' : '加载更多' }}
        </button>
        <span v-else class="mute-2 small">没有更多了</span>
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

.pending-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 16px;
  margin-bottom: 16px;
  border-radius: var(--radius);
  border: 1px solid rgba(251, 191, 36, .32);
  background: rgba(251, 191, 36, .1);
  color: #fcd34d;
}

.pending-text { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.pending-text .mono { color: var(--text); }

.table-wrap { overflow-x: auto; }

.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
.tbl th {
  text-align: left;
  color: var(--text-mute);
  font-weight: 500;
  font-size: 12px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
.tbl td {
  padding: 9px 10px;
  border-bottom: 1px solid var(--border-soft);
  vertical-align: top;
  white-space: nowrap;
}

.row-actions { display: flex; gap: 6px; flex-wrap: wrap; }

.more { display: flex; justify-content: center; padding-top: 12px; }

.pill-ok { background: rgba(52, 211, 153, .1); border-color: rgba(52, 211, 153, .32); color: #6ee7b7; }
.pill-off { color: var(--text-mute); }
</style>
