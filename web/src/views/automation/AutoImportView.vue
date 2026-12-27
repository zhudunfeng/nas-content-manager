<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError, api, errorMessage, isAbort } from '../../utils/api'
import type { ImportMapping, ImportMappingInput } from '../../features/automation/automation'
import type { CollectionCapabilities, CollectionSource } from '../../features/collection/types'
import type { Library } from '../../features/library/types'
import type { ContentType } from '../../types/media'
import { formatDate, typeLabels } from '../../utils/format'
import CollectionTargetFields from '../../components/collection/CollectionTargetFields.vue'
import DialogShell from '../../components/shared/DialogShell.vue'
import Icon from '../../components/shared/Icon.vue'
import '../../styles/collection.css'
import '../../styles/automation.css'

/** 待处理入口可以直接定位到指定映射。 */
interface Props { /** 需要打开的映射编号。 */ initialMappingId?: string }
const props = defineProps<Props>()
const emit = defineEmits<{ 'open-sources': []; 'open-tasks': []; opened: [] }>()
const mappings = ref<ImportMapping[]>([])
const sources = ref<CollectionSource[]>([])
const capabilities = ref<CollectionCapabilities | null>(null)
const libraries = ref<Library[]>([])
const loading = ref<boolean>(true)
const error = ref<string>('')
const actionError = ref<string>('')
const feedback = ref<string>('')
const showDialog = ref<boolean>(false)
const editing = ref<ImportMapping | null>(null)
const sourceId = ref<string>('')
const rootId = ref<string>('')
const path = ref<string>('')
const contentType = ref<ContentType>('video')
const createLibrary = ref<boolean>(true)
const libraryId = ref<number>(0)
const enabled = ref<boolean>(false)
const stableSeconds = ref<number>(60)
const includeExisting = ref<boolean>(false)
const consent = ref<boolean>(false)
const saving = ref<boolean>(false)
const uncertain = ref<boolean>(false)
const formError = ref<string>('')
const busyID = ref<string>('')
let controller: AbortController | null = null
let actionController: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let disposed: boolean = false
const externalSources = computed<CollectionSource[]>((): CollectionSource[] => sources.value.filter((source: CollectionSource): boolean => source.kind === 'external'))
const roots = computed<CollectionCapabilities['roots']>((): CollectionCapabilities['roots'] => (capabilities.value?.roots || []).filter((root): boolean => root.id.startsWith('media-')))

/** 显示发现、稳定与阻塞阶段，不把任务受理数当成入库完成数。 */
function mappingState(value: string): string { return ({ disabled: '已停用', watching: '持续观察', stabilizing: '等待文件稳定', blocked: '需要处理' } as Record<string, string>)[value] || value }
/** 从原业务来源显示映射名称。 */
function sourceName(id: string): string { return sources.value.find((source: CollectionSource): boolean => source.id === id)?.name || '外部来源' }
/** 分别读取映射和授权事实，失败保留上次快照。 */
async function refresh(): Promise<void> {
  if (disposed || document.hidden || controller) return
  const request: AbortController = new AbortController()
  controller = request
  clearTimeout(timer)
  try {
    const [mappingResult, sourceResult, capabilityResult, libraryResult] = await Promise.allSettled([
      api<{ mappings: ImportMapping[] }>('/automation/import-mappings', 'GET', undefined, request.signal),
      api<{ sources: CollectionSource[] }>('/collection/sources', 'GET', undefined, request.signal),
      api<CollectionCapabilities>('/collection/capabilities', 'GET', undefined, request.signal),
      api<{ libraries: Library[] }>('/libraries', 'GET', undefined, request.signal),
    ])
    if (disposed || request.signal.aborted || controller !== request) return
    const failures: string[] = []
    if (mappingResult.status === 'fulfilled') mappings.value = mappingResult.value.mappings
    else if (!isAbort(mappingResult.reason)) failures.push(`映射：${errorMessage(mappingResult.reason)}`)
    if (sourceResult.status === 'fulfilled') sources.value = sourceResult.value.sources
    else if (!isAbort(sourceResult.reason)) failures.push(`来源：${errorMessage(sourceResult.reason)}`)
    if (capabilityResult.status === 'fulfilled') capabilities.value = capabilityResult.value
    else if (!isAbort(capabilityResult.reason)) failures.push(`授权目录：${errorMessage(capabilityResult.reason)}`)
    if (libraryResult.status === 'fulfilled') libraries.value = libraryResult.value.libraries
    else if (!isAbort(libraryResult.reason)) failures.push(`媒体库：${errorMessage(libraryResult.reason)}`)
    error.value = failures.join('；')
    if (props.initialMappingId && !showDialog.value) {
      const mapping: ImportMapping | undefined = mappings.value.find((entry: ImportMapping): boolean => entry.id === props.initialMappingId)
      if (mapping) open(mapping)
      else if (mappingResult.status === 'fulfilled') actionError.value = '该映射已不可用，请查看当前记录。'
      emit('opened')
    }
  } finally { if (controller === request) { controller = null; loading.value = false; if (!disposed && !document.hidden) timer = setTimeout((): void => { void refresh() }, 6000) } }
}
/** 手动刷新不改变已打开编辑表单的修订与目标。 */
function restart(): void { controller?.abort(); controller = null; clearTimeout(timer); void refresh() }
/** 新建或编辑时复制服务器事实，启用持续发现需要本次明确授权。 */
function open(mapping: ImportMapping | null = null): void {
  if (saving.value || busyID.value || showDialog.value) return
  editing.value = mapping
  sourceId.value = mapping?.sourceId || externalSources.value[0]?.id || ''
  const source: CollectionSource | undefined = externalSources.value.find((entry: CollectionSource): boolean => entry.id === sourceId.value)
  rootId.value = mapping?.rootId || source?.rootId || ''
  path.value = mapping?.path || source?.path || ''
  contentType.value = mapping?.contentType || 'video'
  createLibrary.value = mapping?.createLibrary ?? true
  libraryId.value = mapping?.libraryId || 0
  enabled.value = mapping?.enabled ?? false
  stableSeconds.value = mapping?.stableSeconds ?? 60
  includeExisting.value = mapping?.includeExisting ?? false
  consent.value = false
  uncertain.value = false
  formError.value = ''
  showDialog.value = true
}
/** 改变来源后仅在新建流程预填来源的完成目录，用户仍可明确选择授权目录。 */
function changeSource(): void {
  const source: CollectionSource | undefined = externalSources.value.find((entry: CollectionSource): boolean => entry.id === sourceId.value)
  rootId.value = source?.rootId || ''
  path.value = source?.path || ''
  consent.value = false
}
/** 保存目录与目标的明确授权，未知写入结果必须先读取映射列表对账。 */
async function save(): Promise<void> {
  if (saving.value || busyID.value || uncertain.value) return
  if (!sourceId.value || !rootId.value || (!createLibrary.value && !libraryId.value)) { formError.value = '请选择外部来源、已授权完成目录和入库目标。'; return }
  if (enabled.value && !consent.value) { formError.value = '启用持续导入前，请确认完成目录与本次自动入库授权。'; return }
  const body: ImportMappingInput = { sourceId: sourceId.value, rootId: rootId.value, path: path.value.trim(), contentType: contentType.value, createLibrary: createLibrary.value, libraryId: createLibrary.value ? 0 : libraryId.value, enabled: enabled.value, stableSeconds: stableSeconds.value, includeExisting: includeExisting.value, revision: editing.value?.revision || 0 }
  const request: AbortController = new AbortController()
  actionController = request
  saving.value = true
  formError.value = ''
  try {
    await api<{ mapping: ImportMapping }>(`/automation/import-mappings${editing.value ? `/${encodeURIComponent(editing.value.id)}` : ''}`, editing.value ? 'PATCH' : 'POST', body, request.signal)
    if (disposed || request.signal.aborted) return
    showDialog.value = false
    feedback.value = '映射已保存。文件需经过稳定观察和原有任务校验，实际扫描覆盖后才算入库。'
    console.info('外部成品自动入库映射已保存')
    restart()
  } catch (failure: unknown) {
    if (!isAbort(failure) && !disposed) {
      uncertain.value = !(failure instanceof ApiError && failure.status >= 400 && failure.status < 500)
      formError.value = `${errorMessage(failure)}${uncertain.value ? '。保存结果尚未确认，请关闭并刷新映射列表核对，勿重复新建。' : failure instanceof ApiError && failure.status === 409 ? '。配置已变化，请关闭并重新打开最新映射。' : ''}`
    }
  } finally { if (actionController === request) { actionController = null; saving.value = false } }
}
/** 立即检查仍遵守稳定窗口和持久请求身份，不能直接宣称已入库。 */
async function run(mapping: ImportMapping): Promise<void> {
  if (busyID.value || saving.value || showDialog.value) return
  const request: AbortController = new AbortController()
  actionController = request
  busyID.value = mapping.id
  actionError.value = ''
  try {
    await api<{ mapping: ImportMapping }>(`/automation/import-mappings/${encodeURIComponent(mapping.id)}/run`, 'POST', { revision: mapping.revision }, request.signal)
    if (disposed || request.signal.aborted) return
    feedback.value = '已请求一次有界检查；尚未稳定的文件会继续等待。'
    restart()
  } catch (failure: unknown) { if (!isAbort(failure) && !disposed) actionError.value = errorMessage(failure) }
  finally { if (actionController === request) { actionController = null; busyID.value = '' } }
}
/** 返回前台读取新事实，离开时停止调度。 */
function visibilityChanged(): void { if (document.hidden) { clearTimeout(timer); controller?.abort(); controller = null } else restart() }
watch((): string | undefined => props.initialMappingId, (): void => { if (props.initialMappingId) restart() })
// 任何授权字段变化都重新确认，避免勾选后悄然改变完成目录或入库目标。
watch([sourceId, rootId, path, contentType, createLibrary, libraryId, enabled, stableSeconds, includeExisting], (): void => { consent.value = false })
onMounted((): void => { void refresh(); document.addEventListener('visibilitychange', visibilityChanged) })
onBeforeUnmount((): void => { disposed = true; clearTimeout(timer); controller?.abort(); actionController?.abort(); document.removeEventListener('visibilitychange', visibilityChanged) })
</script>

<template>
  <section class="automation-page" aria-label="外部成品自动入库">
    <div class="automation-heading"><div><h2>让外部成品持续进入媒体库</h2><p class="field-hint">只观察明确授权的完成目录，原始文件保持只读。下载中的目录请勿加入映射。</p></div><div class="automation-actions"><button class="secondary-button" :disabled="loading" @click="restart"><Icon name="refresh" />刷新映射</button><button class="primary-button" :disabled="loading || !!error || !externalSources.length" @click="open()"><Icon name="plus" />添加自动入库映射</button></div></div>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p><p v-if="actionError" class="error-box" role="alert">{{ actionError }}</p><p v-if="feedback" class="automation-feedback" role="status">{{ feedback }}</p>
    <p class="section-note">完成目录应由外部服务在成品就绪后移动进入。大小和修改时间稳定是观察条件，不能证明任意生产者已结束写入。</p>
    <div v-if="!loading && !externalSources.length && !error" class="collection-empty"><Icon name="collection" :size="36" /><h3>先连接一个外部来源</h3><p>添加 MoviePilot、AutoBangumi、Sonarr 或 Radarr 来源后，明确选择其完成目录。</p><button class="secondary-button" @click="emit('open-sources')">管理外部来源</button></div>
    <p v-else-if="loading && !mappings.length" role="status">正在读取自动入库映射…</p>
    <div v-else-if="!mappings.length && !error" class="collection-empty"><Icon name="folder" :size="36" /><h3>尚未配置自动入库</h3><p>添加映射并明确启用后，后台会持续观察稳定成品。</p></div>
    <div v-else class="automation-grid"><article v-for="mapping in mappings" :key="mapping.id" class="automation-card" :data-mapping-id="mapping.id"><h3>{{ sourceName(mapping.sourceId) }}<span class="status-pill">{{ mappingState(mapping.state) }}</span></h3><p class="field-hint">{{ roots.find((root): boolean => root.id === mapping.rootId)?.path || mapping.rootId }} / {{ mapping.path || '根目录' }}</p><p>{{ typeLabels[mapping.contentType] }} · {{ mapping.libraryId ? libraries.find((library): boolean => library.id === mapping.libraryId)?.name || '原目标已不可用' : mapping.createLibrary ? '首次创建独立媒体库' : '等待指定目标' }}</p><div class="automation-meta"><span>稳定窗口 {{ mapping.stableSeconds }} 秒</span><span>待观察 {{ mapping.pendingCount }}</span><span>任务已受理 {{ mapping.acceptedCount }}</span></div><p class="field-hint">最近成功检查：{{ formatDate(mapping.lastSuccessAt) }}<br />已受理数量不代表实际入库完成，请到收集任务查看。</p><p v-if="mapping.lastError" class="error-box">{{ mapping.lastError }}</p><div class="automation-actions"><button class="secondary-button" :disabled="!!busyID" @click="open(mapping)">编辑映射</button><button class="secondary-button" :disabled="!!busyID || !mapping.enabled" @click="run(mapping)">{{ busyID === mapping.id ? '检查已请求…' : '立即检查' }}</button><button class="text-button" @click="emit('open-tasks')">查看收集任务</button></div></article></div>
  </section>
  <DialogShell v-if="showDialog" :title="editing ? '编辑自动入库映射' : '添加自动入库映射'" @close="!saving && (showDialog = false)">
    <form class="collection-form" @submit.prevent="save"><fieldset class="automation-fieldset" :disabled="saving || uncertain"><legend>已授权的完成目录</legend><div class="collection-field-grid"><label>外部来源<select v-model="sourceId" required @change="changeSource"><option value="" disabled>选择外部来源</option><option v-for="source in externalSources" :key="source.id" :value="source.id">{{ source.name }}{{ source.enabled ? '' : '（已停用）' }}</option></select><span class="field-hint">来源需启用后才能持续导入。</span></label><label>完成目录所在的授权根<select v-model="rootId" required><option value="" disabled>选择已授权媒体根</option><option v-for="root in roots" :key="root.id" :value="root.id">{{ root.name }} · {{ root.path }}</option></select><span class="field-hint">这里只能使用部署或本机已经授权的目录。</span></label><label>完成目录相对路径<input v-model="path" maxlength="1024" placeholder="例如：complete/series" /><span class="field-hint">位于所选根目录内；留空使用该根。不要填写下载临时目录。</span></label><label>稳定窗口（秒）<input v-model.number="stableSeconds" type="number" min="5" max="86400" required /><span class="field-hint">默认60秒，至少两次成功观察且文件版本不变后才会提交。</span></label></div></fieldset>
      <CollectionTargetFields v-model:content-type="contentType" v-model:create-library="createLibrary" v-model:library-id="libraryId" :libraries="libraries" :disabled="saving || uncertain" />
      <label class="collection-check"><input v-model="includeExisting" type="checkbox" :disabled="saving || uncertain" /><span>将首次发现时已存在的成品也纳入导入<span class="field-hint">默认不勾选：先建立历史基线，之后的新成品才进入稳定观察。</span></span></label><label class="collection-check"><input v-model="enabled" type="checkbox" :disabled="saving || uncertain" /><span>启用持续自动入库<span class="field-hint">停用只暂停新发现，保留已受理任务和历史身份。</span></span></label><label v-if="enabled" class="collection-check collection-consent"><input v-model="consent" type="checkbox" :disabled="saving || uncertain" /><span>我确认这是外部服务的完成目录，并授权按上述目标自动入库<span class="field-hint">原文件只读；目录、来源或目标失效后会进入“需要处理”。</span></span></label><p v-if="formError" class="error-box" role="alert">{{ formError }}</p><div class="dialog-actions"><button class="secondary-button" type="button" :disabled="saving" @click="showDialog = false; restart()">关闭</button><button class="primary-button" type="submit" :disabled="saving || uncertain || (enabled && !consent)">{{ saving ? '正在保存…' : '保存映射' }}</button></div>
    </form>
  </DialogShell>
</template>
