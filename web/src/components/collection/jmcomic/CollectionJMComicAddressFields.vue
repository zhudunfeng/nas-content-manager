<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, errorMessage, isAbort } from '../../../utils/api'
import { sessionGeneration } from '../../../stores/session'
import type { JMComicAddresses, JMComicAddressStatus } from '../../../features/collection/jmcomic/types'
import type { CollectionSource } from '../../../features/collection/types'

/** 漫画地址编辑器只读取当前来源和服务端默认值。 */
interface Props {
  /** 来源已经保存的完整地址。 */ addresses?: JMComicAddresses
  /** 服务端提供的锁定依赖默认地址。 */ defaults?: JMComicAddresses
  /** 保存期间禁止改动草稿。 */ disabled: boolean
  /** 已保存来源编号；新建来源不提供检测。 */ sourceId?: string
  /** 当前编辑依据的来源修订，拒绝其他修订的迟到检测。 */ sourceRevision?: number
  /** 上次由服务端记录的实际地址。 */ status?: JMComicAddressStatus
  /** 父表单没有未保存编辑时才可检测。 */ canRefresh: boolean
}
/** 多行地址草稿保留用户输入，提交时才规范化空白。 */
interface AddressDraft {
  /** API 主机，每行一个。 */ apiDomains: string
  /** 图床主机，每行一个。 */ imageDomains: string
  /** 网页主机，每行一个。 */ htmlDomains: string
  /** API 域名更新入口，每行一个。 */ domainServerUrls: string
  /** 网页跳转入口。 */ redirectUrl: string
  /** 地址发布页。 */ publicationUrl: string
  /** API 域名自动更新开关。 */ autoUpdateApi: boolean
  /** 图床自动更新开关。 */ autoUpdateImages: boolean
}
/** 列表字段限定为四个可编辑地址组。 */
type ListKey = 'apiDomains' | 'imageDomains' | 'htmlDomains' | 'domainServerUrls'
/** 一个地址组的中文表单说明。 */
interface AddressField {
  /** 固定字段名。 */ key: ListKey
  /** 中文标签。 */ label: string
  /** 具体用途与填写要求。 */ hint: string
}
const props = defineProps<Props>()
const emit = defineEmits<{ refreshing: [value: boolean] }>()
const initialized = ref<boolean>(false)
const refreshing = ref<boolean>(false)
const refreshError = ref<string>('')
const refreshFeedback = ref<string>('')
/** 观察结果独立于配置草稿，失败时保留上次成功事实。 */
const observed = ref<JMComicAddressStatus | undefined>(props.status)
/** 组件绑定的账号代次，账号切换后不再接收旧地址观察。 */
const generation: number = sessionGeneration()
let request: AbortController | null = null
let disposed: boolean = false
const draft = ref<AddressDraft>({ apiDomains: '', imageDomains: '', htmlDomains: '', domainServerUrls: '', redirectUrl: '', publicationUrl: '', autoUpdateApi: true, autoUpdateImages: true })
/** 只有地址草稿与已保存值完全一致时，检测才代表表单当前意图。 */
const addressDirty = computed<boolean>((): boolean => {
  const value: JMComicAddresses | undefined = props.addresses || props.defaults
  return !value || JSON.stringify(draft.value) !== JSON.stringify(toDraft(value))
})
const busy = computed<boolean>((): boolean => props.disabled || refreshing.value)
const fields: AddressField[] = [
  { key: 'apiDomains', label: 'API 域名', hint: '搜索、目录和下载元数据使用。每行一个主机或主机:端口，必填 1–8 个；不填写协议、路径或凭据。启用自动发现时可能由更新结果替换。' },
  { key: 'imageDomains', label: '图床域名', hint: '漫画图片请求使用。每行一个主机或主机:端口，必填 1–8 个；关闭图床自动更新后仅使用这里的候选。' },
  { key: 'htmlDomains', label: '网页域名', hint: '每行一个主机或主机:端口，最多 8 个。可留空，由网页跳转入口发现；当前搜索下载使用 API，填写此项不会切换客户端。' },
  { key: 'domainServerUrls', label: 'API 域名更新入口', hint: '每行一个完整 HTTPS 地址，最多 8 个；不能带凭据、查询参数或片段。启用 API 自动发现时至少填写一个。' },
]

/** 复制配置到独立草稿，避免编辑过程中改写来源快照。 */
function fillDraft(value: JMComicAddresses): void {
  draft.value = toDraft(value)
  initialized.value = true
}
/** 以固定字段顺序构造草稿，使改动判断不受服务器 JSON 字段顺序影响。 */
function toDraft(value: JMComicAddresses): AddressDraft {
  return { apiDomains: value.apiDomains.join('\n'), imageDomains: value.imageDomains.join('\n'), htmlDomains: value.htmlDomains.join('\n'), domainServerUrls: value.domainServerUrls.join('\n'), redirectUrl: value.redirectUrl, publicationUrl: value.publicationUrl, autoUpdateApi: value.autoUpdateApi, autoUpdateImages: value.autoUpdateImages }
}
/** 延迟到默认值到达后初始化一次，后续轮询不能覆盖未保存输入。 */
function initialize(): void {
  const value: JMComicAddresses | undefined = props.addresses || props.defaults
  if (!initialized.value && value) fillDraft(value)
}
/** 恢复服务端默认配置，仅修改草稿，保存来源后才生效。 */
function restoreDefaults(): void {
  if (!busy.value && props.defaults) fillDraft(props.defaults)
}
/** 展示服务器观察时间；不合法时间保留中性说明。 */
function observedTime(value: string): string {
  const time: Date = new Date(value)
  return Number.isNaN(time.getTime()) ? '时间未提供' : time.toLocaleString('zh-CN', { hour12: false })
}
/** 使用已保存来源显式刷新实际地址，绝不把结果写入配置草稿。 */
async function refreshAddresses(): Promise<void> {
  if (disposed || generation !== sessionGeneration() || busy.value || !props.sourceId || !props.canRefresh || addressDirty.value) return
  const controller: AbortController = new AbortController()
  request = controller
  refreshing.value = true
  emit('refreshing', true)
  refreshError.value = ''
  refreshFeedback.value = ''
  try {
    const result: { source: CollectionSource } = await api<{ source: CollectionSource }>(`/collection/sources/${encodeURIComponent(props.sourceId)}/jmcomic/addresses/refresh`, 'POST', {}, controller.signal)
    if (disposed || controller.signal.aborted || request !== controller || generation !== sessionGeneration()) return
    if (result.source.id !== props.sourceId || result.source.revision !== props.sourceRevision) throw new Error('来源配置已变化，请关闭后重新读取来源。')
    if (!result.source.jmcomicAddressStatus) throw new Error('执行端未返回实际地址，请保留上次结果并重试。')
    observed.value = result.source.jmcomicAddressStatus
    refreshFeedback.value = '已刷新执行端实际地址；填写的配置保持不变。'
    console.info('漫画来源实际地址已刷新')
  } catch (failure: unknown) {
    if (!isAbort(failure) && !disposed && request === controller && generation === sessionGeneration()) refreshError.value = errorMessage(failure)
  } finally {
    if (request === controller) { request = null; refreshing.value = false; emit('refreshing', false) }
  }
}
/** 关闭编辑器或账号切换时取消检测，清除旧账号观察和反馈。 */
function abortRefresh(): void {
  request?.abort()
  request = null
  refreshing.value = false
  observed.value = undefined
  refreshError.value = ''
  refreshFeedback.value = ''
  emit('refreshing', false)
}
/** 解析非空行，空白行不构成候选地址。 */
function splitLines(value: string): string[] {
  return value.split(/\r?\n/).map((entry: string): string => entry.trim()).filter((entry: string): boolean => entry !== '')
}
/** 核验主机与显式端口的基本格式，网络权限由服务端代理判断。 */
function validHost(value: string): boolean {
  if (!value || value.length > 253 || /[\s/\\?#@%]/.test(value)) return false
  try {
    const parsed: URL = new URL(`https://${value}`)
    if (parsed.username || parsed.password || !parsed.hostname) return false
    if (value.startsWith('[')) return /^\[[0-9a-f:]+\](?::\d{1,5})?$/i.test(value) && (!value.includes(']:') || Number(value.slice(value.lastIndexOf(':') + 1)) >= 1 && Number(value.slice(value.lastIndexOf(':') + 1)) <= 65535)
    if (!/^[a-z0-9.-]+(?::\d{1,5})?$/i.test(value)) return false
    const parts: string[] = value.split(':')
    if (parts[1] !== undefined && (Number(parts[1]) < 1 || Number(parts[1]) > 65535)) return false
    return (parts[0] || '').split('.').every((label: string): boolean => label.length >= 1 && label.length <= 63 && /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/i.test(label))
  } catch { return false }
}
/** 完整入口只允许 HTTPS，排除凭据、查询参数、片段与控制字符。 */
function validEndpoint(value: string): boolean {
  if (!value || value.length > 1024 || /[\s\\?#]/.test(value)) return false
  try {
    const parsed: URL = new URL(value)
    return value.startsWith('https://') && parsed.protocol === 'https:' && !parsed.username && !parsed.password && validHost(value.slice(8).split('/')[0] || '')
  } catch { return false }
}
/** 提交前核验四组地址及完整配置预算，后端仍执行权威校验。 */
function readAddresses(): JMComicAddresses {
  if (!initialized.value) throw new Error('漫画默认地址尚未读取成功，请关闭后刷新能力再编辑。')
  const value: JMComicAddresses = { ...draft.value, apiDomains: splitLines(draft.value.apiDomains), imageDomains: splitLines(draft.value.imageDomains), htmlDomains: splitLines(draft.value.htmlDomains), domainServerUrls: splitLines(draft.value.domainServerUrls), redirectUrl: draft.value.redirectUrl.trim(), publicationUrl: draft.value.publicationUrl.trim() }
  for (const field of fields) {
    const entries: string[] = value[field.key]
    const required: boolean = field.key === 'apiDomains' || field.key === 'imageDomains' || field.key === 'domainServerUrls' && value.autoUpdateApi
    if (entries.length > 8 || required && entries.length === 0) throw new Error(`${field.label}${required ? '必须填写 1–8 个地址' : '最多填写 8 个地址'}。`)
    if (new Set(entries.map((entry: string): string => entry.toLowerCase())).size !== entries.length) throw new Error(`${field.label}不能重复。`)
    if (entries.some((entry: string): boolean => !(field.key === 'domainServerUrls' ? validEndpoint(entry) : validHost(entry)))) throw new Error(`${field.label}格式无效，请按字段说明填写。`)
  }
  if (!validEndpoint(value.redirectUrl) || !validEndpoint(value.publicationUrl)) throw new Error('网页跳转入口和地址发布页必须是无凭据、查询参数或片段的完整 HTTPS 地址。')
  if (new TextEncoder().encode(JSON.stringify(value)).length > 8192) throw new Error('漫画地址配置总长度不能超过 8 KiB，请缩短地址或减少候选。')
  return value
}
watch((): JMComicAddresses | undefined => props.addresses || props.defaults, initialize, { immediate: true })
watch((): JMComicAddressStatus | undefined => props.status, (value: JMComicAddressStatus | undefined): void => {
  if (disposed || generation !== sessionGeneration() || !value) return
  if (!observed.value || Date.parse(value.updatedAt) >= Date.parse(observed.value.updatedAt)) observed.value = value
})
onMounted((): void => { window.addEventListener('session-changing', abortRefresh) })
onBeforeUnmount((): void => { disposed = true; abortRefresh(); window.removeEventListener('session-changing', abortRefresh) })
defineExpose({ readAddresses })
</script>

<template>
  <details class="collection-advanced jmcomic-address-fields">
    <summary>站点与图片地址配置</summary>
    <div class="collection-advanced-fields">
      <p class="field-hint">地址按当前来源保存。保存后新的搜索与预览立即生效，无需重启；已提交任务及重试沿用接受时的地址。所有网络请求继续受此来源的 NAS 私网授权约束。</p>
      <p v-if="!initialized" class="error-box" role="alert">漫画默认地址尚未读取成功，请关闭后刷新能力；已保存的地址不会被清空。</p>
      <section class="jmcomic-address-observed" aria-label="自动更新的实际地址" :aria-busy="refreshing">
        <h3>自动更新结果</h3>
        <p class="field-hint">以下显示执行端最近观察到的地址，与下方保存配置分开。搜索、预览或手动刷新成功后更新；不表示所有候选节点均已连通。</p>
        <template v-if="observed">
          <p class="field-hint">更新时间：<time :datetime="observed.updatedAt">{{ observedTime(observed.updatedAt) }}</time></p>
          <table class="jmcomic-address-table"><caption class="sr-only">最近一次执行端实际地址</caption><tbody><tr><th scope="row">实际 API 域名</th><td><ul><li v-for="domain in observed.addresses.apiDomains" :key="domain">{{ domain }}</li></ul></td></tr><tr><th scope="row">实际图床域名</th><td><ul><li v-for="domain in observed.addresses.imageDomains" :key="domain">{{ domain }}</li></ul></td></tr></tbody></table>
        </template>
        <p v-else class="field-hint">尚无已确认的自动更新结果。</p>
        <button v-if="sourceId" class="secondary-button collection-self-start" type="button" :disabled="busy || !initialized || !canRefresh || addressDirty" aria-describedby="jmcomic-address-refresh-hint" @click="refreshAddresses">{{ refreshing ? '正在刷新实际地址…' : '刷新自动更新结果' }}</button>
        <p id="jmcomic-address-refresh-hint" class="field-hint">{{ !sourceId ? '创建来源并保存后，可以刷新实际地址。' : addressDirty || !canRefresh ? '存在未保存的修改，请先保存来源，再刷新实际地址。' : '使用此来源已经保存的配置连接执行端；不会保存或覆盖当前表单。' }}</p>
        <p v-if="refreshError" class="error-box" role="alert">{{ refreshError }}<span v-if="observed">。上方保留上次成功观察的地址。</span></p>
        <p v-if="refreshFeedback" class="field-hint" role="status">{{ refreshFeedback }}</p>
      </section>
      <button class="secondary-button collection-self-start" type="button" :disabled="busy || !defaults" @click="restoreDefaults">恢复默认地址</button>
      <label class="collection-check"><input v-model="draft.autoUpdateApi" type="checkbox" :disabled="busy || !initialized" /><span>自动发现 API 域名<span class="field-hint">启用后从下方更新入口获取节点；关闭后仅使用填写的 API 域名。</span></span></label>
      <label class="collection-check"><input v-model="draft.autoUpdateImages" type="checkbox" :disabled="busy || !initialized" /><span>自动更新图床域名<span class="field-hint">启用后接纳 API 返回的新图床；关闭后使用填写的图床候选。</span></span></label>
      <label v-for="field in fields" :key="field.key" :for="`jmcomic-address-${field.key}`">{{ field.label }}<textarea :id="`jmcomic-address-${field.key}`" v-model="draft[field.key]" rows="3" maxlength="8192" :disabled="busy || !initialized" autocomplete="off" spellcheck="false" :aria-describedby="`jmcomic-address-${field.key}-hint`" /><span :id="`jmcomic-address-${field.key}-hint`" class="field-hint">{{ field.hint }}</span></label>
      <label for="jmcomic-address-redirect">网页跳转入口<input id="jmcomic-address-redirect" v-model="draft.redirectUrl" maxlength="1024" :disabled="busy || !initialized" autocomplete="off" spellcheck="false" aria-describedby="jmcomic-address-redirect-hint" /><span id="jmcomic-address-redirect-hint" class="field-hint">用于发现网页域名的完整 HTTPS 地址；不能带凭据、查询参数或片段。当前 API 搜索下载不会因此切换到网页客户端。</span></label>
      <label for="jmcomic-address-publication">地址发布页<input id="jmcomic-address-publication" v-model="draft.publicationUrl" maxlength="1024" :disabled="busy || !initialized" autocomplete="off" spellcheck="false" aria-describedby="jmcomic-address-publication-hint" /><span id="jmcomic-address-publication-hint" class="field-hint">网页地址发布页的完整 HTTPS 地址；不能带凭据、查询参数或片段。用于网页地址发现，不是 API 候选主机。</span></label>
    </div>
  </details>
</template>

<style scoped>
.jmcomic-address-fields textarea, .jmcomic-address-fields input { min-width: 0; }
.jmcomic-address-fields textarea { overflow-wrap: anywhere; }
.jmcomic-address-observed { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 14px; border: 1px solid var(--border); border-radius: 8px; }
.jmcomic-address-observed h3 { margin: 0; font-size: 14px; }
.jmcomic-address-observed p { margin: 0; }
.jmcomic-address-table { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 12px; }
.jmcomic-address-table th, .jmcomic-address-table td { padding: 8px 0; vertical-align: top; text-align: left; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
.jmcomic-address-table th { width: 105px; padding-right: 12px; font-weight: 500; }
.jmcomic-address-table ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 5px; }
@media (max-width: 400px) { .jmcomic-address-observed { padding: 10px; } .jmcomic-address-table th { width: 80px; } }
</style>
