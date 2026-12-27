<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, createRequestId, errorMessage, isAbort } from '../../utils/api'
import type { UploadSettings } from '../../features/uploads/uploads'

/** 结果未知时保持原意图和版本，避免重试覆盖其他页面的设置。 */
interface PendingUploadSettings {
  /** 保存前的版本。 */ revision: string
  /** 同一次操作的稳定编号。 */ requestId: string
  /** 本次明确选择的状态。 */ enabled: boolean
}
const settings = ref<UploadSettings | null>(null)
const enabled = ref<boolean>(true)
const loading = ref<boolean>(false)
const saving = ref<boolean>(false)
const error = ref<string>('')
const feedback = ref<string>('')
const pending = ref<PendingUploadSettings | null>(null)
const requiresRead = ref<boolean>(false)
const dirty = ref<boolean>(false)
let controller: AbortController | null = null
let disposed: boolean = false
const changed = computed<boolean>((): boolean => settings.value !== null && settings.value.enabled !== enabled.value)
const state = computed<string>((): string => settings.value?.available ? '可上传' : settings.value?.enabled ? '暂不可用' : '已关闭')
const source = computed<string>((): string => ({ saved: '已保存设置', deployment: '部署配置', default: '默认设置' })[settings.value?.source || 'default'])

/** 读取独立应用设置；读取事实不会替换未保存或结果未知的选择。 */
async function refresh(reset: boolean = false): Promise<void> {
  if (disposed || controller || saving.value) return
  const request: AbortController = new AbortController()
  controller = request
  loading.value = true
  try {
    const result: UploadSettings = await api<UploadSettings>('/uploads/settings', 'GET', undefined, request.signal)
    if (disposed || request.signal.aborted || controller !== request) return
    settings.value = result
    if (!pending.value && (reset || !dirty.value)) { enabled.value = result.enabled; dirty.value = false }
    requiresRead.value = false
    error.value = ''
  } catch (failure: unknown) {
    if (!disposed && !isAbort(failure)) error.value = errorMessage(failure)
  } finally {
    if (controller === request) { controller = null; loading.value = false }
  }
}

/** 保存并即时应用上传开关；网络结果未知时只允许重试原请求。 */
async function save(): Promise<void> {
  if (disposed || saving.value || loading.value || requiresRead.value || !settings.value || (!pending.value && !changed.value)) return
  const request: AbortController = new AbortController()
  controller = request
  saving.value = true
  error.value = ''
  feedback.value = ''
  if (!pending.value) pending.value = { revision: settings.value.revision, requestId: createRequestId(), enabled: enabled.value }
  try {
    const result: UploadSettings = await api<UploadSettings>('/uploads/settings', 'PUT', pending.value, request.signal)
    if (disposed || request.signal.aborted || controller !== request) return
    settings.value = result
    enabled.value = result.enabled
    dirty.value = false
    pending.value = null
    feedback.value = result.enabled ? result.available ? '本地上传已启用，设置已保存，无需重启。' : '启用设置已保存，上传目录仍需处理，请查看上方原因。' : '本地上传已关闭，设置已保存。已确认分片和已有内容会保留。'
    console.info('本地上传设置已保存')
  } catch (failure: unknown) {
    if (disposed || isAbort(failure)) return
    if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) {
      pending.value = null
      requiresRead.value = true
      error.value = `${errorMessage(failure)}。请重新读取上传设置，核对后再保存。`
    } else error.value = `${errorMessage(failure)}。保存结果尚未确认，请重试原保存请求。`
  } finally {
    if (controller === request) controller = null
    saving.value = false
  }
}

/** 标记管理员正在修改上传配置并清除旧的成功提示。 */
function markDirty(): void { dirty.value = true; feedback.value = '' }

/** 返回页面时只更新服务端事实，保留用户尚未保存的选择。 */
function refreshOnReturn(): void { if (!document.hidden && !dirty.value && !pending.value) void refresh() }
onMounted((): void => { void refresh(); document.addEventListener('visibilitychange', refreshOnReturn) })
onBeforeUnmount((): void => { disposed = true; controller?.abort(); pending.value = null; document.removeEventListener('visibilitychange', refreshOnReturn) })
</script>

<template>
  <section class="automation-card upload-settings-card" aria-labelledby="upload-settings-heading" :aria-busy="loading || saving">
    <h3 id="upload-settings-heading">本地上传<span v-if="settings" class="status-pill">{{ state }}</span></h3>
    <p class="field-hint">默认启用，支持视频、漫画、小说和图片。保存后立即生效，无需重启服务。</p>
    <p v-if="loading" class="field-hint" role="status">正在读取上传设置…</p>
    <template v-if="settings">
      <p v-if="settings.reason" class="section-note">{{ settings.reason }}</p>
      <form class="upload-settings-form" @submit.prevent="save">
        <label class="upload-settings-toggle" for="upload-settings-enabled"><input id="upload-settings-enabled" v-model="enabled" type="checkbox" :disabled="loading || saving || !!pending || requiresRead" aria-describedby="upload-settings-hint" @change="markDirty" /><span>启用本地上传</span></label>
        <p id="upload-settings-hint" class="field-hint">关闭后无法新建上传或继续写入分片，后台整理也会暂停。已确认的分片会保留，重新启用后可以继续处理。已经入库的内容仍可访问。</p>
        <p class="field-hint">配置来源 · {{ source }}</p>
        <div class="automation-actions"><button class="primary-button" type="submit" :disabled="loading || saving || requiresRead || (!pending && !changed)">{{ saving ? '正在保存…' : pending ? '重试原保存请求' : '保存上传设置' }}</button><button class="secondary-button" type="button" :disabled="loading || saving" @click="refresh(true)">重新读取上传设置</button></div>
        <p v-if="pending && !saving" class="field-hint" role="status">本次保存结果待确认，开关已锁定。重试会使用原来的选择和请求编号。</p>
      </form>
    </template>
    <button v-else-if="!loading" class="secondary-button" type="button" @click="refresh(true)">重新读取上传设置</button>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>
    <p v-if="feedback" class="automation-feedback" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.upload-settings-form { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.upload-settings-toggle { display: flex; flex-direction: row; align-items: center; gap: 12px; min-height: 44px; cursor: pointer; }
.upload-settings-toggle input { width: 20px; height: 20px; min-height: 20px; padding: 0; flex: 0 0 auto; accent-color: var(--accent); }
</style>
