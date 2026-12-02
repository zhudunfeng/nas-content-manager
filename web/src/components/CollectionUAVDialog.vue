<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, createRequestId, errorMessage, isAbort } from '../api'
import { collectionTime } from '../collection'
import { uavSiteDefinition, uavSites } from '../uav'
import type { UAVSiteDefinition } from '../uav'
import type { CollectionCapabilities, CollectionCapability, CollectionPreview, CollectionSource, CollectionTask, CollectionUAVAccessMode, CollectionUAVItem, CollectionUAVOptions, CollectionUAVPage, CollectionUAVResolution, CollectionUAVRoute, CollectionUAVSite, Library } from '../types'
import CollectionTargetFields from './CollectionTargetFields.vue'
import DialogShell from './DialogShell.vue'
import Icon from './Icon.vue'

/** 视频入口只接收已保存的来源与现有媒体库。 */
interface Props {
  /** 来源快照。 */ sources: CollectionSource[]
  /** 现有媒体库。 */ libraries: Library[]
  /** 实际执行端能力。 */ capabilities: CollectionCapabilities | null
  /** 优先选择的来源。 */ initialSourceId?: string
}
/** 首次提交后固定意图，网络结果不明时仍复用原始请求。 */
interface TaskInput {
  /** 持久幂等编号。 */ requestId: string
  /** 已确认的预览。 */ previewId: string
  /** 固定视频分类。 */ contentType: 'video'
  /** 是否创建独立媒体库。 */ createLibrary: boolean
  /** 现有目标库。 */ libraryId: number
}
const props = defineProps<Props>()
const emit = defineEmits<{ close: []; 'open-task': [task: CollectionTask] }>()
const sources = computed<CollectionSource[]>((): CollectionSource[] => props.sources.filter((source: CollectionSource): boolean => source.kind === 'uav' && source.enabled))
const sourceId = ref<string>(sources.value.find((source: CollectionSource): boolean => source.id === props.initialSourceId)?.id || sources.value[0]?.id || '')
const site = ref<CollectionUAVSite>('jable')
const definition = computed<UAVSiteDefinition>((): UAVSiteDefinition => uavSiteDefinition(site.value))
const source = computed<CollectionSource | undefined>((): CollectionSource | undefined => sources.value.find((entry: CollectionSource): boolean => entry.id === sourceId.value))
const mode = ref<'search' | 'url'>('search')
const query = ref<string>('')
const videoURL = ref<string>('')
const accessMode = ref<CollectionUAVAccessMode>('anonymous')
const mirror = ref<string>('')
const route = ref<CollectionUAVRoute>('auto')
const resolution = ref<CollectionUAVResolution>('highest')
const result = ref<CollectionUAVPage | null>(null)
const searchError = ref<string>('')
const searching = ref<boolean>(false)
const selected = ref<CollectionUAVItem | null>(null)
const preview = ref<CollectionPreview | null>(null)
const busy = ref<boolean>(false)
const previewing = ref<boolean>(false)
const error = ref<string>('')
const preferenceLoading = ref<boolean>(false)
const createLibrary = ref<boolean>(true)
const libraryId = ref<number>(0)
const input = ref<TaskInput | null>(null)
const now = ref<number>(Date.now())
const controller: AbortController = new AbortController()
let searchController: AbortController | null = null
let previewController: AbortController | null = null
/** 每秒检查预览有效期，退出时释放计时器。 */
const expiryTimer: ReturnType<typeof setInterval> = setInterval((): void => { now.value = Date.now() }, 1000)
const expired = computed<boolean>((): boolean => !!preview.value && (!Number.isFinite(Date.parse(preview.value.expiresAt)) || Date.parse(preview.value.expiresAt) <= now.value))
const matchingAuthHosts = computed<string[]>((): string[] => (source.value?.uavAuthHosts || []).filter((host: string): boolean => definition.value.hosts.includes(host) && (!mirror.value || host === mirror.value)))
const unavailableReason = computed<string>((): string => {
  if (!sources.value.some((source: CollectionSource): boolean => source.id === sourceId.value)) return '还没有启用的 UAV 来源，请先添加或启用视频插件来源。'
  if (!props.capabilities) return '平台能力尚未读取成功，请关闭弹窗并刷新状态。'
  if (!props.capabilities.workerReady) return props.capabilities.workerReason || '获取执行端尚未连接。'
  const capability = props.capabilities.capabilities.find((entry: CollectionCapability): boolean => entry.kind === 'uav')
  if (!capability?.available) return capability?.reason || '执行端尚未启用或安装 UAV 视频插件，请按部署文档配置后重启执行端。'
  if (accessMode.value === 'authenticated' && !matchingAuthHosts.value.length) return '当前站点或镜像没有已保存会话，请在视频来源中配置对应域名的 Cookie 与 User-Agent。'
  return ''
})

/** 只组装公开选择，省略默认字段以保留历史请求语义。 */
function options(): CollectionUAVOptions | undefined {
  const value: CollectionUAVOptions = {}
  if (accessMode.value !== 'anonymous') value.accessMode = accessMode.value
  if (mirror.value) value.mirror = mirror.value
  if (site.value === 'supjav' && route.value !== 'auto') value.route = route.value
  if (resolution.value !== 'highest') value.resolution = resolution.value
  return Object.keys(value).length ? value : undefined
}
/** 取消旧搜索并隔离迟到响应，错误不作为空结果展示。 */
function clearSearch(): void {
  searchController?.abort()
  searchController = null
  searching.value = false
  result.value = null
  searchError.value = ''
}
/** 输入变化使旧选择和预览失效，已提交意图保持锁定。 */
function clearSelection(): void {
  if (input.value) return
  previewController?.abort()
  previewController = null
  previewing.value = false
  selected.value = null
  preview.value = null
  error.value = ''
}
/** 查询固定站点的一页结果，不推测上游未知的总数量。 */
async function search(page: number = 1): Promise<void> {
  if (busy.value || input.value || unavailableReason.value || !definition.value.searchable || mode.value !== 'search') return
  const value: string = query.value.trim()
  if (!value || Array.from(value).length > 120 || /[\u0000-\u001f\u007f]/.test(value)) { searchError.value = '请输入 1–120 个字符的视频关键词。'; return }
  if (!Number.isInteger(page) || page < 1 || page > 1000) { searchError.value = '搜索页码超出允许范围。'; return }
  clearSearch()
  clearSelection()
  const request: AbortController = new AbortController()
  searchController = request
  searching.value = true
  try {
    const response = await api<CollectionUAVPage>(`/collection/sources/${encodeURIComponent(sourceId.value)}/uav/search`, 'POST', { site: site.value, query: value, page, uavOptions: options() }, request.signal)
    if (request.signal.aborted || searchController !== request) return
    result.value = response
  } catch (failure: unknown) {
    if (!request.signal.aborted && searchController === request && !isAbort(failure)) searchError.value = errorMessage(failure)
  } finally {
    if (searchController === request) { searchController = null; searching.value = false }
  }
}
/** 选择单个结果后先读取服务端预览，不直接触发下载。 */
async function selectVideo(item: CollectionUAVItem): Promise<void> {
  if (busy.value || input.value || unavailableReason.value) return
  clearSelection()
  selected.value = item
  await loadPreview()
}
/** 只检查固定站点的单视频链接格式，服务端独立执行路径和编号白名单校验。 */
function validVideoURL(): boolean {
  try {
    const value: string = videoURL.value.trim()
    const parsed: URL = new URL(value)
    return value.length <= 2048 && !/[\u0000-\u0020\u007f]/.test(value) && parsed.protocol === 'https:' && !parsed.username && !parsed.password && !parsed.hash && !parsed.port && definition.value.hosts.includes(parsed.hostname)
  } catch {
    // 格式错误用于本地表单提示，真实来源校验仍由服务端负责。
    return false
  }
}
/** 预览只提交公开选择，旧请求被取消后也不能覆盖当前选择。 */
async function loadPreview(): Promise<void> {
  if (busy.value || input.value || (mode.value === 'search' && !selected.value) || unavailableReason.value) return
  if (mode.value === 'url' && !validVideoURL()) { error.value = '请输入所选站点的 HTTPS 单视频链接，不包含账号、片段或额外端口。'; return }
  previewController?.abort()
  const request: AbortController = new AbortController()
  previewController = request
  previewing.value = true
  error.value = ''
  preview.value = null
  const body: { sourceId: string; uavSite: CollectionUAVSite; videoId?: string; uavUrl?: string; uavOptions?: CollectionUAVOptions } = { sourceId: sourceId.value, uavSite: site.value, uavOptions: options() }
  if (mode.value === 'url') body.uavUrl = videoURL.value.trim()
  else if (selected.value) body.videoId = selected.value.videoId
  try {
    const response = await api<{ preview: CollectionPreview }>('/collection/previews', 'POST', body, request.signal)
    if (!request.signal.aborted && previewController === request) preview.value = response.preview
  } catch (failure: unknown) {
    if (!request.signal.aborted && previewController === request && !isAbort(failure)) error.value = errorMessage(failure)
  } finally {
    if (previewController === request) { previewController = null; previewing.value = false }
  }
}
/** 确认后沿用持久下载与视频扫描流程，未知结果重试保留原请求。 */
async function submit(): Promise<void> {
  if (busy.value || preferenceLoading.value || previewing.value || !preview.value || (!input.value && (expired.value || unavailableReason.value))) return
  if (!input.value && !createLibrary.value && !libraryId.value) { error.value = '请选择视频库或创建独立媒体库。'; return }
  if (!input.value) input.value = { requestId: createRequestId(), previewId: preview.value.id, contentType: 'video', createLibrary: createLibrary.value, libraryId: createLibrary.value ? 0 : libraryId.value }
  busy.value = true
  error.value = ''
  clearSearch()
  try {
    const response = await api<{ task: CollectionTask }>('/collection/tasks', 'POST', input.value, controller.signal)
    if (controller.signal.aborted) return
    console.info('视频插件收集任务已受理')
    emit('open-task', response.task)
  } catch (failure: unknown) { if (!isAbort(failure)) error.value = errorMessage(failure) }
  finally { busy.value = false }
}
/** 参数变化立即取消搜索与预览，已提交的未知结果保留原始意图。 */
function invalidate(): void {
  if (input.value) return
  clearSearch()
  clearSelection()
}
watch(site, (): void => {
  if (input.value) return
  mirror.value = ''
  route.value = 'auto'
  videoURL.value = ''
  if (!definition.value.searchable) mode.value = 'url'
  invalidate()
}, { flush: 'sync' })
watch([sourceId, mode, query, videoURL, accessMode, mirror, route, resolution], invalidate, { flush: 'sync' })
watch((): number => source.value?.revision || 0, invalidate, { flush: 'sync' })
onBeforeUnmount((): void => { clearSearch(); previewController?.abort(); controller.abort(); clearInterval(expiryTimer) })
</script>

<template>
  <DialogShell title="UAV 视频搜索与下载" @close="emit('close')">
    <div class="collection-form">
      <p class="muted">搜索或粘贴单视频链接，选择访问方式与线路，预览后确认下载到视频库。</p>
      <div class="collection-field-grid">
        <label>视频插件来源<select v-model="sourceId" :disabled="busy || !!input"><option value="" disabled>选择已启用的视频来源</option><option v-for="source in sources" :key="source.id" :value="source.id">{{ source.name }}</option></select></label>
        <label>视频站点<select v-model="site" :disabled="busy || !!input"><optgroup label="支持搜索与单视频链接"><option v-for="entry in uavSites.filter((item: UAVSiteDefinition): boolean => item.searchable)" :key="entry.id" :value="entry.id">{{ entry.label }}</option></optgroup><optgroup label="仅链接 · 上游兼容适配器"><option v-for="entry in uavSites.filter((item: UAVSiteDefinition): boolean => !item.searchable)" :key="entry.id" :value="entry.id">{{ entry.label }}</option></optgroup></select></label>
      </div>
      <div v-if="definition.searchable" class="collection-tabs uav-entry-mode" role="group" aria-label="视频查找方式"><button type="button" :class="{ active: mode === 'search' }" :aria-pressed="mode === 'search'" :disabled="busy || !!input" @click="mode = 'search'">关键词搜索</button><button type="button" :class="{ active: mode === 'url' }" :aria-pressed="mode === 'url'" :disabled="busy || !!input" @click="mode = 'url'">单视频链接</button></div>
      <p v-else class="section-note">此站点仅提供上游兼容链接解析，没有关键词搜索；旧适配器不保证站点当前在线。每次只处理一个视频。</p>
      <details class="collection-advanced">
        <summary>访问方式、镜像、线路与画质</summary>
        <div class="collection-advanced-fields">
          <label>访问方式<select v-model="accessMode" :disabled="busy || !!input"><option value="anonymous">匿名访问</option><option value="authenticated">使用已保存会话</option><option value="auto">自动：有匹配会话时使用</option></select><span class="field-hint">会话为对应域名的有效 Cookie 与 User-Agent，在视频来源中配置。会话失效会明确报错。</span></label>
          <p class="field-hint" role="status">{{ matchingAuthHosts.length ? `已配置会话：${matchingAuthHosts.join('、')}` : '当前站点或镜像未配置会话。' }}{{ site === 'huangguo' ? ' 黄果播放查询保持使用上游公开匿名接口。' : '' }}</p>
          <div class="collection-field-grid">
            <label>站点镜像<select v-model="mirror" :disabled="busy || !!input"><option value="">自动切换可用镜像</option><option v-for="host in definition.hosts" :key="host" :value="host">{{ host }}</option></select><span class="field-hint">指定镜像后只使用该域名，不自动改用其他镜像。</span></label>
            <label>视频画质<select v-model="resolution" :disabled="busy || !!input"><option value="highest">最高可用画质</option><option value="lowest">最低可用画质</option><option value="1080">优先 1080p</option><option value="720">优先 720p</option><option value="480">优先 480p</option><option value="360">优先 360p</option></select><span class="field-hint">优先选择不高于目标的可用画质；来源未提供目标时按上游规则选择。</span></label>
          </div>
          <label v-if="site === 'supjav'">播放线路<select v-model="route" :disabled="busy || !!input"><option value="auto">自动：失败时尝试后续线路</option><option v-for="name in ['EVS', 'FST', 'VAS', 'LUC', 'VOE', 'TV', 'ST']" :key="name" :value="name">{{ name }}{{ name === 'ST' ? '（直连 MP4）' : '' }}</option></select><span class="field-hint">指定线路不可用时会报错，不会下载另一条线路；可更换后重新预览。</span></label>
        </div>
      </details>
      <p v-if="unavailableReason" class="error-box" role="alert">{{ unavailableReason }}</p>
      <form v-if="mode === 'search' && definition.searchable" class="uav-search" @submit.prevent="search()">
        <!-- HTML按UTF-16计长，允许120个双码元字符；提交仍按Unicode字符校验120上限。 -->
        <label for="uav-query">视频关键词<input id="uav-query" v-model="query" autofocus maxlength="240" :disabled="busy || !!input" placeholder="输入视频关键词" autocomplete="off" /></label>
        <button class="secondary-button" type="submit" :disabled="busy || !!input || !query.trim() || !!unavailableReason"><Icon name="search" />{{ searching ? '重新搜索' : '搜索视频' }}</button>
      </form>
      <form v-else class="uav-search" @submit.prevent="loadPreview()">
        <label for="uav-video-url">单视频链接<input id="uav-video-url" v-model="videoURL" type="url" maxlength="2048" :disabled="busy || !!input" :placeholder="definition.example" autocomplete="off" spellcheck="false" /><span class="field-hint">只接受 {{ definition.hosts.join('、') }} 的单视频链接，服务端会校验路径。</span></label>
        <button class="secondary-button" type="submit" :disabled="busy || !!input || !videoURL.trim() || !!unavailableReason">{{ previewing ? '重新预览' : '预览链接' }}</button>
      </form>
      <p v-if="searching" role="status" class="field-hint">正在搜索视频…</p>
      <p v-if="searchError" class="error-box" role="alert">{{ searchError }}</p>
      <template v-if="result">
        <div class="collection-section-heading"><h3>搜索结果</h3><span class="field-hint">第 {{ result.page }} 页 · 当前页 {{ result.items.length }} 项</span></div>
        <p v-if="!result.items.length" class="section-note" role="status">没有找到匹配的视频，请更换关键词或站点。</p>
        <div v-else class="uav-results">
          <article v-for="item in result.items" :key="item.videoId" class="collection-preview-row">
            <strong>{{ item.title }}</strong><p class="field-hint">编号 {{ item.videoId }} · {{ item.duration || '时长未知' }}</p>
            <button class="text-button collection-self-start" :disabled="busy || !!input" @click="selectVideo(item)">{{ previewing && selected?.videoId === item.videoId ? '正在预览…' : '选择并预览' }}<Icon name="arrow" :size="16" /></button>
          </article>
        </div>
        <div class="collection-pagination"><button class="secondary-button" :disabled="busy || !!input || searching || result.page <= 1" @click="search(result.page - 1)">上一页</button><span>第 {{ result.page }} 页</span><button class="secondary-button" :disabled="busy || !!input || searching || !result.hasNext || result.page >= 1000" @click="search(result.page + 1)">下一页</button></div>
      </template>
      <p v-if="previewing" class="field-hint" role="status">正在读取视频预览…</p>
      <button v-if="mode === 'search' && selected && !preview && !previewing" class="secondary-button collection-self-start" :disabled="!!input || !!unavailableReason" @click="loadPreview">重试视频预览</button>
      <template v-if="preview">
        <article class="collection-preview-row" aria-label="视频下载预览"><strong>{{ preview.title }}</strong><p class="field-hint">{{ selected ? `视频编号 ${selected.videoId} · ` : '' }}{{ expired && !input ? '预览已过期，请重新预览' : `有效至 ${collectionTime(preview.expiresAt)}` }}</p><p class="field-hint">{{ definition.label }} · {{ accessMode === 'anonymous' ? '匿名访问' : accessMode === 'authenticated' ? '已保存会话' : '自动会话' }} · {{ mirror || '自动镜像' }} · {{ site === 'supjav' ? `${route === 'auto' ? '自动线路' : route} · ` : '' }}{{ resolution === 'highest' ? '最高画质' : resolution === 'lowest' ? '最低画质' : `${resolution}p 优先` }}</p><p class="field-hint">文件大小与数量在获取后校验，完成发布后才会扫描入库。</p><p v-for="(warning, index) in preview.warnings" :key="index" class="collection-warning">{{ warning }}</p><button v-if="expired && !input" class="text-button collection-self-start" :disabled="busy || previewing || !!unavailableReason" @click="loadPreview">重新预览视频</button></article>
        <CollectionTargetFields content-type="video" v-model:create-library="createLibrary" v-model:library-id="libraryId" :libraries="libraries" @preference-loading="preferenceLoading = $event" :preference-source-id="sourceId" preference-mode="acquire" :preference-preview-id="preview?.id" :disabled="busy || !!input" fixed-type fixed-type-hint="视频插件固定导入视频库，入库后使用现有播放器。" />
      </template>
      <p v-if="error" class="error-box" role="alert">{{ error }}<span v-if="input"> 重试会核对原请求；请保留此窗口，避免重复提交。</span></p>
      <div class="dialog-actions"><button class="secondary-button" type="button" @click="emit('close')">关闭</button><button v-if="preview" class="primary-button" type="button" :disabled="busy || preferenceLoading || previewing || (!input && (expired || !!unavailableReason || (!createLibrary && !libraryId)))" @click="submit"><Icon name="download" />{{ busy && input ? '正在提交…' : input ? '重试原请求' : '确认下载并入库' }}</button></div>
    </div>
  </DialogShell>
</template>

<style scoped>
/* 沿用收集表单间距与主题，让长标题在小屏内自然换行。 */
.uav-search { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.uav-search > label { flex: 1; min-width: 0; }
.uav-search > button { margin-top: 24px; flex-shrink: 0; }
.uav-results { display: flex; flex-direction: column; gap: 12px; max-height: 380px; overflow-y: auto; }
.uav-entry-mode { width: fit-content; max-width: 100%; }
.uav-entry-mode button { white-space: normal; }
@media (max-width: 600px) { .uav-search { flex-direction: column; } .uav-search > label { width: 100%; } .uav-search > button { margin-top: 0; } .uav-entry-mode { width: 100%; } .uav-entry-mode button { flex: 1; } }
</style>
