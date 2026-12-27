<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, createRequestId, errorMessage, isAbort } from '../../utils/api'
import { downloadDraftValues, parseDownloadSettings, publishDownloadLimits } from '../../features/downloads/download-limits'
import type { DownloadLimitField, DownloadSettings, PendingDownloadSettings } from '../../features/downloads/download-limits'

const settings = ref<DownloadSettings | null>(null)
const draft = ref<Record<string, string>>({})
/** 草稿基准独立于状态轮询，避免自动采用新版本覆盖别人设置。 */
const baseline = ref<DownloadSettings | null>(null)
const loading = ref<boolean>(false)
const saving = ref<boolean>(false)
const readError = ref<string>('')
const actionError = ref<string>('')
const feedback = ref<string>('')
const dirty = ref<boolean>(false)
const requiresRead = ref<boolean>(false)
const pending = ref<PendingDownloadSettings | null>(null)
let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | null = null
let disposed: boolean = false
const locked = computed<boolean>((): boolean => saving.value || loading.value || !!pending.value || requiresRead.value || !!readError.value)
const changed = computed<boolean>((): boolean => !!baseline.value && baseline.value.fields.some((field: DownloadLimitField): boolean => draft.value[field.key] !== String(baseline.value?.values[field.key])))
const stale = computed<boolean>((): boolean => !!baseline.value && !!settings.value && (baseline.value.revision !== settings.value.revision || baseline.value.instanceId !== settings.value.instanceId))
const groups = computed<[string, DownloadLimitField[]][]>((): [string, DownloadLimitField[]][] => {
  const result: Map<string, DownloadLimitField[]> = new Map<string, DownloadLimitField[]>()
  for (const field of baseline.value?.fields || []) result.set(field.group, [...(result.get(field.group) || []), field])
  return [...result.entries()]
})
const source = computed<string>((): string => ({ saved: '已保存设置', deployment: '部署初始配置', default: '默认设置' })[settings.value?.source || 'default'] || '执行端设置')

/** 将明确确认的当前值作为新的编辑基准。 */
function resetDraft(value: DownloadSettings): void {
  baseline.value = value
  draft.value = Object.fromEntries(value.fields.map((field: DownloadLimitField): [string, string] => [field.key, String(value.values[field.key])]))
  dirty.value = false; requiresRead.value = false
}
/** 参数输入保留原始文本，防止空值或小数被隐式转换。 */
function edit(field: DownloadLimitField, event: Event): void { draft.value[field.key] = (event.target as HTMLInputElement | HTMLSelectElement).value; dirty.value = true; feedback.value = ''; actionError.value = '' }
/** 恢复默认只修改草稿，确认保存后才影响执行端。 */
function restoreDefaults(): void {
  if (locked.value || !baseline.value) return
  draft.value = Object.fromEntries(baseline.value.fields.map((field: DownloadLimitField): [string, string] => [field.key, String(field.default)]))
  dirty.value = true; feedback.value = ''; actionError.value = ''
}
/** 后一次轮询在前一次结束后安排，后台页面暂停，不重叠请求。 */
function schedule(): void {
  if (timer) clearTimeout(timer)
  timer = null
  if (!disposed && !document.hidden) timer = setTimeout((): void => { timer = null; void refresh() }, readError.value ? 15000 : settings.value?.applying ? 1500 : 10000)
}
/** 只刷新服务端事实；明确重读才丢弃草稿，未知原请求始终保留。 */
async function refresh(reset: boolean = false): Promise<void> {
  if (disposed || controller || saving.value) return
  if (timer) { clearTimeout(timer); timer = null }
  const request: AbortController = new AbortController()
  controller = request; loading.value = true
  try {
    const result: DownloadSettings = parseDownloadSettings(await api<unknown>('/collection/settings', 'GET', undefined, request.signal))
    if (disposed || request.signal.aborted || controller !== request) return
    settings.value = result
    if (feedback.value && !result.applying && !pending.value) feedback.value = '设置已保存，执行端已应用，无需重启服务。'
    if (!pending.value && (reset || !dirty.value)) { resetDraft(result); if (reset) { actionError.value = ''; feedback.value = '' } }
    readError.value = ''
    publishDownloadLimits(result)
  } catch (failure: unknown) { if (!disposed && !isAbort(failure)) readError.value = `${errorMessage(failure)} 当前执行状态尚未确认。` }
  finally { if (controller === request) { controller = null; loading.value = false }; schedule() }
}
/** 保存全量参数；未知结果保留完整请求，冲突后必须显式重读。 */
async function save(): Promise<void> {
  if (disposed || saving.value || controller || !baseline.value || requiresRead.value || (!pending.value && (!changed.value || stale.value || !!readError.value))) return
  actionError.value = ''; feedback.value = ''
  if (!pending.value) {
    try { pending.value = { revision: baseline.value.revision, requestId: createRequestId(), values: downloadDraftValues(baseline.value.fields, draft.value) } }
    catch (failure: unknown) { actionError.value = errorMessage(failure); return }
  }
  if (timer) { clearTimeout(timer); timer = null }
  const request: AbortController = new AbortController()
  controller = request; saving.value = true
  try {
    const result: DownloadSettings = parseDownloadSettings(await api<unknown>('/collection/settings', 'PUT', pending.value, request.signal))
    if (disposed || request.signal.aborted || controller !== request) return
    settings.value = result; pending.value = null; readError.value = ''; resetDraft(result)
    publishDownloadLimits(result)
    feedback.value = result.applying ? '设置已保存，正在安全切换现有任务；完成前请查看应用状态。' : '设置已保存，执行端已应用，无需重启服务。'
    console.info('下载运行设置已保存', { revision: result.revision, applying: result.applying })
  } catch (failure: unknown) {
    if (disposed || isAbort(failure)) return
    if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) {
      pending.value = null; requiresRead.value = true
      actionError.value = `${errorMessage(failure)}。请点击“重新读取并重置草稿”，核对当前设置后再编辑。`
    } else actionError.value = `${errorMessage(failure)}。保存结果尚未确认，输入已锁定；请重试原保存请求。`
  } finally { if (controller === request) controller = null; saving.value = false; schedule() }
}
/** 页面隐藏时停止定时读取，返回后立即核实应用状态。 */
function onVisibility(): void { if (timer) { clearTimeout(timer); timer = null }; if (!document.hidden) void refresh() }
/** 换账号和卸载同步取消请求、轮询和暂存的保存意图。 */
function dispose(): void {
  disposed = true; controller?.abort(); controller = null
  if (timer) clearTimeout(timer)
  timer = null; pending.value = null; settings.value = null; baseline.value = null; draft.value = {}
  loading.value = false; saving.value = false; dirty.value = false; requiresRead.value = false
  readError.value = ''; actionError.value = ''; feedback.value = ''
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('session-changing', dispose)
}
onMounted((): void => { document.addEventListener('visibilitychange', onVisibility); window.addEventListener('session-changing', dispose); void refresh() })
onBeforeUnmount(dispose)
</script>

<template>
  <section class="automation-card download-settings-card" aria-labelledby="download-settings-heading" :aria-busy="saving">
    <h3 id="download-settings-heading">下载限制与运行策略<span v-if="settings" class="status-pill">{{ pending ? '保存待确认' : readError ? '状态待确认' : settings.applying ? '正在更新现有任务' : '执行端已应用' }}</span></h3>
    <p class="field-hint">保存后无需重启。正在运行的 JMComic、UAV 和黄果任务会安全停止当前阶段，再按新策略恢复。无法续传时会重新下载。</p>
    <p class="field-hint">保存后需重新生成尚未提交的预览。已发布内容按发布时的预算继续访问。已有漫画来源的选章页数可在各来源中调整。</p>
    <p v-if="loading && !settings" class="field-hint" role="status">正在读取执行端下载设置…</p>
    <template v-if="settings && baseline">
      <p class="field-hint">配置来源：{{ source }} · 共 {{ baseline.fields.length }} 项参数</p>
      <p class="section-note" role="status">{{ pending ? '本次保存结果尚未确认，当前显示最近读取的执行状态。请使用原保存请求核对结果。' : readError ? '执行端暂时不可用，当前显示最近读取的设置，尚未确认应用状态。' : settings.applying ? `有 ${settings.applying} 个活动任务正在切换运行设置，等待当前进程安全退出后恢复。` : '执行端已采用当前设置，现有任务的策略切换已完成。' }}</p>
      <form class="download-settings-form" novalidate @submit.prevent="save">
        <details v-for="([group, fields], index) in groups" :key="group" class="download-settings-group" :open="index === 0">
          <summary>{{ group }}<span class="field-hint">{{ fields.length }} 项</span></summary>
          <div class="download-settings-fields">
            <div v-for="field in fields" :key="field.key" class="download-settings-field">
              <label :for="`download-limit-${field.key}`">{{ field.label }}<span v-if="field.unit !== '开关'" class="field-hint">（{{ field.unit }}）</span></label>
              <select v-if="field.unit === '开关'" :id="`download-limit-${field.key}`" :value="draft[field.key]" :disabled="locked" :aria-describedby="`download-limit-hint-${field.key}`" @change="edit(field, $event)"><option value="1">启用</option><option value="0">关闭</option></select>
              <input v-else :id="`download-limit-${field.key}`" :value="draft[field.key]" type="number" :min="field.min" :max="field.max" step="1" required :disabled="locked" :aria-describedby="`download-limit-hint-${field.key}`" @input="edit(field, $event)" />
              <span :id="`download-limit-hint-${field.key}`" class="field-hint">{{ field.description }}<span class="download-settings-range">{{ field.unit === '开关' ? `默认${field.default ? '启用' : '关闭'}` : `范围 ${field.min}–${field.max} ${field.unit} · 默认 ${field.default}` }}</span></span>
            </div>
          </div>
        </details>
        <p v-if="stale && !pending" class="error-box" role="alert">执行端或设置版本已变更，当前草稿仍保留原版本。请重新读取并重置草稿后核对。</p>
        <p v-if="requiresRead" class="field-hint" role="status">本次保存未被接受，需要明确重新读取后再保存。</p>
        <p v-if="pending && !saving" class="field-hint" role="status">本次保存结果待确认，全部输入已锁定。请保留此页面，重试会保持原版本、请求编号和完整参数；离开或刷新后会先读取执行端状态，不会自动重放保存。</p>
        <div class="automation-actions"><button class="primary-button" type="submit" :disabled="loading || saving || requiresRead || (!pending && (!changed || stale || !!readError))">{{ saving ? '正在保存…' : pending ? '重试原保存请求' : '保存并应用下载设置' }}</button><button class="secondary-button" type="button" :disabled="locked" @click="restoreDefaults">恢复默认草稿</button><button class="secondary-button" type="button" :disabled="loading || saving" @click="refresh(true)">{{ pending ? '重新读取执行状态' : '重新读取并重置草稿' }}</button></div>
      </form>
    </template>
    <button v-else-if="!loading" class="secondary-button" type="button" @click="refresh(true)">重新读取下载设置</button>
    <p v-if="readError" class="error-box" role="alert">{{ readError }}</p>
    <p v-if="actionError" class="error-box" role="alert">{{ actionError }}</p>
    <p v-if="feedback && !readError" class="automation-feedback" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.download-settings-form { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.download-settings-group { border: 1px solid var(--border); border-radius: 12px; min-width: 0; }
.download-settings-group summary { display: flex; align-items: center; gap: 12px; padding: 14px; min-height: 44px; cursor: pointer; font-weight: 600; }
.download-settings-group summary::before { content: '›'; color: var(--muted); }
.download-settings-group[open] summary::before { transform: rotate(90deg); }
.download-settings-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px 20px; padding: 4px 16px 18px; }
.download-settings-field { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.download-settings-field label { display: flex; flex-direction: row; flex-wrap: wrap; align-items: baseline; gap: 4px; font-weight: 500; }
.download-settings-field input, .download-settings-field select { width: 100%; min-width: 0; min-height: 44px; }
.download-settings-range { display: block; margin-top: 4px; overflow-wrap: anywhere; }
@media (max-width: 600px) { .download-settings-fields { grid-template-columns: minmax(0, 1fr); } .download-settings-form .automation-actions > button { flex: 1 1 100%; } }
</style>
