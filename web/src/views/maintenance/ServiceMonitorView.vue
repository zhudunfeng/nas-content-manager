<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { formatSize } from '../../utils/format'
import { monitorStateLabel, type MonitorService, type MonitorSnapshot, type MonitorState, type MonitorStorage } from '../../features/maintenance/monitor'
import { sessionGeneration } from '../../stores/session'
import Icon from '../../components/shared/Icon.vue'

/** 从只读监控跳转到已有管理员日志查询页。 */
const emit = defineEmits<{ 'open-logs': [] }>()
/** 默认自动刷新间隔，避免频繁探测 NAS 和可选服务。 */
const refreshMilliseconds: number = 15000
/** 单次浏览器请求的等待上限，超时后保留上次采样。 */
const requestTimeoutMilliseconds: number = 12000
/** 服务端可要求更慢刷新，但不能让页面无限暂停或高频轮询。 */
const maximumRefreshMilliseconds: number = 300000
const snapshot = ref<MonitorSnapshot | null>(null)
const loading = ref<boolean>(false)
const failure = ref<string>('')
const autoRefresh = ref<boolean>(true)
/** 页面打开时绑定的账号代次，账号变化后立即废弃数据。 */
const generation: number = sessionGeneration()
let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let disposed: boolean = false
let resumeAfterRequest: boolean = false

const healthyServices = computed<number>((): number => snapshot.value?.services.filter((service: MonitorService): boolean => service.state === 'healthy').length ?? 0)
const enabledServices = computed<number>((): number => snapshot.value?.services.filter((service: MonitorService): boolean => service.state !== 'disabled').length ?? 0)
const attentionServices = computed<number>((): number => snapshot.value?.services.filter((service: MonitorService): boolean => service.state === 'warning' || service.state === 'error').length ?? 0)
const memoryPercent = computed<number | null>((): number | null => {
  const total: number | null | undefined = snapshot.value?.system.memoryTotalBytes
  const used: number | null | undefined = snapshot.value?.system.memoryUsedBytes
  return typeof total === 'number' && total > 0 && typeof used === 'number' && Number.isFinite(used) ? Math.max(0, Math.min(100, used / total * 100)) : null
})

/** 保留真实零值，未知容量与零可用空间使用不同文案。 */
function bytes(value: number | null): string {
  return value === null || !Number.isFinite(value) || value < 0 ? '未知' : value === 0 ? '0 B' : formatSize(value)
}

/** 将有效百分比限定在可展示范围，不把未知值转成零。 */
function percent(value: number | null): string {
  return value === null || !Number.isFinite(value) ? '未知' : `${Math.max(0, Math.min(100, value)).toFixed(1)}%`
}

/** 格式化本实例的运行时长，不根据浏览器时钟补造新采样。 */
function uptime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '未知'
  const minutes: number = Math.floor(seconds / 60)
  const days: number = Math.floor(minutes / 1440)
  const hours: number = Math.floor(minutes / 60) % 24
  return days > 0 ? `${days} 天 ${hours} 小时` : hours > 0 ? `${hours} 小时 ${minutes % 60} 分钟` : minutes > 0 ? `${minutes} 分钟` : `${Math.floor(seconds)} 秒`
}

/** 显示包含日期和秒数的采集时间，空值明确表示尚未观测。 */
function timestamp(value: string): string {
  if (!value) return '尚无记录'
  const date: Date = new Date(value)
  return Number.isNaN(date.getTime()) ? '未知' : date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
}

/** 按服务用途选取随应用发布的本地图标。 */
function serviceIcon(service: MonitorService): string {
  return service.id === 'nas' ? 'monitor' : service.id === 'sqlite' ? 'storage' : service.id === 'qbittorrent' ? 'download' : service.id === 'torrent-search' ? 'search' : 'collection'
}

/** 按存储配置用途展示中文标签，未知用途保持一般目录。 */
function storageKind(storage: MonitorStorage): string {
  const labels: Record<string, string> = { data: '业务数据', 'media-root': '授权媒体根', library: '媒体库', download: '下载目录', upload: '上传目录' }
  return labels[storage.kind] ?? '配置目录'
}

/** 只为已有可靠采样的容量显示进度，零值仍是有效采样。 */
function validPercent(value: number | null): boolean {
  return value !== null && Number.isFinite(value) && value >= 0 && value <= 100
}

/** 标记需要关注的真实服务或容量状态。 */
function needsAttention(state: MonitorState): boolean {
  return state === 'warning' || state === 'error'
}

/** 确认请求仍属于当前挂载页面与账号；超时错误另行处理。 */
function ownsRequest(request: AbortController): boolean {
  return !disposed && generation === sessionGeneration() && controller === request
}

/** 只有完成当前请求后才安排下一轮，避免慢服务造成探测重入。 */
function scheduleRefresh(): void {
  clearTimeout(timer)
  if (disposed || generation !== sessionGeneration() || !autoRefresh.value || document.hidden || controller) return
  const suggested: number = (snapshot.value?.refreshAfterSeconds ?? 0) * 1000
  const interval: number = Number.isFinite(suggested) ? Math.min(maximumRefreshMilliseconds, Math.max(refreshMilliseconds, suggested)) : refreshMilliseconds
  timer = setTimeout((): void => { void refresh() }, interval)
}

/** 读取真实监控快照，故障保留原采样并明确提示，不显示伪造健康。 */
async function refresh(): Promise<void> {
  if (disposed || generation !== sessionGeneration() || document.hidden || controller) return
  clearTimeout(timer)
  const request: AbortController = new AbortController()
  controller = request
  loading.value = true
  let timedOut: boolean = false
  const timeout: ReturnType<typeof setTimeout> = setTimeout((): void => { timedOut = true; request.abort() }, requestTimeoutMilliseconds)
  try {
    const result: MonitorSnapshot = await api<MonitorSnapshot>('/monitor', 'GET', undefined, request.signal)
    // 取消或切换页面后的成功响应也必须忽略，不能依赖 fetch 一定及时中止。
    if (!ownsRequest(request) || request.signal.aborted) return
    snapshot.value = result
    failure.value = ''
  } catch (error: unknown) {
    if (!ownsRequest(request) || document.hidden) return
    if (timedOut) failure.value = '读取监控超时，请检查连接后重试。'
    else if (!isAbort(error)) failure.value = errorMessage(error)
  } finally {
    clearTimeout(timeout)
    if (controller === request) {
      controller = null
      if (!disposed && generation === sessionGeneration()) {
        loading.value = false
        // 隐藏后立即返回页面时，先等旧请求退出，再开始新一轮。
        if (resumeAfterRequest && autoRefresh.value && !document.hidden) {
          resumeAfterRequest = false
          void refresh()
        } else {
          resumeAfterRequest = false
          scheduleRefresh()
        }
      }
    }
  }
}

/** 切换自动刷新只影响后续读取，手动刷新始终保留。 */
function toggleAutomatic(): void {
  clearTimeout(timer)
  if (autoRefresh.value && !document.hidden && !controller) void refresh()
}

/** 隐藏页面时释放请求和计时器，重新可见后按自动刷新选择恢复。 */
function visibilityChanged(): void {
  clearTimeout(timer)
  if (document.hidden) {
    resumeAfterRequest = false
    controller?.abort()
  } else if (autoRefresh.value) {
    if (controller) resumeAfterRequest = true
    else void refresh()
  }
}

/** 账号切换或页面退出时同步撤销请求，清除所有管理员观测数据。 */
function dispose(): void {
  disposed = true
  clearTimeout(timer)
  resumeAfterRequest = false
  controller?.abort()
  snapshot.value = null
  failure.value = ''
  loading.value = false
}

onMounted((): void => {
  document.addEventListener('visibilitychange', visibilityChanged)
  window.addEventListener('session-changing', dispose)
  void refresh()
})
onBeforeUnmount((): void => {
  dispose()
  document.removeEventListener('visibilitychange', visibilityChanged)
  window.removeEventListener('session-changing', dispose)
})
</script>

<template>
  <section class="service-monitor" aria-labelledby="service-monitor-title">
    <div class="monitor-heading">
      <div class="monitor-heading-copy"><h2 id="service-monitor-title">运行概览</h2><p>查看服务连接与存储余量，及时发现需要处理的问题。</p></div>
      <div class="monitor-controls">
        <button class="secondary-button" type="button" @click="emit('open-logs')"><Icon name="logs" :size="17" />查看服务日志</button>
        <label class="monitor-auto"><input v-model="autoRefresh" type="checkbox" @change="toggleAutomatic" /><span>自动刷新</span></label>
        <button class="secondary-button" type="button" aria-label="刷新监控" :disabled="loading" @click="refresh"><Icon name="refresh" :size="17" />{{ loading ? '读取中…' : '刷新' }}</button>
      </div>
    </div>

    <div class="monitor-sample-note"><span class="monitor-live-dot" :class="{ 'monitor-live-paused': !autoRefresh || failure }" aria-hidden="true" /><p>{{ autoRefresh ? '每 15 秒自动刷新，页面隐藏时暂停' : '自动刷新已暂停，可手动读取' }}<span v-if="snapshot"> · 采集于 <time :datetime="snapshot.collectedAt">{{ timestamp(snapshot.collectedAt) }}</time></span></p></div>
    <div v-if="failure" class="error-box monitor-error" role="alert"><div><strong>{{ snapshot ? '监控未能刷新，以下保留上次采样' : '暂时无法读取监控' }}</strong><p>{{ failure }}</p><p v-if="snapshot">以下状态来自 {{ timestamp(snapshot.collectedAt) }}，当前情况尚未确认。</p></div><button class="secondary-button" type="button" :disabled="loading" @click="refresh">重新读取</button></div>
    <div v-if="!snapshot && loading" class="monitor-loading" role="status"><span class="loader" />正在采集服务与存储状态…</div>

    <template v-if="snapshot">
      <div class="monitor-overview" :class="{ 'monitor-stale': failure }">
        <article class="monitor-metric"><div class="monitor-metric-label"><Icon name="clock" :size="19" /><span>本次持续运行</span></div><strong>{{ uptime(snapshot.uptimeSeconds) }}</strong><p>启动于 {{ timestamp(snapshot.startedAt) }}</p></article>
        <article class="monitor-metric"><div class="monitor-metric-label"><Icon name="cpu" :size="19" /><span>CPU 使用率</span></div><strong>{{ snapshot.system.cpuPercent === null ? '采样中 / 未知' : percent(snapshot.system.cpuPercent) }}</strong><p>{{ snapshot.system.logicalCpus }} 个可见逻辑处理器 · {{ snapshot.system.os }} / {{ snapshot.system.arch }}</p></article>
        <article class="monitor-metric"><div class="monitor-metric-label"><Icon name="memory" :size="19" /><span>内存使用率</span></div><strong>{{ percent(memoryPercent) }}</strong><p>已用 {{ bytes(snapshot.system.memoryUsedBytes) }} / {{ bytes(snapshot.system.memoryTotalBytes) }}</p></article>
        <article class="monitor-metric"><div class="monitor-metric-label"><Icon name="monitor" :size="19" /><span>服务观测</span></div><strong>{{ healthyServices }}<small> / {{ enabledServices }} 正常</small></strong><p>{{ attentionServices ? `${attentionServices} 项需要注意` : '详细连接状态见下方服务卡片' }}</p></article>
      </div>

      <div class="monitor-scope"><Icon name="info" :size="18" /><div><p>{{ snapshot.system.scope }}</p><p>应用进程堆内存 {{ bytes(snapshot.system.processHeapBytes) }} · {{ snapshot.system.goroutines }} 个 Go 协程 · 可用内存 {{ bytes(snapshot.system.memoryAvailableBytes) }}</p></div></div>
      <ul v-if="snapshot.warnings.length" class="monitor-warnings" aria-label="采集提示"><li v-for="(warning, index) in snapshot.warnings" :key="index"><Icon name="warning" :size="16" /><span>{{ warning }}</span></li></ul>

      <section class="monitor-section" aria-labelledby="monitor-services-title">
        <div class="monitor-section-heading"><div><h2 id="monitor-services-title">服务状态</h2><p>只读检查当前应用及固定依赖，已配置不代表实时在线。</p></div><span class="monitor-section-count">{{ snapshot.services.length }} 项观测</span></div>
        <div v-if="snapshot.services.length" class="monitor-service-grid" :class="{ 'monitor-stale': failure }">
          <article v-for="service in snapshot.services" :key="service.id" class="monitor-service-card" :data-service-id="service.id">
            <div class="monitor-card-heading"><span class="monitor-card-icon"><Icon :name="serviceIcon(service)" :size="23" /></span><span class="monitor-state" :class="[`monitor-state-${service.state}`, { 'monitor-state-stale': failure }]"><span aria-hidden="true" />{{ failure ? '待重新确认' : monitorStateLabel(service.state) }}</span></div>
            <h3>{{ service.name }}</h3><p class="monitor-service-message">{{ service.message }}</p>
            <dl class="monitor-service-times"><div><dt>状态观测</dt><dd>{{ timestamp(service.observedAt) }}</dd></div><div><dt>最近成功</dt><dd>{{ timestamp(service.lastSuccessAt) }}</dd></div></dl>
          </article>
        </div>
        <div v-else class="monitor-empty"><Icon name="info" /><p>本次未返回服务观测，请稍后刷新。</p></div>
      </section>

      <section class="monitor-section" aria-labelledby="monitor-storage-title">
        <div class="monitor-section-heading"><div><h2 id="monitor-storage-title">存储空间</h2><p>显示各目录所在文件系统的容量；同一存储卷的容量不相加，并非目录自身占用。</p></div><span class="monitor-section-count">{{ snapshot.storage.length }} 个目录</span></div>
        <div v-if="snapshot.storage.length" class="monitor-storage-list" :class="{ 'monitor-stale': failure }">
          <article v-for="storage in snapshot.storage" :key="storage.id" class="monitor-storage-card" :data-storage-id="storage.id">
            <div class="monitor-storage-heading"><span class="monitor-card-icon"><Icon name="storage" :size="23" /></span><div class="monitor-storage-copy"><h3>{{ storage.label }}</h3><p>{{ storageKind(storage) }}</p></div><span class="monitor-state" :class="[`monitor-state-${storage.state}`, { 'monitor-state-stale': failure }]"><span aria-hidden="true" />{{ failure ? '上次采样' : monitorStateLabel(storage.state) }}</span></div>
            <p class="monitor-storage-path">{{ storage.path }}</p>
            <div class="monitor-capacity-heading"><span>已用 {{ bytes(storage.usedBytes) }}<span class="monitor-capacity-total"> / {{ bytes(storage.totalBytes) }}</span></span><strong>{{ percent(storage.usedPercent) }}</strong></div>
            <meter v-if="validPercent(storage.usedPercent)" class="monitor-capacity-meter" :class="{ 'monitor-capacity-warning': needsAttention(storage.state) }" min="0" max="100" :value="storage.usedPercent ?? 0" :aria-label="`${storage.label}所在文件系统已用空间`">{{ percent(storage.usedPercent) }}</meter><div v-else class="monitor-capacity-unknown" aria-hidden="true" />
            <div class="monitor-storage-footer"><span>当前可用 <strong>{{ bytes(storage.availableBytes) }}</strong></span><span>文件系统总容量 {{ bytes(storage.totalBytes) }}</span></div>
            <p v-if="storage.message" class="monitor-storage-message" :class="{ 'monitor-message-attention': needsAttention(storage.state) }">{{ storage.message }}</p>
          </article>
        </div>
        <div v-else class="monitor-empty"><Icon name="folder" /><p>本次没有可展示的存储目录，请检查配置或重新读取。</p></div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.service-monitor { display: grid; gap: 22px; min-width: 0; }
.monitor-heading, .monitor-section-heading { display: flex; align-items: center; justify-content: space-between; gap: 18px; }
.monitor-heading-copy, .monitor-section-heading > div { min-width: 0; }
.monitor-heading p, .monitor-section-heading p { color: var(--muted); font-size: 13px; margin-top: 5px; }
.monitor-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 14px; flex-shrink: 0; }
.monitor-auto { flex-direction: row; align-items: center; gap: 9px; min-height: 44px; cursor: pointer; color: var(--muted); font-size: 13px; white-space: nowrap; }
.monitor-auto input { width: 18px; height: 18px; min-height: 18px; padding: 0; margin: 0; accent-color: var(--accent); }
.monitor-sample-note { display: flex; align-items: flex-start; gap: 8px; color: var(--faint); font-size: 12px; margin-top: -12px; }
.monitor-live-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); margin-top: 7px; flex: 0 0 auto; }
.monitor-live-paused { background: var(--muted); }
.monitor-loading { display: flex; align-items: center; justify-content: center; gap: 12px; min-height: 220px; color: var(--muted); border: 1px dashed var(--border); border-radius: 12px; }
.monitor-error { display: flex; align-items: center; justify-content: space-between; gap: 18px; }
.monitor-error > div { min-width: 0; }
.monitor-error strong { font-weight: 600; }
.monitor-error p { font-size: 13px; }
.monitor-error button { flex-shrink: 0; }
.monitor-overview { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.monitor-metric { min-width: 0; padding: 20px; border: 1px solid var(--border); background: var(--surface); border-radius: 12px; }
.monitor-metric-label { display: flex; align-items: center; gap: 9px; color: var(--muted); font-size: 13px; }
.monitor-metric-label svg { color: var(--accent); }
.monitor-metric > strong { display: block; font-size: clamp(23px, 2.1vw, 30px); line-height: 1.35; font-weight: 600; letter-spacing: -.035em; margin: 16px 0 8px; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.monitor-metric > strong small { color: var(--muted); font-size: 13px; font-weight: 400; letter-spacing: 0; }
.monitor-metric p { color: var(--faint); font-size: 11px; line-height: 1.7; overflow-wrap: anywhere; }
.monitor-scope { display: flex; align-items: flex-start; gap: 10px; padding: 14px 16px; border-radius: 10px; background: var(--surface-subtle); border: 1px solid var(--line); color: var(--muted); font-size: 12px; }
.monitor-scope svg { margin-top: 2px; color: var(--accent); }
.monitor-scope p + p { margin-top: 4px; color: var(--faint); }
.monitor-warnings { display: grid; gap: 8px; padding: 0; margin: -8px 0 0; list-style: none; color: var(--warning); font-size: 12px; }
.monitor-warnings li { display: flex; align-items: flex-start; gap: 8px; }
.monitor-warnings svg { margin-top: 3px; }
.monitor-section { display: grid; gap: 17px; min-width: 0; }
.monitor-section + .monitor-section { margin-top: 6px; }
.monitor-section-count { flex-shrink: 0; color: var(--faint); font-size: 12px; }
.monitor-service-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.monitor-service-card { min-width: 0; border: 1px solid var(--border); border-radius: 12px; padding: 18px; background: var(--surface); }
.monitor-card-heading { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 16px; }
.monitor-card-icon { display: inline-flex; align-items: center; justify-content: center; width: 42px; height: 42px; background: var(--accent-soft); color: var(--accent); border-radius: 11px; flex: 0 0 auto; }
.monitor-state { display: inline-flex; align-items: center; justify-content: center; gap: 6px; color: var(--muted); border: 1px solid var(--line); border-radius: 20px; padding: 4px 9px; font-size: 11px; line-height: 1.5; white-space: nowrap; }
.monitor-state > span { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.monitor-state-healthy { color: var(--accent); border-color: var(--accent-soft); background: var(--accent-soft); }
.monitor-state-warning { color: var(--warning); }
.monitor-state-error { color: var(--danger); border-color: var(--danger-soft); background: var(--danger-soft); }
.monitor-state-stale { color: var(--muted); border-color: var(--line); background: var(--surface-subtle); }
.monitor-service-card h3, .monitor-storage-card h3 { font-size: 15px; line-height: 1.5; }
.monitor-service-message { color: var(--muted); font-size: 12px; line-height: 1.8; margin-top: 7px; min-height: 44px; overflow-wrap: anywhere; }
.monitor-service-times { display: grid; gap: 6px; border-top: 1px solid var(--line); padding-top: 12px; margin: 14px 0 0; font-size: 11px; color: var(--faint); }
.monitor-service-times > div { display: flex; justify-content: space-between; gap: 8px; }
.monitor-service-times dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }
.monitor-storage-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.monitor-storage-card { min-width: 0; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 20px; }
.monitor-storage-heading { display: flex; align-items: center; gap: 12px; }
.monitor-storage-copy { min-width: 0; flex: 1; }
.monitor-storage-copy p { font-size: 11px; color: var(--faint); margin-top: 3px; }
.monitor-storage-path { padding: 10px 12px; background: var(--surface-subtle); border: 1px solid var(--line); border-radius: 7px; font-family: Consolas, monospace; font-size: 11px; line-height: 1.7; color: var(--muted); overflow-wrap: anywhere; word-break: break-word; margin: 16px 0; }
.monitor-capacity-heading { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 8px; font-size: 13px; font-variant-numeric: tabular-nums; }
.monitor-capacity-heading strong { font-size: 15px; font-weight: 500; }
.monitor-capacity-total { color: var(--faint); font-size: 12px; }
.monitor-capacity-meter, .monitor-capacity-unknown { display: block; width: 100%; height: 7px; border: 0; border-radius: 8px; background: var(--surface-hover); margin: 12px 0; overflow: hidden; }
.monitor-capacity-meter { appearance: none; }
.monitor-capacity-meter::-webkit-meter-bar { border: 0; border-radius: 8px; background: var(--surface-hover); height: 7px; }
.monitor-capacity-meter::-webkit-meter-optimum-value { background: var(--accent); border-radius: 8px; }
.monitor-capacity-meter::-moz-meter-bar { background: var(--accent); border-radius: 8px; }
.monitor-capacity-warning::-webkit-meter-optimum-value { background: var(--warning); }
.monitor-capacity-warning::-moz-meter-bar { background: var(--warning); }
.monitor-capacity-unknown { background: repeating-linear-gradient(115deg, var(--surface-hover), var(--surface-hover) 6px, var(--surface-subtle) 6px, var(--surface-subtle) 12px); }
.monitor-storage-footer { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 5px 12px; font-size: 11px; color: var(--faint); }
.monitor-storage-footer strong { color: var(--text); font-weight: 500; }
.monitor-storage-message { margin-top: 12px; padding-top: 11px; border-top: 1px solid var(--line); font-size: 11px; color: var(--faint); }
.monitor-message-attention { color: var(--warning); }
.monitor-empty { display: flex; align-items: center; justify-content: center; gap: 10px; border: 1px dashed var(--border); border-radius: 12px; min-height: 100px; color: var(--muted); font-size: 13px; padding: 20px; }
.monitor-stale { opacity: .75; }
@media (max-width: 1200px) {
  .monitor-heading { align-items: flex-start; flex-direction: column; }
  .monitor-overview { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .monitor-service-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 700px) {
  .service-monitor { gap: 20px; }
  .monitor-heading { align-items: flex-start; flex-direction: column; gap: 12px; }
  .monitor-controls { justify-content: space-between; width: 100%; }
  .monitor-sample-note { margin-top: -7px; }
  .monitor-overview, .monitor-service-grid, .monitor-storage-list { grid-template-columns: minmax(0, 1fr); }
  .monitor-metric { padding: 18px; }
  .monitor-metric > strong { font-size: 27px; margin-top: 12px; }
  .monitor-section-heading { align-items: flex-start; }
  .monitor-section-count { margin-top: 5px; }
  .monitor-storage-card { padding: 17px; }
  .monitor-error { flex-direction: column; align-items: flex-start; gap: 12px; }
  .monitor-storage-heading { flex-wrap: wrap; }
  .monitor-service-times > div { flex-wrap: wrap; }
}
</style>
