<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import type { RecycleSettings } from '../../features/recycle/types'

const emit = defineEmits<{ changed: [settings: RecycleSettings] }>()
const settings = ref<RecycleSettings | null>(null)
const retentionDays = ref<number | string>('')
const loading = ref<boolean>(false)
const saving = ref<boolean>(false)
const readError = ref<string>('')
const saveError = ref<string>('')
const feedback = ref<string>('')
const requiresRead = ref<boolean>(false)
const fieldID: string = `recycle-retention-${useId()}`
const generation: number = sessionGeneration()
const changed = computed<boolean>((): boolean => settings.value !== null && retentionDays.value !== settings.value.retentionDays)
const valid = computed<boolean>((): boolean => typeof retentionDays.value === 'number' && Number.isInteger(retentionDays.value) && retentionDays.value >= 1 && retentionDays.value <= 3650)
let readRequest: AbortController | null = null
let saveRequest: AbortController | null = null
let disposed: boolean = false

/** 只接收仍属于当前页面会话且未取消的请求结果。 */
function canApply(signal: AbortSignal): boolean {
  return !disposed && !signal.aborted && generation === sessionGeneration()
}

/** 读取已保存配置，并在写入结果不确定时通过服务器事实解除表单锁定。 */
async function refresh(): Promise<void> {
  if (disposed || generation !== sessionGeneration()) return
  readRequest?.abort()
  const request: AbortController = new AbortController()
  readRequest = request
  loading.value = true
  readError.value = ''
  try {
    const current: RecycleSettings = await api<RecycleSettings>('/recycle-bin/settings', 'GET', undefined, request.signal)
    if (!canApply(request.signal) || readRequest !== request) return
    settings.value = current
    retentionDays.value = current.retentionDays
    if (requiresRead.value) saveError.value = '已重新读取服务器配置，请核对当前已保存值后再决定是否修改。'
    requiresRead.value = false
    emit('changed', current)
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request.signal) && readRequest === request) readError.value = errorMessage(error)
  } finally {
    if (canApply(request.signal) && readRequest === request) {
      readRequest = null
      loading.value = false
    }
  }
}

/** 保存管理员保留天数；冲突或未知结果只读回当前状态，不自动重发写入。 */
async function save(): Promise<void> {
  if (saving.value || loading.value || requiresRead.value || readError.value || !settings.value || !changed.value) return
  saveError.value = ''
  feedback.value = ''
  if (!valid.value) { saveError.value = '保留天数必须是 1 至 3650 之间的整数。'; return }
  const request: AbortController = new AbortController()
  const update: RecycleSettings = { retentionDays: Number(retentionDays.value), revision: settings.value.revision }
  saveRequest = request
  saving.value = true
  try {
    const current: RecycleSettings = await api<RecycleSettings>('/recycle-bin/settings', 'PUT', update, request.signal)
    if (!canApply(request.signal) || saveRequest !== request) return
    settings.value = current
    retentionDays.value = current.retentionDays
    feedback.value = `已保存。之后删除的内容保留 ${current.retentionDays} 天，无需重启。`
    console.info('回收站保留期限已保存')
    emit('changed', current)
  } catch (error: unknown) {
    if (isAbort(error) || !canApply(request.signal) || saveRequest !== request) return
    const conflict: boolean = error instanceof ApiError && error.status === 409
    const uncertain: boolean = !(error instanceof ApiError) || error.status >= 500
    if (conflict || uncertain) {
      requiresRead.value = true
      saveError.value = conflict ? '配置已被其他页面修改，正在重新读取，请核对后再保存。' : '保存结果尚未确认，正在读取已保存配置；请核对后再操作。'
      await refresh()
    } else saveError.value = errorMessage(error)
  } finally {
    if (canApply(request.signal) && saveRequest === request) {
      saveRequest = null
      saving.value = false
    }
  }
}

/** 页面重新可见且没有未保存编辑时，读取其他页面可能更新的设置。 */
function refreshOnReturn(): void {
  if (!document.hidden && !saving.value && !changed.value) void refresh()
}

/** 会话切换和组件卸载时取消所有请求，避免旧设置残留到新账号。 */
function abortRequests(): void {
  readRequest?.abort()
  saveRequest?.abort()
  settings.value = null
  retentionDays.value = ''
  readError.value = ''
  saveError.value = ''
  feedback.value = ''
}

onMounted((): void => {
  void refresh()
  document.addEventListener('visibilitychange', refreshOnReturn)
  window.addEventListener('session-changing', abortRequests)
})
onBeforeUnmount((): void => {
  disposed = true
  abortRequests()
  document.removeEventListener('visibilitychange', refreshOnReturn)
  window.removeEventListener('session-changing', abortRequests)
})
</script>

<template>
  <section class="settings-panel recycle-settings" aria-label="回收站设置">
    <h2>回收站设置</h2>
    <p class="muted">默认保留 30 天，可按需要调整。保存后对新删除的内容立即生效，已有内容的到期时间保持不变。</p>
    <form class="recycle-settings-form" :aria-busy="loading || saving" @submit.prevent="save">
      <label :for="fieldID">保留天数</label>
      <div class="recycle-settings-controls">
        <div class="recycle-days-field">
          <input :id="fieldID" v-model="retentionDays" type="number" min="1" max="3650" step="1" required inputmode="numeric" :aria-describedby="`${fieldID}-hint`" :disabled="loading || saving || requiresRead || !settings || !!readError" />
          <span>天</span>
        </div>
        <button type="submit" class="primary-button" :disabled="loading || saving || requiresRead || !!readError || !changed || !valid">{{ saving ? '正在保存…' : '保存设置' }}</button>
        <button type="button" class="secondary-button" :disabled="loading || saving" @click="refresh">{{ loading ? '正在读取…' : '读取已保存配置' }}</button>
      </div>
      <p :id="`${fieldID}-hint`" class="field-hint">填写 1 至 3650 的整数。到期后后台将永久清理文件；手动清空不受此期限限制。</p>
      <p v-if="settings" class="field-hint">{{ readError ? '上次读取' : '当前已保存' }}：{{ settings.retentionDays }} 天{{ changed ? ' · 表单修改尚未保存' : '' }}。</p>
    </form>
    <p v-if="readError" class="error-box" role="alert">读取配置失败：{{ readError }}。请重新读取后操作。</p>
    <p v-if="saveError" class="error-box" role="alert">{{ saveError }}</p>
    <p v-if="feedback" class="recycle-settings-feedback" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.recycle-settings > .muted { margin-top: 12px; font-size: 12px; line-height: 1.8; }
.recycle-settings-form { display: flex; flex-direction: column; gap: 12px; margin-top: 20px; }
.recycle-settings-form > label { font-size: 12px; }
.recycle-settings-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.recycle-days-field { display: flex; align-items: center; gap: 10px; min-width: 0; }
.recycle-days-field input { width: 120px; min-height: 44px; }
.recycle-days-field span { color: var(--muted); font-size: 12px; }
.recycle-settings-controls > button { min-height: 44px; }
.recycle-settings .error-box, .recycle-settings-feedback { margin-top: 16px; }
.recycle-settings-feedback { color: var(--accent); font-size: 12px; line-height: 1.8; }
@media (max-width: 767px) {
  .recycle-settings-controls > button { flex: 1 1 auto; justify-content: center; }
  .recycle-days-field { flex-basis: 100%; }
  .recycle-days-field input { flex: 1; width: 0; }
}
</style>
