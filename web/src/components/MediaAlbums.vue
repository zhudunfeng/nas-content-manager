<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../api'
import { albumTypes, uncertainAlbumWrite, validAlbumName } from '../albums'
import { formatDate, typeLabels } from '../format'
import { sessionGeneration } from '../session'
import type { AlbumType, Item, ItemPage, MediaAlbum } from '../types'
import DialogShell from './DialogShell.vue'
import Icon from './Icon.vue'
import MediaCard from './MediaCard.vue'

/** 外层详情或阅读器变更后触发服务器刷新。 */
interface Props { /** 当前账号内的内容刷新代次。 */ refreshKey: number }
const props = defineProps<Props>()
const emit = defineEmits<{ openItem: [item: Item, context: Item[]] }>()
/** 合集仅使用一个原生弹窗，模式切换不叠加弹窗。 */
type DialogMode = 'create' | 'rename' | 'delete' | 'add' | null
const type = ref<AlbumType>('comic')
const albums = ref<MediaAlbum[]>([])
const activeID = ref<number | null>(null)
const activeAlbum = computed<MediaAlbum | null>((): MediaAlbum | null => albums.value.find((album: MediaAlbum): boolean => album.id === activeID.value) || null)
const loading = ref<boolean>(false)
const listError = ref<string>('')
const members = ref<Item[]>([])
const memberTotal = ref<number>(0)
const memberPage = ref<number>(1)
const memberLoading = ref<boolean>(false)
const memberError = ref<string>('')
const dialog = ref<DialogMode>(null)
const target = ref<MediaAlbum | null>(null)
const name = ref<string>('')
const dialogError = ref<string>('')
const requiresRead = ref<boolean>(false)
const busy = ref<boolean>(false)
const feedback = ref<string>('')
const candidates = ref<Item[]>([])
const candidateSearch = ref<string>('')
const appliedSearch = ref<string>('')
const candidatePage = ref<number>(1)
const candidateTotal = ref<number>(0)
const candidateLoading = ref<boolean>(false)
const candidateError = ref<string>('')
const addedIDs = ref<Set<number>>(new Set<number>())
const failedCovers = ref<Set<number>>(new Set<number>())
const safeCancel = ref<HTMLButtonElement | null>(null)
const generation: number = sessionGeneration()
/** 成员每页最多展示 24 项，复用后端有界分页。 */
const pageSize: number = 24
/** 添加弹窗每页展示 12 项，避免长列表吞没对话框。 */
const candidateSize: number = 12
const dialogTitle = computed<string>((): string => dialog.value === 'create' ? `新建${typeLabels[type.value]}合集` : dialog.value === 'rename' ? '重命名合集' : dialog.value === 'delete' ? '删除合集' : `添加${typeLabels[type.value]}到合集`)
let listRequest: AbortController | null = null
let memberRequest: AbortController | null = null
let candidateRequest: AbortController | null = null
let writeRequest: AbortController | null = null
let disposed: boolean = false

/** 过滤旧账号、旧查询与卸载后的异步结果。 */
function canApply(request: AbortController): boolean {
  return !disposed && !request.signal.aborted && generation === sessionGeneration()
}

/** 离开合集时取消正在读取的成员页并清空该合集的视图状态。 */
function resetMembers(): void {
  memberRequest?.abort()
  memberRequest = null
  activeID.value = null
  members.value = []
  memberTotal.value = 0
  memberPage.value = 1
  memberLoading.value = false
  memberError.value = ''
  addedIDs.value = new Set<number>()
}

/** 读取当前类型的个人合集，保留已打开合集并校对最新修订。 */
async function refreshAlbums(): Promise<boolean> {
  if (disposed || generation !== sessionGeneration()) return false
  listRequest?.abort()
  const request: AbortController = new AbortController()
  listRequest = request
  loading.value = true
  listError.value = ''
  try {
    const result = await api<{ albums: MediaAlbum[] }>(`/albums?type=${type.value}`, 'GET', undefined, request.signal)
    if (!canApply(request) || listRequest !== request) return false
    albums.value = result.albums
    failedCovers.value = new Set<number>()
    if (activeID.value !== null && !activeAlbum.value) resetMembers()
    return true
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request) && listRequest === request) listError.value = errorMessage(error)
    return false
  } finally {
    if (canApply(request) && listRequest === request) { loading.value = false; listRequest = null }
  }
}

/** 合集成员直接复用既有媒体分页和个人状态，不另建阅读模型。 */
async function refreshMembers(): Promise<void> {
  if (disposed || generation !== sessionGeneration() || !activeAlbum.value) return
  memberRequest?.abort()
  const request: AbortController = new AbortController()
  const albumID: number = activeAlbum.value.id
  memberRequest = request
  memberLoading.value = true
  memberError.value = ''
  try {
    const query: URLSearchParams = new URLSearchParams({ albumId: String(albumID), page: String(memberPage.value), pageSize: String(pageSize), sort: 'title' })
    const result: ItemPage = await api<ItemPage>(`/items?${query}`, 'GET', undefined, request.signal)
    if (!canApply(request) || memberRequest !== request || activeID.value !== albumID) return
    if (result.total > 0 && (memberPage.value - 1) * pageSize >= result.total) {
      memberPage.value = Math.max(1, Math.ceil(result.total / pageSize))
      await refreshMembers()
      return
    }
    members.value = result.items
    memberTotal.value = result.total
    for (const item of result.items) addedIDs.value.add(item.id)
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request) && memberRequest === request) memberError.value = errorMessage(error)
  } finally {
    if (canApply(request) && memberRequest === request) { memberLoading.value = false; memberRequest = null }
  }
}

/** 内容或阅读进度变化后重新读取合集中仍有权限访问的成员。 */
async function refresh(): Promise<void> {
  // 已选合集的成员读取独立校验所有权与媒体权限，可以先于合集摘要呈现。
  await Promise.all([refreshAlbums(), refreshMembers()])
}

/** 切换类型时取消旧查询，避免把其他类型成员显示到新合集页。 */
function selectType(next: AlbumType): void {
  if (busy.value || next === type.value) return
  resetMembers()
  candidateRequest?.abort()
  type.value = next
  feedback.value = ''
  void refreshAlbums()
}

/** 打开合集并从第一页读取内容。 */
function openAlbum(album: MediaAlbum): void {
  resetMembers()
  activeID.value = album.id
  feedback.value = ''
  void refreshMembers()
}

/** 从合集内容返回同类型合集列表。 */
function backToAlbums(): void {
  resetMembers()
  void refreshAlbums()
}

/** 翻页时只更新对应列表，保留合集上下文。 */
function changeMemberPage(delta: number): void {
  memberPage.value += delta
  void refreshMembers()
}

/** 在单一原生弹窗中准备创建、改名、删除或加入内容流程。 */
async function showDialog(mode: Exclude<DialogMode, null>, album: MediaAlbum | null = null): Promise<void> {
  target.value = album ? { ...album } : null
  name.value = mode === 'rename' ? album?.name || '' : ''
  dialogError.value = ''
  requiresRead.value = false
  feedback.value = ''
  dialog.value = mode
  if (mode === 'add') {
    candidateSearch.value = ''
    appliedSearch.value = ''
    candidatePage.value = 1
    addedIDs.value = new Set<number>(members.value.map((item: Item): number => item.id))
    void refreshCandidates()
  }
  await nextTick()
  if (mode === 'delete') safeCancel.value?.focus()
}

/** 完成请求前保持弹窗，关闭时取消候选读取并释放表单。 */
function closeDialog(): void {
  if (busy.value) return
  candidateRequest?.abort()
  dialog.value = null
  target.value = null
  candidates.value = []
  candidateError.value = ''
  candidateLoading.value = false
  candidateSearch.value = ''
  name.value = ''
  requiresRead.value = false
  dialogError.value = ''
}

/** 创建和改名保留原修订，不自动重放未知结果的写入。 */
async function saveAlbum(): Promise<void> {
  if (busy.value || requiresRead.value || !['create', 'rename'].includes(dialog.value || '')) return
  if (!validAlbumName(name.value)) { dialogError.value = '合集名称需要 1 至 80 个字符。'; return }
  const editing: MediaAlbum | null = target.value
  const creating: boolean = dialog.value === 'create'
  const request: AbortController = new AbortController()
  writeRequest = request
  busy.value = true
  dialogError.value = ''
  try {
    const result = await api<{ album: MediaAlbum }>(creating ? '/albums' : `/albums/${editing?.id}`, creating ? 'POST' : 'PATCH', creating ? { name: name.value.trim(), type: type.value } : { name: name.value.trim(), revision: editing?.revision }, request.signal)
    if (!canApply(request)) return
    feedback.value = creating ? `已创建“${result.album.name}”，可以打开后添加内容。` : '合集名称已更新。'
    console.info(creating ? '个人合集已创建' : '个人合集已重命名')
    busy.value = false
    closeDialog()
    await refresh()
  } catch (error: unknown) {
    if (isAbort(error) || !canApply(request)) return
    const conflict: boolean = error instanceof ApiError && error.status === 409
    requiresRead.value = conflict || uncertainAlbumWrite(error)
    dialogError.value = requiresRead.value ? conflict ? '合集已被修改或达到数量上限，请读取最新合集后核对。' : '保存结果尚未确认，请读取最新合集后核对，避免重复创建或覆盖修改。' : errorMessage(error)
  } finally {
    if (canApply(request) && writeRequest === request) { busy.value = false; writeRequest = null }
  }
}

/** 删除只移除合集和成员关系，原媒体文件不受影响。 */
async function deleteAlbum(): Promise<void> {
  if (busy.value || requiresRead.value || !target.value) return
  const albumID: number = target.value.id
  const request: AbortController = new AbortController()
  writeRequest = request
  busy.value = true
  dialogError.value = ''
  try {
    await api(`/albums/${albumID}`, 'DELETE', undefined, request.signal)
    if (!canApply(request)) return
    if (activeID.value === albumID) resetMembers()
    albums.value = albums.value.filter((album: MediaAlbum): boolean => album.id !== albumID)
    feedback.value = '合集已删除，原内容仍保留在媒体库。'
    console.info('个人合集已删除，原媒体保留')
    busy.value = false
    closeDialog()
    await refreshAlbums()
  } catch (error: unknown) {
    if (isAbort(error) || !canApply(request)) return
    requiresRead.value = true
    dialogError.value = uncertainAlbumWrite(error) ? '删除结果尚未确认，请读取最新合集后核对。' : errorMessage(error)
  } finally {
    if (canApply(request) && writeRequest === request) { busy.value = false; writeRequest = null }
  }
}

/** 发生冲突或未知结果后只读校对，不隐式补发原写入。 */
async function reconcile(): Promise<void> {
  if (busy.value || loading.value) return
  if (!await refreshAlbums()) { dialogError.value = listError.value; return }
  await refreshMembers()
  if (disposed || generation !== sessionGeneration()) return
  if (dialog.value === 'add') {
    requiresRead.value = false
    dialogError.value = '已读取最新内容。再次加入同一内容不会重复添加。'
    await refreshCandidates()
  } else {
    closeDialog()
    feedback.value = '已读取最新合集，请核对列表后再决定是否操作。'
  }
}

/** 分页搜索本类型的授权媒体；重复加入由服务端幂等处理。 */
async function refreshCandidates(): Promise<void> {
  candidateRequest?.abort()
  if (dialog.value !== 'add' || !target.value) return
  const request: AbortController = new AbortController()
  candidateRequest = request
  candidateLoading.value = true
  candidateError.value = ''
  try {
    const query: URLSearchParams = new URLSearchParams({ type: target.value.type, page: String(candidatePage.value), pageSize: String(candidateSize), sort: 'title' })
    if (appliedSearch.value) query.set('q', appliedSearch.value)
    const result: ItemPage = await api<ItemPage>(`/items?${query}`, 'GET', undefined, request.signal)
    if (!canApply(request) || candidateRequest !== request || dialog.value !== 'add') return
    candidates.value = result.items
    candidateTotal.value = result.total
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request) && candidateRequest === request) candidateError.value = errorMessage(error)
  } finally {
    if (canApply(request) && candidateRequest === request) { candidateLoading.value = false; candidateRequest = null }
  }
}

/** 搜索条件提交后从第一页读取，不在输入过程中写入数据。 */
function searchCandidates(): void {
  candidatePage.value = 1
  appliedSearch.value = candidateSearch.value.trim()
  void refreshCandidates()
}

/** 候选页切换保持同一合集，不在前端累积无限列表。 */
function changeCandidatePage(delta: number): void {
  candidatePage.value += delta
  void refreshCandidates()
}

/** 添加已有内容并重读统计，任何时候都不复制或移动原文件。 */
async function addItem(item: Item): Promise<void> {
  if (busy.value || requiresRead.value || !target.value) return
  const request: AbortController = new AbortController()
  const albumID: number = target.value.id
  writeRequest = request
  busy.value = true
  dialogError.value = ''
  try {
    await api(`/albums/${albumID}/items/${item.id}`, 'PUT', undefined, request.signal)
    if (!canApply(request)) return
    addedIDs.value.add(item.id)
    feedback.value = `已加入“${item.title}”。`
    console.info('已有媒体已加入个人合集')
    await refresh()
  } catch (error: unknown) {
    if (isAbort(error) || !canApply(request)) return
    requiresRead.value = true
    dialogError.value = uncertainAlbumWrite(error) ? '加入结果尚未确认，请读取最新合集后核对。' : errorMessage(error)
  } finally {
    if (canApply(request)) { busy.value = false; writeRequest = null }
  }
}

/** 从当前合集移除关系，成员列表重新读取并修正空末页。 */
async function removeItem(item: Item): Promise<void> {
  if (busy.value || !activeAlbum.value) return
  const request: AbortController = new AbortController()
  const albumID: number = activeAlbum.value.id
  writeRequest = request
  busy.value = true
  memberError.value = ''
  try {
    await api(`/albums/${albumID}/items/${item.id}`, 'DELETE', undefined, request.signal)
    if (!canApply(request)) return
    addedIDs.value.delete(item.id)
    feedback.value = `已移出“${item.title}”，原内容仍保留。`
    console.info('已有媒体已移出个人合集')
    await refresh()
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request)) memberError.value = uncertainAlbumWrite(error) ? '移出结果尚未确认，请刷新合集并核对列表。' : errorMessage(error)
  } finally {
    if (canApply(request)) { busy.value = false; writeRequest = null }
  }
}

/** 合集卡片中的收藏状态确认成功后重读，避免详情和卡片分离。 */
async function favorite(item: Item): Promise<void> {
  if (busy.value) return
  const request: AbortController = new AbortController()
  writeRequest = request
  busy.value = true
  try {
    await api(`/items/${item.id}/favorite`, 'POST', { favorite: !item.favorite }, request.signal)
    if (!canApply(request)) return
    await refreshMembers()
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request)) memberError.value = errorMessage(error)
  } finally {
    if (canApply(request)) { busy.value = false; writeRequest = null }
  }
}

/** 把当前成员页交给现有详情和图片阅读器保留浏览上下文。 */
function openItem(item: Item): void {
  emit('openItem', item, [...members.value])
}

/** 图片加载失败后使用本地类型图标，避免破损封面。 */
function coverFailed(id: number): void {
  failedCovers.value.add(id)
}

/** 会话变化立即停止旧请求并清空所有个人数据。 */
function clear(): void {
  listRequest?.abort()
  resetMembers()
  candidateRequest?.abort()
  writeRequest?.abort()
  albums.value = []
  candidates.value = []
  dialog.value = null
  target.value = null
  name.value = ''
  candidateSearch.value = ''
  feedback.value = ''
  listError.value = ''
  candidateError.value = ''
  dialogError.value = ''
}

watch((): number => props.refreshKey, (): void => { void refresh() })
onMounted((): void => { void refreshAlbums(); window.addEventListener('session-changing', clear) })
onBeforeUnmount((): void => { disposed = true; clear(); window.removeEventListener('session-changing', clear) })
</script>

<template>
  <section class="media-albums" aria-label="我的合集">
    <div class="album-toolbar"><div class="album-types" role="group" aria-label="合集类型"><button v-for="kind in albumTypes" :key="kind" type="button" :class="{ active: type === kind }" :aria-pressed="type === kind" :disabled="busy" @click="selectType(kind)"><Icon :name="kind" :size="18" />{{ typeLabels[kind] }}合集</button></div><button type="button" class="primary-button" :disabled="busy || loading || !!listError" @click="showDialog('create')"><Icon name="plus" />新建合集</button></div>
    <p class="album-intro muted">把相关{{ typeLabels[type] }}整理到一起。合集仅自己可见，删除合集或移出内容都不会删除原文件。</p>
    <p v-if="listError" class="error-box" role="alert">{{ listError }}<button type="button" class="text-button" :disabled="loading || busy" @click="refresh">重新读取合集</button></p>
    <p v-if="feedback" class="album-feedback" role="status">{{ feedback }}</p>
    <template v-if="activeAlbum">
      <div class="album-detail-heading"><button type="button" class="text-button" :disabled="busy" @click="backToAlbums"><Icon name="back" :size="18" />全部合集</button><div class="album-heading-copy"><h2>{{ activeAlbum.name }}</h2><p class="muted">{{ typeLabels[activeAlbum.type] }}合集 · {{ memberTotal }} 个可见内容</p></div><div class="album-actions"><button type="button" class="secondary-button" :disabled="busy || loading || memberLoading" @click="showDialog('add', activeAlbum)"><Icon name="plus" :size="17" />添加内容</button><button type="button" class="secondary-button" :disabled="busy || loading" @click="refresh"><Icon name="refresh" :size="17" />刷新合集</button><button type="button" class="icon-button" :aria-label="`重命名合集：${activeAlbum.name}`" :disabled="busy || loading" @click="showDialog('rename', activeAlbum)"><Icon name="edit" :size="18" /></button><button type="button" class="icon-button danger-text" :aria-label="`删除合集：${activeAlbum.name}`" :disabled="busy || loading" @click="showDialog('delete', activeAlbum)"><Icon name="trash" :size="18" /></button></div></div>
      <p v-if="memberError" class="error-box" role="alert">{{ memberError }}<button type="button" class="text-button" :disabled="busy || memberLoading" @click="refresh">刷新成员</button></p>
      <p v-if="memberLoading && !members.length" class="album-loading" role="status"><span class="loader" />正在读取合集内容…</p>
      <div v-else-if="members.length" class="media-grid album-member-grid" :class="{ 'photo-grid': type === 'image', 'book-grid': type === 'comic' }" :aria-busy="memberLoading"><div v-for="item in members" :key="item.id" class="album-member"><MediaCard :item="item" @open="openItem" @favorite="favorite" /><button type="button" class="text-button album-remove" :aria-label="`从合集中移除：${item.title}`" :disabled="busy || memberLoading" @click="removeItem(item)"><Icon name="close" :size="15" />移出合集</button></div></div>
      <div v-else-if="!memberError" class="empty-state"><Icon name="albums" :size="48" /><h2>合集里还没有可见内容</h2><p>加入已有{{ typeLabels[type] }}，便于下次集中浏览。授权失效或进入回收站的内容会自动隐藏。</p><button type="button" class="primary-button" :disabled="busy || loading" @click="showDialog('add', activeAlbum)"><Icon name="plus" />添加内容</button></div>
      <div v-if="memberTotal > pageSize" class="pagination"><button type="button" class="secondary-button" :disabled="busy || memberLoading || memberPage <= 1" @click="changeMemberPage(-1)">上一页</button><span>第 {{ memberPage }} / {{ Math.ceil(memberTotal / pageSize) }} 页</span><button type="button" class="secondary-button" :disabled="busy || memberLoading || memberPage * pageSize >= memberTotal" @click="changeMemberPage(1)">下一页</button></div>
    </template>
    <template v-else>
      <p v-if="loading && !albums.length" class="album-loading" role="status"><span class="loader" />正在读取合集…</p>
      <div v-else-if="albums.length" class="album-grid" :aria-busy="loading"><article v-for="album in albums" :key="album.id" class="album-card"><button type="button" class="album-open" :aria-label="`打开合集：${album.name}`" :disabled="loading" @click="openAlbum(album)"><div class="album-art" :class="`shortcut-${album.type}`"><img v-if="album.coverUrl && !failedCovers.has(album.id)" :src="album.coverUrl" alt="" loading="lazy" decoding="async" @error="coverFailed(album.id)" /><Icon v-else :name="album.type" :size="42" /><span class="album-art-badge"><Icon name="albums" :size="15" />{{ typeLabels[album.type] }}合集</span></div><div class="album-card-copy"><h2>{{ album.name }}</h2><p>{{ album.itemCount }} 个可见内容 · {{ formatDate(album.updatedAt) }}</p></div></button><div class="album-card-actions"><button type="button" class="text-button" :aria-label="`重命名合集：${album.name}`" :disabled="busy || loading" @click="showDialog('rename', album)"><Icon name="edit" :size="16" />改名</button><button type="button" class="text-button danger-text" :aria-label="`删除合集：${album.name}`" :disabled="busy || loading" @click="showDialog('delete', album)"><Icon name="trash" :size="16" />删除合集</button></div></article></div>
      <div v-else-if="!listError" class="empty-state"><Icon name="albums" :size="50" /><h2>创建你的第一个{{ typeLabels[type] }}合集</h2><p>按系列、主题或自己的习惯，把相关内容放在一起。</p><button type="button" class="primary-button" @click="showDialog('create')"><Icon name="plus" />新建合集</button></div>
    </template>
  </section>

  <DialogShell v-if="dialog" :title="dialogTitle" @close="closeDialog">
    <div class="album-dialog" :aria-busy="busy">
      <template v-if="dialog === 'create' || dialog === 'rename'"><form class="album-name-form" @submit.prevent="saveAlbum"><p class="muted">{{ dialog === 'create' ? `创建仅自己可见的${typeLabels[type]}合集，之后可加入已有内容。` : '修改名称不会影响合集内的内容。' }}</p><label for="album-name">合集名称<input id="album-name" v-model="name" required maxlength="160" autofocus :disabled="busy || requiresRead" placeholder="例如：喜欢的系列" aria-describedby="album-name-hint" /></label><p id="album-name-hint" class="field-hint">1 至 80 个字符。每个账号最多创建 200 个合集。</p><p v-if="dialogError" class="error-box" role="alert">{{ dialogError }}</p><div class="dialog-actions"><button type="button" class="secondary-button" :disabled="busy" @click="closeDialog">取消</button><button v-if="requiresRead" type="button" class="primary-button" :disabled="busy || loading" @click="reconcile">读取最新合集</button><button v-else type="submit" class="primary-button" :disabled="busy || !validAlbumName(name)">{{ busy ? '保存中…' : dialog === 'create' ? '创建合集' : '保存名称' }}</button></div></form></template>
      <template v-else-if="dialog === 'delete'"><p>确定删除合集“{{ target?.name }}”？</p><p class="muted">合集中的{{ typeLabels[type] }}仍保留在媒体库，收藏、标签和阅读进度也会保留。</p><p v-if="dialogError" class="error-box" role="alert">{{ dialogError }}</p><div class="dialog-actions"><button ref="safeCancel" type="button" class="secondary-button" :disabled="busy" @click="closeDialog">保留合集</button><button v-if="requiresRead" type="button" class="primary-button" :disabled="loading || busy" @click="reconcile">读取最新合集</button><button v-else type="button" class="danger-button" :disabled="busy" @click="deleteAlbum">{{ busy ? '删除中…' : '确认删除合集' }}</button></div></template>
      <template v-else-if="dialog === 'add'"><p class="muted">加入“{{ target?.name }}”。只显示你有权访问的{{ typeLabels[type] }}，已加入的内容不会重复添加。</p><form class="album-search" @submit.prevent="searchCandidates"><label for="album-candidate-search">搜索可添加内容<input id="album-candidate-search" v-model="candidateSearch" maxlength="100" placeholder="按标题、文件名或标签查找" :disabled="busy" /></label><button type="submit" class="secondary-button" :disabled="busy || candidateLoading"><Icon name="search" :size="17" />搜索</button></form><p v-if="dialogError" class="error-box" role="alert">{{ dialogError }}<button v-if="requiresRead" type="button" class="text-button" :disabled="busy || loading" @click="reconcile">读取最新合集</button></p><p v-if="candidateError" class="error-box" role="alert">{{ candidateError }}<button type="button" class="text-button" :disabled="busy || candidateLoading" @click="refreshCandidates">重新读取内容</button></p><p v-if="candidateLoading" class="album-loading" role="status"><span class="loader" />正在读取可添加内容…</p><div v-else-if="candidates.length" class="album-candidates"><article v-for="item in candidates" :key="item.id" class="album-candidate"><span class="candidate-icon"><Icon :name="item.type" :size="23" /></span><div><h3>{{ item.title }}</h3><p>{{ item.relativePath }}</p></div><button type="button" class="secondary-button" :aria-label="`${addedIDs.has(item.id) ? '已加入合集' : '加入合集'}：${item.title}`" :disabled="busy || requiresRead || addedIDs.has(item.id)" @click="addItem(item)"><Icon :name="addedIDs.has(item.id) ? 'check' : 'plus'" :size="16" />{{ addedIDs.has(item.id) ? '已加入' : '加入' }}</button></article></div><p v-else-if="!candidateError" class="album-candidate-empty muted">{{ appliedSearch ? '没有匹配的内容，请调整搜索。' : `暂无可添加的${typeLabels[type]}，请先将内容加入媒体库。` }}</p><div v-if="candidateTotal > candidateSize" class="pagination album-candidate-pages"><button type="button" class="secondary-button" :disabled="busy || candidateLoading || candidatePage <= 1" @click="changeCandidatePage(-1)">上一页</button><span>第 {{ candidatePage }} / {{ Math.ceil(candidateTotal / candidateSize) }} 页</span><button type="button" class="secondary-button" :disabled="busy || candidateLoading || candidatePage * candidateSize >= candidateTotal" @click="changeCandidatePage(1)">下一页</button></div><p v-if="feedback" class="album-feedback" role="status">{{ feedback }}</p><div class="dialog-actions"><button type="button" class="primary-button" :disabled="busy" @click="closeDialog">完成</button></div></template>
    </div>
  </DialogShell>
</template>

<style scoped>
.media-albums { min-width: 0; }
.media-albums .text-button, .album-dialog .text-button { min-height: 44px; }
.album-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
.album-types { display: flex; gap: 6px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 4px; max-width: 100%; }
.album-types > button { display: flex; align-items: center; justify-content: center; gap: 8px; border: 0; border-radius: 7px; background: transparent; min-height: 44px; padding: 10px 14px; font-weight: 600; color: var(--muted); }
.album-types > button.active { background: var(--accent-soft); color: var(--accent); }
.album-intro { font-size: 12px; line-height: 1.9; margin: 20px 0 24px; }
.album-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 22px; }
.album-card { border: 1px solid var(--line); background: var(--surface); border-radius: 12px; min-width: 0; overflow: hidden; }
.album-open { display: block; background: transparent; border: 0; padding: 0; width: 100%; text-align: left; }
.album-art { display: flex; align-items: center; justify-content: center; position: relative; aspect-ratio: 16 / 10; overflow: hidden; }
.album-art.shortcut-video { background: var(--video-tint); color: var(--video-ink); }
.album-art.shortcut-comic { background: var(--comic-tint); color: var(--comic-ink); }
.album-art.shortcut-image { background: var(--image-tint); color: var(--image-ink); }
.album-art img { width: 100%; height: 100%; object-fit: cover; }
.album-art-badge { display: inline-flex; align-items: center; gap: 6px; position: absolute; left: 12px; bottom: 12px; border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 5px; padding: 6px 8px; font-size: 11px; }
.album-card-copy { padding: 18px 18px 10px; }
.album-card-copy h2 { font-size: 16px; line-height: 1.6; margin: 0; overflow-wrap: anywhere; }
.album-card-copy p { color: var(--muted); font-size: 12px; line-height: 1.8; margin: 7px 0 0; }
.album-card-actions { display: flex; justify-content: space-between; gap: 12px; padding: 0 14px 10px; }
.album-card-actions .text-button { min-height: 44px; padding: 8px 4px; font-size: 12px; }
.album-detail-heading { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; margin: 8px 0 28px; }
.album-detail-heading > .text-button { min-height: 44px; }
.album-heading-copy { flex: 1; min-width: 0; }
.album-heading-copy h2 { margin: 0; font-size: 20px; line-height: 1.6; overflow-wrap: anywhere; }
.album-heading-copy p { font-size: 12px; margin: 5px 0 0; }
.album-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.album-actions .secondary-button { font-size: 12px; }
.album-member { min-width: 0; }
.album-remove { font-size: 12px; min-height: 44px; margin-top: 5px; }
.album-feedback { color: var(--accent); font-size: 12px; line-height: 1.9; overflow-wrap: anywhere; margin-block: 16px; }
.album-loading { display: flex; align-items: center; justify-content: center; gap: 12px; color: var(--muted); min-height: 140px; font-size: 13px; }
.media-albums .error-box { margin-bottom: 22px; }
.album-dialog { padding: 26px; min-width: 0; }
.album-dialog > p, .album-name-form > .muted { line-height: 1.9; font-size: 13px; overflow-wrap: anywhere; }
.album-name-form, .album-search label { display: flex; flex-direction: column; gap: 12px; }
.album-name-form > label { display: flex; flex-direction: column; gap: 9px; margin-top: 7px; font-size: 12px; }
.album-name-form input, .album-search input { width: 100%; min-width: 0; min-height: 44px; }
.album-name-form .field-hint { margin: 0; }
.album-dialog .dialog-actions { margin-top: 22px; flex-wrap: wrap; }
.album-search { display: flex; align-items: end; gap: 12px; margin-block: 20px; }
.album-search label { flex: 1; min-width: 0; font-size: 12px; }
.album-candidates { display: flex; flex-direction: column; gap: 10px; }
.album-candidate { display: flex; align-items: center; gap: 12px; border: 1px solid var(--line); border-radius: 9px; padding: 12px; min-width: 0; }
.candidate-icon { display: grid; place-items: center; background: var(--surface-subtle); border-radius: 8px; width: 44px; height: 48px; flex-shrink: 0; color: var(--muted); }
.album-candidate > div { flex: 1; min-width: 0; }
.album-candidate h3 { margin: 0; font-size: 13px; line-height: 1.7; overflow-wrap: anywhere; }
.album-candidate p { margin: 5px 0 0; color: var(--muted); font-size: 11px; line-height: 1.7; overflow-wrap: anywhere; }
.album-candidate .secondary-button { flex-shrink: 0; font-size: 12px; padding-inline: 12px; }
.album-candidate-empty { padding-block: 35px; text-align: center; line-height: 1.9; font-size: 13px; }
.album-candidate-pages { padding-block: 22px 0; }
@media (max-width: 767px) {
  .album-toolbar { align-items: stretch; gap: 12px; }
  .album-types { width: 100%; }
  .album-types > button { flex: 1; padding: 10px 6px; font-size: 12px; gap: 5px; }
  .album-toolbar > .primary-button { width: 100%; }
  .album-grid { grid-template-columns: minmax(0, 1fr); gap: 18px; }
  .album-detail-heading { align-items: start; }
  .album-detail-heading > .text-button { flex-basis: 100%; justify-content: start; }
  .album-actions { width: 100%; }
  .album-actions > .secondary-button { flex: 1; padding-inline: 10px; }
  .album-heading-copy h2 { font-size: 18px; }
  .album-dialog { padding: 21px 18px; }
  .album-search { flex-direction: column; align-items: stretch; }
  .album-search input, .album-name-form input { font-size: 16px; }
  .album-candidate { gap: 9px; padding: 11px; flex-wrap: wrap; }
  .album-candidate > div { min-width: calc(100% - 55px); }
  .album-candidate > button { width: 100%; }
}
</style>
