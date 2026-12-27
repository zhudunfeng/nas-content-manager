<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import type { TargetMode, TargetPreference } from '../../features/automation/automation'
import { typeLabels } from '../../utils/format'
import type { Library } from '../../features/library/types'
import type { ContentType } from '../../types/media'

/** 所有收集入口共用的媒体目标字段。 */
interface Props {
  /** 目标分类。 */ contentType: ContentType
  /** 是否创建独立媒体库。 */ createLibrary: boolean
  /** 现有目标库编号。 */ libraryId: number
  /** 当前可选择的媒体库。 */ libraries: Library[]
  /** 提交中锁定目标，避免改变幂等意图。 */ disabled?: boolean
  /** 网页输出固定对应视频或音乐分类。 */ fixedType?: boolean
  /** 固定媒体分类时使用的业务说明。 */ fixedTypeHint?: string
  /** 用于读取服务器目标偏好的来源。 */ preferenceSourceId?: string
  /** 服务器实际获取或只读登记模式。 */ preferenceMode?: TargetMode
  /** 已取得预览时进行精确路径复核。 */ preferencePreviewId?: string
  /** 编辑已有策略时保留其明确目标，不应用新默认。 */ preferenceEnabled?: boolean
}
// 可选Boolean属性缺省会被Vue转换为false，必须显式默认启用新意图的目标建议。
const props = withDefaults(defineProps<Props>(), { preferenceEnabled: true })
const emit = defineEmits<{ 'update:contentType': [value: ContentType]; 'update:createLibrary': [value: boolean]; 'update:libraryId': [value: number]; 'preference-loading': [value: boolean] }>()
const matchingLibraries = computed<Library[]>((): Library[] => props.libraries.filter((library: Library): boolean => library.type === props.contentType))
const preferenceMessage = ref<string>('')
const preferenceLoading = ref<boolean>(false)
let preferenceController: AbortController | null = null
let touched: boolean = false

/** 读取建议期间通知外层暂缓新提交，防止失效目标尚未返回就沿用旧建库授权。 */
function setPreferenceLoading(value: boolean): void { preferenceLoading.value = value; emit('preference-loading', value) }
/** 显式手选立即取消迟到建议，之后只使用用户本次选择。 */
function touchTarget(): void {
  touched = true
  preferenceController?.abort()
  preferenceController = null
  setPreferenceLoading(false)
  preferenceMessage.value = ''
}
/** 只向新意图建议经过服务器复核的目标，迟到建议不得覆盖用户选择。 */
async function loadPreference(): Promise<void> {
  preferenceController?.abort()
  preferenceController = null
  preferenceMessage.value = ''
  if (!props.preferenceSourceId || !props.preferenceMode || props.preferenceEnabled === false || props.disabled) { setPreferenceLoading(false); return }
  const request: AbortController = new AbortController()
  preferenceController = request
  setPreferenceLoading(true)
  const query: URLSearchParams = new URLSearchParams({ sourceId: props.preferenceSourceId, mode: props.preferenceMode, contentType: props.contentType })
  if (props.preferencePreviewId) query.set('previewId', props.preferencePreviewId)
  try {
    const result = await api<{ preference: TargetPreference | null }>(`/automation/target-preferences?${query}`, 'GET', undefined, request.signal)
    if (request.signal.aborted || preferenceController !== request || touched || props.disabled) return
    if (!result.preference) return
    if (!result.preference.valid) {
      emit('update:createLibrary', false)
      emit('update:libraryId', 0)
      preferenceMessage.value = `上次目标已失效，请重新选择。${result.preference.reason}`
      return
    }
    emit('update:createLibrary', result.preference.createLibrary)
    emit('update:libraryId', result.preference.libraryId)
    preferenceMessage.value = '已带入上次使用且当前仍有效的入库目标；提交后服务器会记住本次选择。'
  } catch (failure: unknown) {
    if (!isAbort(failure) && preferenceController === request) preferenceMessage.value = `目标建议暂不可用：${errorMessage(failure)}。仍可手动选择。`
  } finally { if (preferenceController === request) { preferenceController = null; setPreferenceLoading(false) } }
}
watch((): [string | undefined, TargetMode | undefined, ContentType] => [props.preferenceSourceId, props.preferenceMode, props.contentType], (): void => { touched = false; void loadPreference() }, { immediate: true })
watch((): [string | undefined, boolean | undefined, boolean | undefined] => [props.preferencePreviewId, props.disabled, props.preferenceEnabled], (): void => {
  if (props.disabled || props.preferenceEnabled === false) { preferenceController?.abort(); preferenceController = null; setPreferenceLoading(false) }
  else if (!touched) void loadPreference()
})
onBeforeUnmount((): void => { preferenceController?.abort(); setPreferenceLoading(false) })

/** 切换分类时重置不兼容的现有库。 */
function changeType(event: Event): void {
  touchTarget()
  const value: string = (event.target as HTMLSelectElement).value
  if (!(value in typeLabels)) return
  emit('update:contentType', value as ContentType)
  emit('update:libraryId', 0)
}
/** 更新目标库编号，保持请求体是数值。 */
function changeLibrary(event: Event): void { touchTarget(); emit('update:libraryId', Number((event.target as HTMLSelectElement).value)) }
/** 显式切换创建目标库的选择。 */
function changeCreate(event: Event): void {
  touchTarget()
  const checked: boolean = (event.target as HTMLInputElement).checked
  emit('update:createLibrary', checked)
  // 新建授权不能携带先前隐藏的现有库编号，避免服务端继续绑定旧目标。
  if (checked) emit('update:libraryId', 0)
}
</script>

<template>
  <fieldset class="collection-target" :disabled="disabled">
    <legend>入库目标</legend>
    <p v-if="preferenceLoading" class="field-hint" role="status">正在核对上次使用的目标…</p>
    <p v-else-if="preferenceMessage" class="field-hint" role="status">{{ preferenceMessage }}</p>
    <div class="collection-field-grid">
      <label>内容类型<select :value="contentType" :disabled="fixedType" @change="changeType"><option v-for="(label, key) in typeLabels" :key="key" :value="key">{{ label }}</option></select><span class="field-hint">{{ fixedType ? fixedTypeHint || '网页输出已对应到视频或音乐；可在输出类型中更改。' : '决定媒体的索引和播放方式。' }}</span></label>
      <label v-if="!createLibrary">已有媒体库<select :value="libraryId" required @change="changeLibrary"><option :value="0" disabled>请选择同类媒体库</option><option v-for="library in matchingLibraries" :key="library.id" :value="library.id">{{ library.name }}</option></select><span class="field-hint">只显示当前内容类型的媒体库。</span></label>
    </div>
    <label class="collection-check"><input type="checkbox" :checked="createLibrary" @change="changeCreate" /><span>创建独立媒体库<span class="field-hint">由服务端按收集目录创建并扫描；已有库路径需符合当前导入方式。</span></span></label>
  </fieldset>
</template>
