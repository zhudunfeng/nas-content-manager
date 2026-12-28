<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { formatSize, typeLabels } from '../../utils/format'
import { sessionGeneration } from '../../stores/session'
import { attachUploadSources, enqueueUpload, pauseUpload, pollUploadQueue, refreshUploadQueue, resetUploadQueue, resumeUpload, uploadAction, uploadQueue, uploadQueueCursor, uploadQueueError, uploadQueueLoading, type UploadQueueEntry, type UploadSource } from '../../features/uploads/upload-queue'
import { uploadAccept, uploadFileProblem, uploadPathProblem, type UploadCapabilities, type UploadImportState, type UploadType } from '../../features/uploads/uploads'
import DialogShell from '../shared/DialogShell.vue'
import Icon from '../shared/Icon.vue'
import './local-upload.css'

/** 上传面板保持挂载，隐藏时本页队列继续工作。 */
interface Props {
  /** 是否显示原生对话框。 */ visible: boolean
  /** 内容页面建议的初始类型。 */ initialType: UploadType
}
const props = defineProps<Props>()
const emit = defineEmits<{ close: []; openLibrary: [kind: UploadType, libraryId: number]; openSettings: [] }>()
/** 上传类型只提供首期四类。 */
const kinds: UploadType[] = ['video', 'comic', 'novel', 'image']
/** 入库文案严格对应后台真实状态，传输完成不会提前显示已入库。 */
const importStateLabels: Record<UploadImportState, string> = { pending: '已保存，等待入库', queued: '已保存，等待扫描', scanning: '正在入库', imported: '已入库', failed: '已保存，入库失败' }
/** 当前选择类型。 */
const kind = ref<UploadType>(props.initialType)
/** 漫画组织方式，切换后必须重新选择。 */
const comicMode = ref<'cbz' | 'folder' | 'images'>('cbz')
/** 只在当前对话框暂存未确认的文件引用。 */
const selectedFiles = shallowRef<File[]>([])
/** 散图形成单本漫画时使用的目录名。 */
const comicName = ref<string>('')
/** 批次展示名称。 */
const title = ref<string>('')
/** 文件预览每次最多展示50项。 */
const previewPage = ref<number>(1)
/** 服务端实际上传能力。 */
const capabilities = ref<UploadCapabilities | null>(null)
/** 能力读取状态。 */
const loading = ref<boolean>(false)
/** 能力读取与选择错误。 */
const error = ref<string>('')
/** 待重选源文件的任务。 */
const reselecting = ref<UploadQueueEntry | null>(null)
/** 标准文件选择器。 */
const fileInput = ref<HTMLInputElement | null>(null)
/** 漫画文件夹选择器。 */
const folderInput = ref<HTMLInputElement | null>(null)
/** 续传源文件选择器。 */
const restoreInput = ref<HTMLInputElement | null>(null)
/** 续传源目录选择器。 */
const restoreFolderInput = ref<HTMLInputElement | null>(null)
/** 能力请求中止器。 */
let capabilityController: AbortController | null = null
/** 单次能力检查的等待上限，超时后允许手动重新检查。 */
const capabilityTimeout: number = 10_000
/** 后台状态轮询定时器。 */
let pollTimer: ReturnType<typeof setInterval> | undefined
/** 浏览器是否提供文件夹选择提示能力。 */
const supportsFolder: boolean = 'webkitdirectory' in document.createElement('input')
/** 文件选择提示与实际模式一致。 */
const accept = computed<string>((): string => kind.value === 'comic' ? comicMode.value === 'cbz' ? '.cbz' : '.jpg,.jpeg,.png,.gif,.webp' : uploadAccept[kind.value])
/** 本地总大小仅用于确认，服务端仍按真实正文与容量校验。 */
const totalBytes = computed<number>((): number => selectedFiles.value.reduce((sum: number, file: File): number => sum + file.size, 0))
/** 文件级预检结果，不静默忽略不支持的条目。 */
const selection = computed<Array<UploadSource & { problem: string }>>((): Array<UploadSource & { problem: string }> => {
  const seen: Set<string> = new Set()
  return selectedFiles.value.map((file: File): UploadSource & { problem: string } => {
    const relativePath: string = kind.value === 'comic' && comicMode.value === 'images' ? `${comicName.value.trim()}/${file.name}` : kind.value === 'comic' && comicMode.value === 'folder' ? file.webkitRelativePath || file.name : file.name
    let problem: string = uploadFileProblem(kind.value, file, capabilities.value?.maxFileBytes || 100 * 1024 ** 3) || uploadPathProblem(relativePath)
    const key: string = relativePath.normalize('NFC').toLowerCase()
    if (!problem && seen.has(key)) problem = '此批次存在相同路径或大小写冲突'
    if (!problem && kind.value === 'comic' && comicMode.value === 'cbz' && !file.name.toLowerCase().endsWith('.cbz')) problem = '当前方式只接受 CBZ，请切换为漫画散图或文件夹'
    if (!problem && kind.value === 'comic' && comicMode.value !== 'cbz' && file.name.toLowerCase().endsWith('.cbz')) problem = '当前方式只接受漫画页图片'
    seen.add(key)
    return { file, relativePath, problem }
  })
})
/** 可翻页检查每个错误文件。 */
const preview = computed<Array<UploadSource & { problem: string }>>((): Array<UploadSource & { problem: string }> => selection.value.slice((previewPage.value - 1) * 50, previewPage.value * 50))
/** 文件选择分页总数。 */
const previewPages = computed<number>((): number => Math.max(1, Math.ceil(selection.value.length / 50)))
/** 全部选择错误数量。 */
const invalidCount = computed<number>((): number => selection.value.filter((source: UploadSource & { problem: string }): boolean => !!source.problem).length)
/** 漫画文件夹按直接页面目录聚合，预先说明生成的章节。 */
const comicGroups = computed<Array<{ name: string; pages: number }>>((): Array<{ name: string; pages: number }> => {
  if (kind.value !== 'comic' || comicMode.value === 'cbz') return []
  const groups: Map<string, number> = new Map()
  for (const source of selection.value) {
    const directory: string = source.relativePath.split('/').slice(0, -1).join('/') || '根目录'
    groups.set(directory, (groups.get(directory) || 0) + 1)
  }
  return Array.from(groups, ([name, pages]: [string, number]): { name: string; pages: number } => ({ name, pages }))
})
/** 批次级限制与散图命名错误。 */
const selectionProblem = computed<string>((): string => {
  if (!selectedFiles.value.length) return ''
  if (selection.value.length > (capabilities.value?.maxFiles || 10000)) return '文件数量超过当前服务器的单批限制'
  if (totalBytes.value > (capabilities.value?.maxBatchBytes || 200 * 1024 ** 3)) return '文件总大小超过当前服务器的单批限制'
  if (kind.value === 'comic' && comicMode.value === 'images' && (!comicName.value.trim() || comicName.value.includes('/') || uploadPathProblem(comicName.value.trim()))) return '请填写合法的单个漫画名称，不能包含目录分隔符'
  return invalidCount.value ? `有 ${invalidCount.value} 个文件需要处理，请检查逐项原因或移除后重新确认` : ''
})

/** 读取真实开关与预算；请求失败保留独立错误和重试入口。 */
async function loadCapabilities(): Promise<void> {
  capabilityController?.abort()
  const controller: AbortController = new AbortController()
  const generation: number = sessionGeneration()
  capabilityController = controller
  capabilities.value = null
  loading.value = true
  error.value = ''
  let timedOut: boolean = false
  const timer: ReturnType<typeof setTimeout> = setTimeout((): void => {
    timedOut = true
    controller.abort()
  }, capabilityTimeout)
  try {
    const result: UploadCapabilities = await api('/uploads/capabilities', 'GET', undefined, controller.signal)
    if (generation !== sessionGeneration() || capabilityController !== controller || controller.signal.aborted) return
    capabilities.value = result
  } catch (failure: unknown) {
    if (generation !== sessionGeneration() || capabilityController !== controller) return
    if (timedOut) error.value = '检查上传状态超时，请重新检查。'
    else if (!isAbort(failure)) error.value = errorMessage(failure)
    if (error.value) console.warn('本地上传能力检查未完成', { timedOut })
  } finally {
    clearTimeout(timer)
    if (generation === sessionGeneration() && capabilityController === controller) {
      capabilityController = null
      loading.value = false
    }
  }
}

/** 清空未确认选择和原生输入，确保类型切换不会混用旧清单。 */
function clearSelection(): void {
  selectedFiles.value = []
  title.value = ''
  comicName.value = ''
  previewPage.value = 1
  if (fileInput.value) fileInput.value.value = ''
  if (folderInput.value) folderInput.value.value = ''
}

/** 标准多选和文件夹选择都保持浏览器提供的完整文件列表。 */
function chooseFiles(event: Event): void {
  const input: HTMLInputElement = event.target as HTMLInputElement
  selectedFiles.value = Array.from(input.files || [])
  previewPage.value = 1
  error.value = ''
  if (!title.value && selectedFiles.value.length) title.value = selectedFiles.value.length === 1 ? selectedFiles.value[0].name : `${typeLabels[kind.value]} · ${selectedFiles.value.length} 个文件`
}

/** 拖放只接收浏览器明确给出的文件，目录使用有组织信息的选择器。 */
function dropFiles(event: DragEvent): void {
  if (!capabilities.value?.enabled) return
  if (kind.value === 'comic' && comicMode.value === 'folder') { error.value = '漫画文件夹请点击“选择文件夹”，以保留目录和章节信息'; return }
  selectedFiles.value = Array.from(event.dataTransfer?.files || [])
  previewPage.value = 1
  error.value = ''
  if (selectedFiles.value.length) title.value = selectedFiles.value.length === 1 ? selectedFiles.value[0].name : `${typeLabels[kind.value]} · ${selectedFiles.value.length} 个文件`
}

/** 单项移除显式改变确认清单。 */
function removeFile(file: File): void {
  selectedFiles.value = selectedFiles.value.filter((candidate: File): boolean => candidate !== file)
  previewPage.value = Math.min(previewPage.value, previewPages.value)
}

/** 用户确认后把不可变清单和源文件交给独立上传队列。 */
function confirmUpload(): void {
  if (!capabilities.value?.enabled || !selectedFiles.value.length || selectionProblem.value || !title.value.trim()) return
  enqueueUpload(kind.value, title.value.trim(), selection.value.map((source: UploadSource): UploadSource => ({ file: source.file, relativePath: source.relativePath })))
  clearSelection()
}

/** 关闭仅释放未确认选择，当前页面队列继续；刷新和离页会停止发送。 */
function close(): void { clearSelection(); emit('close') }

/** 根据服务端实际状态展示中文阶段，传输百分比不能代表已入库。 */
function stateLabel(entry: UploadQueueEntry): string {
  const upload = entry.upload
  if (!upload) return entry.running ? '准备上传' : '等待继续'
  if (upload.state === 'published') return importStateLabels[upload.importState] || '已保存'
	if (upload.state === 'processing') return ({ verifying: '正在校验', assembling: '正在合并', validating: '正在验证格式', transcoding: '正在转码为 MP4' } as Record<string, string>)[upload.stage] || '正在整理文件'
  return ({ manifesting: '登记文件清单', receiving: entry.running ? '正在上传' : '已暂停 · 等待源文件', publishing: '正在发布', blocked: '等待恢复权限或配置', failed: '整理失败', recovery_required: '需要管理员核对存储', cancelling: '正在取消', cancelled: '已取消', expired: '已过期' } as Record<string, string>)[upload.state] || '等待状态确认'
}

/** 控制按钮只依据真实可恢复状态开放。 */
function canTransfer(entry: UploadQueueEntry): boolean { return !entry.upload || ['manifesting', 'receiving'].includes(entry.upload.state) }

/** 发布后的内容沿用原媒体库列表与播放器阅读器。 */
function openLibrary(entry: UploadQueueEntry): void {
  if (!entry.upload || entry.upload.importState !== 'imported') return
  close()
  emit('openLibrary', entry.contentType, entry.upload.libraryId)
}

/** 为指定任务选择本地文件；刷新后必须重新授予浏览器文件读取能力。 */
function requestSources(entry: UploadQueueEntry, folder: boolean): void {
  reselecting.value = entry
  const input: HTMLInputElement | null = folder ? restoreFolderInput.value : restoreInput.value
  if (input) { input.value = ''; input.click() }
}

/** 重选只匹配候选，真正继续前逐片摘要复验。 */
async function restoreSources(event: Event): Promise<void> {
  const entry: UploadQueueEntry | null = reselecting.value
  const files: File[] = Array.from((event.target as HTMLInputElement).files || [])
  reselecting.value = null
  if (entry && files.length) await attachUploadSources(entry, files)
}

/** 显示剩余传输估计，哈希与后台处理时间不做虚构承诺。 */
function remaining(entry: UploadQueueEntry): string {
  if (!entry.bytesPerSecond || !entry.upload || entry.upload.state !== 'receiving') return '剩余时间未知'
  const seconds: number = Math.ceil(Math.max(0, entry.totalBytes - entry.upload.confirmedBytes - entry.sendingBytes) / entry.bytesPerSecond)
  return seconds < 60 ? `预计传输剩余 ${seconds} 秒` : `预计传输剩余 ${Math.ceil(seconds / 60)} 分钟`
}

watch(kind, clearSelection)
watch(comicMode, clearSelection)
watch((): boolean => props.visible, (visible: boolean): void => {
  if (visible) {
    if (!selectedFiles.value.length) kind.value = props.initialType
    void loadCapabilities()
    void refreshUploadQueue()
  } else {
    // 关闭面板只取消能力检查，已经确认的上传仍由原队列推进。
    capabilityController?.abort()
    capabilityController = null
    loading.value = false
  }
}, { immediate: true })
onMounted((): void => { pollTimer = setInterval((): void => { if (!document.hidden) void pollUploadQueue() }, 3000) })
onBeforeUnmount((): void => { capabilityController?.abort(); clearInterval(pollTimer); clearSelection(); resetUploadQueue() })
</script>

<template>
  <DialogShell v-if="visible" title="本地上传" @close="close">
    <div class="local-upload-body">
      <p class="muted">把本机文件保存到 NAS，上传后可用原播放器和阅读器打开。</p>
      <p v-if="loading" class="field-hint" role="status">正在检查上传能力…</p>
      <div v-if="error" class="error-box" role="alert">{{ error }}<button class="text-button" type="button" @click="loadCapabilities">重新检查</button></div>
      <div v-if="capabilities && !capabilities.enabled" class="upload-unavailable" role="status"><Icon name="info" /><div><strong>本地上传暂不可用</strong><p>{{ capabilities.reason || '请检查上传开关和专属存储是否可用。' }}</p><p class="field-hint">可在能力设置中启用本地上传；目录不可用时，请检查部署存储和写入权限。</p><div class="upload-card-actions"><button class="secondary-button" type="button" @click="emit('openSettings')">打开上传设置</button><button class="secondary-button" type="button" @click="loadCapabilities">重新检查</button></div></div></div>
      <form v-if="capabilities?.enabled" class="upload-selection" @submit.prevent="confirmUpload">
        <fieldset><legend>1. 选择内容类型</legend><div class="upload-type-picker"><button v-for="type in kinds" :key="type" type="button" :aria-pressed="kind === type" :class="{ active: kind === type }" @click="kind = type"><Icon :name="type" />{{ typeLabels[type] }}</button></div></fieldset>
        <fieldset v-if="kind === 'comic'"><legend>漫画组织方式</legend><div class="upload-modes"><label><input v-model="comicMode" type="radio" value="cbz" />CBZ 漫画</label><label v-if="supportsFolder"><input v-model="comicMode" type="radio" value="folder" />图片文件夹</label><label><input v-model="comicMode" type="radio" value="images" />散图组成一本</label></div><p class="field-hint">CBZ 每文件一本；文件夹中直接包含图片的目录各形成一条漫画/章节，页面按自然名称顺序阅读。</p></fieldset>
        <label v-if="kind === 'comic' && comicMode === 'images'" for="upload-comic-name">漫画名称<input id="upload-comic-name" v-model="comicName" maxlength="100" required placeholder="例如：夏日手记" /></label>
        <div class="upload-drop-zone" @dragover.prevent @drop.prevent="dropFiles">
          <Icon name="upload" :size="28" /><strong>2. 选择文件并检查清单</strong><p>{{ kind === 'comic' && comicMode === 'folder' ? '选择漫画图片文件夹，保留原有章节目录' : '拖入文件，或点击下方按钮选择' }}</p>
          <button class="secondary-button" type="button" @click="kind === 'comic' && comicMode === 'folder' ? folderInput?.click() : fileInput?.click()">{{ kind === 'comic' && comicMode === 'folder' ? '选择文件夹' : '选择文件' }}</button>
          <input ref="fileInput" class="upload-hidden-input" type="file" :accept="accept" multiple tabindex="-1" aria-label="选择本地上传文件" @change="chooseFiles" />
          <input ref="folderInput" class="upload-hidden-input" type="file" webkitdirectory multiple tabindex="-1" aria-label="选择漫画图片文件夹" @change="chooseFiles" />
        </div>
		<p class="field-hint">{{ kind === 'video' ? 'AVI 上传后会自动转为 H.264/AAC MP4，再发布到视频库。' : kind === 'image' ? 'JPG、JPEG、PNG、GIF、WebP，单图不超过 32 MiB。' : kind === 'novel' ? 'TXT 不超过 16 MiB；EPUB 不超过 64 MiB，正文还需通过阅读器安全验证。' : 'CBZ 不超过 2 GiB，单页不超过 32 MiB；不支持 CBR、加密、分卷或 ZIP64。' }}</p>
        <template v-if="selectedFiles.length">
          <div class="upload-selection-heading"><strong>{{ selectedFiles.length }} 个文件 · {{ formatSize(totalBytes) }}</strong><button class="text-button" type="button" @click="clearSelection">清空选择</button></div>
          <label for="upload-batch-title">批次名称<input id="upload-batch-title" v-model="title" required maxlength="150" /></label>
          <div v-if="comicGroups.length" class="upload-organization"><strong>将形成 {{ comicGroups.length }} 条漫画/章节，共 {{ selectedFiles.length }} 页</strong><details><summary>检查章节组织</summary><p v-for="group in comicGroups.slice(0, 30)" :key="group.name">{{ group.name }} · {{ group.pages }} 页</p><p v-if="comicGroups.length > 30" class="field-hint">显示前 30 条；其余目录遵循相同规则。</p></details></div>
          <ul class="upload-file-preview"><li v-for="(source, index) in preview" :key="`${previewPage}-${index}`"><div><span>{{ source.relativePath }}</span><small>{{ formatSize(source.file.size) }}</small><p v-if="source.problem" class="danger-text">{{ source.problem }}</p></div><button class="icon-button" type="button" :aria-label="`移除文件：${source.relativePath}`" @click="removeFile(source.file)"><Icon name="close" :size="16" /></button></li></ul>
          <div v-if="previewPages > 1" class="upload-pagination"><button class="secondary-button" type="button" :disabled="previewPage <= 1" @click="previewPage--">上一页</button><span>{{ previewPage }} / {{ previewPages }}</span><button class="secondary-button" type="button" :disabled="previewPage >= previewPages" @click="previewPage++">下一页</button></div>
          <p v-if="selectionProblem" class="error-box" role="alert">{{ selectionProblem }}</p>
          <p class="field-hint">确认后保存至“本地上传 · {{ typeLabels[kind] }}”专属媒体库。相同文件名会独立保存。</p>
          <button class="primary-button upload-confirm" type="submit" :disabled="!!selectionProblem || !title.trim()"><Icon name="upload" />确认上传 {{ selectedFiles.length }} 个文件</button>
        </template>
      </form>
      <section class="upload-queue-section" aria-labelledby="upload-queue-title">
        <div class="upload-selection-heading"><h3 id="upload-queue-title">上传队列 <span>{{ uploadQueue.length }}</span></h3><button class="text-button" type="button" :disabled="uploadQueueLoading" @click="refreshUploadQueue()">{{ uploadQueueLoading ? '读取中…' : '刷新列表' }}</button></div>
        <p class="field-hint">关闭面板后，本页面继续上传。刷新、关闭页面或系统挂起可能停止发送；重新选择源文件可复核并续传。</p>
        <p v-if="uploadQueueError" class="error-box" role="alert">{{ uploadQueueError }}</p>
        <p v-if="!uploadQueue.length && !uploadQueueLoading && !uploadQueueError" class="upload-queue-empty">尚无上传任务。选择文件，开始保存你的内容。</p>
        <article v-for="entry in uploadQueue" :key="entry.key" class="upload-queue-card">
          <div class="upload-card-heading"><span class="upload-card-icon"><Icon :name="entry.contentType" /></span><div><h4>{{ entry.title }}</h4><p>{{ entry.fileCount }} 个文件 · {{ formatSize(entry.totalBytes) }}</p></div><span class="upload-state" :class="{ 'upload-imported': entry.upload?.importState === 'imported' }">{{ stateLabel(entry) }}</span></div>
          <progress :value="entry.upload?.confirmedBytes || 0" :max="entry.totalBytes" :aria-label="`${entry.title}：服务端已确认进度`" />
          <p class="upload-confirmed">服务端已确认 {{ formatSize(entry.upload?.confirmedBytes || 0) }} / {{ formatSize(entry.totalBytes) }}<span v-if="entry.sendingBytes"> · 当前发送 {{ formatSize(entry.sendingBytes) }}</span></p>
          <p v-if="entry.running && entry.bytesPerSecond" class="field-hint">{{ formatSize(entry.bytesPerSecond) }}/秒 · {{ remaining(entry) }}</p>
          <p v-if="entry.activity" class="upload-activity" role="status">{{ entry.activity }}</p>
          <p v-if="entry.upload?.expiresAt && canTransfer(entry)" class="field-hint">未完成保留至 {{ new Date(entry.upload.expiresAt).toLocaleString('zh-CN') }}</p>
          <p v-if="entry.error || entry.upload?.error" class="error-box" role="alert">{{ entry.error || entry.upload?.error }}</p>
          <div class="upload-card-actions">
            <button v-if="entry.running && canTransfer(entry)" class="secondary-button" type="button" @click="pauseUpload(entry)"><Icon name="pause" :size="16" />暂停</button>
            <button v-else-if="!entry.running && canTransfer(entry) && entry.hasSources" class="secondary-button" type="button" :disabled="!capabilities?.enabled" @click="resumeUpload(entry)"><Icon name="play" :size="16" />继续上传</button>
            <template v-if="!entry.running && entry.upload && canTransfer(entry)"><button class="secondary-button" type="button" @click="requestSources(entry, false)">重新选择源文件</button><button v-if="supportsFolder && entry.contentType === 'comic'" class="secondary-button" type="button" @click="requestSources(entry, true)">重新选择源目录</button></template>
            <button v-if="!entry.running && ['failed', 'blocked'].includes(entry.upload?.state || '')" class="secondary-button" type="button" :disabled="!capabilities?.enabled" @click="uploadAction(entry, 'retry-processing')">重试整理</button>
            <button v-if="!entry.running && entry.upload?.state === 'published' && entry.upload.importState === 'failed'" class="secondary-button" type="button" :disabled="!capabilities?.enabled" @click="uploadAction(entry, 'retry-import')">仅重试入库</button>
            <button v-if="entry.upload?.importState === 'imported'" class="primary-button" type="button" @click="openLibrary(entry)">查看内容<Icon name="arrow" :size="16" /></button>
            <button v-if="!entry.running && (!entry.upload || ['manifesting', 'receiving', 'processing', 'failed', 'blocked', 'recovery_required'].includes(entry.upload.state))" class="text-button danger-text" type="button" @click="uploadAction(entry, 'cancel')">取消上传</button>
          </div>
        </article>
        <button v-if="uploadQueueCursor" class="secondary-button" type="button" :disabled="uploadQueueLoading" @click="refreshUploadQueue(true)">下一页历史任务</button>
        <p v-if="uploadQueueCursor" class="field-hint">历史任务每页最多 50 条；进行中的任务继续保留在队列。</p>
      </section>
      <input ref="restoreInput" class="upload-hidden-input" type="file" multiple tabindex="-1" aria-label="重新选择续传源文件" @change="restoreSources" />
      <input ref="restoreFolderInput" class="upload-hidden-input" type="file" webkitdirectory multiple tabindex="-1" aria-label="重新选择续传源目录" @change="restoreSources" />
    </div>
  </DialogShell>
</template>
