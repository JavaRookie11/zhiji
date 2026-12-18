// M2 充值订阅：套餐 / 当前订阅 / 订单 / 支付二维码 / mock 支付的接口封装。
// 金额单位统一为「分」，页面展示用 yuan() 转换；积分比例 1 元 = 20 积分。
import { errText, isApiError } from '~/composables/useApi'

export type BillingCycle = 'yearly' | 'monthly'
export type PayChannel = 'wechat' | 'alipay'
export type OrderType = 'subscribe' | 'credit_pack'

/** 1 元 = 20 积分（后端 points_per_fen = 0.2，与此一致）。 */
export const POINTS_PER_YUAN = 20
/** 自定义充值最低 1 元，即 20 积分。 */
export const MIN_CUSTOM_POINTS = 20

export interface ProductFeature {
  type?: string
  label?: string
}

export interface Product {
  product_code: string
  type: 'subscription' | 'credit_pack'
  tier_key: string | null
  name: string
  billing_cycle: BillingCycle | null
  price_fen: number
  original_price_fen: number | null
  credits: number
  credits_per_month: number | null
  features: Array<string | ProductFeature>
  is_highlight: boolean
  sort_order: number
}

export interface Subscription {
  product_code: string
  tier_key: string | null
  billing_cycle: BillingCycle | null
  status: string
  current_period_start: string | null
  current_period_end: string | null
  cancel_at_period_end: boolean
}

export interface Order {
  id: number
  order_no: string
  product_code: string
  product_snapshot: Record<string, any> | null
  order_type: OrderType | string
  amount_fen: number
  pay_channel: string | null
  trade_type: string | null
  qrcode_url: string | null
  qrcode_expires_at: string | null
  status: string
  expires_at: string | null
  paid_at: string | null
  created_at: string | null
}

export interface OrderPage {
  items: Order[]
  page: number
  page_size: number
}

export interface OrderStatus {
  order_no: string
  status: string
  paid_at: string | null
}

/* ------------------------------------------------------------------ 展示工具 */

/** 分 → 元（保留两位小数）。 */
export function yuan(fen: number | null | undefined): string {
  const n = Number(fen)
  if (!Number.isFinite(n)) return '0.00'
  return (n / 100).toFixed(2)
}

/** 积分 → 元文案（1 元 = 20 积分）。 */
export function pointsToYuanText(points: number | null | undefined): string {
  const n = Number(points)
  if (!Number.isFinite(n) || n <= 0) return '0.00'
  return (n / POINTS_PER_YUAN).toFixed(2)
}

/** ISO 时间 → YYYY-MM-DD HH:mm。 */
export function formatTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/** features 兼容字符串与 {type,label} 两种形态。 */
export function featureText(f: string | ProductFeature | null | undefined): string {
  if (!f) return ''
  if (typeof f === 'string') return f
  return f.label || ''
}

export function featureIcon(f: string | ProductFeature | null | undefined): string {
  if (!f) return '•'
  if (typeof f === 'string') return '•'
  const t = String(f.type || '').toLowerCase()
  if (t === 'featured') return '★'
  if (t === 'check') return '✓'
  return '•'
}

export function orderTypeLabel(t: string | null | undefined): string {
  return t === 'subscribe' ? '订阅' : '充值'
}

export function statusLabel(s: string | null | undefined): string {
  if (s === 'paid') return '已支付'
  if (s === 'closed') return '已关闭'
  if (s === 'pending') return '待支付'
  return s || '未知'
}

/** 订单状态对应的 pill 类名（pill-ok / pill-off 在各页面 scoped 样式里定义）。 */
export function statusPill(s: string | null | undefined): string {
  if (s === 'paid') return 'pill-ok'
  if (s === 'closed') return 'pill-off'
  return ''
}

/** 商品名：优先取 product_snapshot.name，取不到退回 product_code。 */
export function productName(o: Order | null | undefined): string {
  if (!o) return '—'
  const snap = o.product_snapshot || {}
  return snap.name || o.product_code || '—'
}

/** 统一的业务错误文案。 */
export function describeOrderError(e: unknown): string {
  if (isApiError(e)) {
    if (e.code === 43004) return '你有一笔订单尚未完成支付，请先去订单页支付或取消'
    if (e.code === 46002) return e.message || '已有生效中的订阅，暂不支持变更套餐'
    return e.message || '请求失败'
  }
  return errText(e)
}

/** 是否是「没有生效中的订阅」（后端 40002 / HTTP 404）。 */
export function isNotFound(e: unknown): boolean {
  return isApiError(e) && (e.code === 40002 || e.status === 404)
}

/* ------------------------------------------------------------------ 接口封装 */

export function useBilling() {
  const { request } = useApi()

  async function listPackages(cycle: BillingCycle): Promise<Product[]> {
    return request<Product[]>('/packages/list?cycle=' + cycle)
  }

  async function listCreditPacks(): Promise<Product[]> {
    return request<Product[]>('/packages/credit-packs')
  }

  async function getSubscription(): Promise<Subscription | null> {
    return request<Subscription | null>('/packages/subscription')
  }

  async function cancelSubscription(): Promise<{ product_code: string; cancel_at_period_end: boolean }> {
    return request('/packages/subscription/cancel', { method: 'POST' })
  }

  async function createSubscribeOrder(productCode: string): Promise<Order> {
    return request<Order>('/orders/subscribe', { method: 'POST', body: { product_code: productCode } })
  }

  async function createCreditPackOrder(payload: { product_code?: string; points?: number }): Promise<Order> {
    return request<Order>('/orders/credit-pack', { method: 'POST', body: payload })
  }

  async function listOrders(page = 1, pageSize = 20): Promise<OrderPage> {
    return request<OrderPage>('/orders/list?page=' + page + '&page_size=' + pageSize)
  }

  async function pendingOrders(): Promise<Order[]> {
    return request<Order[]>('/orders/pending')
  }

  async function getOrder(id: number): Promise<Order> {
    return request<Order>('/orders/' + id)
  }

  async function getOrderStatus(id: number): Promise<OrderStatus> {
    return request<OrderStatus>('/orders/' + id + '/status')
  }

  async function createQrcode(id: number, channel: PayChannel): Promise<Order> {
    return request<Order>('/orders/' + id + '/' + channel + '/qrcode', { method: 'POST' })
  }

  async function refreshQrcode(id: number): Promise<Order> {
    return request<Order>('/orders/' + id + '/refresh-qrcode', { method: 'POST' })
  }

  async function cancelOrder(id: number): Promise<Order> {
    return request<Order>('/orders/' + id + '/cancel', { method: 'POST' })
  }

  /** 仅 mock 支付通道可用，真实环境没有这个接口。 */
  async function mockPay(orderNo: string): Promise<any> {
    return request('/pay/mock/' + orderNo + '/paid', { method: 'POST' })
  }

  return {
    listPackages,
    listCreditPacks,
    getSubscription,
    cancelSubscription,
    createSubscribeOrder,
    createCreditPackOrder,
    listOrders,
    pendingOrders,
    getOrder,
    getOrderStatus,
    createQrcode,
    refreshQrcode,
    cancelOrder,
    mockPay
  }
}
