<script setup lang="ts">
import type { PropType } from 'vue'
import { errText } from '~/composables/useApi'
import {
  useBilling,
  yuan,
  statusLabel,
  statusPill,
  type Order,
  type PayChannel
} from '~/composables/useBilling'

const props = defineProps({
  order: { type: Object as PropType<Order>, required: true },
  channel: { type: String as PropType<PayChannel>, default: 'wechat' }
})

const emit = defineEmits(['paid', 'close', 'cancelled'])

const billing = useBilling()

const current = ref<Order>(props.order)
const channel = ref<PayChannel>(props.channel)
const qrUrl = ref<string | null>(props.order.qrcode_url || null)
const busy = ref(false)
const errorMsg = ref('')
const okMsg = ref('')

const nowTs = ref(Date.now())
let clockTimer: any = null

let pollTimer: any = null
let autoCloseTimer: any = null

const amountText = computed(() => '¥' + yuan(current.value.amount_fen))
const isPaid = computed(() => current.value.status === 'paid')
const grantedPoints = computed(() => Number((current.value.product_snapshot as any)?.credits || 0))

/** 支付倒计时（计划 §2.6.1：二维码 + 倒计时）。 */
const remainText = computed(() => {
  if (!current.value.expires_at) return ''
  const diff = new Date(current.value.expires_at).getTime() - nowTs.value
  if (Number.isNaN(diff)) return ''
  if (diff <= 0) return '已超时'
  const total = Math.floor(diff / 1000)
  const m = String(Math.floor(total / 60)).padStart(2, '0')
  const s = String(total % 60).padStart(2, '0')
  return m + ':' + s
})

function successText() {
  const points = grantedPoints.value
  const what = points > 0 ? '已发放 ' + points + ' 积分' : '已到账'
  return current.value.order_type === 'subscribe' ? '支付成功，' + what + '并开通订阅' : '支付成功，' + what
}

function stopPolling() {
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

async function loadQrcode(ch: PayChannel) {
  busy.value = true
  errorMsg.value = ''
  try {
    const o = await billing.createQrcode(current.value.id, ch)
    current.value = o
    qrUrl.value = o.qrcode_url
    channel.value = ch
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

async function onChannel(ch: PayChannel) {
  if (busy.value) return
  if (ch === channel.value && qrUrl.value) return
  await loadQrcode(ch)
}

function markPaid() {
  stopPolling()
  emit('paid')
  if (autoCloseTimer) clearTimeout(autoCloseTimer)
  autoCloseTimer = setTimeout(() => emit('close'), 3000)
}

async function poll() {
  pollTimer = null
  try {
    const s = await billing.getOrderStatus(current.value.id)
    if (s.status === 'paid') {
      okMsg.value = successText()
      markPaid()
      return
    }
    if (s.status === 'closed') {
      errorMsg.value = '订单已关闭（可能已超时），请重新下单'
      return
    }
  } catch {
    // 轮询失败不打断用户操作，下一轮继续
  }
  pollTimer = setTimeout(poll, 2000)
}

async function mockPay() {
  if (busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    await billing.mockPay(current.value.order_no)
    // 回读订单真实状态，避免停留在 pending
    const fresh = await billing.getOrder(current.value.id)
    current.value = fresh
    if (fresh.status === 'paid') {
      okMsg.value = successText() + '（mock 模拟通道）'
      markPaid()
    } else {
      errorMsg.value = '订单状态仍为 ' + fresh.status + '，请稍后重试'
    }
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

async function cancelOrder() {
  if (busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    const o = await billing.cancelOrder(current.value.id)
    current.value = o
    stopPolling()
    okMsg.value = '订单已取消'
    emit('cancelled')
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

watch(
  () => [props.order?.id, props.order?.qrcode_url],
  () => {
    current.value = props.order
    qrUrl.value = props.order.qrcode_url || null
  }
)

onMounted(async () => {
  if (!qrUrl.value) await loadQrcode(channel.value)
  clockTimer = setInterval(() => {
    nowTs.value = Date.now()
  }, 1000)
  pollTimer = setTimeout(poll, 2000)
})

onBeforeUnmount(() => {
  stopPolling()
  if (clockTimer) clearInterval(clockTimer)
  if (autoCloseTimer) clearTimeout(autoCloseTimer)
})
</script>

<template>
  <Teleport to="body">
    <div class="pay-mask" @click.self="emit('close')">
      <div class="pay-panel" data-testid="pay-dialog">
        <div class="pay-head">
          <div>
            <h3 class="pay-title">订单支付</h3>
            <div class="mono small muted">订单号 {{ current.order_no }}</div>
          </div>
          <span class="pill" :class="statusPill(current.status)">{{ statusLabel(current.status) }}</span>
        </div>

        <div class="pay-body">
          <div class="msg-box" data-testid="pay-msg">
            <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
            <div v-if="okMsg" class="alert alert-ok">{{ okMsg }}</div>
          </div>

          <div class="pay-amount">
            <span class="muted small">应付金额</span>
            <b class="amount">{{ amountText }}</b>
            <span v-if="current.expires_at" class="mute-2 small">
              支付剩余 <b class="countdown" data-testid="pay-countdown">{{ remainText }}</b>
            </span>
          </div>

          <div class="field">
            <label class="label">支付方式</label>
            <div class="channels">
              <button
                class="btn channel"
                :class="{ on: channel === 'wechat' }"
                data-testid="pay-channel-wechat"
                :disabled="busy"
                @click="onChannel('wechat')"
              >
                微信支付
              </button>
              <button
                class="btn channel"
                :class="{ on: channel === 'alipay' }"
                data-testid="pay-channel-alipay"
                :disabled="busy"
                @click="onChannel('alipay')"
              >
                支付宝
              </button>
            </div>
          </div>

          <div class="qr-wrap" data-testid="pay-qrcode">
            <div class="qr-placeholder">
              <span class="qr-hint">二维码占位</span>
              <span class="qr-sub">mock 通道返回唤起链接，未接入真实二维码图片</span>
            </div>
            <div class="qr-text mono small">{{ qrUrl || '支付链接未生成' }}</div>
            <div class="mute-2 small">
              通道 {{ current.pay_channel || channel }} · 交易类型 {{ current.trade_type || '—' }}
            </div>
          </div>

          <div class="pay-note small">
            当前为模拟支付（mock 通道），不会产生真实扣款；正式环境需替换为微信 / 支付宝真实二维码与回调。
          </div>
        </div>

        <div class="pay-foot">
          <button class="btn btn-sm btn-ghost" data-testid="pay-close" @click="emit('close')">关闭</button>
          <button
            class="btn btn-sm"
            data-testid="pay-cancel"
            :disabled="busy || isPaid"
            @click="cancelOrder"
          >
            取消订单
          </button>
          <button
            class="btn btn-sm btn-primary"
            data-testid="pay-mock"
            :disabled="busy || isPaid"
            @click="mockPay"
          >
            模拟支付成功（mock）
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.pay-mask {
  position: fixed;
  inset: 0;
  background: rgba(6, 8, 14, .72);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
  overflow-y: auto;
  z-index: 1000;
}

.pay-panel {
  width: 460px;
  max-width: 100%;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 24px 60px rgba(0, 0, 0, .45);
}

.pay-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
}

.pay-title { margin: 0 0 4px; font-size: 15px; font-weight: 600; }
.pay-body { padding: 18px 20px; }

.msg-box:empty { display: none; }

.pay-amount {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
  padding: 12px 14px;
  margin-bottom: 14px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
}

.amount { font-size: 22px; }
.countdown { color: #fbbf24; font-variant-numeric: tabular-nums; }

.channels { display: flex; gap: 10px; }
.channel { flex: 1; }
.channel.on { border-color: var(--brand-1); background: rgba(91, 108, 255, .16); color: #dbe2ff; }

.qr-wrap {
  margin-top: 4px;
  padding: 14px;
  border: 1px dashed var(--border);
  border-radius: 10px;
  background: var(--bg-soft);
}

.qr-placeholder {
  height: 132px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background:
    repeating-linear-gradient(45deg, rgba(91, 108, 255, .06) 0 10px, transparent 10px 20px),
    var(--panel-2);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  text-align: center;
}

.qr-hint { font-size: 13px; color: var(--text-dim); }
.qr-sub { font-size: 11px; color: var(--text-mute); padding: 0 12px; }
.qr-text { margin-top: 10px; color: #c7d2fe; word-break: break-all; }

.pay-note { margin-top: 12px; color: var(--text-mute); }

.pay-foot {
  padding: 14px 20px;
  border-top: 1px solid var(--border);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.pill-ok { background: rgba(52, 211, 153, .1); border-color: rgba(52, 211, 153, .32); color: #6ee7b7; }
.pill-off { color: var(--text-mute); }
</style>
