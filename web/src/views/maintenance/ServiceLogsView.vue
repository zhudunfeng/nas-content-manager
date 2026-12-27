<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import { defaultServiceLogFilters, serviceLogLevelLabel, serviceLogPageSize, serviceLogParameters, serviceLogSourceNames, serviceLogSourceStateLabel, validServiceLogTraceId, type ServiceLogEntry, type ServiceLogFilters, type ServiceLogResult, type ServiceLogSourceID } from '../../features/maintenance/serviceLogs'
import Icon from '../../components/shared/Icon.vue'
import ServiceLogSettings from '../../components/maintenance/ServiceLogSettings.vue'

/** 用户主动开启后每十五秒刷新一次，默认不轮询日志。 */
const refreshMilliseconds: number = 15000
/** 单轮聚合请求的浏览器等待上限，失败不抹掉上次结果。 */
const timeoutMilliseconds: number = 12000
const draft = ref<ServiceLogFilters>(defaultServiceLogFilters())
const applied = ref<ServiceLogFilters>(defaultServiceLogFilters())
/** 成功结果所使用的条件，失败后不得用新条件冒充旧快照范围。 */
const resultFilters = ref<ServiceLogFilters>(defaultServiceLogFilters())
const result = ref<ServiceLogResult | null>(null)
const loading = ref<boolean>(false)
const filterError = ref<string>('')
const requestError = ref<string>('')
const failureTraceId = ref<string>('')
const automatic = ref<boolean>(false)
const page = ref<number>(1)
const resultHeading = ref<HTMLHeadingElement | null>(null)
/** 当前组件仅接受挂载时账号的数据。 */
const generation: number = sessionGeneration()
let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let disposed: boolean = false
let resumeAfterRequest: boolean = false

const pages = computed<number>((): number => Math.max(1, Math.ceil((result.value?.entries.length ?? 0) / serviceLogPageSize)))
const visibleEntries = computed<ServiceLogEntry[]>((): ServiceLogEntry[] => result.value?.entries.slice((page.value - 1) * serviceLogPageSize, page.value * serviceLogPageSize) ?? [])
const pendingFilters = computed<boolean>((): boolean => JSON.stringify(draft.value) !== JSON.stringify(applied.value))
const partialSources = computed<number>((): number => result.value?.sources.filter((source): boolean => source.state === 'unavailable' || source.state === 'unsupported').length ?? 0)
const appliedDescription = computed<string>((): string => {
  const periods: Record<ServiceLogFilters['period'], string> = { '15m': '最近 15 分钟', '1h': '最近 1 小时', '24h': '最近 24 小时', all: '全部有限留存', custom: '自定义时间' }
  return `${resultFilters.value.source === 'all' ? '全部来源' : sourceName(resultFilters.value.source)} · ${resultFilters.value.level === 'all' ? '全部级别' : `${serviceLogLevelLabel(resultFilters.value.level)}（精确级别）`} · ${periods[resultFilters.value.period]}`
})

/** 格式化实际日志时间，保留秒数，不根据浏览器时间推算历史。 */
function dateTime(value: string): string {
  if (!value) return '暂无记录'
  const date: Date = new Date(value)
  return Number.isNaN(date.getTime()) ? '未知时间' : date.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
}

/** 优先采用服务端来源名称，不把未知来源解释成已接入服务。 */
function sourceName(id: string): string {
  return result.value?.sources.find((source): boolean => source.id === id)?.name ?? serviceLogSourceNames[id as ServiceLogSourceID] ?? '未知来源'
}

/** 为展开区生成稳定字段顺序，只显示已清理文本。 */
function entryFields(entry: ServiceLogEntry): [string, string][] {
  return Object.entries(entry.fields).sort(([left]: [string, string], [right]: [string, string]): number => left.localeCompare(right))
}

/** 只有仍拥有当前请求的页面和账号才能修改显示内容。 */
function owns(request: AbortController): boolean {
  return !disposed && generation === sessionGeneration() && controller === request
}

/** 当前读取结束后再排下一轮，避免慢来源导致自动请求累积。 */
function schedule(): void {
  clearTimeout(timer)
  if (disposed || generation !== sessionGeneration() || document.hidden || !automatic.value || controller) return
  timer = setTimeout((): void => { void load(applied.value) }, refreshMilliseconds)
}

/** 按已验证条件读取有界快照；新查询取消旧查询，并隔离迟到成功和失败。 */
async function load(filters: ServiceLogFilters): Promise<void> {
  if (disposed || generation !== sessionGeneration() || document.hidden) return
  let parameters: URLSearchParams
  try {
    parameters = serviceLogParameters(filters)
  } catch (error: unknown) {
    filterError.value = errorMessage(error)
    return
  }
  clearTimeout(timer)
  // 查询条件只在显式提交后生效，自动刷新使用已应用条件。
  controller?.abort()
  const request: AbortController = new AbortController()
  controller = request
  const requestedFilters: ServiceLogFilters = { ...filters }
  applied.value = requestedFilters
  filterError.value = ''
  loading.value = true
  let timedOut: boolean = false
  const timeout: ReturnType<typeof setTimeout> = setTimeout((): void => { timedOut = true; request.abort() }, timeoutMilliseconds)
  try {
    const snapshot: ServiceLogResult = await api<ServiceLogResult>(`/logs?${parameters.toString()}`, 'GET', undefined, request.signal)
    if (!owns(request) || request.signal.aborted) return
    result.value = snapshot
    resultFilters.value = requestedFilters
    page.value = 1
    requestError.value = ''
    failureTraceId.value = ''
  } catch (error: unknown) {
    if (!owns(request) || document.hidden) return
    if (timedOut) {
      requestError.value = '日志查询超时，请缩小时间或来源范围后重试。'
      failureTraceId.value = ''
    } else if (!isAbort(error)) {
      requestError.value = errorMessage(error)
      failureTraceId.value = error instanceof ApiError ? error.traceId ?? '' : ''
    }
  } finally {
    clearTimeout(timeout)
    if (controller === request) {
      controller = null
      if (!disposed && generation === sessionGeneration()) {
        loading.value = false
        if (resumeAfterRequest && !document.hidden) {
          resumeAfterRequest = false
          void load(applied.value)
        } else {
          resumeAfterRequest = false
          schedule()
        }
      }
    }
  }
}

/** 显式应用表单草稿，不在每次输入时触发查询。 */
function submit(): void {
  void load({ ...draft.value, keyword: draft.value.keyword.trim(), traceId: draft.value.traceId.trim() })
}

/** 重置为最近一小时的全部来源和级别，并立即读取。 */
function reset(): void {
  draft.value = defaultServiceLogFilters()
  void load(draft.value)
}

/** 手动刷新保持当前已应用条件，未提交草稿不会悄悄生效。 */
function refresh(): void {
  if (!loading.value) void load(applied.value)
}

/** 点击有效请求关联标识后精确查询，在有限留存中寻找整条调用链。 */
function queryTrace(traceId: string): void {
  if (!validServiceLogTraceId(traceId)) return
  draft.value = { ...defaultServiceLogFilters(), period: 'all', traceId }
  void load(draft.value)
}

/** 手动切换自动刷新只控制已应用条件的后续轮询。 */
function changeAutomatic(): void {
  clearTimeout(timer)
  if (automatic.value && !controller && !document.hidden) void load(applied.value)
}

/** 本地分页只遍历本次返回的有限集合，不冒充服务端全部历史。 */
function changePage(delta: number): void {
  page.value = Math.max(1, Math.min(pages.value, page.value + delta))
  resultHeading.value?.focus({ preventScroll: true })
}

/** 隐藏时取消计时和请求，重新可见时刷新当前条件并保留未提交草稿。 */
function visibilityChanged(): void {
  clearTimeout(timer)
  if (document.hidden) {
    resumeAfterRequest = false
    controller?.abort()
  } else if (controller) resumeAfterRequest = true
  else void load(applied.value)
}

/** 退出或切换账号时立即清除来源、日志、筛选与错误中的管理员数据。 */
function dispose(): void {
  disposed = true
  clearTimeout(timer)
  controller?.abort()
  resumeAfterRequest = false
  result.value = null
  draft.value = defaultServiceLogFilters()
  applied.value = defaultServiceLogFilters()
  resultFilters.value = defaultServiceLogFilters()
  requestError.value = ''
  failureTraceId.value = ''
  filterError.value = ''
  loading.value = false
}

onMounted((): void => {
  document.addEventListener('visibilitychange', visibilityChanged)
  window.addEventListener('session-changing', dispose)
  void load(applied.value)
})
onBeforeUnmount((): void => {
  dispose()
  document.removeEventListener('visibilitychange', visibilityChanged)
  window.removeEventListener('session-changing', dispose)
})
</script>

<template>
  <section class="service-logs" aria-labelledby="service-logs-title">
    <div class="logs-heading"><div><h2 id="service-logs-title">日志查询</h2><p>聚合栖库与已接入执行端的近期日志，按请求关联标识追踪问题。</p></div><div class="logs-refresh-controls"><label class="logs-auto"><input v-model="automatic" type="checkbox" @change="changeAutomatic" /><span>自动刷新日志</span></label><button class="secondary-button" type="button" aria-label="刷新日志" :disabled="loading" @click="refresh"><Icon name="refresh" :size="17" />{{ loading ? '查询中…' : '刷新' }}</button></div></div>

    <ServiceLogSettings @changed="load(applied)" />

    <form class="logs-filter" aria-label="日志筛选" @submit.prevent="submit">
      <div class="logs-filter-grid">
        <label>日志来源<select v-model="draft.source"><option value="all">全部来源</option><option v-for="(name, id) in serviceLogSourceNames" :key="id" :value="id">{{ name }}</option></select></label>
        <label>日志级别<select v-model="draft.level"><option value="all">全部级别</option><option value="debug">调试（精确级别）</option><option value="info">信息（精确级别）</option><option value="warn">警告（精确级别）</option><option value="error">错误（精确级别）</option></select></label>
        <label>时间范围<select v-model="draft.period"><option value="15m">最近 15 分钟</option><option value="1h">最近 1 小时</option><option value="24h">最近 24 小时</option><option value="all">保留全部</option><option value="custom">自定义起止</option></select></label>
        <label class="logs-keyword">关键词<input v-model="draft.keyword" type="search" maxlength="200" placeholder="搜索安全消息与字段" /></label>
        <label class="logs-trace-filter">Trace ID<input v-model="draft.traceId" type="text" maxlength="32" placeholder="精确的 32 位小写十六进制" autocomplete="off" autocapitalize="none" spellcheck="false" /></label>
        <template v-if="draft.period === 'custom'"><label>开始时间<input v-model="draft.since" type="datetime-local" step="1" /></label><label>结束时间<input v-model="draft.until" type="datetime-local" step="1" /></label></template>
      </div>
      <p class="logs-filter-hint">级别为精确匹配；关键词按字面检索，不支持正则。自定义时间使用当前设备时区。</p>
      <p v-if="filterError" id="logs-filter-error" class="error-box" role="alert">{{ filterError }}</p>
      <div class="logs-filter-actions"><span>{{ pendingFilters ? '筛选条件有修改，点击查询后生效。' : '每次最多返回最新 200 条，本页不会加载全部历史。' }}</span><div><button class="secondary-button" type="button" @click="reset">重置筛选</button><button class="primary-button" type="submit"><Icon name="search" :size="17" />查询日志</button></div></div>
    </form>

    <div class="logs-retention-note"><Icon name="info" :size="18" /><p>日志仅在各服务的有限内存与轮转文件范围内留存，最早时间见下方来源；此处不包含 qBittorrent、Jackett 等外接程序的原生日志。{{ automatic ? '每 15 秒刷新当前条件，页面隐藏时暂停。' : '自动刷新默认关闭，可手动查询或刷新。' }}</p></div>
    <div v-if="requestError" class="error-box logs-error" role="alert"><div><strong>{{ result ? '查询未完成，保留下方上次结果' : '暂时无法查询日志' }}</strong><p>{{ requestError }}</p><p v-if="result">上次采集 {{ dateTime(result.collectedAt) }}，当前日志尚未确认。</p><p v-if="failureTraceId" class="logs-error-trace">本次失败 Trace ID：<code>{{ failureTraceId }}</code></p></div><button class="secondary-button" type="button" :disabled="loading" @click="refresh">重新查询</button></div>

    <template v-if="result">
      <section class="logs-source-section" aria-labelledby="logs-sources-title"><div class="logs-section-heading"><h2 id="logs-sources-title">来源与留存</h2><span>采集于 {{ dateTime(result.collectedAt) }}</span></div><p v-if="partialSources" class="logs-partial">{{ partialSources }} 个来源暂不可用或尚未接入，其余可用来源仍会返回结果。</p><div class="logs-source-grid" :class="{ 'logs-stale': requestError }"><article v-for="source in result.sources" :key="source.id" class="logs-source-card" :data-log-source="source.id"><div class="logs-source-heading"><h3>{{ source.name }}</h3><span class="logs-source-state" :class="`logs-source-${source.state}`">{{ requestError ? '上次状态' : serviceLogSourceStateLabel(source.state) }}</span></div><p>{{ source.message }}</p><dl><div><dt>当前保留</dt><dd>{{ source.retained }} 条</dd></div><div><dt>最早留存</dt><dd>{{ dateTime(source.oldestAt) }}</dd></div></dl></article></div></section>

      <section class="logs-result-section" aria-labelledby="logs-results-title"><div class="logs-section-heading"><div><h2 id="logs-results-title" ref="resultHeading" tabindex="-1">查询结果<span v-if="requestError" class="logs-old-label">上次快照</span></h2><p>{{ appliedDescription }}</p></div><span>{{ result.entries.length }} 条 · 最新优先</span></div><p v-if="result.truncated" class="logs-truncated" role="status"><Icon name="warning" :size="17" />日志超出本次查询范围，当前返回 {{ result.entries.length }} 条。请缩小时间范围或添加关键词。</p><p class="logs-page-range">分页仅针对本次返回的最新 {{ result.entries.length }} 条，不能据此判断完整历史或匹配总量。</p>
        <div v-if="visibleEntries.length" class="logs-entry-list" :class="{ 'logs-stale': requestError }" :aria-busy="loading"><article v-for="entry in visibleEntries" :key="`${entry.source}:${entry.id}`" class="logs-entry" :data-log-id="entry.id"><div class="logs-entry-meta"><span class="logs-level" :class="`logs-level-${entry.level.toLowerCase()}`">{{ serviceLogLevelLabel(entry.level) }}</span><span class="logs-entry-source">{{ sourceName(entry.source) }}</span><time :datetime="entry.time">{{ dateTime(entry.time) }}</time></div><p class="logs-message">{{ entry.message }}</p><button v-if="validServiceLogTraceId(entry.traceId)" class="logs-entry-trace" type="button" :aria-label="`查询 Trace ID ${entry.traceId}`" @click="queryTrace(entry.traceId)"><Icon name="link" :size="15" /><span>Trace ID <code>{{ entry.traceId }}</code></span><Icon name="search" :size="14" /></button><details v-if="Object.keys(entry.fields).length" class="logs-entry-fields"><summary>查看字段（{{ Object.keys(entry.fields).length }}）</summary><dl><div v-for="[name, value] in entryFields(entry)" :key="name"><dt>{{ name }}</dt><dd>{{ value }}</dd></div></dl></details></article></div>
        <div v-else class="logs-empty"><Icon name="logs" :size="34" /><h3>没有找到匹配日志</h3><p>{{ partialSources ? '部分来源未返回结果，也可调整条件查询其他可用来源。' : '试试更宽的时间范围，或减少关键词与级别条件。' }}</p><button class="secondary-button" type="button" @click="reset">重置筛选</button></div>
        <nav v-if="result.entries.length > serviceLogPageSize" class="logs-pagination" aria-label="本次日志结果分页"><button class="secondary-button" type="button" :disabled="page <= 1" @click="changePage(-1)"><Icon name="back" :size="16" />上一页</button><span>第 {{ page }} / {{ pages }} 页</span><button class="secondary-button" type="button" :disabled="page >= pages" @click="changePage(1)">下一页<Icon name="chevron" :size="16" /></button></nav>
      </section>
    </template>
    <div v-else-if="loading" class="logs-initial-loading" role="status"><span class="loader" />正在读取各服务近期日志…</div>
  </section>
</template>

<style scoped>
.service-logs { display: grid; gap: 22px; min-width: 0; }
.logs-heading, .logs-section-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.logs-heading > div, .logs-section-heading > div { min-width: 0; }
.logs-heading p, .logs-section-heading p { color: var(--muted); font-size: 13px; margin-top: 5px; }
.logs-refresh-controls { display: flex; align-items: center; gap: 14px; flex-shrink: 0; }
.logs-auto { flex-direction: row; align-items: center; gap: 8px; min-height: 44px; font-size: 12px; color: var(--muted); white-space: nowrap; cursor: pointer; }
.logs-auto input { width: 18px; height: 18px; min-height: 18px; padding: 0; margin: 0; accent-color: var(--accent); }
.logs-filter { display: grid; gap: 16px; padding: 22px; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; }
.logs-filter-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 17px; }
.logs-filter-grid label { font-size: 12px; min-width: 0; }
.logs-filter-grid input, .logs-filter-grid select { width: 100%; font-size: 13px; }
.logs-trace-filter { grid-column: span 2; }
.logs-trace-filter input { font-family: Consolas, monospace; }
.logs-filter-hint { font-size: 11px; color: var(--faint); }
.logs-filter-actions { display: flex; align-items: center; justify-content: space-between; gap: 15px; padding-top: 14px; border-top: 1px solid var(--line); }
.logs-filter-actions > span { color: var(--faint); font-size: 12px; line-height: 1.7; }
.logs-filter-actions > div { display: flex; gap: 10px; flex-shrink: 0; }
.logs-retention-note { display: flex; align-items: flex-start; gap: 10px; border-radius: 10px; background: var(--surface-subtle); border: 1px solid var(--line); padding: 14px 16px; font-size: 12px; color: var(--muted); }
.logs-retention-note svg { color: var(--accent); margin-top: 2px; }
.logs-error { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.logs-error > div { min-width: 0; }
.logs-error button { flex-shrink: 0; }
.logs-error-trace code { overflow-wrap: anywhere; }
.logs-source-section, .logs-result-section { display: grid; gap: 15px; min-width: 0; }
.logs-section-heading > span { color: var(--faint); font-size: 11px; flex-shrink: 0; }
.logs-source-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 13px; }
.logs-source-card { min-width: 0; padding: 17px; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; }
.logs-source-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.logs-source-heading h3 { font-size: 13px; }
.logs-source-state { border: 1px solid var(--border); border-radius: 16px; padding: 3px 7px; color: var(--muted); font-size: 10px; white-space: nowrap; }
.logs-source-ready { background: var(--accent-soft); border-color: var(--accent-soft); color: var(--accent); }
.logs-source-memory-only, .logs-source-unavailable { color: var(--warning); }
.logs-source-card > p { color: var(--muted); font-size: 11px; margin-top: 10px; min-height: 38px; overflow-wrap: anywhere; }
.logs-source-card dl { display: grid; gap: 6px; margin: 11px 0 0; padding-top: 10px; border-top: 1px solid var(--line); font-size: 10px; color: var(--faint); }
.logs-source-card dl > div { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.logs-source-card dd { margin: 0; }
.logs-partial, .logs-truncated { color: var(--warning); font-size: 12px; line-height: 1.7; }
.logs-truncated { display: flex; align-items: flex-start; gap: 8px; padding: 12px 14px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface-subtle); }
.logs-truncated svg { margin-top: 2px; }
.logs-page-range { color: var(--faint); font-size: 11px; margin-top: -6px; }
.logs-old-label { display: inline-block; color: var(--warning); font-size: 11px; font-weight: 400; margin-left: 10px; }
.logs-entry-list { display: grid; gap: 10px; min-width: 0; }
.logs-entry { min-width: 0; padding: 17px 19px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
.logs-entry-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 11px; color: var(--faint); font-size: 11px; }
.logs-entry-meta time { margin-left: auto; font-variant-numeric: tabular-nums; }
.logs-entry-source { color: var(--muted); }
.logs-level { padding: 3px 8px; border: 1px solid var(--line); border-radius: 5px; color: var(--muted); font-size: 10px; }
.logs-level-info { color: var(--accent); background: var(--accent-soft); border-color: var(--accent-soft); }
.logs-level-warn { color: var(--warning); }
.logs-level-error { color: var(--danger); background: var(--danger-soft); border-color: var(--danger-soft); }
.logs-message { margin-top: 10px; font-size: 13px; line-height: 1.9; overflow-wrap: anywhere; white-space: pre-wrap; }
.logs-entry-trace { display: flex; align-items: center; gap: 8px; max-width: 100%; min-height: 44px; margin-top: 6px; border: 0; background: none; padding: 7px 0; text-align: left; color: var(--muted); font-size: 10px; }
.logs-entry-trace > span { min-width: 0; overflow-wrap: anywhere; }
.logs-entry-trace code { font-size: 11px; }
.logs-entry-trace:hover { color: var(--accent); }
.logs-entry-fields { border-top: 1px solid var(--line); margin-top: 8px; }
.logs-entry-fields summary { display: list-item; min-height: 44px; padding: 13px 0; color: var(--muted); font-size: 11px; cursor: pointer; }
.logs-entry-fields summary:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; border-radius: 4px; }
.logs-entry-fields dl { display: grid; gap: 7px; margin: 0 0 8px; padding: 11px 13px; border-radius: 7px; background: var(--surface-subtle); font: 11px/1.8 Consolas, monospace; }
.logs-entry-fields dl > div { display: grid; grid-template-columns: minmax(80px, 130px) minmax(0, 1fr); gap: 14px; min-width: 0; }
.logs-entry-fields dt { color: var(--faint); overflow-wrap: anywhere; }
.logs-entry-fields dd { color: var(--muted); overflow-wrap: anywhere; white-space: pre-wrap; margin: 0; }
.logs-empty { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 40px 20px; border: 1px dashed var(--border); border-radius: 12px; color: var(--muted); text-align: center; }
.logs-empty h3 { color: var(--text); font-size: 16px; }
.logs-empty p { font-size: 12px; max-width: 450px; }
.logs-pagination { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.logs-pagination > span { color: var(--muted); font-size: 12px; white-space: nowrap; }
.logs-initial-loading { display: flex; align-items: center; justify-content: center; gap: 12px; min-height: 200px; color: var(--muted); font-size: 13px; }
.logs-stale { opacity: .72; }
@media (max-width: 1100px) {
  .logs-source-grid { grid-template-columns: minmax(0, 1fr); }
  .logs-source-card > p { min-height: 0; }
  .logs-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .logs-trace-filter { grid-column: span 2; }
  .logs-heading { align-items: flex-start; flex-direction: column; }
  .logs-refresh-controls { justify-content: space-between; width: 100%; }
}
@media (max-width: 700px) {
  .service-logs { gap: 19px; }
  .logs-filter { padding: 17px; }
  .logs-filter-grid { grid-template-columns: minmax(0, 1fr); gap: 15px; }
  .logs-trace-filter { grid-column: auto; }
  .logs-filter-actions { flex-direction: column; align-items: stretch; gap: 11px; }
  .logs-filter-actions > div { justify-content: flex-end; }
  .logs-section-heading { align-items: flex-start; flex-direction: column; gap: 8px; }
  .logs-error { flex-direction: column; align-items: flex-start; }
  .logs-entry { padding: 15px; }
  .logs-entry-meta time { width: 100%; margin-left: 0; }
  .logs-entry-fields dl > div { grid-template-columns: minmax(64px, 90px) minmax(0, 1fr); gap: 10px; }
  .logs-entry-trace code { display: block; margin-top: 2px; }
}
</style>
