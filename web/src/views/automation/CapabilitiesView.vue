<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError, api, createRequestId, errorMessage, isAbort } from '../../utils/api'
import type { CapabilityField, CapabilitySettings } from '../../features/automation/automation'
import type { EngineComponentId } from '../../features/downloads/engine-types'
import EngineStatusCards from '../../components/downloads/engine/EngineStatusCards.vue'
import EngineSetupDialog from '../../components/downloads/engine/EngineSetupDialog.vue'
import PasswordInput from '../../components/shared/PasswordInput.vue'
import Icon from '../../components/shared/Icon.vue'
import UploadSettingsCard from '../../components/uploads/UploadSettingsCard.vue'
import DownloadSettingsCard from '../../components/downloads/DownloadSettingsCard.vue'
import '../../styles/collection.css'
import '../../styles/automation.css'

const emit = defineEmits<{ 'open-sources': []; 'open-imports': [] }>()
const settings = ref<CapabilitySettings | null>(null)
const values = ref<Record<string, string>>({})
const loading = ref<boolean>(false)
const busy = ref<boolean>(false)
const error = ref<string>('')
const feedback = ref<string>('')
const dirty = ref<boolean>(false)
const secretReset = ref<number>(0)
/** 写入结果未知时，保留完全相同的请求与应用选择，秘密只存在当前组件内存。 */
interface PendingCapability {
  /** 原配置版本。 */ revision: string
  /** 本次持久请求身份。 */ requestId: string
  /** 冻结的受控参数。 */ values: Record<string, string>
  /** 原来是否要求应用。 */ apply: boolean
}
const pending = ref<PendingCapability | null>(null)
const engineDialog = ref<boolean>(false)
const engineComponent = ref<EngineComponentId | undefined>(undefined)
const engineRefresh = ref<number>(0)
let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let disposed: boolean = false
const groups = computed<string[]>((): string[] => [...new Set((settings.value?.fields || []).filter((field: CapabilityField): boolean => field.key !== 'searchSourcesFile').map((field: CapabilityField): string => field.group || '能力配置'))])

/** 清空仅存在内存中的敏感表单，并恢复每个密码控件的遮罩。 */
function clearSecrets(): void {
  for (const field of settings.value?.fields || []) if (field.type === 'secret') values.value[field.key] = ''
  secretReset.value++
}
/** 取得本分组的固定字段，不接收浏览器自定义配置键。 */
function fieldsFor(group: string): CapabilityField[] { return (settings.value?.fields || []).filter((field: CapabilityField): boolean => (field.group || '能力配置') === group && field.key !== 'searchSourcesFile') }
/** 将服务器固定的模式和布尔选项解释为中文。 */
function optionLabel(value: string): string { return ({ auto: '自动检测', true: '启用', false: '关闭', disabled: '未启用', managed: '由栖库管理', external: '连接已有服务' } as Record<string, string>)[value] || value }
/** 将服务器固定分组标识转换为设置页中文标题。 */
function groupLabel(value: string): string { return ({ collection: '漫画与视频获取', bt: 'BT 下载', search: 'BT 搜索', worker: '外接执行端' } as Record<string, string>)[value] || value }
/** 显示实际配置来源，不将保存值当作已生效。 */
function sourceLabel(value: string): string { return ({ process: '进程环境', dotenv: '程序 .env', saved: '已保存设置', default: '默认设置', cli: '启动命令参数', deployment: '部署配置' } as Record<string, string>)[value] || value }
/** 显示实际准备和连接阶段。 */
function stateLabel(value: string): string { return ({ ready: '已就绪', disabled: '未启用', unavailable: '暂不可用', initializing: '准备中', preparing: '准备中', error: '需要处理', failed: '需要处理', configured: '已配置', pending: '等待应用', connected: '已连接' } as Record<string, string>)[value] || value }
/** 普通单源的名称、地址或秘密发生明确修改时，切换为普通单源配置。 */
function simpleSearchChanged(): boolean {
  return (settings.value?.fields || []).some((field: CapabilityField): boolean => field.key === 'sourceAPIKey' ? !!values.value[field.key] : ['sourceName', 'sourceURL'].includes(field.key) && (values.value[field.key] ?? '') !== field.savedValue)
}
/** 显式清空高级来源文件路径，保留表单中已有的普通单源信息。 */
function useSimpleSearch(): void { values.value.searchSourcesFile = ''; dirty.value = true }
/** 读取配置事实，用户编辑期间只更新运行状态，避免覆盖未保存输入。 */
async function refresh(reset: boolean = false): Promise<void> {
  if (disposed || document.hidden || controller || busy.value) return
  const request: AbortController = new AbortController()
  controller = request
  loading.value = !settings.value
  try {
    const result: CapabilitySettings = await api<CapabilitySettings>('/capabilities', 'GET', undefined, request.signal)
    if (disposed || request.signal.aborted || controller !== request) return
    settings.value = result
    if (reset || !dirty.value) {
      values.value = Object.fromEntries(result.fields.map((field: CapabilityField): [string, string] => [field.key, field.type === 'secret' ? '' : field.savedValue]))
      dirty.value = false
      secretReset.value++
    }
    error.value = ''
  } catch (failure: unknown) { if (!isAbort(failure) && !disposed) error.value = errorMessage(failure) }
  finally {
    if (controller === request) { controller = null; loading.value = false }
    clearTimeout(timer)
    if (!disposed && !document.hidden) timer = setTimeout((): void => { void refresh() }, 10000)
  }
}
/** 保存固定配置；应用会重启本机服务，独立按钮明确告知浏览器连接将短暂中断。 */
async function save(apply: boolean): Promise<void> {
  if (busy.value || !settings.value?.editable) return
  controller?.abort()
  controller = null
  clearTimeout(timer)
  busy.value = true
  error.value = ''
  feedback.value = ''
  const request: AbortController = new AbortController()
  controller = request
  if (!pending.value) {
    const payload: Record<string, string> = {}
    for (const field of settings.value.fields) {
      const value: string = values.value[field.key] ?? ''
      // 只提交用户真正修改的参数，不能把GET中展示的旧部署值隐式复制进网页保存层。
      if (field.type === 'secret' ? value !== '' : value !== field.savedValue) payload[field.key] = value
    }
    // 高级文件优先级更高；普通单源修改显式撤销该文件选择，避免新单源保存后始终不生效。
    if (simpleSearchChanged()) payload.searchSourcesFile = ''
    pending.value = { revision: settings.value.revision, requestId: createRequestId(), values: payload, apply }
  }
  try {
    const acceptedApply: boolean = pending.value.apply
    const result: CapabilitySettings = await api<CapabilitySettings>('/capabilities', 'PUT', pending.value, request.signal)
    if (disposed || request.signal.aborted) return
    settings.value = result
    values.value = Object.fromEntries(result.fields.map((field: CapabilityField): [string, string] => [field.key, field.type === 'secret' ? '' : field.savedValue]))
    dirty.value = false
    pending.value = null
    feedback.value = acceptedApply ? '设置已保存，正在按后台生命周期应用。服务连接可能短暂中断，请读取状态确认实际就绪。' : '设置已保存。点击“保存并应用”后才会重新启动服务；上层环境覆盖的配置会继续生效。'
    console.info('能力设置保存请求已确认')
  } catch (failure: unknown) {
    if (!isAbort(failure) && !disposed) {
      if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) pending.value = null
      error.value = `${errorMessage(failure)}${pending.value ? '。保存结果尚未确认，表单已锁定；先读取配置，重试仍使用原请求和原应用选择。' : '。请重新读取配置后调整；不会自动重放本次变更。'}`
    }
  } finally {
    clearSecrets()
    if (controller === request) controller = null
    busy.value = false
    if (!disposed && !document.hidden) timer = setTimeout((): void => { void refresh() }, 10000)
  }
}
/** 仅检测当前已生效的连接，不将尚未保存表单拿去安装或获取资源。 */
async function check(): Promise<void> {
  if (busy.value) return
  controller?.abort()
  const request: AbortController = new AbortController()
  controller = request
  busy.value = true
  error.value = ''
  try {
    const result: CapabilitySettings = await api<CapabilitySettings>('/capabilities/check', 'POST', {}, request.signal)
    if (disposed || request.signal.aborted) return
    settings.value = result
    feedback.value = '已检测当前实际配置。表单中尚未应用的值不属于本次检测结果。'
    engineRefresh.value++
  } catch (failure: unknown) { if (!isAbort(failure) && !disposed) error.value = errorMessage(failure) }
  finally { if (controller === request) controller = null; busy.value = false; if (!disposed && !document.hidden) timer = setTimeout((): void => { void refresh() }, 10000) }
}
/** 打开原有引擎管理，保留其部署告知和任务恢复。 */
function manageEngine(component?: EngineComponentId): void { engineComponent.value = component; engineDialog.value = true }
/** 页面重新可见时恢复有界轮询。 */
function visibilityChanged(): void {
  clearTimeout(timer)
  if (document.hidden) { if (!busy.value) { controller?.abort(); controller = null } }
  else void refresh()
}
onMounted((): void => { void refresh(); document.addEventListener('visibilitychange', visibilityChanged) })
onBeforeUnmount((): void => { disposed = true; clearTimeout(timer); controller?.abort(); clearSecrets(); pending.value = null; document.removeEventListener('visibilitychange', visibilityChanged) })
</script>

<template>
  <section class="automation-page" aria-label="统一能力设置">
    <div class="automation-heading"><div><h2>获取与自动化能力</h2><p class="field-hint">在字段下查看调整影响。检测当前能力会检查已生效的连接和配置。</p></div><div class="automation-actions"><button class="secondary-button" :disabled="busy || loading" @click="refresh(true)"><Icon name="refresh" />重新读取配置</button><button class="secondary-button" :disabled="busy || loading" @click="check">检测当前能力</button></div></div>
    <p v-if="loading" role="status">正在读取能力设置…</p>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>
    <p v-if="feedback" class="automation-feedback" role="status">{{ feedback }}</p>
    <UploadSettingsCard />
    <DownloadSettingsCard />
    <template v-if="settings">
      <div class="automation-grid"><article v-for="state in settings.states" :key="state.kind" class="automation-card"><h3>{{ state.name }}<span class="status-pill">{{ stateLabel(state.state) }}</span></h3><p class="field-hint">{{ state.reason }}</p></article></div>
      <h3 id="capability-host-heading">宿主连接与插件配置</h3>
      <p class="section-note">{{ settings.message }}</p>
      <p v-if="settings.restartPending" class="automation-feedback" role="status">存在已保存且等待应用的设置。应用会重新启动服务，当前播放和下载协调可能短暂中断。</p>
      <form v-if="settings.fields.length" class="collection-form capability-form" aria-labelledby="capability-host-heading" @submit.prevent="save(false)">
        <fieldset v-for="group in groups" :key="group" class="automation-fieldset" :disabled="busy || !!pending || !settings.editable">
          <legend>{{ groupLabel(group) }}</legend>
          <div class="automation-field-grid">
            <div v-for="field in fieldsFor(group)" :key="field.key" class="automation-field">
              <label :for="`capability-${field.key}`">{{ field.label }}</label>
              <select v-if="field.type === 'select'" :id="`capability-${field.key}`" v-model="values[field.key]" :aria-describedby="`capability-hint-${field.key}`" @change="dirty = true">
                <option v-for="option in field.options" :key="option" :value="option">{{ optionLabel(option) }}</option>
              </select>
              <PasswordInput v-else-if="field.type === 'secret'" :id="`capability-${field.key}`" :key="`${field.key}-${secretReset}`" v-model="values[field.key]!" :secret-label="field.label" :disabled="busy || !!pending || !settings.editable" autocomplete="new-password" :placeholder="field.configured ? '已配置，留空保留原值' : '输入凭据'" :aria-describedby="`capability-hint-${field.key}`" @input="dirty = true" />
              <input v-else :id="`capability-${field.key}`" v-model="values[field.key]" autocomplete="off" :aria-describedby="`capability-hint-${field.key}`" @input="dirty = true" />
              <p :id="`capability-hint-${field.key}`" class="field-hint">{{ field.description }}</p>
              <p class="field-hint">当前来源：{{ sourceLabel(field.source) }}<template v-if="field.type !== 'secret'"> · 生效值：{{ field.value || '未设置' }}</template><template v-else> · {{ field.configured ? '已配置凭据' : '尚未配置凭据' }}</template><strong v-if="field.overridden" class="danger-text"> · 保存值受上层配置覆盖</strong></p>
            </div>
          </div>
        </fieldset>
        <details v-if="settings.fields.some((field): boolean => field.key === 'searchSourcesFile')" class="automation-fieldset">
          <summary>高级搜索来源文件</summary>
          <div v-for="field in settings.fields.filter((entry): boolean => entry.key === 'searchSourcesFile')" :key="field.key" class="automation-field">
            <label :for="`capability-${field.key}`">{{ field.label }}</label>
            <input :id="`capability-${field.key}`" v-model="values[field.key]" :disabled="busy || !!pending || !settings.editable" :aria-describedby="`capability-hint-${field.key} capability-advanced-search-switch`" @input="dirty = true" />
            <p :id="`capability-hint-${field.key}`" class="field-hint">{{ field.description }}</p>
            <p id="capability-advanced-search-switch" class="field-hint">修改普通单源的名称、接口地址或密钥时，保存会清空高级文件路径并切回普通单源。</p>
            <button v-if="settings.editable" class="secondary-button" type="button" :disabled="busy || !!pending" @click="useSimpleSearch">清空高级文件，使用普通单源</button>
          </div>
        </details>
        <p v-if="settings.editable" class="field-hint">应用后，可用「检测当前能力」核实新连接。</p>
        <div v-if="settings.editable && !pending" class="automation-actions"><button class="secondary-button" type="submit" :disabled="busy">{{ busy ? '正在处理…' : '仅保存设置' }}</button><button class="primary-button" type="button" :disabled="busy" @click="save(true)">保存并应用（重启服务）</button></div>
        <div v-if="pending" class="automation-feedback" role="status"><p>本次{{ pending.apply ? '保存并应用' : '仅保存' }}结果待确认。请保留此页面，重试会沿用原请求，不改变已冻结参数。</p><button class="secondary-button" type="button" :disabled="busy" @click="save(pending.apply)">重试原保存请求</button></div>
      </form>
    </template>
    <EngineStatusCards :paused="engineDialog" :refresh-key="engineRefresh" @manage="manageEngine" />
    <div class="automation-grid"><article class="automation-card"><h3>RSS 订阅与外部服务</h3><p class="field-hint">来源连接、私密凭据和订阅规则在资源收集中管理。RSS 首次收取建立基线，历史回填需明确操作。</p><button class="secondary-button" @click="emit('open-sources')">管理来源与订阅</button></article><article class="automation-card"><h3>外部成品自动入库</h3><p class="field-hint">完成目录映射经过稳定观察后，复用原有入库校验和扫描。</p><button class="secondary-button" @click="emit('open-imports')">管理自动入库</button></article></div>
  </section>
  <EngineSetupDialog v-if="engineDialog" :initial-component="engineComponent" @close="engineDialog = false; engineRefresh++" />
</template>
