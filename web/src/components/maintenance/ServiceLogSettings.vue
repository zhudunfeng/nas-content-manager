<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { api, ApiError, errorMessage } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import { serviceLogSourceNames, type ServiceLogPollingRoute, type ServiceLogSettings, type ServiceLogSettingsView, type ServiceLogSourceID } from '../../features/maintenance/serviceLogs'
import Icon from '../shared/Icon.vue'

const emit = defineEmits<{ changed: [] }>()
/** 读取或保存一次服务日志配置的最长等待时间。 */
const requestTimeoutMs: number = 12000
const generation: number = sessionGeneration()
const routesId: string = `service-log-routes-${useId()}`
const saved = ref<ServiceLogSettings | null>(null)
const draft = ref<ServiceLogSettings | null>(null)
const pollingRoutes = ref<ServiceLogPollingRoute[]>([])
const routeText = ref<string>('')
const working = ref<'read' | 'save' | null>(null)
const readRequired = ref<boolean>(false)
const failure = ref<string>('')
const feedback = ref<string>('')
let controller: AbortController | null = null
let disposed: boolean = false

/** 允许粘贴多行规则，过滤空行后交给服务端校验精确模板。 */
const routes = computed<string[]>((): string[] => routeText.value.split(/\r?\n/).map((line: string): string => line.trim()).filter(Boolean))
const changed = computed<boolean>((): boolean => saved.value !== null && draft.value !== null && (
  saved.value.suppressPolling !== draft.value.suppressPolling ||
  saved.value.includeCollectionWorker !== draft.value.includeCollectionWorker ||
  saved.value.includeEngineHelper !== draft.value.includeEngineHelper ||
  saved.value.excludedRoutes.join('\n') !== routes.value.join('\n') ||
  saved.value.includedPollingRoutes.length !== draft.value.includedPollingRoutes.length ||
  draft.value.includedPollingRoutes.some((id: string): boolean => !saved.value?.includedPollingRoutes.includes(id))
))
const routesBySource = computed<Record<ServiceLogSourceID, ServiceLogPollingRoute[]>>((): Record<ServiceLogSourceID, ServiceLogPollingRoute[]> => {
  const grouped: Record<ServiceLogSourceID, ServiceLogPollingRoute[]> = { nas: [], 'collection-worker': [], 'engine-helper': [] }
  for (const route of pollingRoutes.value) grouped[route.source].push(route)
  return grouped
})

/** 同名路由在不同服务内独立配置。 */
function pollingRouteID(route: ServiceLogPollingRoute): string {
  return `${route.source}:${route.path}`
}

/** 切换单个内置路由的记录状态，保存前保留全部其它接口的选择。 */
function togglePollingRoute(route: ServiceLogPollingRoute): void {
  if (!draft.value) return
  const id: string = pollingRouteID(route)
  const current: string[] = draft.value.includedPollingRoutes
  draft.value.includedPollingRoutes = current.includes(id) ? current.filter((value: string): boolean => value !== id) : [...current, id]
}

/** 仅仍属于当前页面及账号的配置请求可以更新表单。 */
function owns(request: AbortController): boolean {
  return !disposed && generation === sessionGeneration() && controller === request
}

/** 延迟到首次打开时读取配置，配置接口异常不阻塞日志查询。 */
function opened(event: Event): void {
  if (event.currentTarget instanceof HTMLDetailsElement && event.currentTarget.open && !saved.value && !failure.value) void update()
}

/** 保存成功或读回冲突后的实际配置时，按原筛选刷新日志查询。 */
async function update(input?: ServiceLogSettings): Promise<void> {
  if (disposed || generation !== sessionGeneration() || controller) return
  const request: AbortController = new AbortController()
  controller = request
  working.value = input ? 'save' : 'read'
  failure.value = ''
  feedback.value = ''
  const timeout: ReturnType<typeof setTimeout> = setTimeout((): void => request.abort(), requestTimeoutMs)
  try {
    const current: ServiceLogSettingsView = await api<ServiceLogSettingsView>('/logs/settings', input ? 'PUT' : 'GET', input, request.signal)
    if (!owns(request)) return
    // 显式挑选 DTO 字段，避免下一次保存误带响应中的 Trace ID。
    const { revision, suppressPolling, includeCollectionWorker, includeEngineHelper, excludedRoutes, includedPollingRoutes } = current
    saved.value = { revision, suppressPolling, includeCollectionWorker, includeEngineHelper, excludedRoutes, includedPollingRoutes }
    draft.value = { ...saved.value }
    pollingRoutes.value = current.pollingRoutes
    routeText.value = excludedRoutes.join('\n')
    if (input || readRequired.value) emit('changed')
    readRequired.value = false
    if (input) feedback.value = '日志配置已保存并生效。'
  } catch (error: unknown) {
    if (!owns(request)) return
    const conflict: boolean = error instanceof ApiError && error.status === 409
    const uncertain: boolean = request.signal.aborted || !(error instanceof ApiError) || error.status >= 500
    if (input && (conflict || uncertain)) {
      // 有可能已经写入，只允许先读取服务器当前状态，再提交新版本。
      readRequired.value = true
      failure.value = conflict ? '日志配置已被更新，请重新读取后再保存。' : '暂时无法确认保存结果，请重新读取配置。'
    } else {
      failure.value = request.signal.aborted ? '读取日志配置超时，请重试。' : errorMessage(error)
    }
  } finally {
    clearTimeout(timeout)
    if (owns(request)) {
      controller = null
      working.value = null
    }
  }
}

/** 提交完整配置及读到的版本，并保持查询筛选独立。 */
function save(): void {
  if (!draft.value || !changed.value || readRequired.value) return
  void update({ ...draft.value, excludedRoutes: routes.value })
}

/** 注销或卸载后立即取消请求并清除当前账号的配置草稿。 */
function dispose(): void {
  disposed = true
  controller?.abort()
  controller = null
  saved.value = null
  draft.value = null
  pollingRoutes.value = []
  routeText.value = ''
  working.value = null
  readRequired.value = false
  failure.value = ''
  feedback.value = ''
}

onMounted((): void => window.addEventListener('session-changing', dispose))
onBeforeUnmount((): void => {
  window.removeEventListener('session-changing', dispose)
  dispose()
})
</script>

<template>
  <details class="logs-settings" @toggle="opened">
    <summary><Icon name="settings" :size="17" />日志配置<Icon class="logs-settings-chevron" name="chevron" :size="15" /></summary>
    <form :aria-busy="working !== null" @submit.prevent="save">
      <fieldset v-if="draft" :disabled="working !== null || readRequired">
        <legend>请求日志</legend>
        <label class="logs-settings-check"><input v-model="draft.suppressPolling" type="checkbox" />屏蔽内置轮询查询的成功日志</label>
        <p>包括下载、采集、任务、监控及日志刷新。失败请求和业务事件仍会记录。</p>
        <details v-if="draft.suppressPolling" class="logs-polling-routes">
          <summary>逐条配置轮询接口<Icon class="logs-settings-chevron" name="chevron" :size="15" /></summary>
          <div class="logs-polling-list">
            <p>取消勾选可解除该接口的内置屏蔽。</p>
            <fieldset v-for="(rules, source) in routesBySource" :key="source">
              <legend>{{ serviceLogSourceNames[source] }}</legend>
              <label v-for="route in rules" :key="route.path" class="logs-settings-check logs-polling-route">
                <input type="checkbox" :checked="!draft.includedPollingRoutes.includes(pollingRouteID(route))" @change="togglePollingRoute(route)" />
                <code>{{ route.path }}</code>
              </label>
            </fieldset>
          </div>
        </details>
        <label :for="routesId">额外屏蔽的主服务查询</label>
        <p :id="`${routesId}-hint`">每行一个精确的路由模板，最多 32 条。例如 <code>/api/items/{id}</code>。规则仅匹配成功的 GET 或 HEAD 请求。</p>
        <textarea :id="routesId" v-model="routeText" :aria-describedby="`${routesId}-hint`" maxlength="3872" rows="3" spellcheck="false" autocapitalize="off" />
      </fieldset>
      <fieldset v-if="draft" :disabled="working !== null || readRequired">
        <legend>聚合来源</legend>
        <label class="logs-settings-check"><input v-model="draft.includeCollectionWorker" type="checkbox" />资源采集执行端</label>
        <label class="logs-settings-check"><input v-model="draft.includeEngineHelper" type="checkbox" />引擎部署助手</label>
        <p>栖库主服务始终纳入查询。停用聚合后，日志仍由原服务按容量留存。</p>
      </fieldset>
      <p v-if="working === 'read'" role="status">正在读取日志配置…</p>
      <p v-if="failure" class="error-box" role="alert">{{ failure }}</p>
      <p v-if="feedback && !changed" class="logs-settings-feedback" role="status">{{ feedback }}</p>
      <div v-if="draft || failure" class="logs-settings-actions">
        <button v-if="draft" type="submit" class="primary-button" :disabled="!changed || working !== null || readRequired">{{ working === 'save' ? '正在保存…' : '保存日志配置' }}</button>
        <button v-if="readRequired || !draft" type="button" class="secondary-button" :disabled="working !== null" @click="update()">重新读取配置</button>
      </div>
    </form>
  </details>
</template>

<style scoped>
.logs-settings { min-width: 0; border: 1px solid var(--border); border-radius: 12px; background: var(--surface); }
summary { display: flex; align-items: center; gap: 9px; min-height: 44px; padding: 10px 16px; cursor: pointer; font-size: 13px; font-weight: 600; list-style: none; }
summary::-webkit-details-marker { display: none; }
.logs-settings-chevron { margin-left: auto; }
details[open] > summary > .logs-settings-chevron { transform: rotate(90deg); }
form { display: grid; gap: 16px; padding: 16px; border-top: 1px solid var(--line); }
fieldset { display: grid; gap: 5px; min-width: 0; border: 0; padding: 0; }
legend { padding: 0; margin-bottom: 5px; font-size: 13px; font-weight: 600; }
p { color: var(--muted); font-size: 12px; line-height: 1.7; overflow-wrap: anywhere; }
label { font-size: 13px; }
fieldset label[for] { margin-top: 9px; }
.logs-settings-check { display: flex; flex-direction: row; align-items: center; gap: 9px; min-height: 44px; cursor: pointer; }
.logs-settings-check input { flex: 0 0 18px; width: 18px; height: 18px; min-height: 18px; padding: 0; accent-color: var(--accent); }
.logs-polling-routes { margin-top: 7px; border: 1px solid var(--border); border-radius: 8px; }
.logs-polling-routes summary { padding-inline: 12px; }
.logs-polling-list { display: grid; gap: 12px; padding: 10px 12px; max-height: 280px; overflow-y: auto; border-top: 1px solid var(--line); }
.logs-polling-list fieldset { gap: 0; }
.logs-polling-route code { min-width: 0; overflow-wrap: anywhere; }
textarea { width: 100%; padding: 10px; resize: vertical; background: var(--surface-subtle); color: var(--text); border: 1px solid var(--border); border-radius: 8px; font: 13px/1.6 Consolas, monospace; }
.logs-settings-actions { display: flex; flex-wrap: wrap; gap: 9px; }
.logs-settings-feedback { color: var(--accent); }
</style>
